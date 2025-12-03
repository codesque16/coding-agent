# Vibe LLM Orchestrator

A traditional agentic orchestrator that uses the `vibe_llm` package for direct access to OpenAI, Anthropic, and Gemini SDKs. This provides more control and flexibility compared to BAML-based approaches.

## Features

- **Multi-Provider Support**: Works with OpenAI, Anthropic, and Google Gemini
- **Direct SDK Access**: Uses native SDKs through the vibe_llm unified wrapper
- **Tool-Based Agentic Loop**: Implements Think-Act-Observe-Repair pattern
- **Comprehensive Toolset**: File operations, bash execution, and more
- **Cost Tracking**: Real-time cost monitoring across all providers
- **Streaming Support**: Full streaming capability with event-based architecture
- **Sandbox Integration**: Seamless integration with E2B/Docker sandboxes
- **Error Recovery**: Automatic retry logic and error handling

## Architecture

```
User Request
    ↓
VibeAgenticOrchestrator
    ↓
┌─────────────────────────────────┐
│  EnhancedUnifiedLLM             │
│  (vibe_llm)                     │
│                                 │
│  ┌──────────┬──────────┬─────┐ │
│  │ OpenAI   │Anthropic │Gemini│ │
│  │ Handler  │ Handler  │Handler│ │
│  └──────────┴──────────┴─────┘ │
└─────────────────────────────────┘
    ↓
Tool Execution
    ↓
Sandbox (E2B/Docker)
    ↓
Preview Server
```

## Available Tools

The orchestrator provides these tools to the LLM:

### 1. `text_response`
Send text messages to the user for communication.

**Parameters:**
- `message` (string): The message content

### 2. `create_file`
Create a new file in the sandbox.

**Parameters:**
- `path` (string): File path relative to project root
- `content` (string): Complete file content

### 3. `update_file`
Update an existing file (replaces content).

**Parameters:**
- `path` (string): File path
- `content` (string): New complete content

### 4. `read_file`
Read file contents from the sandbox.

**Parameters:**
- `path` (string): File path to read

### 5. `list_files`
List files in a directory.

**Parameters:**
- `path` (string): Directory path
- `recursive` (boolean): Whether to list recursively
- `max_depth` (integer): Maximum depth for recursive listing

### 6. `delete_file`
Delete a file from the sandbox.

**Parameters:**
- `path` (string): File path to delete

### 7. `execute_bash`
Execute bash commands in the sandbox.

**Parameters:**
- `command` (string): Bash command to execute
- `timeout` (integer): Timeout in seconds (default: 60)

## Configuration

### Environment Variables

Create a `.env` file in the backend directory:

```bash
# Enable vibe_llm orchestrator
USE_VIBE_LLM=true

# API Keys
ANTHROPIC_API_KEY=sk-ant-xxx
OPENAI_API_KEY=sk-xxx
GOOGLE_API_KEY=xxx

# Default settings
DEFAULT_MODEL=gpt-4o-mini
DEFAULT_TEMPERATURE=0.7
DEFAULT_MAX_ITERATIONS=5
```

### Switching Between Orchestrators

To switch between BAML and vibe_llm orchestrators:

```bash
# Use vibe_llm orchestrator (recommended)
export USE_VIBE_LLM=true

# Use BAML orchestrator (legacy)
export USE_VIBE_LLM=false
```

## Usage

### Basic Usage

```python
from vibe_orchestrator import VibeAgenticOrchestrator

orchestrator = VibeAgenticOrchestrator()

async for event in orchestrator.generate(
    user_message="Create a React counter app",
    files={},
    history=[],
    model="gpt-4o-mini",
    temperature=0.7,
    max_iterations=5
):
    print(event)
```

### Event Types

The orchestrator emits various event types:

