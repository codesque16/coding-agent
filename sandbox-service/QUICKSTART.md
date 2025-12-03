# Quick Start Guide: Tiered Sandbox System

## What You Have

A complete tiered sandbox system with:

```
sandbox-service/
├── sdk/python/sandbox_sdk/      # Python SDK (unified interface)
│   ├── client.py                # Main SandboxClient
│   ├── interfaces.py            # Abstract Sandbox/Backend interfaces  
│   ├── models.py                # Data models
│   └── backends/
│       ├── docker.py            # Docker backend (dev)
│       └── firecracker.py       # Firecracker backend (prod)
├── docker/
│   ├── Dockerfile.sandbox-service
│   ├── requirements.txt
│   └── sandbox_service/main.py  # HTTP service wrapping Docker
├── examples/
│   └── basic_usage.py           # Example usage
├── docker-compose.yml           # Simple sandbox service
└── docker-compose.dev.yml       # Full stack for development
```

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     Your Application                             │
│              (AI Code Generation Backend)                        │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      Sandbox SDK                                 │
│                   (Unified Interface)                            │
│                                                                  │
│   client = SandboxClient()                                       │
│   sandbox = await client.create_sandbox(template="nodejs-20")    │
│   await sandbox.write_file("app.js", code)                       │
│   result = await sandbox.exec("node app.js")                     │
└─────────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┴───────────────┐
              ▼                               ▼
┌─────────────────────────┐     ┌─────────────────────────────────┐
│   DEVELOPMENT           │     │   PRODUCTION                    │
│   (Docker Backend)      │     │   (Firecracker Backend)         │
│                         │     │                                 │
│   • macOS / Linux       │     │   • Linux bare metal only       │
│   • Fast iteration      │     │   • Hardware isolation          │
│   • Container isolation │     │   • Multi-tenant secure         │
│   • Good for testing    │     │   • Required for untrusted code │
└─────────────────────────┘     └─────────────────────────────────┘
```

## Quick Start (macOS/Linux)

### 1. Start the Sandbox Service

```bash
cd sandbox-service

# Start sandbox service with Docker
docker-compose up -d

# Check it's running
curl http://localhost:8194/health
```

### 2. Install the SDK

```bash
cd sdk/python
pip install -e .
```

### 3. Use the SDK

```python
import asyncio
from sandbox_sdk import SandboxClient

async def main():
    async with SandboxClient() as client:
        # Create sandbox
        sandbox = await client.create_sandbox(template="nodejs-20")
        
        # Write code
        await sandbox.write_file("index.js", 'console.log("Hello!")')
        
        # Run it
        result = await sandbox.exec("node index.js")
        print(result.stdout)  # Hello!
        
        # Cleanup
        await sandbox.terminate()

asyncio.run(main())
```

### 4. Run the Example

```bash
python examples/basic_usage.py
```

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `SANDBOX_BACKEND` | `docker` or `firecracker` | `docker` |
| `SANDBOX_API_URL` | Firecracker daemon URL | `http://localhost:8080` |
| `SANDBOX_API_KEY` | API key for auth | None |

## Switching Backends

```python
# Development (Docker) - default
client = SandboxClient(backend="docker")

# Production (Firecracker)
client = SandboxClient(
    backend="firecracker",
    api_url="https://sandbox.yourserver.com",
    api_key="your-api-key",
)

# Or via environment
# export SANDBOX_BACKEND=firecracker
# export SANDBOX_API_URL=https://sandbox.yourserver.com
client = SandboxClient()  # Auto-detects from env
```

## Available Templates

| Template | Description |
|----------|-------------|
| `nodejs-20` | Node.js 20 with npm |
| `nodejs-18` | Node.js 18 LTS |
| `python-3.11` | Python 3.11 with pip |
| `python-3.12` | Python 3.12 with pip |
| `ubuntu-22.04` | Ubuntu base |

## SDK API Reference

### SandboxClient

```python
client = SandboxClient(
    backend="docker",      # or "firecracker"
    api_url=None,          # For remote Firecracker
    api_key=None,          # For authentication
)

await client.initialize()
sandbox = await client.create_sandbox(template="nodejs-20")
await client.shutdown()
```

### Sandbox

```python
# File operations
await sandbox.write_file("path", "content")
content = await sandbox.read_file("path")
await sandbox.delete_file("path")
files = await sandbox.list_files("/app")
exists = await sandbox.file_exists("path")
await sandbox.mkdir("path")

# Command execution
result = await sandbox.exec("npm install", timeout=60)
# result.stdout, result.stderr, result.exit_code

# Long-running processes
process = await sandbox.spawn("npm run dev", ports=[5173])
await sandbox.kill_process(process.id)
async for log in sandbox.process_logs(process.id):
    print(log)

# Preview
url = sandbox.get_preview_url(5173)

# Lifecycle
await sandbox.pause()
await sandbox.resume()
await sandbox.terminate()
```

## Next Steps

1. **For Development**: Use as-is with Docker backend
2. **For Production**: 
   - Set up Linux server with KVM
   - Deploy Firecracker daemon (to be implemented in Go)
   - Point SDK to remote server

## Production Deployment (Future)

The Firecracker backend expects a daemon running at `SANDBOX_API_URL` that:
- Manages Firecracker MicroVMs
- Provides the same HTTP API as the Docker service
- Handles networking (TAP devices, port forwarding)
- Manages VM images (rootfs, kernels)

This daemon needs to run on Linux with KVM support (bare metal or nested virt).
