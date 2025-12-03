"""
Sandbox HTTP Service.

A FastAPI service that provides an HTTP API for managing Docker-based sandboxes.
This is used for local development. In production, this would be replaced by
a Firecracker-based service.
"""

import asyncio
import base64
import os
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Any

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
import docker
from docker.models.containers import Container
from docker.errors import NotFound, APIError


# =============================================================
# Pydantic Models
# =============================================================

class ResourceConfig(BaseModel):
    cpu: int = 1
    memory_mb: int = 512
    disk_mb: int = 1024


class NetworkConfig(BaseModel):
    enable_internet: bool = True
    exposed_ports: List[int] = Field(default_factory=lambda: [3000, 5173, 8080])


class CreateSandboxRequest(BaseModel):
    template: str = "nodejs-20"
    resources: ResourceConfig = Field(default_factory=ResourceConfig)
    network: NetworkConfig = Field(default_factory=NetworkConfig)
    env_vars: Dict[str, str] = Field(default_factory=dict)
    working_dir: str = "/app"
    timeout_seconds: int = 3600


class SandboxResponse(BaseModel):
    id: str
    status: str
    template: str
    ip_address: Optional[str] = None
    preview_url: Optional[str] = None
    created_at: str


class WriteFileRequest(BaseModel):
    path: str
    content: str
    encoding: str = "utf-8"  # or "base64"


class ExecRequest(BaseModel):
    command: str
    cwd: str = "/app"
    env: Dict[str, str] = Field(default_factory=dict)
    timeout: int = 30


class ExecResponse(BaseModel):
    stdout: str
    stderr: str
    exit_code: int
    duration_ms: int


class SpawnRequest(BaseModel):
    command: str
    cwd: str = "/app"
    env: Dict[str, str] = Field(default_factory=dict)
    ports: List[int] = Field(default_factory=list)


class SpawnResponse(BaseModel):
    process_id: str
    pid: Optional[int] = None


class MkdirRequest(BaseModel):
    path: str
    parents: bool = True


class FileInfo(BaseModel):
    path: str
    is_directory: bool
    size_bytes: int = 0
    permissions: str = ""


# =============================================================
# Template Definitions
# =============================================================

TEMPLATES = {
    "nodejs-20": {
        "image": "node:20-slim",
        "working_dir": "/app",
    },
    "nodejs-18": {
        "image": "node:18-slim",
        "working_dir": "/app",
    },
    "python-3.11": {
        "image": "python:3.11-slim",
        "working_dir": "/app",
    },
    "python-3.12": {
        "image": "python:3.12-slim",
        "working_dir": "/app",
    },
    "ubuntu-22.04": {
        "image": "ubuntu:22.04",
        "working_dir": "/root",
    },
}


# =============================================================
# Sandbox Manager
# =============================================================