```python
{
    "type": "status",
    "data": "Initializing sandbox..."
}

{
    "type": "sandbox_created",
    "data": {"id": "sandbox-123"}
}

{
    "type": "tool_call",
    "data": {
        "tool": "create_file",
        "params": {"path": "src/App.tsx", "content": "..."},
        "id": "tool-call-123"
    }
}

{
    "type": "tool_result",
    "data": {
        "tool": "create_file",
        "output": "File created successfully",
        "status": "success",
        "params": {...}
    }
}

{
    "type": "cost_update",
    "data": {
        "iteration": 1,
        "input_tokens": 1500,
        "output_tokens": 500,
        "cost_usd": 0.0123,
        "cost_inr": 1.02,
        "model": "gpt-4o-mini"
    }
}

{
    "type": "token",
    "data": "Creating your app..."
}

{
    "type": "preview_ready",
    "data": {"url": "https://sandbox-123.preview.com"}
}

{
    "type": "done"
}
```

### WebSocket Integration

The orchestrator integrates with FastAPI WebSockets:

```python
@app.websocket("/ws/generate")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    
    data = await websocket.receive_json()
    
    async for event in orchestrator.generate(
        user_message=data["message"],
        files=data.get("files", {}),
        history=data.get("history", []),
        model=data.get("model", "gpt-4o-mini")
    ):
        await websocket.send_json(event)
```

## Model Selection

### Anthropic Models
- `claude-opus-4-20250514` - Most capable, highest cost
- `claude-sonnet-4-20250514` - Balanced performance
- `claude-3-5-sonnet-latest` - Latest Sonnet version
- `claude-3-5-haiku-latest` - Fast and economical

### OpenAI Models
- `gpt-4.1` - Latest GPT-4 Turbo
- `gpt-4o` - Optimized GPT-4
- `gpt-4o-mini` - Smaller, faster
- `o1` - Reasoning model
- `o3` - Advanced reasoning

### Google Models
- `gemini-2.0-flash` - Fast and efficient
- `gemini-1.5-pro` - Most capable Gemini
- `gemini-1.5-flash` - Balanced option

## Agentic Loop Flow

1. **Initialization**
   - Create or reuse sandbox
   - Load system prompt with context
   - Prepare conversation history

2. **Think Phase**
   - LLM analyzes the request
   - Decides which tools to use
   - Plans the implementation

3. **Act Phase**
   - Execute tool calls (create files, run commands, etc.)
   - Stream tool execution events to frontend
   - Update sandbox state

4. **Observe Phase**
   - Collect tool results
   - Add results to conversation context
   - Check for errors

5. **Repair Phase** (if needed)
   - If errors occurred, feed them back to LLM
   - LLM attempts to fix the issues
   - Repeat until success or max iterations

6. **Verification**
   - Run TypeScript type checking (if applicable)
   - Run build scripts
   - Ensure dependencies are installed

7. **Preview**
   - Start development server (Vite, react-scripts, etc.)
   - Return preview URL to frontend

## Cost Tracking

The orchestrator tracks costs in real-time:

```python
{
    "type": "cost_update",
    "data": {
        "iteration": 1,
        "input_tokens": 1500,
        "output_tokens": 500,
        "cost_usd": 0.0123,
        "cost_inr": 1.02,  # Automatically converted
        "model": "claude-3-5-sonnet-latest"
    }
}
```

Costs are calculated using current pricing for each provider and automatically converted to INR.

## Error Handling

The orchestrator has comprehensive error handling:

- **Retry Logic**: Automatic retries with exponential backoff
- **Tool Errors**: Captured and fed back to LLM for correction
- **Sandbox Errors**: Graceful handling of sandbox failures
- **API Errors**: Provider-specific error classification

## Logging

All interactions are logged to `data/logs/orchestrator.jsonl`:

```json
{
  "conversation_id": "conv-123",
  "message_id": "msg-456",
  "timestamp": "2025-12-03T10:30:00Z",
  "model": "gpt-4o-mini",
  "provider": "anthropic",
  "input_tokens": 1500,
  "output_tokens": 500,
  "total_cost_usd": 0.0123,
  "tool_calls": [...],
  "duration_ms": 2500
}
```

