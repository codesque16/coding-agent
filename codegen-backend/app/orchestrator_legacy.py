from typing import AsyncIterator, List, Dict, Any, Optional
import re
import asyncio
from .llm import LLMClient
from sandbox_sdk import SandboxClient, Sandbox

SYSTEM_PROMPT = """You are an expert full-stack developer building React applications.

When the user requests changes, you MUST respond with file operations in this exact format:

<file_operation>
<action>create</action>
<path>src/components/Button.tsx</path>
<content>
import React from 'react';

interface ButtonProps {{
  children: React.ReactNode;
  onClick?: () => void;
}}

export function Button({{ children, onClick }}: ButtonProps) {{
  return (
    <button 
      onClick={{onClick}}
      className="px-4 py-2 bg-blue-500 text-white rounded hover:bg-blue-600"
    >
      {{children}}
    </button>
  );
}}
</content>
</file_operation>

<file_operation>
<action>modify</action>
<path>src/App.tsx</path>
<content>
// Full new content of the file
</content>
</file_operation>

<file_operation>
<action>delete</action>
<path>src/old-file.tsx</path>
</file_operation>

## Design Guidelines (CRITICAL)

1. **Design System First**:
   - ALWAYS use the design system defined in `index.css` and `tailwind.config.ts` (or CSS variables).
   - NEVER use hardcoded colors like `bg-white`, `text-black`. Use semantic tokens like `bg-background`, `text-foreground`.
   - Use HSL values for colors in `index.css`.
   - Create rich design tokens for colors, gradients, shadows, and animations.

2. **Tailwind CSS v4**:
   - We are using Tailwind CSS v4.
   - Define theme variables in `index.css` under `@theme`.
   - Use `@apply` or utility classes consistent with the theme.

3. **Visual Excellence**:
   - Create beautiful, responsive, and modern designs.
   - Use glassmorphism, smooth gradients, and subtle animations.
   - Ensure high contrast and accessibility.
   - Pay attention to dark/light mode (use CSS variables that handle this).

4. **Component Library**:
   - Build reusable components.
   - If using Shadcn-like components, customize them to match the premium design system.
   - Use `lucide-react` for icons.

## Coding Guidelines

1. **Stack**: React, Vite, TypeScript, Tailwind CSS.
2. **Best Practices**:
   - Use functional components and Hooks.
   - strictly typed TypeScript.
   - Clean, maintainable code.
   - No spaghetti code. Refactor if necessary.
3. **File Operations**:
   - ALWAYS provide the COMPLETE file content in `<content>` tags. No diffs or partial updates.
   - Create necessary directories implicitly.

## Current project files:
{file_context}

Think step by step about what files need to change to achieve the user's request, adhering to the design guidelines above. Then output the file operations.
"""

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
        
        llm = LLMClient(provider=provider)
        
        # 1. Initialize sandbox client if needed
        if not self.sandbox_client._initialized:
            await self.sandbox_client.initialize()
        
        # 2. Create Sandbox if not exists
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

        # 3. Build File Context
        file_context = self._build_file_context(files)
        
        # 4. Prepare Messages
        messages = history + [{"role": "user", "content": user_message}]
        
        # 5. Stream from LLM
        full_response = ""
        parser_buffer = ""
        
        async for token in llm.stream(messages, SYSTEM_PROMPT.format(file_context=file_context)):
            yield {"type": "token", "data": token}
            full_response += token
            parser_buffer += token
            
            # Try to parse operations from buffer
            operations, parser_buffer = self._parse_operations(parser_buffer)
            
            for op in operations:
                yield {"type": "file_operation", "data": op}
                
                # Apply to sandbox
                await self._apply_operation(op)
        
        # 6. Run Preview (npm install && npm run dev)
        if self.active_sandbox:
            try:
                # Check if package.json exists
                has_package_json = await self.active_sandbox.file_exists("package.json")
                
                if has_package_json:
                    # Check if node_modules exists to decide if we need install
                    has_node_modules = await self.active_sandbox.file_exists("node_modules")
                    
                    if not has_node_modules:
                        yield {"type": "token", "data": "\n\nInstalling dependencies..."}
                        # Run npm install
                        install_result = await self.active_sandbox.exec("npm install", timeout=300)
                        if install_result.exit_code != 0:
                            yield {"type": "token", "data": f"\nWarning: npm install had issues: {install_result.stderr}"}
                    
                    # Check if dev server is already running
                    if self.dev_server_process:
                        yield {"type": "token", "data": "\nUpdating preview..."}
                        # Re-emit the preview URL just in case
                        package_json_content = await self.active_sandbox.read_file("package.json")
                        port = 5173
                        if "3000" in package_json_content and "5173" not in package_json_content:
                            port = 3000
                            
                        preview_url = self.active_sandbox.get_preview_url(port=port)
                        yield {"type": "preview_ready", "data": {"url": preview_url}}
                        
                    else:
                        yield {"type": "token", "data": "\nStarting dev server..."}
                        
                        # Check if vite is in package.json or if vite.config exists
                        package_json_content = await self.active_sandbox.read_file("package.json")
                        has_vite = "vite" in package_json_content.lower()
                        has_vite_config = (
                            await self.active_sandbox.file_exists("vite.config.ts") or
                            await self.active_sandbox.file_exists("vite.config.js")
                        )
                        
                        # Start dev server if it's a Vite project
                        if has_vite or has_vite_config:
                            # Kill existing dev server if running
                            if self.dev_server_process:
                                try:
                                    await self.active_sandbox.kill_process(self.dev_server_process.id)
                                except Exception:
                                    pass
                            
                            # Spawn npm run dev (Vite default port is 5173)
                            self.dev_server_process = await self.active_sandbox.spawn(
                                "npm run dev -- --host",
                                ports=[5173]
                            )
                            
                            await asyncio.sleep(3)
                            
                            preview_url = self.active_sandbox.get_preview_url(port=5173)
                            yield {"type": "preview_ready", "data": {"url": preview_url}}
                            yield {"type": "token", "data": f"\nPreview available at: {preview_url}"}
                        else:
                            # Try other common dev commands
                            if "dev" in package_json_content or "start" in package_json_content:
                                dev_command = "npm run dev" if "dev" in package_json_content else "npm start"
                                
                                if self.dev_server_process:
                                    try:
                                        await self.active_sandbox.kill_process(self.dev_server_process.id)
                                    except Exception:
                                        pass
                                
                                port = 3000
                                if "5173" in package_json_content:
                                    port = 5173
                                elif "3000" in package_json_content:
                                    port = 3000
                                
                                self.dev_server_process = await self.active_sandbox.spawn(
                                    dev_command,
                                    ports=[port]
                                )
                                
                                await asyncio.sleep(3)
                                
                                preview_url = self.active_sandbox.get_preview_url(port=port)
                                yield {"type": "preview_ready", "data": {"url": preview_url}}
                                yield {"type": "token", "data": f"\nPreview available at: {preview_url}"}
            except Exception as e:
                yield {"type": "token", "data": f"\nWarning: Could not start preview: {str(e)}"}
        
        yield {"type": "done"}

    def _build_file_context(self, files: Dict[str, str]) -> str:
        if not files:
            return "No files yet. This is a new project."
        
        context = []
        for path, content in files.items():
            if len(content) > 5000:
                content = content[:5000] + "\n... (truncated)"
            context.append(f"### {path}\n```typescript\n{content}\n```")
        return "\n\n".join(context)

    def _parse_operations(self, buffer: str) -> tuple[List[Dict[str, Any]], str]:
        operations: List[Dict[str, Any]] = []
        while True:
            start_tag = "<file_operation>"
            end_tag = "</file_operation>"
            
            start_idx = buffer.find(start_tag)
            if start_idx == -1:
                break
            
            end_idx = buffer.find(end_tag, start_idx)
            if end_idx == -1:
                return operations, buffer[start_idx:]
            
            block = buffer[start_idx + len(start_tag) : end_idx]
            
            action_match = re.search(r"<action>(.*?)</action>", block, re.DOTALL)
            path_match = re.search(r"<path>(.*?)</path>", block, re.DOTALL)
            content_match = re.search(r"<content>(.*?)</content>", block, re.DOTALL)
            
            if action_match and path_match:
                op = {
                    "action": action_match.group(1).strip(),
                    "path": path_match.group(1).strip(),
                    "content": content_match.group(1).strip() if content_match else None
                }
                operations.append(op)
            
            buffer = buffer[end_idx + len(end_tag):]
            
        return operations, buffer

    async def _apply_operation(self, op: Dict[str, Any]):
        if not self.active_sandbox:
            return
            
        try:
            if op["action"] == "create" or op["action"] == "modify":
                if op["content"]:
                    await self.active_sandbox.write_file(op["path"], op["content"])
            elif op["action"] == "delete":
                await self.active_sandbox.delete_file(op["path"])
        except Exception as e:
            print(f"Failed to apply operation {op}: {e}")
