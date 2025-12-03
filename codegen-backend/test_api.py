import asyncio
import aiohttp
import os
from dotenv import load_dotenv
from app.orchestrator import AgenticOrchestrator

load_dotenv()

async def test_api_endpoint():
    print("--- Starting API Endpoint Test ---")
    
    # 1. Initialize Orchestrator and Sandbox
    orchestrator = AgenticOrchestrator()
    print("Initializing sandbox...")
    await orchestrator.sandbox_client.initialize()
    sandbox = await orchestrator.sandbox_client.create_sandbox("nodejs-20")
    orchestrator.active_sandbox = sandbox
    print(f"Sandbox created: {sandbox.id}")
    
    # 2. Create some files
    print("Creating test files...")
    await sandbox.write_file("src/test.txt", "Hello World")
    await sandbox.write_file("public/favicon.ico", "fake-ico-content")
    await sandbox.write_file("node_modules/ignore-me.txt", "should be ignored")
    
    # 3. Test the API logic (simulating the endpoint since we can't easily spin up the full FastAPI app here without blocking)
    # We'll replicate the logic from main.py
    print("Fetching files via logic...")
    
    file_list = await sandbox.list_files("/")
    
    excluded_patterns = [
        'node_modules/',
        '.git/',
        # 'package-lock.json',
        '.DS_Store',
        # 'dist/',
        # 'build/',
    ]
    
    files = {}
    for file_info in file_list:
        path = file_info.path
        
        # Skip if path matches any excluded pattern
        if any(pattern in path for pattern in excluded_patterns):
            continue
        
        # Only include actual files (not directories)
        if file_info.type == 'file':
            try:
                content = await sandbox.read_file(path)
                files[path] = content
            except Exception as e:
                print(f"Failed to read file {path}: {e}")
                continue
    
    print(f"Files found: {list(files.keys())}")
    
    # Verify results
    assert "src/test.txt" in files
    assert "public/favicon.ico" in files
    assert "node_modules/ignore-me.txt" not in files
    assert files["src/test.txt"] == "Hello World"
    
    print("✅ API Logic Verification Passed!")
    
    # Clean up
    await sandbox.kill()

if __name__ == "__main__":
    asyncio.run(test_api_endpoint())
