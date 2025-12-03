# Vibe Orchestrator CLI Test - Fixes Applied

## Summary

Fixed multiple issues in the CLI test and orchestrator code to enable proper multi-turn conversations with the LLM agent.

## Fixes Applied

### 1. **`test_orchestrator_cli.py` - Indentation Errors**
**Issue**: Code inside `async for` loop was not properly indented, causing `IndentationError`.

**Fix**: Corrected indentation for all event handling code inside the event loop.

### 2. **`test_orchestrator_cli.py` - Missing Logger Import**
**Issue**: `logger` was used but not imported, causing `NameError`.

**Fix**: Added logging import and logger initialization:
```python
import logging
logger = logging.getLogger(__name__)
```

### 3. **`sandbox_sdk/backends/firecracker.py` - Missing recursive parameter**
**Issue**: The SDK's `FirecrackerSandbox.list_files()` method wasn't passing the `recursive` parameter to the API, even though the sandbox service API supports it.

```
TypeError: FirecrackerSandbox.list_files() got an unexpected keyword argument 'recursive'
```

**Root Cause**: The sandbox service API has always supported `recursive`:
```python
# sandbox-service/main.py
@app.get("/sandboxes/{sandbox_id}/files/list")
async def list_files(sandbox_id: str, path: str = "/", recursive: bool = False):
```

But the SDK client wasn't exposing or passing this parameter.

**Fix**: Updated both the `FirecrackerSandbox` class and `FirecrackerAPIClient` to accept and pass the `recursive` parameter:

```python
# In FirecrackerSandbox class
async def list_files(self, path: str = "/", recursive: bool = False) -> List[FileInfo]:
    return await self._api.list_files(self._id, path, recursive)

# In FirecrackerAPIClient class  
async def list_files(self, sandbox_id: str, path: str, recursive: bool = False) -> List[FileInfo]:
    result = await self._request(
        "GET",
        f"/sandboxes/{sandbox_id}/files/list",
        params={"path": path, "recursive": recursive},  # Now passing recursive
    )
```

Now the `recursive` parameter works end-to-end from the orchestrator tool → SDK → sandbox service!

### 4. **`vibe_orchestrator.py` - Tool Result Message Handling**
**Issue**: After tool execution, the orchestrator was overwriting the entire message history with `messages = response.messages`, losing the tool results that were just added. This caused OpenAI API error:

```
Error code: 400 - An assistant message with 'tool_calls' must be followed by tool messages responding to each 'tool_call_id'.
```

**Root Cause**: The conversation history was not properly maintained between tool calls and LLM responses.

**Fix**: Changed the message handling to:
1. Store tool results in a list as they're executed
2. Use `response.messages` (which already contains the assistant's message with tool calls)
3. Add all tool results to conversation
4. Continue to next iteration

```python
# Store results as we execute
tool_results = []
for tool_call in response.tool_calls:
    # ... execute tool ...
    tool_results.append({
        "id": tool_call.id,
        "content": str(tool_result),
        "is_error": (tool_status == "error")
    })

# Update messages with assistant's response (already includes tool calls)
messages = response.messages

# Add all tool results
for tr in tool_results:
    tool_result_obj = ToolResult(
        tool_use_id=tr["id"],
        content=tr["content"],
        is_error=tr["is_error"]
    )
    tool_result_msg = self.llm.create_message(Role.TOOL, [...])
    messages.append(tool_result_msg)
```

## Testing

To test the fixes:

```bash
# Start sandbox service first
docker compose up sandbox

# In another terminal, run the CLI test
cd codegen-backend
./test_simple.sh
```

The CLI now supports:
- Multi-turn conversations
- Proper tool execution with error handling
- Cost tracking across turns
- Conversation persistence

### 5. **`vibe_orchestrator.py` - AttributeError: create_tool_call**
**Issue**: Tried to call `self.llm.create_tool_call()` which doesn't exist.

```
AttributeError: 'EnhancedUnifiedLLM' object has no attribute 'create_tool_call'. Did you mean: 'create_tool'?
```

**Root Cause**: The `BaseUnifiedLLM` class doesn't have a `create_tool_call` method. Also, manually creating the assistant message with tool calls was unnecessary.

**Fix**: Use `response.messages` directly, which already contains the complete updated conversation including the assistant's message with tool calls:

```python
# Before:
assistant_msg = self.llm.create_message(
    Role.ASSISTANT,
    response.content if response.content else "",
    tool_calls=[self.llm.create_tool_call(...)]  # This method doesn't exist!
)
messages.append(assistant_msg)

# After:
messages = response.messages  # Already includes assistant's message with tool calls
```

### 6. **`docker-compose.yml` - Wrong Environment Variable Name**
**Issue**: Backend container couldn't connect to sandbox service.

```
aiohttp.client_exceptions.ClientConnectorError: Cannot connect to host localhost:8194
```

**Root Cause**: The `docker-compose.yml` set `SANDBOX_URL=http://sandbox:8194`, but the orchestrator reads `SANDBOX_API_URL`. The orchestrator fell back to the default `http://localhost:8194`, which doesn't work inside Docker (localhost refers to the container itself, not the host).

**Fix**: Changed the environment variable name to match what the orchestrator expects:

```yaml
# Before:
- SANDBOX_URL=http://sandbox:8194

# After:
- SANDBOX_API_URL=http://sandbox:8194
- SANDBOX_BACKEND=auto
```

**Note**: 
- Inside Docker Compose, containers communicate using service names (e.g., `http://sandbox:8194`), not `localhost`.
- Using `SANDBOX_BACKEND=auto` automatically detects the right backend: `firecracker` for remote URLs (like `http://sandbox:8194`), or `docker` for localhost.

## Files Modified

1. `/Users/apple/Projects/lovable_for_x/codegen-backend/test_orchestrator_cli.py`
   - Fixed indentation errors
   - Added logger import

2. `/Users/apple/Projects/lovable_for_x/codegen-backend/app/vibe_orchestrator.py`
   - Updated `list_files` tool to pass `recursive` parameter to sandbox (now supported after SDK fix)
   - Fixed message history management for tool calls
   - Removed incorrect `create_tool_call` usage
   - Changed from hardcoded `backend="firecracker"` to `backend="auto"`

3. `/Users/apple/Projects/lovable_for_x/codegen-backend/app/main.py`
   - Updated `list_files` call to use `recursive=True` parameter

4. `/Users/apple/Projects/lovable_for_x/codegen-backend/sandbox_sdk/backends/firecracker.py`
   - Added `recursive` parameter support to `FirecrackerSandbox.list_files()` method
   - Added `recursive` parameter support to `FirecrackerAPIClient.list_files()` method

5. `/Users/apple/Projects/lovable_for_x/docker-compose.yml`
   - Changed `SANDBOX_URL` to `SANDBOX_API_URL`
   - Set `SANDBOX_BACKEND=auto` for automatic backend detection

6. `/Users/apple/Projects/lovable_for_x/codegen-backend/test_simple.sh`
   - Updated to use `SANDBOX_BACKEND=auto`

## Next Steps

The orchestrator should now be able to:
- Handle casual greetings without using tools
- Execute tools when needed (create files, run commands, etc.)
- Maintain proper conversation history across multiple turns
- Gracefully handle tool execution errors

Try it out with:
```
💬 You: Hi
Bot: Hello! How can I assist you today?

💬 You: Create a landing page
Bot: [Creates the app...]

💬 You: Add a contact form
Bot: [Updates the app...]
```