class SandboxManager:
    """Manages Docker-based sandboxes."""
    
    def __init__(self):
        self.client = docker.from_env()
        self.sandboxes: Dict[str, Dict[str, Any]] = {}
        self.preview_host = os.environ.get("PREVIEW_HOST", "localhost")
        self.base_port = 10000
        self.next_port = self.base_port
    
    def _allocate_ports(self, ports: List[int]) -> Dict[int, int]:
        """Allocate host ports for container ports."""
        mapping = {}
        for port in ports:
            # Find next available port
            while True:
                current_port = self.next_port
                self.next_port += 1
                
                if self._is_port_available(current_port):
                    mapping[port] = current_port
                    break
        return mapping

    def _is_port_available(self, port: int) -> bool:
        """Check if a port is available on the host."""
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            return s.connect_ex(('localhost', port)) != 0
    
    async def create_sandbox(self, request: CreateSandboxRequest) -> SandboxResponse:
        """Create a new sandbox container."""
        template = TEMPLATES.get(request.template)
        if not template:
            raise HTTPException(status_code=400, detail=f"Unknown template: {request.template}")
        
        # Pull image if needed
        try:
            self.client.images.get(template["image"])
        except NotFound:
            self.client.images.pull(template["image"])
        
        # Allocate ports
        port_mapping = self._allocate_ports(request.network.exposed_ports)
        port_bindings = {f"{p}/tcp": hp for p, hp in port_mapping.items()}
        
        # Create container
        container = self.client.containers.run(
            image=template["image"],
            command="sleep infinity",
            detach=True,
            working_dir=request.working_dir,
            environment=request.env_vars,
            mem_limit=f"{request.resources.memory_mb}m",
            cpu_count=request.resources.cpu,
            ports=port_bindings,
            labels={"sandbox": "true", "template": request.template},
        )
        
        sandbox_id = container.id[:12]
        
        # Get container IP
        container.reload()
        networks = container.attrs.get("NetworkSettings", {}).get("Networks", {})
        ip_address = None
        for network in networks.values():
            ip_address = network.get("IPAddress")
            if ip_address:
                break
        
        # Store sandbox info
        self.sandboxes[sandbox_id] = {
            "container": container,
            "template": request.template,
            "port_mapping": port_mapping,
            "created_at": datetime.utcnow(),
            "processes": {},
        }
        
        # Build preview URL
        preview_port = port_mapping.get(5173) or port_mapping.get(3000) or list(port_mapping.values())[0] if port_mapping else None
        preview_url = f"http://{self.preview_host}:{preview_port}" if preview_port else None
        
        return SandboxResponse(
            id=sandbox_id,
            status="running",
            template=request.template,
            ip_address=ip_address,
            preview_url=preview_url,
            created_at=datetime.utcnow().isoformat(),
        )
    
    async def get_sandbox(self, sandbox_id: str) -> SandboxResponse:
        """Get sandbox information."""
        if sandbox_id not in self.sandboxes:
            raise HTTPException(status_code=404, detail="Sandbox not found")
        
        info = self.sandboxes[sandbox_id]
        container = info["container"]
        container.reload()
        
        return SandboxResponse(
            id=sandbox_id,
            status=container.status,
            template=info["template"],
            ip_address=self._get_container_ip(container),
            preview_url=None,
            created_at=info["created_at"].isoformat(),
        )
    
    def _get_container_ip(self, container: Container) -> Optional[str]:
        """Get container IP address."""
        try:
            networks = container.attrs.get("NetworkSettings", {}).get("Networks", {})
            for network in networks.values():
                ip = network.get("IPAddress")
                if ip:
                    return ip
        except Exception:
            pass
        return None
    
    async def list_sandboxes(self) -> List[SandboxResponse]:
        """List all sandboxes."""
        result = []
        for sandbox_id, info in self.sandboxes.items():
            try:
                container = info["container"]
                container.reload()
                result.append(SandboxResponse(
                    id=sandbox_id,
                    status=container.status,
                    template=info["template"],
                    ip_address=self._get_container_ip(container),
                    preview_url=None,
                    created_at=info["created_at"].isoformat(),
                ))
            except Exception:
                pass
        return result
    
    async def terminate_sandbox(self, sandbox_id: str) -> None:
        """Terminate a sandbox."""
        if sandbox_id not in self.sandboxes:
            raise HTTPException(status_code=404, detail="Sandbox not found")
        
        info = self.sandboxes[sandbox_id]
        try:
            info["container"].remove(force=True)
        except NotFound:
            pass
        
        del self.sandboxes[sandbox_id]
    
    async def write_file(self, sandbox_id: str, request: WriteFileRequest) -> None:
        """Write a file to the sandbox."""
        if sandbox_id not in self.sandboxes:
            raise HTTPException(status_code=404, detail="Sandbox not found")
        
        container = self.sandboxes[sandbox_id]["container"]
        
        # Decode content
        if request.encoding == "base64":
            content = base64.b64decode(request.content)
        else:
            content = request.content.encode("utf-8")
        
        # Create parent directory
        parent = os.path.dirname(request.path)
        if parent:
            container.exec_run(["mkdir", "-p", parent])
        
        # Write file using base64
        b64_content = base64.b64encode(content).decode("ascii")
        result = container.exec_run(
            ["sh", "-c", f'echo "{b64_content}" | base64 -d > {request.path}']
        )
        
        if result.exit_code != 0:
            raise HTTPException(status_code=500, detail=f"Failed to write file: {result.output.decode()}")
    
    async def read_file(self, sandbox_id: str, path: str) -> bytes:
        """Read a file from the sandbox."""
        if sandbox_id not in self.sandboxes:
            raise HTTPException(status_code=404, detail="Sandbox not found")
        
        container = self.sandboxes[sandbox_id]["container"]
        
        result = container.exec_run(["base64", path])
        
        if result.exit_code != 0:
            if b"No such file" in result.output:
                raise HTTPException(status_code=404, detail="File not found")
            raise HTTPException(status_code=500, detail=f"Failed to read file: {result.output.decode()}")
        
        return base64.b64decode(result.output.strip())
    
    async def delete_file(self, sandbox_id: str, path: str) -> None:
        """Delete a file from the sandbox."""
        if sandbox_id not in self.sandboxes:
            raise HTTPException(status_code=404, detail="Sandbox not found")
        
        container = self.sandboxes[sandbox_id]["container"]
        container.exec_run(["rm", "-rf", path])
    
    async def list_files(self, sandbox_id: str, path: str, recursive: bool = False) -> List[FileInfo]:
        """List files in the sandbox."""
        if sandbox_id not in self.sandboxes:
            raise HTTPException(status_code=404, detail="Sandbox not found")
        
        container = self.sandboxes[sandbox_id]["container"]
        
        if recursive:
            # Use find for recursive listing
            cmd = f"find {path} -not -path '*/.*' -printf '%M %s %T@ %p\\n'"
            result = container.exec_run(["sh", "-c", cmd])
            
            if result.exit_code != 0:
                return []
                
            files = []
            output = result.output.decode()
            for line in output.strip().split("\n"):
                parts = line.split(" ", 3)
                if len(parts) == 4:
                    permissions, size, timestamp, full_path = parts
                    
                    # Skip the root directory itself if it appears
                    if full_path == path:
                        continue
                        
                    files.append(FileInfo(
                        path=full_path,
                        is_directory=permissions.startswith("d"),
                        size_bytes=int(size),
                        permissions=permissions,
                    ))
            return files
        else:
            result = container.exec_run(
                ["sh", "-c", f'ls -la {path} 2>/dev/null || echo "NOT_FOUND"']
            )
            
            output = result.output.decode()
            if "NOT_FOUND" in output:
                return []
            
            files = []
            for line in output.strip().split("\n")[1:]:  # Skip "total" line
                parts = line.split()
                if len(parts) >= 9:
                    permissions = parts[0]
                    size = int(parts[4]) if parts[4].isdigit() else 0
                    name = " ".join(parts[8:])
                    
                    if name not in (".", ".."):
                        files.append(FileInfo(
                            path=f"{path}/{name}".replace("//", "/"),
                            is_directory=permissions.startswith("d"),
                            size_bytes=size,
                            permissions=permissions,
                        ))
            
            return files
    
    async def file_exists(self, sandbox_id: str, path: str) -> bool:
        """Check if a file exists."""
        if sandbox_id not in self.sandboxes:
            raise HTTPException(status_code=404, detail="Sandbox not found")
        
        container = self.sandboxes[sandbox_id]["container"]
        result = container.exec_run(["test", "-e", path])
        return result.exit_code == 0
    
    async def mkdir(self, sandbox_id: str, request: MkdirRequest) -> None:
        """Create a directory."""
        if sandbox_id not in self.sandboxes:
            raise HTTPException(status_code=404, detail="Sandbox not found")
        
        container = self.sandboxes[sandbox_id]["container"]
        flag = "-p" if request.parents else ""
        container.exec_run(["mkdir", flag, request.path])
    
    async def exec_command(self, sandbox_id: str, request: ExecRequest) -> ExecResponse:
        """Execute a command in the sandbox."""
        if sandbox_id not in self.sandboxes:
            raise HTTPException(status_code=404, detail="Sandbox not found")
        
        container = self.sandboxes[sandbox_id]["container"]
        
        start = datetime.utcnow()
        
        try:
            result = container.exec_run(
                cmd=["sh", "-c", request.command],
                workdir=request.cwd,
                environment=request.env,
                demux=True,
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
        
        duration = (datetime.utcnow() - start).total_seconds() * 1000
        
        stdout = result.output[0].decode("utf-8") if result.output[0] else ""
        stderr = result.output[1].decode("utf-8") if result.output[1] else ""
        
        return ExecResponse(
            stdout=stdout,
            stderr=stderr,
            exit_code=result.exit_code,
            duration_ms=int(duration),
        )
    
    async def spawn_process(self, sandbox_id: str, request: SpawnRequest) -> SpawnResponse:
        """Spawn a long-running process."""
        if sandbox_id not in self.sandboxes:
            raise HTTPException(status_code=404, detail="Sandbox not found")
        
        container = self.sandboxes[sandbox_id]["container"]
        process_id = str(uuid.uuid4())[:8]
        
        pid_file = f"/tmp/process_{process_id}.pid"
        log_file = f"/tmp/process_{process_id}.log"
        
        spawn_cmd = f"""
            cd {request.cwd} && \
            nohup sh -c '{request.command}' > {log_file} 2>&1 & \
            echo $! > {pid_file}
        """
        
        container.exec_run(["sh", "-c", spawn_cmd])
        
        # Get PID
        result = container.exec_run(["cat", pid_file])
        pid = int(result.output.decode().strip()) if result.exit_code == 0 else None
        
        # Store process info
        self.sandboxes[sandbox_id]["processes"][process_id] = {
            "pid": pid,
            "command": request.command,
            "log_file": log_file,
        }
        
        return SpawnResponse(process_id=process_id, pid=pid)
    
    async def kill_process(self, sandbox_id: str, process_id: str) -> None:
        """Kill a spawned process."""
        if sandbox_id not in self.sandboxes:
            raise HTTPException(status_code=404, detail="Sandbox not found")
        
        processes = self.sandboxes[sandbox_id].get("processes", {})
        if process_id not in processes:
            raise HTTPException(status_code=404, detail="Process not found")
        
        container = self.sandboxes[sandbox_id]["container"]
        pid = processes[process_id].get("pid")
        
        if pid:
            container.exec_run(["kill", "-9", str(pid)])
        
        del processes[process_id]
    
    async def get_process_logs(self, sandbox_id: str, process_id: str) -> str:
        """Get logs from a spawned process."""
        if sandbox_id not in self.sandboxes:
            raise HTTPException(status_code=404, detail="Sandbox not found")
        
        processes = self.sandboxes[sandbox_id].get("processes", {})
        if process_id not in processes:
            raise HTTPException(status_code=404, detail="Process not found")
        
        container = self.sandboxes[sandbox_id]["container"]
        log_file = processes[process_id]["log_file"]
        
        result = container.exec_run(["cat", log_file])
        return result.output.decode("utf-8", errors="replace")


# =============================================================
# FastAPI App
# =============================================================

app = FastAPI(
    title="Sandbox Service",
    description="HTTP API for managing Docker-based sandboxes",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

manager = SandboxManager()


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    try:
        manager.client.ping()
        return {
            "status": "healthy",
            "backend": "docker",
            "active_sandboxes": len(manager.sandboxes),
        }
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}


@app.post("/sandboxes", response_model=SandboxResponse)
async def create_sandbox(request: CreateSandboxRequest):
    """Create a new sandbox."""
    return await manager.create_sandbox(request)


@app.get("/sandboxes", response_model=List[SandboxResponse])
async def list_sandboxes():
    """List all sandboxes."""
    return await manager.list_sandboxes()


@app.get("/sandboxes/{sandbox_id}", response_model=SandboxResponse)
async def get_sandbox(sandbox_id: str):
    """Get sandbox information."""
    return await manager.get_sandbox(sandbox_id)


@app.delete("/sandboxes/{sandbox_id}")
async def terminate_sandbox(sandbox_id: str):
    """Terminate a sandbox."""
    await manager.terminate_sandbox(sandbox_id)
    return {"status": "terminated"}


@app.post("/sandboxes/{sandbox_id}/files")
async def write_file(sandbox_id: str, request: WriteFileRequest):
    """Write a file to the sandbox."""
    await manager.write_file(sandbox_id, request)
    return {"status": "ok"}


@app.get("/sandboxes/{sandbox_id}/files")
async def read_file(sandbox_id: str, path: str):
    """Read a file from the sandbox."""
    content = await manager.read_file(sandbox_id, path)
    return {"content": base64.b64encode(content).decode("ascii")}


@app.delete("/sandboxes/{sandbox_id}/files")
async def delete_file(sandbox_id: str, path: str):
    """Delete a file from the sandbox."""
    await manager.delete_file(sandbox_id, path)
    return {"status": "ok"}


@app.get("/sandboxes/{sandbox_id}/files/list", response_model=List[FileInfo])
async def list_files(sandbox_id: str, path: str = "/", recursive: bool = False):
    """List files in the sandbox."""
    files = await manager.list_files(sandbox_id, path, recursive)
    return files


@app.get("/sandboxes/{sandbox_id}/files/exists")
async def file_exists(sandbox_id: str, path: str):
    """Check if a file exists."""
    exists = await manager.file_exists(sandbox_id, path)
    return {"exists": exists}


@app.post("/sandboxes/{sandbox_id}/files/mkdir")
async def mkdir(sandbox_id: str, request: MkdirRequest):
    """Create a directory."""
    await manager.mkdir(sandbox_id, request)
    return {"status": "ok"}


@app.post("/sandboxes/{sandbox_id}/exec", response_model=ExecResponse)
async def exec_command(sandbox_id: str, request: ExecRequest):
    """Execute a command in the sandbox."""
    return await manager.exec_command(sandbox_id, request)


@app.post("/sandboxes/{sandbox_id}/spawn", response_model=SpawnResponse)
async def spawn_process(sandbox_id: str, request: SpawnRequest):
    """Spawn a long-running process."""
    return await manager.spawn_process(sandbox_id, request)


@app.delete("/sandboxes/{sandbox_id}/processes/{process_id}")
async def kill_process(sandbox_id: str, process_id: str):
    """Kill a spawned process."""
    await manager.kill_process(sandbox_id, process_id)
    return {"status": "ok"}


@app.get("/sandboxes/{sandbox_id}/processes/{process_id}/logs")
async def get_process_logs(sandbox_id: str, process_id: str):
    """Get logs from a spawned process."""
    logs = await manager.get_process_logs(sandbox_id, process_id)
    return {"logs": logs}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8194)
