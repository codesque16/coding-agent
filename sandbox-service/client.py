"""
Sandbox SDK Client.

The main entry point for using the sandbox SDK. Automatically selects
the appropriate backend based on configuration and environment.
"""

import os
from typing import Optional, Dict, Any, List

from .interfaces import Sandbox, SandboxBackend
from .models import (
    SandboxConfig,
    SandboxInfo,
    ResourceConfig,
    NetworkConfig,
    BackendType,
    TEMPLATES,
)
from .backends.docker import DockerSandboxBackend
from .backends.firecracker import FirecrackerSandboxBackend


class SandboxClient:
    """
    Main client for creating and managing sandboxes.
    
    Automatically selects the appropriate backend based on configuration:
    - Development (macOS/Linux): Docker backend
    - Production (Linux with KVM): Firecracker backend
    
    Usage:
        ```python
        from sandbox_sdk import SandboxClient
        
        async def main():
            client = SandboxClient()
            await client.initialize()
            
            sandbox = await client.create_sandbox(template="nodejs-20")
            await sandbox.write_file("index.js", "console.log('Hello!')")
            result = await sandbox.exec("node index.js")
            print(result.stdout)
            
            await sandbox.terminate()
            await client.shutdown()
        ```
    
    Environment Variables:
        SANDBOX_BACKEND: Backend to use ('docker' or 'firecracker')
        SANDBOX_API_URL: URL for Firecracker daemon
        SANDBOX_API_KEY: API key for Firecracker daemon
        SANDBOX_PREVIEW_HOST: Host for preview URLs (Docker)
        SANDBOX_PREVIEW_DOMAIN: Domain for preview URLs (Firecracker)
    """
    
    def __init__(
        self,
        backend: Optional[str] = None,
        api_url: Optional[str] = None,
        api_key: Optional[str] = None,
        preview_host: Optional[str] = None,
        preview_domain: Optional[str] = None,
    ):
        """
        Initialize the sandbox client.
        
        Args:
            backend: Backend to use ('docker', 'firecracker', or 'auto')
            api_url: URL for remote sandbox daemon (Firecracker)
            api_key: API key for authentication
            preview_host: Host for preview URLs (Docker backend)
            preview_domain: Domain for preview URLs (Firecracker backend)
        """
        # Get config from params or environment
        self._backend_name = backend or os.environ.get("SANDBOX_BACKEND", "docker")
        self._api_url = api_url or os.environ.get("SANDBOX_API_URL", "http://localhost:8080")
        self._api_key = api_key or os.environ.get("SANDBOX_API_KEY")
        self._preview_host = preview_host or os.environ.get("SANDBOX_PREVIEW_HOST", "localhost")
        self._preview_domain = preview_domain or os.environ.get("SANDBOX_PREVIEW_DOMAIN")
        
        self._backend: Optional[SandboxBackend] = None
        self._initialized = False
    
    def _create_backend(self) -> SandboxBackend:
        """Create the appropriate backend based on configuration."""
        if self._backend_name == "auto":
            # Auto-detect: use Firecracker if API URL is remote, else Docker
            if self._api_url and not self._api_url.startswith("http://localhost"):
                self._backend_name = "firecracker"
            else:
                self._backend_name = "docker"
        
        if self._backend_name == "docker":
            return DockerSandboxBackend(
                preview_host=self._preview_host,
            )
        elif self._backend_name == "firecracker":
            return FirecrackerSandboxBackend(
                api_url=self._api_url,
                api_key=self._api_key,
                preview_domain=self._preview_domain,
            )
        else:
            raise ValueError(f"Unknown backend: {self._backend_name}")
    
    async def initialize(self) -> None:
        """
        Initialize the client and backend.
        
        Must be called before using any other methods.
        """
        if self._initialized:
            return
        
        self._backend = self._create_backend()
        await self._backend.initialize()
        self._initialized = True
    
    async def shutdown(self) -> None:
        """
        Shutdown the client and cleanup resources.
        
        Should be called when done using the client.
        """
        if self._backend:
            await self._backend.shutdown()
        self._initialized = False
    
    @property
    def backend_name(self) -> str:
        """Get the name of the active backend."""
        return self._backend.name if self._backend else self._backend_name
    
    async def create_sandbox(
        self,
        template: str = "nodejs-20",
        cpu: int = 1,
        memory_mb: int = 512,
        disk_mb: int = 1024,
        timeout_seconds: int = 3600,
        enable_internet: bool = True,
        exposed_ports: Optional[List[int]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        working_dir: str = "/app",
    ) -> Sandbox:
        """
        Create a new sandbox.
        
        Args:
            template: Base template (nodejs-20, python-3.11, etc.)
            cpu: Number of vCPUs
            memory_mb: Memory in MB
            disk_mb: Disk space in MB
            timeout_seconds: Auto-terminate after this time
            enable_internet: Allow outbound internet access
            exposed_ports: Ports to expose for preview
            env_vars: Environment variables
            working_dir: Default working directory
            
        Returns:
            A Sandbox instance
            
        Example:
            ```python
            sandbox = await client.create_sandbox(
                template="nodejs-20",
                memory_mb=1024,
                exposed_ports=[3000, 5173],
            )
            ```
        """
        if not self._initialized:
            await self.initialize()
        
        config = SandboxConfig(
            template=template,
            resources=ResourceConfig(
                cpu=cpu,
                memory_mb=memory_mb,
                disk_mb=disk_mb,
                timeout_seconds=timeout_seconds,
            ),
            network=NetworkConfig(
                enable_internet=enable_internet,
                exposed_ports=exposed_ports or [3000, 5173, 8080],
            ),
            env_vars=env_vars or {},
            working_dir=working_dir,
        )
        
        return await self._backend.create_sandbox(config)
    
    async def get_sandbox(self, sandbox_id: str) -> Optional[Sandbox]:
        """
        Get an existing sandbox by ID.
        
        Args:
            sandbox_id: The sandbox identifier
            
        Returns:
            Sandbox instance or None if not found
        """
        if not self._initialized:
            await self.initialize()
        
        return await self._backend.get_sandbox(sandbox_id)
    
    async def list_sandboxes(self) -> List[SandboxInfo]:
        """
        List all active sandboxes.
        
        Returns:
            List of SandboxInfo objects
        """
        if not self._initialized:
            await self.initialize()
        
        return await self._backend.list_sandboxes()
    
    async def terminate_sandbox(self, sandbox_id: str) -> None:
        """
        Terminate a sandbox by ID.
        
        Args:
            sandbox_id: The sandbox identifier
        """
        if not self._initialized:
            await self.initialize()
        
        await self._backend.terminate_sandbox(sandbox_id)
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Check the health of the sandbox system.
        
        Returns:
            Dict with health status information
        """
        if not self._initialized:
            await self.initialize()
        
        return await self._backend.health_check()
    
    @staticmethod
    def get_available_templates() -> Dict[str, Dict[str, Any]]:
        """
        Get available sandbox templates.
        
        Returns:
            Dict of template names to template info
        """
        return TEMPLATES.copy()
    
    # ============ Context Manager ============
    
    async def __aenter__(self) -> "SandboxClient":
        await self.initialize()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.shutdown()
