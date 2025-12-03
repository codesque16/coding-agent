"""Docker-based sandbox backend for development environments."""

import asyncio
import uuid
import os
import base64
from datetime import datetime
from typing import AsyncGenerator, List, Optional, Dict, Any

import docker
from docker.models.containers import Container
from docker.errors import NotFound

from ..interfaces import Sandbox, SandboxBackend
from ..models import (
    SandboxConfig,
    SandboxInfo,
    SandboxStatus,
    ExecResult,
    ProcessHandle,
    FileInfo,
    TEMPLATES,
)


class DockerSandbox(Sandbox):
    """
    Docker container-based sandbox implementation.
    
    Uses Docker containers for isolation. Suitable for development
    environments where hardware-level isolation is not required.
    """
    
    def __init__(
        self,
        container: Container,
        config: SandboxConfig,
        preview_host: str = "localhost",
        port_mapping: Dict[int, int] = None,
    ):
        self._container = container
        self._config = config
        self._preview_host = preview_host
        self._port_mapping = port_mapping or {}
        self._spawned_processes: Dict[str, ProcessHandle] = {}
        self._created_at = datetime.utcnow()
    
    @property
    def id(self) -> str:
        return self._container.id[:12]
    
    @property
    def info(self) -> SandboxInfo:
        self._container.reload()
        status_map = {
            "created": SandboxStatus.CREATING,
            "running": SandboxStatus.RUNNING,
            "paused": SandboxStatus.PAUSED,
            "exited": SandboxStatus.TERMINATED,
            "dead": SandboxStatus.ERROR,
        }
        return SandboxInfo(
            id=self.id,
            status=status_map.get(self._container.status, SandboxStatus.ERROR),
            template=self._config.template,
            created_at=self._created_at,
            preview_base_url=f"http://{self._preview_host}",
            ip_address=self._get_container_ip(),
        )
    
    def _get_container_ip(self) -> Optional[str]:
        """Get the container's IP address."""
        try:
            self._container.reload()
            networks = self._container.attrs.get("NetworkSettings", {}).get("Networks", {})
            for network in networks.values():
                ip = network.get("IPAddress")
                if ip:
                    return ip
        except Exception:
            pass
        return None
    
    # ============ File Operations ============
    
    async def write_file(self, path: str, content: str | bytes) -> None:
        """Write content to a file in the container."""
        if not path.startswith("/"):
            path = f"{self._config.working_dir}/{path}"
        
        # Ensure parent directory exists
        parent_dir = os.path.dirname(path)
        if parent_dir:
            await self.exec(f"mkdir -p {parent_dir}", timeout=5)
        
        # Write file using base64 to handle special characters
        if isinstance(content, str):
            content = content.encode("utf-8")
        
        b64_content = base64.b64encode(content).decode("ascii")
        
        # Use echo with base64 decode to write file
        result = await self.exec(
            f'echo "{b64_content}" | base64 -d > {path}',
            timeout=10,
        )
        
        if result.exit_code != 0:
            raise IOError(f"Failed to write file {path}: {result.stderr}")
    
    async def read_file(self, path: str) -> str:
        """Read content from a file in the container."""
        content = await self.read_file_bytes(path)
        return content.decode("utf-8")
    
    async def read_file_bytes(self, path: str) -> bytes:
        """Read file content as bytes."""
        if not path.startswith("/"):
            path = f"{self._config.working_dir}/{path}"
        
        result = await self.exec(f"base64 {path}", timeout=10)
        
        if result.exit_code != 0:
            if "No such file" in result.stderr:
                raise FileNotFoundError(f"File not found: {path}")
            raise IOError(f"Failed to read file {path}: {result.stderr}")
        
        return base64.b64decode(result.stdout.strip())
    
    async def delete_file(self, path: str) -> None:
        """Delete a file or directory from the container."""
        if not path.startswith("/"):
            path = f"{self._config.working_dir}/{path}"
        
        result = await self.exec(f"rm -rf {path}", timeout=10)
        
        if result.exit_code != 0:
            raise IOError(f"Failed to delete {path}: {result.stderr}")
    
    async def list_files(self, path: str = "/", recursive: bool = False) -> List[FileInfo]:
        """List files and directories at the given path."""
        if not path.startswith("/"):
            path = f"{self._config.working_dir}/{path}"
        
        if recursive:
            # Use find for recursive listing
            # Format: permissions size timestamp path
            # %M: permissions (e.g. -rw-r--r--)
            # %s: size in bytes
            # %T@: modification time (unix timestamp)
            # %p: full path
            cmd = f"find {path} -not -path '*/.*' -printf '%M %s %T@ %p\\n'"
            result = await self.exec(cmd, timeout=30)
            
            if result.exit_code != 0:
                return []
                
            files = []
            for line in result.stdout.strip().split("\n"):
                parts = line.split(" ", 3)
                if len(parts) == 4:
                    permissions, size, timestamp, full_path = parts
                    
                    # Skip the root directory itself if it appears
                    if full_path == path:
                        continue
                        
                    # Normalize path
                    rel_path = full_path
                    
                    files.append(FileInfo(
                        path=rel_path,
                        is_directory=permissions.startswith("d"),
                        size_bytes=int(size),
                        # modified_at=datetime.fromtimestamp(float(timestamp)), # Interface doesn't have modified_at yet?
                        permissions=permissions,
                    ))
            return files
        else:
            # Use ls with specific format for parsing
            result = await self.exec(
                f'ls -la --time-style=+%s {path} 2>/dev/null || echo "NOT_FOUND"',
                timeout=10,
            )
            
            if "NOT_FOUND" in result.stdout or result.exit_code != 0:
                return []
            
            files = []
            for line in result.stdout.strip().split("\n")[1:]:  # Skip "total" line
                parts = line.split()
                if len(parts) >= 7:
                    permissions = parts[0]
                    file_size = int(parts[4]) if parts[4].isdigit() else 0
                    file_timestamp = int(parts[5]) if parts[5].isdigit() else 0
                    name = " ".join(parts[6:])
                    
                    if name not in (".", ".."):
                        files.append(FileInfo(
                            path=f"{path}/{name}".replace("//", "/"),
                            is_directory=permissions.startswith("d"),
                            size_bytes=file_size,
                            permissions=permissions,
                        ))
            
            return files
    
    async def file_exists(self, path: str) -> bool:
        """Check if a file or directory exists."""
        if not path.startswith("/"):
            path = f"{self._config.working_dir}/{path}"
        
        result = await self.exec(f'test -e {path} && echo "EXISTS"', timeout=5)
        return "EXISTS" in result.stdout
    
    async def mkdir(self, path: str, parents: bool = True) -> None:
        """Create a directory."""
        if not path.startswith("/"):
            path = f"{self._config.working_dir}/{path}"
        
        flag = "-p" if parents else ""
        result = await self.exec(f"mkdir {flag} {path}", timeout=5)
        
        if result.exit_code != 0:
            raise IOError(f"Failed to create directory {path}: {result.stderr}")
    
    # ============ Command Execution ============
    
    async def exec(
        self,
        command: str,
        cwd: Optional[str] = None,
        env: Optional[Dict[str, str]] = None,
        timeout: int = 30,
    ) -> ExecResult:
        """Execute a command and wait for completion."""
        work_dir = cwd or self._config.working_dir
        
        # Build environment
        environment = dict(self._config.env_vars)
        if env:
            environment.update(env)
        
        # Run in event loop executor to not block
        loop = asyncio.get_event_loop()
        
        start_time = datetime.utcnow()
        
        try:
            exit_code, output = await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    lambda: self._container.exec_run(
                        cmd=["sh", "-c", command],
                        workdir=work_dir,
                        environment=environment,
                        demux=True,
                    )
                ),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            return ExecResult(
                stdout="",
                stderr=f"Command timed out after {timeout} seconds",
                exit_code=-1,
                duration_ms=timeout * 1000,
            )
        
        duration = (datetime.utcnow() - start_time).total_seconds() * 1000
        
        stdout = output[0].decode("utf-8") if output[0] else ""
        stderr = output[1].decode("utf-8") if output[1] else ""
        
        return ExecResult(
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            duration_ms=int(duration),
        )
    
    async def exec_stream(
        self,
        command: str,
        cwd: Optional[str] = None,
        env: Optional[Dict[str, str]] = None,
        timeout: int = 30,
    ) -> AsyncGenerator[str, None]:
        """Execute a command and stream output."""
        work_dir = cwd or self._config.working_dir
        
        environment = dict(self._config.env_vars)
        if env:
            environment.update(env)
        
        # Create exec instance
        exec_id = self._container.client.api.exec_create(
            self._container.id,
            cmd=["sh", "-c", command],
            workdir=work_dir,
            environment=environment,
            stdout=True,
            stderr=True,
        )
        
        # Start exec and stream output
        output = self._container.client.api.exec_start(
            exec_id["Id"],
            stream=True,
            demux=False,
        )
        
        for chunk in output:
            if chunk:
                yield chunk.decode("utf-8", errors="replace")
    
    async def spawn(
        self,
        command: str,
        cwd: Optional[str] = None,
        env: Optional[Dict[str, str]] = None,
        ports: Optional[List[int]] = None,
    ) -> ProcessHandle:
        """Start a long-running process."""
        work_dir = cwd or self._config.working_dir
        
        environment = dict(self._config.env_vars)
        if env:
            environment.update(env)
        
        # Generate process ID
        process_id = str(uuid.uuid4())[:8]
        
        # Start process in background with nohup
        # Write PID to a file for later management
        pid_file = f"/tmp/process_{process_id}.pid"
        log_file = f"/tmp/process_{process_id}.log"
        
        spawn_command = f"""
            cd {work_dir} && \
            nohup sh -c '{command}' > {log_file} 2>&1 & \
            echo $! > {pid_file}
        """
        
        result = await self.exec(spawn_command, timeout=5)
        
        if result.exit_code != 0:
            raise RuntimeError(f"Failed to spawn process: {result.stderr}")
        
        # Get the PID
        pid_result = await self.exec(f"cat {pid_file}", timeout=5)
        pid = int(pid_result.stdout.strip()) if pid_result.stdout.strip().isdigit() else None
        
        handle = ProcessHandle(
            id=process_id,
            command=command,
            pid=pid,
            ports=ports or [],
        )
        
        self._spawned_processes[process_id] = handle
        
        return handle
    
    async def kill_process(self, process_id: str) -> None:
        """Kill a spawned process."""
        if process_id not in self._spawned_processes:
            raise ValueError(f"Unknown process: {process_id}")
        
        handle = self._spawned_processes[process_id]
        
        if handle.pid:
            await self.exec(f"kill -9 {handle.pid} 2>/dev/null || true", timeout=5)
        
        del self._spawned_processes[process_id]
    
    async def process_logs(
        self,
        process_id: str,
        follow: bool = False,
    ) -> AsyncGenerator[str, None]:
        """Stream logs from a spawned process."""
        log_file = f"/tmp/process_{process_id}.log"
        
        if follow:
            async for chunk in self.exec_stream(f"tail -f {log_file}"):
                yield chunk
        else:
            result = await self.exec(f"cat {log_file}", timeout=10)
            yield result.stdout
    
    # ============ Preview & Networking ============
    
    def get_preview_url(self, port: int = 5173) -> str:
        """Get the public URL for accessing a port on this sandbox."""
        # Check if we have a mapped port
        if port in self._port_mapping:
            host_port = self._port_mapping[port]
            return f"http://{self._preview_host}:{host_port}"
        
        # Otherwise try direct container port (for Docker network access)
        container_ip = self._get_container_ip()
        if container_ip:
            return f"http://{container_ip}:{port}"
        
        # Fallback to localhost with same port
        return f"http://{self._preview_host}:{port}"
    
    # ============ Lifecycle ============
    
    async def pause(self) -> None:
        """Pause the container."""
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._container.pause)
    
    async def resume(self) -> None:
        """Resume the container."""
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._container.unpause)
    
    async def terminate(self) -> None:
        """Terminate and remove the container."""
        loop = asyncio.get_event_loop()
        try:
            await loop.run_in_executor(
                None,
                lambda: self._container.remove(force=True)
            )
        except NotFound:
            pass  # Already removed


