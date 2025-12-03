"""Abstract interfaces for sandbox backends."""

from abc import ABC, abstractmethod
from typing import AsyncGenerator, List, Optional, Dict, Any

from .models import (
    SandboxConfig,
    SandboxInfo,
    ExecResult,
    ProcessHandle,
    FileInfo,
)


class Sandbox(ABC):
    """
    Abstract base class for a sandbox instance.
    
    A sandbox provides an isolated environment for running code,
    with file system access, command execution, and network capabilities.
    """
    
    @property
    @abstractmethod
    def id(self) -> str:
        """Unique identifier for this sandbox."""
        pass
    
    @property
    @abstractmethod
    def info(self) -> SandboxInfo:
        """Get current information about this sandbox."""
        pass
    
    # ============ File Operations ============
    
    @abstractmethod
    async def write_file(self, path: str, content: str | bytes) -> None:
        """
        Write content to a file in the sandbox.
        
        Args:
            path: Absolute or relative path (relative to working_dir)
            content: File content (string or bytes)
        """
        pass
    
    @abstractmethod
    async def read_file(self, path: str) -> str:
        """
        Read content from a file in the sandbox.
        
        Args:
            path: Absolute or relative path
            
        Returns:
            File content as string
            
        Raises:
            FileNotFoundError: If file doesn't exist
        """
        pass
    
    @abstractmethod
    async def read_file_bytes(self, path: str) -> bytes:
        """Read file content as bytes."""
        pass
    
    @abstractmethod
    async def delete_file(self, path: str) -> None:
        """Delete a file or directory from the sandbox."""
        pass
    
    @abstractmethod
    async def list_files(self, path: str = "/", recursive: bool = False) -> List[FileInfo]:
        """
        List files and directories at the given path.
        
        Args:
            path: Directory path to list
            
        Returns:
            List of FileInfo objects
        """
        pass
    
    @abstractmethod
    async def file_exists(self, path: str) -> bool:
        """Check if a file or directory exists."""
        pass
    
    @abstractmethod
    async def mkdir(self, path: str, parents: bool = True) -> None:
        """Create a directory."""
        pass
    
    # ============ Command Execution ============
    
    @abstractmethod
    async def exec(
        self,
        command: str,
        cwd: Optional[str] = None,
        env: Optional[Dict[str, str]] = None,
        timeout: int = 30,
    ) -> ExecResult:
        """
        Execute a command and wait for completion.
        
        Args:
            command: Shell command to execute
            cwd: Working directory (defaults to sandbox working_dir)
            env: Additional environment variables
            timeout: Timeout in seconds
            
        Returns:
            ExecResult with stdout, stderr, and exit_code
        """
        pass
    
    @abstractmethod
    async def exec_stream(
        self,
        command: str,
        cwd: Optional[str] = None,
        env: Optional[Dict[str, str]] = None,
        timeout: int = 30,
    ) -> AsyncGenerator[str, None]:
        """
        Execute a command and stream output.
        
        Yields combined stdout/stderr as it's produced.
        """
        # This is an async generator
        if False:  # pragma: no cover
            yield ""
    
    @abstractmethod
    async def spawn(
        self,
        command: str,
        cwd: Optional[str] = None,
        env: Optional[Dict[str, str]] = None,
        ports: Optional[List[int]] = None,
    ) -> ProcessHandle:
        """
        Start a long-running process (e.g., dev server).
        
        Args:
            command: Shell command to execute
            cwd: Working directory
            env: Additional environment variables
            ports: Ports that the process will listen on
            
        Returns:
            ProcessHandle for managing the process
        """
        pass
    
    @abstractmethod
    async def kill_process(self, process_id: str) -> None:
        """Kill a spawned process."""
        pass
    
    @abstractmethod
    async def process_logs(
        self,
        process_id: str,
        follow: bool = False,
    ) -> AsyncGenerator[str, None]:
        """Stream logs from a spawned process."""
        # This is an async generator
        if False:  # pragma: no cover
            yield ""
    
    # ============ Preview & Networking ============
    
    @abstractmethod
    def get_preview_url(self, port: int = 5173) -> str:
        """
        Get the public URL for accessing a port on this sandbox.
        
        Args:
            port: The port to access (default 5173 for Vite)
            
        Returns:
            Public URL to access the service
        """
        pass
    
    # ============ Lifecycle ============
    
    @abstractmethod
    async def pause(self) -> None:
        """Pause the sandbox (if supported)."""
        pass
    
    @abstractmethod
    async def resume(self) -> None:
        """Resume a paused sandbox."""
        pass
    
    @abstractmethod
    async def terminate(self) -> None:
        """Terminate and cleanup the sandbox."""
        pass
    
    # ============ Context Manager ============
    
    async def __aenter__(self) -> "Sandbox":
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.terminate()


class SandboxBackend(ABC):
    """
    Abstract base class for sandbox backends.
    
    A backend is responsible for creating and managing sandbox instances
    using a specific technology (Docker, Firecracker, etc.).
    """
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Name of this backend (e.g., 'docker', 'firecracker')."""
        pass
    
    @abstractmethod
    async def initialize(self) -> None:
        """Initialize the backend (connect to services, etc.)."""
        pass
    
    @abstractmethod
    async def shutdown(self) -> None:
        """Shutdown the backend and cleanup resources."""
        pass
    
    @abstractmethod
    async def create_sandbox(self, config: SandboxConfig) -> Sandbox:
        """
        Create a new sandbox instance.
        
        Args:
            config: Configuration for the sandbox
            
        Returns:
            A Sandbox instance
        """
        pass
    
    @abstractmethod
    async def get_sandbox(self, sandbox_id: str) -> Optional[Sandbox]:
        """
        Get an existing sandbox by ID.
        
        Args:
            sandbox_id: The sandbox identifier
            
        Returns:
            Sandbox instance or None if not found
        """
        pass
    
    @abstractmethod
    async def list_sandboxes(self) -> List[SandboxInfo]:
        """List all active sandboxes."""
        pass
    
    @abstractmethod
    async def terminate_sandbox(self, sandbox_id: str) -> None:
        """Terminate a sandbox by ID."""
        pass
    
    @abstractmethod
    async def health_check(self) -> Dict[str, Any]:
        """
        Check the health of the backend.
        
        Returns:
            Dict with health status information
        """
        pass
