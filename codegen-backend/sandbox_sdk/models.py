"""Data models for the Sandbox SDK."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Dict, List, Any
from datetime import datetime


class SandboxStatus(Enum):
    """Status of a sandbox instance."""
    CREATING = "creating"
    RUNNING = "running"
    PAUSED = "paused"
    TERMINATED = "terminated"
    ERROR = "error"


class BackendType(Enum):
    """Available sandbox backends."""
    DOCKER = "docker"
    FIRECRACKER = "firecracker"


@dataclass
class ResourceConfig:
    """Resource configuration for a sandbox."""
    cpu: int = 1                    # Number of vCPUs
    memory_mb: int = 512            # Memory in MB
    disk_mb: int = 1024             # Disk space in MB
    timeout_seconds: int = 3600     # Auto-terminate after this time


@dataclass
class NetworkConfig:
    """Network configuration for a sandbox."""
    enable_internet: bool = True    # Allow outbound internet access
    exposed_ports: List[int] = field(default_factory=list)  # Ports to expose
    dns_servers: List[str] = field(default_factory=lambda: ["8.8.8.8", "8.8.4.4"])


@dataclass
class SandboxConfig:
    """Configuration for creating a sandbox."""
    template: str = "nodejs-20"     # Base template (nodejs-20, python-3.11, etc.)
    resources: ResourceConfig = field(default_factory=ResourceConfig)
    network: NetworkConfig = field(default_factory=NetworkConfig)
    env_vars: Dict[str, str] = field(default_factory=dict)
    working_dir: str = "/app"


@dataclass
class SandboxInfo:
    """Information about a sandbox instance."""
    id: str
    status: SandboxStatus
    template: str
    created_at: datetime
    preview_base_url: Optional[str] = None
    ip_address: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExecResult:
    """Result of executing a command in a sandbox."""
    stdout: str
    stderr: str
    exit_code: int
    duration_ms: int = 0


@dataclass
class ProcessHandle:
    """Handle to a long-running process in a sandbox."""
    id: str
    command: str
    pid: Optional[int] = None
    ports: List[int] = field(default_factory=list)


@dataclass
class FileInfo:
    """Information about a file in a sandbox."""
    path: str
    is_directory: bool
    size_bytes: int = 0
    modified_at: Optional[datetime] = None
    permissions: str = ""


# Template definitions
TEMPLATES = {
    "nodejs-20": {
        "description": "Node.js 20 with npm",
        "base_image": "node:20-slim",
        "default_working_dir": "/app",
        "pre_installed": ["node", "npm", "npx"],
    },
    "nodejs-18": {
        "description": "Node.js 18 LTS with npm",
        "base_image": "node:18-slim",
        "default_working_dir": "/app",
        "pre_installed": ["node", "npm", "npx"],
    },
    "python-3.11": {
        "description": "Python 3.11 with pip",
        "base_image": "python:3.11-slim",
        "default_working_dir": "/app",
        "pre_installed": ["python3", "pip"],
    },
    "python-3.12": {
        "description": "Python 3.12 with pip",
        "base_image": "python:3.12-slim",
        "default_working_dir": "/app",
        "pre_installed": ["python3", "pip"],
    },
    "ubuntu-22.04": {
        "description": "Ubuntu 22.04 base",
        "base_image": "ubuntu:22.04",
        "default_working_dir": "/root",
        "pre_installed": ["bash", "apt"],
    },
}
