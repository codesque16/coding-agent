"""Firecracker-based sandbox backend for production environments."""

import aiohttp
from datetime import datetime
from typing import AsyncGenerator, List, Optional, Dict, Any

from ..interfaces import Sandbox, SandboxBackend
from ..models import (
    SandboxConfig,
    SandboxInfo,
    SandboxStatus,
    ExecResult,
    ProcessHandle,
    FileInfo,
)


class FirecrackerSandbox(Sandbox):
    """
    Firecracker MicroVM-based sandbox implementation.
    
    Uses Firecracker MicroVMs for hardware-level isolation.
    Suitable for production environments with untrusted code.
    """
    
    def __init__(
        self,
        sandbox_id: str,
        api_client: "FirecrackerAPIClient",
        config: SandboxConfig,
        vm_ip: str,
        preview_base_url: str,
    ):
        self._id = sandbox_id
        self._api = api_client
        self._config = config
        self._vm_ip = vm_ip
        self._preview_base_url = preview_base_url
        self._created_at = datetime.utcnow()
        self._status = SandboxStatus.RUNNING
    
    @property
    def id(self) -> str:
        return self._id
    
    @property
    def info(self) -> SandboxInfo:
        return SandboxInfo(
            id=self._id,
            status=self._status,
            template=self._config.template,
            created_at=self._created_at,
            preview_base_url=self._preview_base_url,
            ip_address=self._vm_ip,
        )
    
    # ============ File Operations ============
    
    async def write_file(self, path: str, content: str | bytes) -> None:
        """Write content to a file in the MicroVM."""
        if not path.startswith("/"):
            path = f"{self._config.working_dir}/{path}"
        
        if isinstance(content, str):
            content = content.encode("utf-8")
        
        await self._api.write_file(self._id, path, content)
    
    async def read_file(self, path: str) -> str:
        """Read content from a file in the MicroVM."""
        content = await self.read_file_bytes(path)
        return content.decode("utf-8")
    
    async def read_file_bytes(self, path: str) -> bytes:
        """Read file content as bytes."""
        if not path.startswith("/"):
            path = f"{self._config.working_dir}/{path}"
        
        return await self._api.read_file(self._id, path)
    
    async def delete_file(self, path: str) -> None:
        """Delete a file or directory from the MicroVM."""
        if not path.startswith("/"):
            path = f"{self._config.working_dir}/{path}"
        
        await self._api.delete_file(self._id, path)
    
    async def list_files(self, path: str = "/", recursive: bool = False) -> List[FileInfo]:
        """List files and directories at the given path."""
        if not path.startswith("/"):
            path = f"{self._config.working_dir}/{path}"
        
        return await self._api.list_files(self._id, path, recursive)
    
    async def file_exists(self, path: str) -> bool:
        """Check if a file or directory exists."""
        if not path.startswith("/"):
            path = f"{self._config.working_dir}/{path}"
        
        return await self._api.file_exists(self._id, path)
    
    async def mkdir(self, path: str, parents: bool = True) -> None:
        """Create a directory."""
        if not path.startswith("/"):
            path = f"{self._config.working_dir}/{path}"
        
        await self._api.mkdir(self._id, path, parents)
    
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
        return await self._api.exec(self._id, command, work_dir, env, timeout)
    
    async def exec_stream(
        self,
        command: str,
        cwd: Optional[str] = None,
        env: Optional[Dict[str, str]] = None,
        timeout: int = 30,
    ) -> AsyncGenerator[str, None]:
        """Execute a command and stream output."""
        work_dir = cwd or self._config.working_dir
        async for chunk in self._api.exec_stream(self._id, command, work_dir, env, timeout):
            yield chunk
    
    async def spawn(
        self,
        command: str,
        cwd: Optional[str] = None,
        env: Optional[Dict[str, str]] = None,
        ports: Optional[List[int]] = None,
    ) -> ProcessHandle:
        """Start a long-running process."""
        work_dir = cwd or self._config.working_dir
        return await self._api.spawn(self._id, command, work_dir, env, ports)
    
    async def kill_process(self, process_id: str) -> None:
        """Kill a spawned process."""
        await self._api.kill_process(self._id, process_id)
    
    async def process_logs(
        self,
        process_id: str,
        follow: bool = False,
    ) -> AsyncGenerator[str, None]:
        """Stream logs from a spawned process."""
        async for chunk in self._api.process_logs(self._id, process_id, follow):
            yield chunk
    
    # ============ Preview & Networking ============
    
    def get_preview_url(self, port: int = 5173) -> str:
        """Get the public URL for accessing a port on this sandbox."""
        # Format: https://{sandbox_id}-{port}.preview.domain.com
        # Or direct IP access for internal networks
        return f"{self._preview_base_url}:{port}"
    
    # ============ Lifecycle ============
    
    async def pause(self) -> None:
        """Pause the MicroVM."""
        await self._api.pause_sandbox(self._id)
        self._status = SandboxStatus.PAUSED
    
    async def resume(self) -> None:
        """Resume the MicroVM."""
        await self._api.resume_sandbox(self._id)
        self._status = SandboxStatus.RUNNING
    
    async def terminate(self) -> None:
        """Terminate the MicroVM."""
        await self._api.terminate_sandbox(self._id)
        self._status = SandboxStatus.TERMINATED


