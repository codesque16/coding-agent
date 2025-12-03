# Sandbox Service

A tiered sandbox solution for secure code execution, designed for AI-powered code generation platforms like Lovable/Bolt.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    Sandbox SDK (Python)                          │
│              Unified API for all environments                    │
└─────────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┴───────────────┐
              ▼                               ▼
┌─────────────────────────┐     ┌─────────────────────────────────┐
│   Docker Backend        │     │   Firecracker Backend           │
│   (Development)         │     │   (Production)                  │
│                         │     │                                 │
│   • macOS/Linux         │     │   • Linux bare metal only       │
│   • Fast iteration      │     │   • Hardware isolation          │
│   • Container isolation │     │   • Multi-tenant secure         │
└─────────────────────────┘     └─────────────────────────────────┘
```

## Quick Start

### Development (macOS/Linux with Docker)

```bash
# Install SDK
pip install -e ./sdk/python

# Start Docker-based sandbox service
docker-compose -f docker-compose.dev.yml up -d

# Use in your code
export SANDBOX_BACKEND=docker
python your_app.py
```

### Production (Linux with Firecracker)

```bash
# On Linux bare metal server
./scripts/setup-firecracker.sh

# Start Firecracker-based sandbox service
./sandbox-daemon --backend=firecracker

# Use in your code
export SANDBOX_BACKEND=firecracker
export SANDBOX_API_URL=http://your-server:8080
python your_app.py
```

## SDK Usage

```python
from sandbox_sdk import SandboxClient

async def main():
    # Auto-detects backend from environment
    client = SandboxClient()
    
    # Create a sandbox
    sandbox = await client.create_sandbox(template="nodejs-20")
    
    # Write files
    await sandbox.write_file("src/App.jsx", "export default () => <h1>Hello</h1>")
    await sandbox.write_file("package.json", '{"name": "app", "scripts": {"dev": "vite"}}')
    
    # Run commands
    result = await sandbox.exec("npm install")
    print(result.stdout)
    
    # Start dev server
    process = await sandbox.spawn("npm run dev", ports=[5173])
    
    # Get preview URL
    preview_url = sandbox.get_preview_url(5173)
    print(f"Preview: {preview_url}")
    
    # Cleanup
    await sandbox.terminate()

asyncio.run(main())
```

## Project Structure

```
sandbox-service/
├── sdk/
│   └── python/
│       └── sandbox_sdk/
│           ├── __init__.py
│           ├── client.py           # Main client
│           ├── interfaces.py       # Abstract interfaces
│           ├── models.py           # Data models
│           └── backends/
│               ├── __init__.py
│               ├── docker.py       # Docker backend (dev)
│               └── firecracker.py  # Firecracker backend (prod)
├── daemon/
│   └── (Go service for Firecracker management)
├── docker/
│   ├── Dockerfile.sandbox          # Dev sandbox container
│   └── templates/                  # Base images
├── scripts/
│   ├── setup-firecracker.sh
│   └── build-rootfs.sh
├── docker-compose.dev.yml
└── README.md
```

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `SANDBOX_BACKEND` | Backend to use: `docker` or `firecracker` | `docker` |
| `SANDBOX_API_URL` | URL of sandbox service (for remote) | `http://localhost:8080` |
| `SANDBOX_TIMEOUT` | Default sandbox timeout in seconds | `3600` |

## Security Model

### Development (Docker)
- Process isolation via containers
- Resource limits (CPU, memory)
- Network isolation (optional)
- Good for testing your own code

### Production (Firecracker)
- Hardware-level isolation via KVM
- Separate kernel per sandbox
- Strong multi-tenant security
- Required for untrusted code
