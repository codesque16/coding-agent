from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import json
import os

# Choose orchestrator based on environment variable
USE_VIBE_LLM = os.getenv("USE_VIBE_LLM", "true").lower() == "true"

if USE_VIBE_LLM:
    from .vibe_orchestrator import VibeAgenticOrchestrator
    print("🚀 Using VibeAgenticOrchestrator (vibe_llm with direct SDK access)")
else:
    from .orchestrator import AgenticOrchestrator
    print("🚀 Using AgenticOrchestrator (BAML-based)")

app = FastAPI()

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],  # Frontend URLs
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize the appropriate orchestrator
if USE_VIBE_LLM:
    orchestrator = VibeAgenticOrchestrator()
else:
    orchestrator = AgenticOrchestrator()

@app.get("/")
async def root():
    return {"message": "Hello World"}

@app.get("/api/sandbox/{sandbox_id}/files")
async def get_sandbox_files(sandbox_id: str):
    """Fetch all files from the sandbox, excluding node_modules and build artifacts"""
    if not orchestrator.active_sandbox or orchestrator.active_sandbox.id != sandbox_id:
        raise HTTPException(status_code=404, detail="Sandbox not found or not active")
    
    try:
        # Filter out unwanted directories and files
        excluded_patterns = [
            'node_modules/',
            '.git/',
            # 'package-lock.json',
            '.DS_Store',
            # 'dist/',
            # 'build/',
        ]

        # List all files in the sandbox recursively
        file_list = await orchestrator.active_sandbox.list_files("/app", recursive=True)
        
        files = {}
        for file_info in file_list:
            # Normalize path - remove leading /app/
            path = file_info.path
            if path.startswith("/app/"):
                path = path[5:]
            elif path.startswith("/app"):
                path = path[4:]
            
            # Skip if path matches any excluded pattern
            if any(pattern in path for pattern in excluded_patterns):
                continue
            
            # Try to read the file (will fail for directories)
            if not file_info.is_directory:
                try:
                    content = await orchestrator.active_sandbox.read_file(file_info.path)
                    files[path] = content
                except Exception as e:
                    # Skip unreadable files
                    continue
        
        return {"files": files}
    except Exception as e:
        import traceback
        print(f"Error fetching files: {str(e)}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Failed to fetch files: {str(e)}")

@app.put("/api/sandbox/{sandbox_id}/files")
async def save_sandbox_file(sandbox_id: str, payload: dict):
    """Save/update a file in the sandbox"""
    if not orchestrator.active_sandbox or orchestrator.active_sandbox.id != sandbox_id:
        raise HTTPException(status_code=404, detail="Sandbox not found or not active")
    
    path = payload.get("path")
    content = payload.get("content")
    
    if not path or content is None:
        raise HTTPException(status_code=400, detail="Missing 'path' or 'content' in request body")
    
    try:
        # Ensure path is absolute (prefix with /app/ if relative)
        if not path.startswith("/"):
            path = f"/app/{path}"
        elif not path.startswith("/app/"):
            path = f"/app{path}"
        
        await orchestrator.active_sandbox.write_file(path, content)
        
        return {"success": True, "path": path}
    except Exception as e:
        import traceback
        print(f"Error saving file: {str(e)}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")

@app.delete("/api/sandbox/{sandbox_id}/files")
async def delete_sandbox_file(sandbox_id: str, path: str):
    """Delete a file or folder from the sandbox"""
    if not orchestrator.active_sandbox or orchestrator.active_sandbox.id != sandbox_id:
        raise HTTPException(status_code=404, detail="Sandbox not found or not active")
    
    try:
        # Use exec to delete file/folder (rm -rf for recursive delete)
        result = await orchestrator.active_sandbox.exec(f"rm -rf {path}")
        if result.exit_code != 0:
            raise HTTPException(status_code=500, detail=f"Failed to delete: {result.stderr}")
        
        return {"success": True, "path": path}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete: {str(e)}")

@app.websocket("/ws/generate")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_text()
            message_data = json.loads(data)
            
            user_message = message_data.get("message")
            files = message_data.get("files", {})
            history = message_data.get("history", [])
            
            # Handle both old 'provider' and new 'model' parameter
            if USE_VIBE_LLM:
                # For vibe_llm, we need the full model name
                model = message_data.get("model", "gpt-4o-mini")
                temperature = message_data.get("temperature", 0.7)
                max_iterations = message_data.get("max_iterations", 5)
                
                async for event in orchestrator.generate(
                    user_message=user_message,
                    files=files,
                    history=history,
                    model=model,
                    temperature=temperature,
                    max_iterations=max_iterations
                ):
                    await websocket.send_json(event)
            else:
                # For BAML orchestrator, use provider
                provider = message_data.get("provider", "openai")
                async for event in orchestrator.generate(user_message, files, history, provider):
                    await websocket.send_json(event)
                
    except WebSocketDisconnect:
        print("Client disconnected")
