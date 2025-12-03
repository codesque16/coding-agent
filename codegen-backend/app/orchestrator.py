from typing import AsyncIterator, List, Dict, Any, Optional
import asyncio
import logging

from baml_client.async_client import b
from baml_client.types import File, Message
from sandbox_sdk import SandboxClient, Sandbox

logger = logging.getLogger(__name__)


class AgenticOrchestrator:
    def __init__(self):
        self.sandbox_client = SandboxClient(backend="auto") # Auto-detect backend
        self.active_sandbox: Optional[Sandbox] = None
        self.dev_server_process: Optional[Any] = None  # ProcessHandle for dev server
        
    async def generate(
        self,
        user_message: str,
        files: Dict[str, str],
        history: List[Dict[str, str]],
        provider: str = "openai"
    ) -> AsyncIterator[Dict[str, Any]]:
        
        # 1. Initialize sandbox (reuse if exists)
        if not self.sandbox_client._initialized:
            await self.sandbox_client.initialize()
        
        if not self.active_sandbox:
            yield {"type": "token", "data": "Initializing sandbox..."}
            try:
                self.active_sandbox = await self.sandbox_client.create_sandbox(
                    template="nodejs-20",
                    timeout_seconds=3600
                )
                yield {"type": "sandbox_created", "data": {"id": self.active_sandbox.id}}
            except Exception as e:
                yield {"type": "error", "data": f"Failed to create sandbox: {str(e)}"}
                return
        else:
            # Reuse existing sandbox
            yield {"type": "token", "data": f"Reusing existing sandbox {self.active_sandbox.id}..."}
            yield {"type": "sandbox_created", "data": {"id": self.active_sandbox.id}}

        # 2. Prepare Context
        # Get package.json if available
        package_json = "{}"
        if "package.json" in files:
            package_json = files["package.json"]
        elif self.active_sandbox:
            try:
                package_json = await self.active_sandbox.read_file("package.json")
            except Exception:
                pass

        # Read system prompt
        try:
            with open("baml_src/system_prompt.txt", "r") as f:
                system_prompt_content = f.read()
        except Exception:
            system_prompt_content = "You are an expert React developer."

        # 3. Agentic Loop (Think-Act-Observe-Repair)
        max_iterations = 5  # Allow more iterations for error recovery
        current_iteration = 0
        
        # Initial context
        current_history = [Message(role=m["role"], content=m["content"]) for m in history]
        current_files = [File(path=p, content=c) for p, c in files.items()]
        current_feedback = user_message

        while current_iteration < max_iterations:
            current_iteration += 1
            yield {"type": "token", "data": f"\n\n--- Iteration {current_iteration} ---\n"}

            try:
                # Call LLM
                stream = b.stream.EditCode(
                    history=current_history,
                    feedback=current_feedback,
                    code_files=current_files,
                    package_json=package_json,
                    system_prompt=system_prompt_content
                )
                
                tools_executed = False
                has_errors = False
                error_feedback = []
                
                # Collect all tools from the stream, then process the final response
                # This ensures we get complete, fully-parsed tools
                try:
                    # Consume the stream and collect partial responses
                    # BAML streams might yield partial parsed results
                    async for _ in stream:
                        pass  # Just consume the stream
                    
                    # Get the final, complete response
                    final_tools = await stream.get_final_response()
                    
                    logger.info(f"Received {len(final_tools) if final_tools else 0} tools from EditCode response")
                    
                    # Check if we can access the raw LLM output
                    # The stream context might have the raw output
                    try:
                        if hasattr(stream, '_ctx') and hasattr(stream._ctx, 'llm_response'):
                            raw_output = stream._ctx.llm_response
                            if raw_output and isinstance(raw_output, str):
                                # Extract any text before the JSON tools array
                                # LLM typically responds with text followed by JSON
                                logger.info(f"Raw LLM output length: {len(raw_output)}")
                                # Try to find text before the JSON array
                                json_start = raw_output.find('[')
                                if json_start > 0:
                                    text_before_json = raw_output[:json_start].strip()
                                    if text_before_json:
                                        yield {"type": "token", "data": text_before_json + "\n\n"}
                    except Exception as e:
                        logger.warning(f"Could not extract raw LLM output: {e}")
                    
                    # If no tools were returned, that's okay - LLM might just be responding
                    if not final_tools or len(final_tools) == 0:
                        logger.info("No tools returned - LLM responded without actions")
                        tools_executed = False
                    elif final_tools:
                        # Process each tool from the final response
                        for idx, tool in enumerate(final_tools):
                            if tool is None:
                                logger.warning(f"Tool {idx} is None, skipping")
                                continue
                            
                            try:
                                # Each tool is now directly a union type member (CreateFile | UpdateFile | etc.)
                                # We can identify it by the tool_name field or class name
                                tool_name = getattr(tool, 'tool_name', tool.__class__.__name__)
                                tool_data = tool.dict()
                                logger.info(f"Processing tool {idx + 1}/{len(final_tools)}: {tool_name}")
                                
                                # Log tool-specific details
                                if tool_name == "TextResponse":
                                    logger.info(f"  -> Text response: {tool.message[:50]}...")
                                elif tool_name == "CreateFile":
                                    logger.info(f"  -> Creating file: {tool.path}")
                                elif tool_name == "UpdateFile":
                                    logger.info(f"  -> Updating file: {tool.path}")
                                elif tool_name == "ReadFile":
                                    logger.info(f"  -> Reading file: {tool.path}")
                                elif tool_name == "ListFiles":
                                    logger.info(f"  -> Listing files: {tool.path} (recursive={tool.recursive})")
                                elif tool_name == "DeleteFile":
                                    logger.info(f"  -> Deleting file: {tool.path}")
                                elif tool_name == "ExecuteBash":
                                    logger.info(f"  -> Executing command: {tool.command}")
                            except Exception as e:
                                # If we can't get the tool name or dict, skip this tool
                                logger.error(f"Failed to process tool {idx}: {str(e)}")
                                yield {"type": "error", "data": f"Failed to process tool: {str(e)}"}
                                continue
                            
                            yield {"type": "tool_call", "data": {"tool": tool_name, "params": tool_data}}
                            
                            output = None
                            status = "success"
                            
                            try:
                                if tool_name == "TextResponse":
                                    # For text responses, yield as tokens to display in chat
                                    output = tool.message
                                    yield {"type": "token", "data": tool.message}
                                    # Mark as success but don't set tools_executed
                                    status = "success"
                                    
                                elif tool_name == "CreateFile":
                                    await self._apply_file_to_sandbox(File(path=tool.path, content=tool.content))
                                    output = f"File {tool.path} created."
                                    # Update local knowledge
                                    files[tool.path] = tool.content
                                    self._update_current_files(current_files, tool.path, tool.content)
                                    tools_executed = True
                                    
                                elif tool_name == "UpdateFile":
                                    await self._apply_file_to_sandbox(File(path=tool.path, content=tool.content))
                                    output = f"File {tool.path} updated."
                                    # Update local knowledge
                                    files[tool.path] = tool.content
                                    self._update_current_files(current_files, tool.path, tool.content)
                                    tools_executed = True
                                    
                                elif tool_name == "ReadFile":
                                    content = await self.active_sandbox.read_file(tool.path)
                                    output = content
                                    # Add to context
                                    self._update_current_files(current_files, tool.path, content)
                                    
                                elif tool_name == "ListFiles":
                                    file_list = await self.active_sandbox.list_files(tool.path, recursive=tool.recursive)
                                    # Filter by depth if needed (simple implementation for now)
                                    output = "\n".join([f"{f.permissions} {f.size_bytes} {f.path}" for f in file_list])
                                    
                                elif tool_name == "DeleteFile":
                                    await self.active_sandbox.delete_file(tool.path)
                                    output = f"File {tool.path} deleted."
                                    if tool.path in files:
                                        del files[tool.path]
                                    # Remove from current_files
                                    current_files = [f for f in current_files if f.path != tool.path]
                                    tools_executed = True
                                    
                                elif tool_name == "ExecuteBash":
                                    yield {"type": "shell_command", "data": {"command": tool.command, "status": "running"}}
                                    exec_result = await self.active_sandbox.exec(tool.command)
                                    output = exec_result.stdout if exec_result.exit_code == 0 else exec_result.stderr
                                    status = "success" if exec_result.exit_code == 0 else "error"
                                    yield {"type": "shell_output", "data": {
                                        "command": tool.command,
                                        "exit_code": exec_result.exit_code,
                                        "output": output,
                                        "status": status
                                    }}
                                    tools_executed = True
                                    
                            except Exception as e:
                                output = f"Error: {str(e)}"
                                status = "error"
                                has_errors = True
                                error_feedback.append(f"{tool_name} failed: {str(e)}")
                                logger.error(f"Error executing {tool_name}: {str(e)}")
                            
                            # Log tool execution result
                            if status == "success":
                                logger.info(f"  -> {tool_name} completed successfully")
                                if tool_name in ["CreateFile", "UpdateFile", "DeleteFile"]:
                                    logger.info(f"     Output: {output}")
                            else:
                                logger.error(f"  -> {tool_name} failed: {output}")
                            
                            # Emit tool result
                            yield {"type": "tool_result", "data": {"tool": tool_name, "output": output, "status": status, "params": tool_data}}
                            
                            # Feed back output if relevant (ReadFile, ListFiles, ExecuteBash)
                            if tool_name in ["ReadFile", "ListFiles", "ExecuteBash"]:
                                current_history.append(Message(role="assistant", content=f"Call {tool_name}"))
                                current_history.append(Message(role="user", content=f"Output: {output}"))
                except Exception as e:
                    yield {"type": "error", "data": f"Failed to process tools: {str(e)}"}
                
                # Decide whether to continue the loop
                if tools_executed and has_errors:
                    # Tools were executed but there were errors - continue to next iteration
                    logger.info(f"Iteration {current_iteration}: Tools executed with errors, continuing to fix...")
                    # Provide error feedback to the LLM
                    error_summary = "\n".join(error_feedback)
                    current_feedback = f"The changes were applied, but verification failed with the following errors:\n{error_summary}\n\nPlease fix these errors."
                    yield {"type": "token", "data": "\n⚠️ Errors detected, attempting to fix...\n"}
                    # Continue to next iteration
                    
                elif tools_executed and not has_errors:
                    # Tools were executed successfully - we're done!
                    logger.info(f"Iteration {current_iteration}: Tools executed successfully!")
                    yield {"type": "token", "data": "\n✅ Changes applied successfully!"}
                    break
                    
                else:
                    # No tools executed - if this is first iteration, maybe LLM just responded conversationally
                    if current_iteration == 1:
                        logger.info("No tools executed in first iteration - might be conversational response")
                        break
                    # Otherwise continue to let agent act
                    logger.info(f"Iteration {current_iteration}: No tools executed, continuing...")
                    pass

            except Exception as e:
                yield {"type": "error", "data": f"Generation failed: {str(e)}"}
                # Don't return here - still try to start preview
                break



        # 5. Final Polish (Favicon check)
        try:
            await self._ensure_favicon()
        except Exception as e:
            logger.warning(f"Could not ensure favicon: {e}")

        # 6. Start Preview (always try, even if verification failed)
        logger.info("Attempting to start preview server...")
        async for event in self._start_preview_server():
            yield event
        yield {"type": "done"}

    async def _apply_file_to_sandbox(self, file: File):
        if not self.active_sandbox:
            return
        try:
            await self.active_sandbox.write_file(file.path, file.content)
        except Exception as e:
            print(f"Failed to apply file {file.path}: {e}")

    async def _verify_sandbox(self) -> Dict[str, Any]:
        """Runs build/check commands and returns success/failure + errors."""
        if not self.active_sandbox:
            return {"success": False, "errors": "No sandbox active"}
        
        errors = []
        
        # 1. Check if package.json exists to determine project type
        package_json_content = ""
        try:
            package_json_content = await self.active_sandbox.read_file("package.json")
        except Exception:
            # No package.json, likely not a JS/TS project, skip npm commands
            return {"success": True, "errors": ""} # Assume success if no build steps apply

        is_ts = "typescript" in package_json_content.lower()
        
        # Ensure dependencies are installed if node_modules is missing
        has_node_modules = await self.active_sandbox.file_exists("node_modules")
        if not has_node_modules:
            install_result = await self.active_sandbox.exec("npm install", timeout=300)
            if install_result.exit_code != 0:
                errors.append(f"npm install failed:\n{install_result.stdout}\n{install_result.stderr}")
                # If install fails, subsequent commands will likely fail, so return early
                return {"success": False, "errors": "\n".join(errors)}

        # Run Type Check
        if is_ts:
            tsc_res = await self.active_sandbox.exec("npx tsc --noEmit")
            if tsc_res.exit_code != 0:
                errors.append(f"TypeScript Errors:\n{tsc_res.stdout}\n{tsc_res.stderr}")

        # Run Build (Vite build or other common build commands)
        # Check for common build scripts in package.json
        if '"build":' in package_json_content:
            build_res = await self.active_sandbox.exec("npm run build")
            if build_res.exit_code != 0:
                 errors.append(f"Build Errors:\n{build_res.stdout}\n{build_res.stderr}")
        
        if errors:
            return {"success": False, "errors": "\n".join(errors)}
        
        return {"success": True, "errors": ""}

    async def _ensure_favicon(self):
        """Ensures a favicon exists in public/favicon.ico"""
        if not self.active_sandbox:
            return
        
        # Check if exists
        if await self.active_sandbox.file_exists("public/favicon.ico"):
            return
            
        # Create public dir if needed
        await self.active_sandbox.exec("mkdir -p public")
        
        # Write a simple SVG favicon or download one
        # Using a simple emoji SVG for now
        svg_favicon = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><text y=".9em" font-size="90">⚛️</text></svg>"""
        await self.active_sandbox.write_file("public/favicon.svg", svg_favicon)
        # Ideally we want .ico, but modern browsers support svg. 
        # Let's write a dummy .ico or just use the svg and ensure index.html links to it.
        # For this task, let's just write a placeholder file to stop 404s.
        await self.active_sandbox.write_file("public/favicon.ico", "Placeholder") 

    async def _start_preview_server(self):
        if not self.active_sandbox:
            logger.warning("No active sandbox, cannot start preview server")
            return

        try:
            # Check if package.json exists
            has_package_json = await self.active_sandbox.file_exists("package.json")
            
            if not has_package_json:
                logger.info("No package.json found, skipping preview server")
                return
            
            logger.info("Starting preview server...")
            
            # Check if node_modules exists to decide if we need install
            has_node_modules = await self.active_sandbox.file_exists("node_modules")
            
            if not has_node_modules:
                logger.info("node_modules not found, running npm install...")
                # Run npm install
                install_result = await self.active_sandbox.exec("npm install", timeout=300)
                if install_result.exit_code != 0:
                    logger.error(f"npm install failed: {install_result.stderr}")
                    yield {"type": "token", "data": f"\nWarning: npm install had issues: {install_result.stderr}"}
                    return
            
            # Check if dev server is already running
            if self.dev_server_process:
                logger.info("Dev server already running, reusing...")
                yield {"type": "token", "data": "\nDev server already running..."}
                # Re-emit the preview URL just in case
                package_json_content = await self.active_sandbox.read_file("package.json")
                port = self._detect_port(package_json_content)
                preview_url = self.active_sandbox.get_preview_url(port=port)
                yield {"type": "preview_ready", "data": {"url": preview_url}}
                return  # Don't start a new server
                    
            # Read package.json to determine project type
            package_json_content = await self.active_sandbox.read_file("package.json")
            logger.info(f"Package.json content: {package_json_content[:200]}...")
            
            # Check if vite is in package.json or if vite.config exists
            has_vite = "vite" in package_json_content.lower()
            has_vite_config = (
                await self.active_sandbox.file_exists("vite.config.ts") or
                await self.active_sandbox.file_exists("vite.config.js")
            )
            
            # Check if react-scripts is being used
            has_react_scripts = "react-scripts" in package_json_content.lower()
            
            # Kill existing dev server if running
            if self.dev_server_process:
                try:
                    await self.active_sandbox.kill_process(self.dev_server_process.id)
                    logger.info("Killed existing dev server process")
                except Exception as e:
                    logger.warning(f"Failed to kill existing process: {e}")
            
            # Start dev server based on project type
            if has_vite or has_vite_config:
                logger.info("Detected Vite project, starting dev server on port 5173")
                # Spawn npm run dev (Vite default port is 5173)
                # IMPORTANT: Add --host to bind to 0.0.0.0
                self.dev_server_process = await self.active_sandbox.spawn(
                    "npm run dev -- --host",
                    ports=[5173]
                )
                port = 5173
            elif has_react_scripts:
                logger.info("Detected react-scripts project, starting dev server on port 3000")
                # react-scripts uses HOST environment variable instead of --host flag
                # Default port is 3000
                self.dev_server_process = await self.active_sandbox.spawn(
                    "HOST=0.0.0.0 npm start",
                    ports=[3000]
                )
                port = 3000
            elif "dev" in package_json_content:
                logger.info("Found 'dev' script, starting dev server")
                dev_command = "npm run dev"
                port = self._detect_port(package_json_content)
                self.dev_server_process = await self.active_sandbox.spawn(
                    dev_command,
                    ports=[port]
                )
            elif "start" in package_json_content:
                logger.info("Found 'start' script, starting dev server")
                dev_command = "npm start"
                port = self._detect_port(package_json_content)
                # Try to set HOST for react-scripts compatibility
                if "react-scripts" in package_json_content.lower():
                    dev_command = f"HOST=0.0.0.0 {dev_command}"
                self.dev_server_process = await self.active_sandbox.spawn(
                    dev_command,
                    ports=[port]
                )
            else:
                logger.warning("No dev/start script found in package.json")
                yield {"type": "token", "data": "\nWarning: No dev or start script found in package.json"}
                return
            
            # Wait for server to start
            logger.info(f"Waiting for dev server to start on port {port}...")
            await asyncio.sleep(5)  # Increased wait time
            
            # Get preview URL
            preview_url = self.active_sandbox.get_preview_url(port=port)
            logger.info(f"Preview server started at: {preview_url}")
            yield {"type": "preview_ready", "data": {"url": preview_url}}
            yield {"type": "token", "data": f"\nPreview available at: {preview_url}"}
            
        except Exception as e:
            logger.error(f"Failed to start preview server: {str(e)}", exc_info=True)
            yield {"type": "token", "data": f"\nWarning: Could not start preview: {str(e)}"}
    
    def _detect_port(self, package_json_content: str) -> int:
        """Detect the port from package.json or use defaults."""
        # Check for explicit port mentions
        if "5173" in package_json_content:
            return 5173
        elif "3000" in package_json_content:
            return 3000
        # Default ports based on common tools
        elif "vite" in package_json_content.lower():
            return 5173
        elif "react-scripts" in package_json_content.lower():
            return 3000
        else:
            # Default to 3000 for most React apps
            return 3000



    def _update_current_files(self, current_files: List[File], path: str, content: str):
        found = False
        for i, f in enumerate(current_files):
            if f.path == path:
                current_files[i] = File(path=path, content=content)
                found = True
                break
        if not found:
            current_files.append(File(path=path, content=content))