class FirecrackerAPIClient:
    """
    HTTP client for communicating with the Firecracker sandbox daemon.
    
    The daemon manages Firecracker VMs and provides a REST API
    for sandbox operations.
    """
    
    def __init__(self, base_url: str, api_key: Optional[str] = None):
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._session: Optional[aiohttp.ClientSession] = None
    
    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            headers = {}
            if self._api_key:
                headers["Authorization"] = f"Bearer {self._api_key}"
            self._session = aiohttp.ClientSession(
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=300),
            )
        return self._session
    
    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()
    
    async def _request(
        self,
        method: str,
        path: str,
        **kwargs,
    ) -> Dict[str, Any]:
        """Make an HTTP request to the sandbox daemon."""
        session = await self._get_session()
        url = f"{self._base_url}{path}"
        
        async with session.request(method, url, **kwargs) as response:
            if response.status >= 400:
                error_text = await response.text()
                raise RuntimeError(f"API error {response.status}: {error_text}")
            
            if response.content_type == "application/json":
                return await response.json()
            return {"data": await response.text()}
    
    # ============ Sandbox Management ============
    
    async def create_sandbox(
        self,
        config: SandboxConfig,
    ) -> Dict[str, Any]:
        """Create a new MicroVM sandbox."""
        return await self._request(
            "POST",
            "/sandboxes",
            json={
                "template": config.template,
                "resources": {
                    "cpu": config.resources.cpu,
                    "memory_mb": config.resources.memory_mb,
                    "disk_mb": config.resources.disk_mb,
                },
                "network": {
                    "enable_internet": config.network.enable_internet,
                    "exposed_ports": config.network.exposed_ports,
                },
                "env_vars": config.env_vars,
                "working_dir": config.working_dir,
                "timeout_seconds": config.resources.timeout_seconds,
            },
        )
    
    async def get_sandbox(self, sandbox_id: str) -> Dict[str, Any]:
        """Get sandbox information."""
        return await self._request("GET", f"/sandboxes/{sandbox_id}")
    
    async def list_sandboxes(self) -> List[Dict[str, Any]]:
        """List all sandboxes."""
        result = await self._request("GET", "/sandboxes")
        return result.get("sandboxes", [])
    
    async def terminate_sandbox(self, sandbox_id: str) -> None:
        """Terminate a sandbox."""
        await self._request("DELETE", f"/sandboxes/{sandbox_id}")
    
    async def pause_sandbox(self, sandbox_id: str) -> None:
        """Pause a sandbox."""
        await self._request("POST", f"/sandboxes/{sandbox_id}/pause")
    
    async def resume_sandbox(self, sandbox_id: str) -> None:
        """Resume a sandbox."""
        await self._request("POST", f"/sandboxes/{sandbox_id}/resume")
    
    # ============ File Operations ============
    
    async def write_file(
        self,
        sandbox_id: str,
        path: str,
        content: bytes,
    ) -> None:
        """Write a file to the sandbox."""
        import base64
        await self._request(
            "POST",
            f"/sandboxes/{sandbox_id}/files",
            json={
                "path": path,
                "content": base64.b64encode(content).decode("ascii"),
                "encoding": "base64",
            },
        )
    
    async def read_file(self, sandbox_id: str, path: str) -> bytes:
        """Read a file from the sandbox."""
        import base64
        result = await self._request(
            "GET",
            f"/sandboxes/{sandbox_id}/files",
            params={"path": path},
        )
        return base64.b64decode(result["content"])
    
    async def delete_file(self, sandbox_id: str, path: str) -> None:
        """Delete a file from the sandbox."""
        await self._request(
            "DELETE",
            f"/sandboxes/{sandbox_id}/files",
            params={"path": path},
        )
    
    async def list_files(self, sandbox_id: str, path: str, recursive: bool = False) -> List[FileInfo]:
        """List files in the sandbox."""
        result = await self._request(
            "GET",
            f"/sandboxes/{sandbox_id}/files/list",
            params={"path": path, "recursive": str(recursive).lower()},
        )
        # API returns the list directly, not wrapped in {"files": [...]}
        return [
            FileInfo(
                path=f["path"],
                is_directory=f["is_directory"],
                size_bytes=f.get("size_bytes", 0),
                permissions=f.get("permissions", ""),
            )
            for f in result
        ]
    
    async def file_exists(self, sandbox_id: str, path: str) -> bool:
        """Check if a file exists in the sandbox."""
        result = await self._request(
            "GET",
            f"/sandboxes/{sandbox_id}/files/exists",
            params={"path": path},
        )
        return result.get("exists", False)
    
    async def mkdir(self, sandbox_id: str, path: str, parents: bool) -> None:
        """Create a directory in the sandbox."""
        await self._request(
            "POST",
            f"/sandboxes/{sandbox_id}/files/mkdir",
            json={"path": path, "parents": parents},
        )
    
    # ============ Command Execution ============
    
    async def exec(
        self,
        sandbox_id: str,
        command: str,
        cwd: str,
        env: Optional[Dict[str, str]],
        timeout: int,
    ) -> ExecResult:
        """Execute a command in the sandbox."""
        result = await self._request(
            "POST",
            f"/sandboxes/{sandbox_id}/exec",
            json={
                "command": command,
                "cwd": cwd,
                "env": env or {},
                "timeout": timeout,
            },
        )
        return ExecResult(
            stdout=result.get("stdout", ""),
            stderr=result.get("stderr", ""),
            exit_code=result.get("exit_code", -1),
            duration_ms=result.get("duration_ms", 0),
        )
    
    async def exec_stream(
        self,
        sandbox_id: str,
        command: str,
        cwd: str,
        env: Optional[Dict[str, str]],
        timeout: int,
    ) -> AsyncGenerator[str, None]:
        """Execute a command and stream output."""
        session = await self._get_session()
        url = f"{self._base_url}/sandboxes/{sandbox_id}/exec/stream"
        
        async with session.post(
            url,
            json={
                "command": command,
                "cwd": cwd,
                "env": env or {},
                "timeout": timeout,
            },
        ) as response:
            async for line in response.content:
                yield line.decode("utf-8", errors="replace")
    
    async def spawn(
        self,
        sandbox_id: str,
        command: str,
        cwd: str,
        env: Optional[Dict[str, str]],
        ports: Optional[List[int]],
    ) -> ProcessHandle:
        """Spawn a long-running process."""
        result = await self._request(
            "POST",
            f"/sandboxes/{sandbox_id}/spawn",
            json={
                "command": command,
                "cwd": cwd,
                "env": env or {},
                "ports": ports or [],
            },
        )
        return ProcessHandle(
            id=result["process_id"],
            command=command,
            pid=result.get("pid"),
            ports=ports or [],
        )
    
    async def kill_process(self, sandbox_id: str, process_id: str) -> None:
        """Kill a spawned process."""
        await self._request(
            "DELETE",
            f"/sandboxes/{sandbox_id}/processes/{process_id}",
        )
    
    async def process_logs(
        self,
        sandbox_id: str,
        process_id: str,
        follow: bool,
    ) -> AsyncGenerator[str, None]:
        """Stream process logs."""
        session = await self._get_session()
        url = f"{self._base_url}/sandboxes/{sandbox_id}/processes/{process_id}/logs"
        
        async with session.get(url, params={"follow": str(follow).lower()}) as response:
            async for line in response.content:
                yield line.decode("utf-8", errors="replace")
    
    # ============ Health ============
    
    async def health_check(self) -> Dict[str, Any]:
        """Check daemon health."""
        return await self._request("GET", "/health")


