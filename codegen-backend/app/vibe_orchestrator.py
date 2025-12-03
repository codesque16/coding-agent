#!/usr/bin/env python3
"""
Agentic Orchestrator using vibe_llm for direct SDK access
A traditional approach to agentic loops with tool calling, sandbox management, and streaming
"""

from typing import AsyncIterator, List, Dict, Any, Optional, Callable
import asyncio
import logging
import json
import sys
import os
from pathlib import Path
from datetime import datetime

# Add vibe_llm to path
sys.path.append(os.path.join(os.path.dirname(__file__), '../../vibe_llm'))

from enhanced_llm_wrapper import EnhancedUnifiedLLM
from streaming_wrapper import StreamingLLMWrapper, StreamEvent, StreamEventType
from llm_wrapper import Role, MessageType
from sandbox_sdk import SandboxClient, Sandbox

logger = logging.getLogger(__name__)


class VibeAgenticOrchestrator:
    """
    Agentic orchestrator that uses vibe_llm for LLM interactions.
    Implements a complete Think-Act-Observe-Repair loop with tool calling.
    """
    
    def __init__(self, log_file_path: str = "data/logs/orchestrator.jsonl"):
        # Initialize LLM wrappers
        self.llm = EnhancedUnifiedLLM()
        self.streaming_llm = StreamingLLMWrapper(log_file_path=log_file_path)
        
        # Initialize sandbox - auto-detect backend based on API URL
        # The service URL is read from SANDBOX_API_URL env var (default: http://localhost:8194)
        # Backend "auto" will use firecracker for remote URLs, docker for localhost
        sandbox_api_url = os.getenv("SANDBOX_API_URL", "http://localhost:8194")
        self.sandbox_client = SandboxClient(
            backend="auto",
            api_url=sandbox_api_url
        )
        self.active_sandbox: Optional[Sandbox] = None
        self.dev_server_process: Optional[Any] = None
        
        # Tool definitions and handlers
        self.tools = self._define_tools()
        self.tool_functions = self._define_tool_functions()
        
        logger.info("VibeAgenticOrchestrator initialized")
    
    def _define_tools(self) -> List:
        """Define tools available to the LLM in vibe_llm format."""
        
        tools = [
            self.llm.create_tool(
                name="text_response",
                description="Send a text response to the user. Use this to explain what you're doing or ask questions.",
                parameters={
                    "type": "object",
                    "properties": {
                        "message": {
                            "type": "string",
                            "description": "The message to send to the user"
                        }
                    },
                    "required": ["message"],
                    "additionalProperties": False
                }
            ),
            
            self.llm.create_tool(
                name="create_file",
                description="Create a new file with the specified content. Use this for creating new source files.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "File path relative to project root (e.g., 'src/App.tsx')"
                        },
                        "content": {
                            "type": "string",
                            "description": "Complete file content"
                        }
                    },
                    "required": ["path", "content"],
                    "additionalProperties": False
                }
            ),
            
            self.llm.create_tool(
                name="update_file",
                description="Update an existing file with new content. Completely replaces the file content.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "File path relative to project root"
                        },
                        "content": {
                            "type": "string",
                            "description": "New complete file content"
                        }
                    },
                    "required": ["path", "content"],
                    "additionalProperties": False
                }
            ),
            
            self.llm.create_tool(
                name="read_file",
                description="Read the contents of a file from the sandbox.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "File path relative to project root"
                        }
                    },
                    "required": ["path"],
                    "additionalProperties": False
                }
            ),
            
            self.llm.create_tool(
                name="list_files",
                description="List files in a directory. Useful for understanding project structure.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Directory path to list (default: '.')"
                        },
                        "recursive": {
                            "type": "boolean",
                            "description": "Whether to list recursively"
                        },
                        "max_depth": {
                            "type": "integer",
                            "description": "Maximum depth for recursive listing"
                        }
                    },
                    "required": ["path"],
                    "additionalProperties": False
                }
            ),
            
            self.llm.create_tool(
                name="delete_file",
                description="Delete a file from the sandbox.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "File path to delete"
                        }
                    },
                    "required": ["path"],
                    "additionalProperties": False
                }
            ),
            
            self.llm.create_tool(
                name="execute_bash",
                description="Execute a bash command in the sandbox. Use for running npm commands, build scripts, etc.",
                parameters={
                    "type": "object",
                    "properties": {
                        "command": {
                            "type": "string",
                            "description": "The bash command to execute"
                        },
                        "timeout": {
                            "type": "integer",
                            "description": "Command timeout in seconds (default: 60)"
                        }
                    },
                    "required": ["command"],
                    "additionalProperties": False
                }
            )
        ]
        
        return tools
    
    def _define_tool_functions(self) -> Dict[str, Callable]:
        """Define the actual implementation functions for each tool."""
        
        async def text_response(message: str) -> str:
            """Send a text response to the user."""
            return message
        
        async def create_file(path: str, content: str) -> str:
            """Create a new file in the sandbox."""
            if not self.active_sandbox:
                raise Exception("No active sandbox")
            
            await self.active_sandbox.write_file(path, content)
            logger.info(f"Created file: {path}")
            return f"File {path} created successfully"
        
        async def update_file(path: str, content: str) -> str:
            """Update an existing file in the sandbox."""
            if not self.active_sandbox:
                raise Exception("No active sandbox")
            
            await self.active_sandbox.write_file(path, content)
            logger.info(f"Updated file: {path}")
            return f"File {path} updated successfully"
        
        async def read_file(path: str) -> str:
            """Read a file from the sandbox."""
            if not self.active_sandbox:
                raise Exception("No active sandbox")
            
            content = await self.active_sandbox.read_file(path)
            logger.info(f"Read file: {path} ({len(content)} bytes)")
            return content
        
        async def list_files(path: str = ".", recursive: bool = False, max_depth: int = 3) -> str:
            """List files in a directory."""
            if not self.active_sandbox:
                raise Exception("No active sandbox")
            
            # Pass recursive parameter directly to sandbox
            file_list = await self.active_sandbox.list_files(path, recursive=recursive)
            
            # If recursive, filter by max_depth
            lines = []
            if recursive:
                # Normalize the base path for depth calculation
                base_path = path.rstrip('/')
                
                for file_info in file_list:
                    file_path = file_info.path
                    
                    # Calculate relative depth from the base path
                    if file_path.startswith(base_path):
                        relative_path = file_path[len(base_path):].lstrip('/')
                    else:
                        relative_path = file_path
                    
                    relative_depth = relative_path.count('/')
                    
                    # Respect max_depth
                    if relative_depth > max_depth:
                        continue
                        
                    lines.append(f"{file_info.permissions} {file_info.size_bytes:>10} {file_info.path}")
            else:
                # Non-recursive, just format all results
                for file_info in file_list:
                    lines.append(f"{file_info.permissions} {file_info.size_bytes:>10} {file_info.path}")
            
            result = "\n".join(lines) if lines else f"No files found in {path}"
            logger.info(f"Listed {len(lines)} files in {path} (recursive={recursive}, max_depth={max_depth})")
            return result
        
        async def delete_file(path: str) -> str:
            """Delete a file from the sandbox."""
            if not self.active_sandbox:
                raise Exception("No active sandbox")
            
            await self.active_sandbox.delete_file(path)
            logger.info(f"Deleted file: {path}")
            return f"File {path} deleted successfully"
        
        async def execute_bash(command: str, timeout: int = 60) -> str:
            """Execute a bash command in the sandbox."""
            if not self.active_sandbox:
                raise Exception("No active sandbox")
            
            logger.info(f"Executing command: {command}")
            result = await self.active_sandbox.exec(command, timeout=timeout)
            
            output = result.stdout if result.exit_code == 0 else result.stderr
            
            if result.exit_code != 0:
                logger.warning(f"Command failed with exit code {result.exit_code}")
                return f"Command failed (exit code {result.exit_code}):\n{output}"
            
            logger.info(f"Command completed successfully")
            return output
        
        return {
            "text_response": text_response,
            "create_file": create_file,
            "update_file": update_file,
            "read_file": read_file,
            "list_files": list_files,
            "delete_file": delete_file,
            "execute_bash": execute_bash
        }
    
    async def generate(
        self,
        user_message: str,
        files: Dict[str, str],
        history: List[Dict[str, str]],
        model: str = "gpt-4o-mini",
        temperature: float = 0.7,
        max_iterations: int = 5
    ) -> AsyncIterator[Dict[str, Any]]:
        """
        Main generation method implementing the agentic loop.
        
        Args:
            user_message: User's request
            files: Current project files {path: content}
            history: Conversation history
            model: LLM model to use
            temperature: Sampling temperature
            max_iterations: Maximum iterations for the agentic loop
        
        Yields:
            Stream of events for the frontend
        """
        
        # 1. Initialize sandbox
        yield {"type": "status", "data": "Initializing sandbox..."}
        
        if not self.sandbox_client._initialized:
            await self.sandbox_client.initialize()
        
        if not self.active_sandbox:
            try:
                self.active_sandbox = await self.sandbox_client.create_sandbox(
                    template="nodejs-20",
                    timeout_seconds=3600
                )
                yield {"type": "sandbox_created", "data": {"id": self.active_sandbox.id}}
                logger.info(f"Created sandbox: {self.active_sandbox.id}")
            except Exception as e:
                yield {"type": "error", "data": f"Failed to create sandbox: {str(e)}"}
                return
        else:
            yield {"type": "sandbox_created", "data": {"id": self.active_sandbox.id}}
            logger.info(f"Reusing sandbox: {self.active_sandbox.id}")
        
        # 2. Prepare context and system prompt
        system_prompt = self._build_system_prompt(files)
        
        # Convert history to vibe_llm format
        messages = [self.llm.create_message(Role.SYSTEM, system_prompt)]
        
        for msg in history:
            role = Role.USER if msg["role"] == "user" else Role.ASSISTANT
            messages.append(self.llm.create_message(role, msg["content"]))
        
        # Add current user message
        messages.append(self.llm.create_message(Role.USER, user_message))
        
        # 3. Agentic Loop (Think-Act-Observe-Repair)
        current_iteration = 0
        tools_executed = False
        
        while current_iteration < max_iterations:
            current_iteration += 1
            yield {"type": "status", "data": f"Iteration {current_iteration}/{max_iterations}"}
            logger.info(f"=== Iteration {current_iteration} ===")
            
            try:
                # Call LLM with tools
                response = await self.llm.generate_with_retry(
                    messages=messages,
                    model=model,
                    temperature=temperature,
                    max_tokens=4096,
                    tools=self.tools,
                    tool_choice="auto"
                )
                
                # Emit cost information
                yield {
                    "type": "cost_update",
                    "data": {
                        "iteration": current_iteration,
                        "input_tokens": response.usage.input_tokens,
                        "output_tokens": response.usage.output_tokens,
                        "cost_usd": response.cost.total_cost_usd,
                        "cost_inr": response.cost.total_cost_inr,
                        "model": model
                    }
                }
                
                # Check if there are tool calls
                if response.tool_calls:
                    logger.info(f"LLM wants to call {len(response.tool_calls)} tool(s)")
                    
                    # Store tool results as we execute them
                    tool_results = []
                    
                    # Process each tool call
                    for tool_call in response.tool_calls:
                        tool_name = tool_call.name
                        tool_args = tool_call.input
                        
                        logger.info(f"Tool call: {tool_name} with args: {json.dumps(tool_args, indent=2)}")
                        
                        # Convert tool names to match frontend expectations (PascalCase)
                        tool_name_display = {
                            "text_response": "TextResponse",
                            "create_file": "CreateFile",
                            "update_file": "UpdateFile",
                            "read_file": "ReadFile",
                            "delete_file": "DeleteFile",
                            "list_files": "ListFiles",
                            "execute_bash": "ExecuteBash"
                        }.get(tool_name, tool_name)
                        
                        # Emit tool call event
                        yield {
                            "type": "tool_call",
                            "data": {
                                "tool": tool_name_display,
                                "params": tool_args,
                                "id": tool_call.id
                            }
                        }
                        
                        # Execute the tool
                        tool_result = None
                        tool_status = "success"
                        
                        try:
                            if tool_name in self.tool_functions:
                                func = self.tool_functions[tool_name]
                                tool_result = await func(**tool_args)
                                
                                # Special handling for text responses - show the message as token
                                if tool_name == "text_response":
                                    yield {"type": "token", "data": tool_result}
                                
                                # Mark that we executed file modification tools
                                if tool_name in ["create_file", "update_file", "delete_file"]:
                                    tools_executed = True
                                    
                                    # Update local files dict
                                    if tool_name in ["create_file", "update_file"]:
                                        files[tool_args["path"]] = tool_args["content"]
                                    elif tool_name == "delete_file":
                                        files.pop(tool_args["path"], None)
                                
                            else:
                                tool_result = f"Error: Unknown tool '{tool_name}'"
                                tool_status = "error"
                        
                        except Exception as e:
                            tool_result = f"Error executing {tool_name}: {str(e)}"
                            tool_status = "error"
                            logger.error(f"Tool execution failed: {e}", exc_info=True)
                        
                        # Emit tool result
                        yield {
                            "type": "tool_result",
                            "data": {
                                "tool": tool_name_display,
                                "output": str(tool_result) if tool_result else "",
                                "status": tool_status,
                                "params": tool_args
                            }
                        }
                        
                        # Store the result
                        tool_results.append({
                            "id": tool_call.id,
                            "content": str(tool_result),
                            "is_error": (tool_status == "error")
                        })
                    
                    # Update messages with assistant's response (including tool calls)
                    # response.messages already contains the updated conversation with the assistant's message
                    messages = response.messages
                    
                    # Now add all tool results to conversation
                    from llm_wrapper import ToolResult
                    for tr in tool_results:
                        tool_result_obj = ToolResult(
                            tool_use_id=tr["id"],
                            content=tr["content"],
                            is_error=tr["is_error"]
                        )
                        tool_result_msg = self.llm.create_message(
                            Role.TOOL,
                            [self.llm.create_tool_result_content(tool_result_obj)]
                        )
                        messages.append(tool_result_msg)
                    
                    # Continue to next iteration for LLM to process tool results
                    continue
                
                else:
                    # No tool calls - LLM provided a text response
                    if response.content:
                        yield {"type": "token", "data": response.content}
                    
                    # If we executed tools in previous iterations, we're done
                    if tools_executed:
                        logger.info("Agentic loop completed successfully")
                        break
                    
                    # If no tools were executed and LLM isn't calling tools, we're done
                    logger.info("No tool calls, ending loop")
                    break
            
            except Exception as e:
                error_msg = f"Error in iteration {current_iteration}: {str(e)}"
                logger.error(error_msg, exc_info=True)
                yield {"type": "error", "data": error_msg}
                break
        
        # 4. Verification (optional)
        if tools_executed:
            yield {"type": "status", "data": "Verifying changes..."}
            verification_result = await self._verify_sandbox()
            
            if not verification_result["success"]:
                yield {
                    "type": "warning",
                    "data": f"Verification had issues:\n{verification_result['errors']}"
                }
        
        # 5. Ensure favicon (disabled - let Vite handle this during project init)
        # try:
        #     await self._ensure_favicon()
        # except Exception as e:
        #     logger.warning(f"Could not ensure favicon: {e}")
        
        # 6. Start preview server
        logger.info("Starting preview server...")
        async for event in self._start_preview_server():
            yield event
        
        yield {"type": "done"}
    
    def _build_system_prompt(self, files: Dict[str, str]) -> str:
        """Build a comprehensive system prompt for the LLM."""
        
        # Try to load system prompt from file
        system_prompt_path = Path("baml_src/system_prompt.txt")
        if system_prompt_path.exists():
            with open(system_prompt_path, "r") as f:
                base_prompt = f.read()
        else:
            base_prompt = """You are an expert full-stack developer specializing in React, TypeScript, and modern web development.

Your goal is to help users build and modify web applications by using the provided tools.

When modifying code:
- Write clean, modern, maintainable code
- Follow best practices and conventions
- Use TypeScript for type safety
- Include proper error handling
- Add helpful comments where needed
- Ensure responsive design

Available Tools:
- text_response: Communicate with the user
- create_file: Create new files
- update_file: Update existing files
- read_file: Read file contents
- list_files: List directory contents
- delete_file: Delete files
- execute_bash: Run shell commands (npm install, etc.)

Workflow:
1. Understand the user's request
2. Read existing files if needed to understand the project
3. Make necessary changes using the tools
4. Verify your changes work correctly
5. Communicate progress to the user

Always use tools to perform actions. Don't just describe what to do - actually do it."""
        
        # Add current file context
        if files:
            file_list = "\n".join([f"  - {path}" for path in files.keys()])
            base_prompt += f"\n\nCurrent project files:\n{file_list}"
        
        return base_prompt
    
    async def _verify_sandbox(self) -> Dict[str, Any]:
        """Run verification checks on the sandbox."""
        if not self.active_sandbox:
            return {"success": False, "errors": "No active sandbox"}
        
        errors = []
        
        # Check if package.json exists
        try:
            package_json = await self.active_sandbox.read_file("package.json")
        except Exception:
            # No package.json, skip verification
            return {"success": True, "errors": ""}
        
        is_ts = "typescript" in package_json.lower()
        
        # Ensure dependencies are installed
        has_node_modules = await self.active_sandbox.file_exists("node_modules")
        if not has_node_modules:
            logger.info("Installing dependencies...")
            install_result = await self.active_sandbox.exec("npm install", timeout=300)
            if install_result.exit_code != 0:
                errors.append(f"npm install failed:\n{install_result.stderr}")
                return {"success": False, "errors": "\n".join(errors)}
        
        # Run TypeScript check
        if is_ts:
            tsc_result = await self.active_sandbox.exec("npx tsc --noEmit")
            if tsc_result.exit_code != 0:
                errors.append(f"TypeScript errors:\n{tsc_result.stderr}")
        
        # Run build if build script exists
        if '"build":' in package_json:
            build_result = await self.active_sandbox.exec("npm run build")
            if build_result.exit_code != 0:
                errors.append(f"Build errors:\n{build_result.stderr}")
        
        if errors:
            return {"success": False, "errors": "\n".join(errors)}
        
        return {"success": True, "errors": ""}
    
    async def _ensure_favicon(self):
        """Ensure a favicon exists in the project."""
        if not self.active_sandbox:
            return
        
        if await self.active_sandbox.file_exists("public/favicon.ico"):
            return
        
        # Create public directory
        await self.active_sandbox.exec("mkdir -p public")
        
        # Create a simple SVG favicon
        svg_favicon = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><text y=".9em" font-size="90">⚛️</text></svg>"""
        await self.active_sandbox.write_file("public/favicon.svg", svg_favicon)
        await self.active_sandbox.write_file("public/favicon.ico", "Placeholder")
    
    async def _start_preview_server(self) -> AsyncIterator[Dict[str, Any]]:
        """Start the development preview server."""
        if not self.active_sandbox:
            logger.warning("No active sandbox")
            return
        
        try:
            # Check if package.json exists
            has_package_json = await self.active_sandbox.file_exists("package.json")
            if not has_package_json:
                logger.info("No package.json found, skipping preview server")
                return
            
            # Check if dev server is already running
            if self.dev_server_process:
                logger.info("Dev server already running")
                package_json = await self.active_sandbox.read_file("package.json")
                port = self._detect_port(package_json)
                preview_url = self.active_sandbox.get_preview_url(port=port)
                yield {"type": "preview_ready", "data": {"url": preview_url}}
                return
            
            # Ensure node_modules exists
            has_node_modules = await self.active_sandbox.file_exists("node_modules")
            if not has_node_modules:
                logger.info("Installing dependencies...")
                install_result = await self.active_sandbox.exec("npm install", timeout=300)
                if install_result.exit_code != 0:
                    yield {"type": "error", "data": f"npm install failed: {install_result.stderr}"}
                    return
            
            # Read package.json to determine project type
            package_json = await self.active_sandbox.read_file("package.json")
            
            # Detect project type and start appropriate server
            has_vite = "vite" in package_json.lower()
            has_vite_config = (
                await self.active_sandbox.file_exists("vite.config.ts") or
                await self.active_sandbox.file_exists("vite.config.js")
            )
            has_react_scripts = "react-scripts" in package_json.lower()
            
            if has_vite or has_vite_config:
                logger.info("Starting Vite dev server on port 5173")
                self.dev_server_process = await self.active_sandbox.spawn(
                    "npm run dev -- --host",
                    ports=[5173]
                )
                port = 5173
            elif has_react_scripts:
                logger.info("Starting react-scripts dev server on port 3000")
                self.dev_server_process = await self.active_sandbox.spawn(
                    "HOST=0.0.0.0 npm start",
                    ports=[3000]
                )
                port = 3000
            elif "dev" in package_json:
                logger.info("Starting dev server")
                port = self._detect_port(package_json)
                self.dev_server_process = await self.active_sandbox.spawn(
                    "npm run dev",
                    ports=[port]
                )
            elif "start" in package_json:
                logger.info("Starting server with npm start")
                port = self._detect_port(package_json)
                dev_command = "npm start"
                if "react-scripts" in package_json.lower():
                    dev_command = f"HOST=0.0.0.0 {dev_command}"
                self.dev_server_process = await self.active_sandbox.spawn(
                    dev_command,
                    ports=[port]
                )
            else:
                logger.warning("No dev/start script found")
                yield {"type": "warning", "data": "No dev or start script found in package.json"}
                return
            
            # Wait for server to start
            logger.info(f"Waiting for server to start on port {port}...")
            await asyncio.sleep(5)
            
            # Get preview URL
            preview_url = self.active_sandbox.get_preview_url(port=port)
            logger.info(f"Preview server started: {preview_url}")
            
            yield {"type": "preview_ready", "data": {"url": preview_url}}
            yield {"type": "token", "data": f"\n\n🚀 Preview available at: {preview_url}"}
        
        except Exception as e:
            logger.error(f"Failed to start preview server: {e}", exc_info=True)
            yield {"type": "error", "data": f"Could not start preview: {str(e)}"}
    
    def _detect_port(self, package_json: str) -> int:
        """Detect the appropriate port from package.json."""
        if "5173" in package_json:
            return 5173
        elif "3000" in package_json:
            return 3000
        elif "vite" in package_json.lower():
            return 5173
        elif "react-scripts" in package_json.lower():
            return 3000
        else:
            return 3000
    
    async def cleanup(self):
        """Cleanup resources."""
        if self.dev_server_process and self.active_sandbox:
            try:
                await self.active_sandbox.kill_process(self.dev_server_process.id)
                logger.info("Killed dev server process")
            except Exception as e:
                logger.warning(f"Failed to kill dev server: {e}")
        
        if self.active_sandbox:
            try:
                await self.sandbox_client.destroy_sandbox(self.active_sandbox.id)
                logger.info("Destroyed sandbox")
            except Exception as e:
                logger.warning(f"Failed to destroy sandbox: {e}")


# Example usage
async def example_usage():
    """Example of how to use the VibeAgenticOrchestrator."""
    
    orchestrator = VibeAgenticOrchestrator()
    
    user_message = "Create a simple React counter app with TypeScript"
    files = {}
    history = []
    
    print("Starting agentic generation...")
    print("=" * 60)
    
    async for event in orchestrator.generate(
        user_message=user_message,
        files=files,
        history=history,
        model="gpt-4o-mini",
        temperature=0.7,
        max_iterations=5
    ):
        event_type = event.get("type")
        data = event.get("data")
        
        if event_type == "status":
            print(f"📊 Status: {data}")
        elif event_type == "sandbox_created":
            print(f"📦 Sandbox: {data['id']}")
        elif event_type == "tool_call":
            print(f"🔧 Tool: {data['tool']} - {json.dumps(data['params'], indent=2)}")
        elif event_type == "tool_result":
            print(f"✅ Result: {data['status']} - {data['output'][:100]}...")
        elif event_type == "cost_update":
            print(f"💰 Cost: ${data['cost_usd']:.6f} ({data['input_tokens']} → {data['output_tokens']} tokens)")
        elif event_type == "token":
            print(f"💬 {data}")
        elif event_type == "preview_ready":
            print(f"🌐 Preview: {data['url']}")
        elif event_type == "error":
            print(f"❌ Error: {data}")
        elif event_type == "done":
            print("✨ Done!")
    
    # Cleanup
    await orchestrator.cleanup()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    asyncio.run(example_usage())

