import asyncio
import os
from dotenv import load_dotenv
from app.orchestrator import AgenticOrchestrator

# Load environment variables from .env file
load_dotenv()

# Mock the Sandbox to avoid needing a real Docker/API connection for this quick test
# Or better, let's try to use the real one if it works, or mock it if it's too heavy.
# Given the environment, I should probably mock the SandboxClient and Sandbox to test the *logic* of the loop.

class MockSandbox:
    def __init__(self):
        self.id = "mock-sandbox"
        self.files = {}
        self.commands = []

    async def file_exists(self, path):
        return path in self.files

    async def read_file(self, path):
        if path in self.files:
            return self.files[path]
        raise Exception(f"File not found: {path}")

    async def write_file(self, path, content):
        print(f"[Sandbox] Writing file: {path}")
        self.files[path] = content

    async def exec(self, cmd, timeout=None):
        print(f"[Sandbox] Executing: {cmd}")
        self.commands.append(cmd)
        
        # Simulate build failure once, then success
        if "npm run build" in cmd:
            if "App.tsx" in self.files and "ERROR" in self.files["App.tsx"]:
                 return type('obj', (object,), {'exit_code': 1, 'stdout': '', 'stderr': 'Build failed: SyntaxError in App.tsx'})
            return type('obj', (object,), {'exit_code': 0, 'stdout': 'Build success', 'stderr': ''})
            
        return type('obj', (object,), {'exit_code': 0, 'stdout': 'OK', 'stderr': ''})

    async def spawn(self, cmd, ports):
        print(f"[Sandbox] Spawning: {cmd}")
        return type('obj', (object,), {'id': 'proc-1'})

    def get_preview_url(self, port):
        return f"http://localhost:{port}"

class MockSandboxClient:
    def __init__(self, backend="auto"):
        self._initialized = True

    async def initialize(self):
        pass

    async def create_sandbox(self, template, timeout_seconds):
        return MockSandbox()

# Patch the orchestrator to use our mock
import app.orchestrator
app.orchestrator.SandboxClient = MockSandboxClient

async def run_test():
    orchestrator = AgenticOrchestrator()
    
    # Simulate a request that might cause an error first
    files = {"package.json": '{"dependencies": {"typescript": "^4.0.0"}}'}
    history = []
    user_message = "Create a simple App.tsx with a syntax error first, then fix it."
    
    print("--- Starting Test ---")
    async for event in orchestrator.generate(user_message, files, history):
        print(f"Event: {event['type']}")
        if event['type'] == 'token':
            print(f"  Data: {event['data']}")
        elif event['type'] == 'error':
            print(f"  Error: {event['data']}")

if __name__ == "__main__":
    asyncio.run(run_test())