class FirecrackerSandboxBackend(SandboxBackend):
    """
    Firecracker-based sandbox backend.
    
    Uses Firecracker MicroVMs for hardware-level isolation.
    Requires a running sandbox daemon on a Linux host with KVM.
    """
    
    def __init__(
        self,
        api_url: str = "http://localhost:8080",
        api_key: Optional[str] = None,
        preview_domain: Optional[str] = None,
    ):
        """
        Initialize the Firecracker backend.
        
        Args:
            api_url: URL of the sandbox daemon API
            api_key: API key for authentication
            preview_domain: Domain for preview URLs (e.g., preview.example.com)
        """
        self._api_url = api_url
        self._api_key = api_key
        self._preview_domain = preview_domain
        
        self._client: Optional[FirecrackerAPIClient] = None
        self._sandboxes: Dict[str, FirecrackerSandbox] = {}
    
    @property
    def name(self) -> str:
        return "firecracker"
    
    async def initialize(self) -> None:
        """Initialize the API client."""
        self._client = FirecrackerAPIClient(
            base_url=self._api_url,
            api_key=self._api_key,
        )
        
        # Verify connection
        await self._client.health_check()
    
    async def shutdown(self) -> None:
        """Shutdown the backend."""
        if self._client:
            await self._client.close()
    
    def _ensure_initialized(self) -> FirecrackerAPIClient:
        """Ensure the client is initialized."""
        if self._client is None:
            raise RuntimeError("FirecrackerBackend not initialized. Call initialize() first.")
        return self._client
    
    async def create_sandbox(self, config: SandboxConfig) -> Sandbox:
        """Create a new Firecracker MicroVM sandbox."""
        client = self._ensure_initialized()
        result = await client.create_sandbox(config)
        
        sandbox_id = result["id"]
        vm_ip = result.get("ip_address", "")
        
        # Build preview URL
        if self._preview_domain:
            preview_base = f"https://{sandbox_id}.{self._preview_domain}"
        else:
            preview_base = f"http://{vm_ip}"
        
        sandbox = FirecrackerSandbox(
            sandbox_id=sandbox_id,
            api_client=client,
            config=config,
            vm_ip=vm_ip,
            preview_base_url=preview_base,
        )
        
        self._sandboxes[sandbox_id] = sandbox
        
        return sandbox
    
    async def get_sandbox(self, sandbox_id: str) -> Optional[Sandbox]:
        """Get an existing sandbox by ID."""
        if sandbox_id in self._sandboxes:
            return self._sandboxes[sandbox_id]
        
        # Try to fetch from daemon
        try:
            client = self._ensure_initialized()
            result = await client.get_sandbox(sandbox_id)
            # Reconstruct sandbox object
            # Note: This won't have the full config, just basic info
            config = SandboxConfig(template=result.get("template", "unknown"))
            sandbox = FirecrackerSandbox(
                sandbox_id=sandbox_id,
                api_client=client,
                config=config,
                vm_ip=result.get("ip_address", ""),
                preview_base_url=result.get("preview_url", ""),
            )
            self._sandboxes[sandbox_id] = sandbox
            return sandbox
        except Exception:
            return None
    
    async def list_sandboxes(self) -> List[SandboxInfo]:
        """List all active sandboxes."""
        client = self._ensure_initialized()
        sandboxes = await client.list_sandboxes()
        return [
            SandboxInfo(
                id=s["id"],
                status=SandboxStatus(s.get("status", "running")),
                template=s.get("template", "unknown"),
                created_at=datetime.fromisoformat(s["created_at"]) if "created_at" in s else datetime.utcnow(),
                preview_base_url=s.get("preview_url"),
                ip_address=s.get("ip_address"),
            )
            for s in sandboxes
        ]
    
    async def terminate_sandbox(self, sandbox_id: str) -> None:
        """Terminate a sandbox by ID."""
        client = self._ensure_initialized()
        await client.terminate_sandbox(sandbox_id)
        if sandbox_id in self._sandboxes:
            del self._sandboxes[sandbox_id]
    
    async def health_check(self) -> Dict[str, Any]:
        """Check the sandbox daemon health."""
        try:
            client = self._ensure_initialized()
            result = await client.health_check()
            return {
                "status": "healthy",
                "backend": "firecracker",
                **result,
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "backend": "firecracker",
                "error": str(e),
            }