## Advanced Features

### Custom Tools

Add custom tools to the orchestrator:

```python
# Define tool schema
custom_tool = orchestrator.llm.create_tool(
    name="search_database",
    description="Search the knowledge database",
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search query"}
        },
        "required": ["query"]
    }
)

# Define implementation
async def search_database(query: str) -> str:
    # Your implementation
    return f"Results for: {query}"

# Add to orchestrator
orchestrator.tools.append(custom_tool)
orchestrator.tool_functions["search_database"] = search_database
```

### Conversation Sessions

Use conversation sessions for multi-turn interactions:

```python
from enhanced_llm_wrapper import ConversationSession

async with orchestrator.llm.conversation_session(
    session_id="user-123",
    model="gpt-4o-mini"
) as session:
    session.add_system_message("You are a helpful coding assistant.")
    
    response1 = await session.send_message("Create a React component")
    response2 = await session.send_message("Add TypeScript types")
    
    # Export conversation
    markdown = session.export_conversation("markdown")
```

### Batch Processing

Process multiple requests concurrently:

```python
requests = [
    {
        "messages": [...],
        "model": "gpt-4o-mini",
        "max_tokens": 2000
    }
    for _ in range(10)
]

responses = await orchestrator.llm.batch_generate(
    requests,
    max_concurrent=5
)
```

## Comparison: BAML vs Vibe LLM

| Feature | BAML | Vibe LLM |
|---------|------|----------|
| SDK Access | Indirect | Direct |
| Provider Support | Limited | Full (OpenAI, Anthropic, Gemini) |
| Tool Calling | BAML-specific | Native SDK tool calling |
| Cost Tracking | Basic | Comprehensive (USD + INR) |
| Streaming | Limited | Full streaming support |
| Error Handling | Basic | Advanced with retry logic |
| Model Switching | Manual | Automatic per request |
| Type Safety | BAML types | Python type hints |

## Performance Tips

1. **Choose the Right Model**
   - Use `gpt-4o-mini` for most tasks (default, fast, cost-effective)
   - Use `claude-3-5-haiku-latest` for simple tasks (very economical)
   - Use `claude-3-5-sonnet-latest` or `gpt-4o` for complex tasks (more capable)

2. **Optimize Iterations**
   - Set `max_iterations=3` for simple tasks
   - Set `max_iterations=5-7` for complex multi-step tasks

3. **Reduce Context Size**
   - Only include relevant files in the context
   - Use `read_file` tool to fetch files on-demand

4. **Batch Operations**
   - For multiple independent tasks, use batch processing

## Troubleshooting

### "Provider not available" Error
Make sure API keys are set in `.env`:
```bash
export ANTHROPIC_API_KEY=sk-ant-xxx
export OPENAI_API_KEY=sk-xxx
export GOOGLE_API_KEY=xxx
```

### Sandbox Timeout
Increase sandbox timeout:
```python
self.active_sandbox = await self.sandbox_client.create_sandbox(
    template="nodejs-20",
    timeout_seconds=7200  # 2 hours
)
```

### High Costs
Monitor costs in real-time and switch to cheaper models:
```python
model = "gpt-4o-mini"  # Default, cost-effective
# or
model = "claude-3-5-haiku-latest"  # Also very economical
temperature = 0.3  # Lower = more deterministic = fewer retries
```

## Future Enhancements

- [ ] Support for streaming tool execution
- [ ] Parallel tool calling
- [ ] Conversation context pruning
- [ ] Model performance analytics
- [ ] Cost budgeting and alerts
- [ ] Custom retry strategies
- [ ] Multi-modal support (images, audio)

## Contributing

To contribute to the vibe_llm orchestrator:

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Submit a pull request

## License

Same as the main project license.

## Support

For issues or questions:
- Check the logs in `data/logs/orchestrator.jsonl`
- Enable debug logging: `LOG_LEVEL=debug`
- Review the vibe_llm package documentation