class DockerSandboxBackend(SandboxBackend):
    """
    Docker-based sandbox backend.
    
    Uses Docker containers for sandbox isolation. Suitable for
    development environments on macOS and Linux.
    """
    
    def __init__(
        self,
        docker_url: Optional[str] = None,
        preview_host: str = "localhost",
        network_name: str = "sandbox-network",
        base_port: int = 10000,
    ):
        """
        Initialize the Docker backend.
        
        Args:
            docker_url: Docker daemon URL (default: from environment)
            preview_host: Host for preview URLs
            network_name: Docker network name for sandboxes
            base_port: Starting port for port mapping
        """
        self._docker_url = docker_url
        self._preview_host = preview_host
        self._network_name = network_name
        self._base_port = base_port
        self._next_port = base_port
        
        self._client: Optional[docker.DockerClient] = None
        self._sandboxes: Dict[str, DockerSandbox] = {}
    
    @property
    def name(self) -> str:
        return "docker"
    
    async def initialize(self) -> None:
        """Initialize Docker client and network."""
        loop = asyncio.get_event_loop()
        
        # Connect to Docker
        self._client = await loop.run_in_executor(
            None,
            lambda: docker.from_env() if not self._docker_url else docker.DockerClient(base_url=self._docker_url)
        )
        
        # Ensure network exists
        await self._ensure_network()
    
    def _ensure_initialized(self) -> docker.DockerClient:
        """Ensure the client is initialized."""
        if self._client is None:
            raise RuntimeError("DockerBackend not initialized. Call initialize() first.")
        return self._client
    
    async def _ensure_network(self) -> None:
        """Ensure the sandbox network exists."""
        loop = asyncio.get_event_loop()
        client = self._ensure_initialized()
        
        try:
            await loop.run_in_executor(
                None,
                lambda: client.networks.get(self._network_name)
            )
        except NotFound:
            await loop.run_in_executor(
                None,
                lambda: client.networks.create(
                    self._network_name,
                    driver="bridge",
                )
            )
    
    async def shutdown(self) -> None:
        """Shutdown backend and cleanup."""
        # Terminate all sandboxes
        for sandbox_id in list(self._sandboxes.keys()):
            try:
                await self.terminate_sandbox(sandbox_id)
            except Exception:
                pass
        
        if self._client:
            self._client.close()
    
    async def create_sandbox(self, config: SandboxConfig) -> Sandbox:
        """Create a new Docker container sandbox."""
        loop = asyncio.get_event_loop()
        client = self._ensure_initialized()
        
        # Get template info
        template_info = TEMPLATES.get(config.template)
        if not template_info:
            raise ValueError(f"Unknown template: {config.template}")
        
        image = template_info["base_image"]
        
        # Pull image if needed
        try:
            await loop.run_in_executor(
                None,
                lambda: client.images.get(image)
            )
        except NotFound:
            await loop.run_in_executor(
                None,
                lambda: client.images.pull(image)
            )
        
        # Allocate ports for common dev server ports
        port_mapping = {}
        ports_to_expose = config.network.exposed_ports or [3000, 5173, 8080]
        
        port_bindings = {}
        for port in ports_to_expose:
            host_port = self._next_port
            self._next_port += 1
            port_mapping[port] = host_port
            port_bindings[f"{port}/tcp"] = host_port
        
        # Create container
        container = await loop.run_in_executor(
            None,
            lambda: client.containers.run(
                image=image,
                command="sleep infinity",  # Keep container running
                detach=True,
                working_dir=config.working_dir,
                environment=config.env_vars,
                mem_limit=f"{config.resources.memory_mb}m",
                cpu_count=config.resources.cpu,
                network=self._network_name,
                ports=port_bindings,
                labels={
                    "sandbox": "true",
                    "template": config.template,
                },
            )
        )
        
        sandbox = DockerSandbox(
            container=container,
            config=config,
            preview_host=self._preview_host,
            port_mapping=port_mapping,
        )
        
        self._sandboxes[sandbox.id] = sandbox
        
        return sandbox
    
    async def get_sandbox(self, sandbox_id: str) -> Optional[Sandbox]:
        """Get an existing sandbox by ID."""
        return self._sandboxes.get(sandbox_id)
    
    async def list_sandboxes(self) -> List[SandboxInfo]:
        """List all active sandboxes."""
        return [sandbox.info for sandbox in self._sandboxes.values()]
    
    async def terminate_sandbox(self, sandbox_id: str) -> None:
        """Terminate a sandbox by ID."""
        sandbox = self._sandboxes.get(sandbox_id)
        if sandbox:
            await sandbox.terminate()
            del self._sandboxes[sandbox_id]
    
    async def health_check(self) -> Dict[str, Any]:
        """Check Docker daemon health."""
        loop = asyncio.get_event_loop()
        
        try:
            client = self._ensure_initialized()
            info = await loop.run_in_executor(
                None,
                lambda: client.info()
            )
            return {
                "status": "healthy",
                "backend": "docker",
                "docker_version": info.get("ServerVersion"),
                "containers_running": info.get("ContainersRunning", 0),
                "active_sandboxes": len(self._sandboxes),
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "backend": "docker",
                "error": str(e),
            }
