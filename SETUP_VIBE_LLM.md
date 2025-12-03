# Setting Up Vibe LLM Orchestrator

This guide will help you set up and run the vibe_llm-based orchestrator.

## Prerequisites

- Docker and Docker Compose installed
- API keys for at least one LLM provider (OpenAI, Anthropic, or Google)

## Quick Start

### 1. Set Up Environment Variables

Create a `.env` file in the project root:

```bash
cp .env.example .env
```

Edit `.env` and add your API keys:

```bash
# At least one of these is required
OPENAI_API_KEY=sk-proj-xxxxx
ANTHROPIC_API_KEY=sk-ant-xxxxx
GOOGLE_API_KEY=xxxxx

# Use vibe_llm orchestrator (recommended)
USE_VIBE_LLM=true
```

### 2. Start the Services

```bash
docker-compose up --build
```

This will start:
- **Sandbox Service** (port 8194) - Docker-based code execution
- **Backend** (port 8000) - FastAPI with vibe_llm orchestrator
- **Frontend** (port 5173) - React UI

### 3. Access the Application

Open your browser to: http://localhost:5173

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│  Frontend (React + TypeScript)                          │
│  Port: 5173                                             │
└──────────────────────┬──────────────────────────────────┘
                       │ WebSocket
                       ↓
┌─────────────────────────────────────────────────────────┐
│  Backend (FastAPI)                                      │
│  Port: 8000                                             │
│                                                          │
│  ┌────────────────────────────────────────────┐        │
│  │  VibeAgenticOrchestrator                   │        │
│  │  - Tool-based agentic loop                 │        │
│  │  - Multi-provider LLM support              │        │
│  │  - Real-time cost tracking                 │        │
│  └────────────────┬───────────────────────────┘        │
│                   │                                      │
│  ┌────────────────▼───────────────────────────┐        │
│  │  vibe_llm (Unified LLM Wrapper)            │        │
│  │                                             │        │
│  │  ┌──────────┐  ┌──────────┐  ┌─────────┐  │        │
│  │  │ OpenAI   │  │Anthropic │  │ Gemini  │  │        │
│  │  │ Handler  │  │ Handler  │  │ Handler │  │        │
│  │  └──────────┘  └──────────┘  └─────────┘  │        │
│  └─────────────────────────────────────────────┘        │
└──────────────────────┬──────────────────────────────────┘
                       │ Docker API
                       ↓
┌─────────────────────────────────────────────────────────┐
│  Sandbox Service (Docker-in-Docker)                     │
│  Port: 8194                                             │
│  - Isolated code execution                              │
│  - Node.js/React project management                     │
│  - Preview server hosting                               │
└─────────────────────────────────────────────────────────┘
```

## How It Works

### 1. User Request Flow

1. User sends a message via the frontend
2. Backend receives request via WebSocket
3. VibeAgenticOrchestrator processes the request

### 2. Agentic Loop

The orchestrator implements a **Think-Act-Observe-Repair** loop:

```
┌──────────────────────────────────────────────────────┐
│ 1. THINK                                             │
│    - LLM analyzes user request                       │
│    - Decides which tools to use                      │
│    - Plans implementation strategy                   │
└──────────────┬───────────────────────────────────────┘
               │
               ↓
┌──────────────────────────────────────────────────────┐
│ 2. ACT                                               │
│    - Execute tool calls:                             │
│      • create_file, update_file                      │
│      • read_file, list_files                         │
│      • execute_bash                                  │
│      • text_response                                 │
└──────────────┬───────────────────────────────────────┘
               │
               ↓
┌──────────────────────────────────────────────────────┐
│ 3. OBSERVE                                           │
│    - Collect tool execution results                  │
│    - Check for errors                                │
│    - Update context with results                     │
└──────────────┬───────────────────────────────────────┘
               │
               ↓
┌──────────────────────────────────────────────────────┐
│ 4. REPAIR (if needed)                                │
│    - If errors occurred, feed back to LLM            │
│    - LLM attempts to fix issues                      │
│    - Repeat until success or max iterations          │
└──────────────────────────────────────────────────────┘
```

### 3. Available Tools

The LLM can use these tools:

| Tool | Purpose | Example |
|------|---------|---------|
| `text_response` | Send messages to user | "I'll create a React app..." |
| `create_file` | Create new files | Create `src/App.tsx` |
| `update_file` | Modify existing files | Update component code |
| `read_file` | Read file contents | Check current implementation |
| `list_files` | Browse directory | See project structure |
| `delete_file` | Remove files | Clean up unused files |
| `execute_bash` | Run commands | `npm install`, `npm run build` |

### 4. Streaming Events

The backend streams events to the frontend:

```typescript
// Event types
{
  type: "status",
  data: "Initializing sandbox..."
}

{
  type: "tool_call",
  data: {
    tool: "create_file",
    params: { path: "src/App.tsx", content: "..." }
  }
}

{
  type: "tool_result",
  data: {
    tool: "create_file",
    output: "File created successfully",
    status: "success"
  }
}

{
  type: "cost_update",
  data: {
    input_tokens: 1500,
    output_tokens: 500,
    cost_usd: 0.0123,
    model: "gpt-4o-mini"
  }
}

{
  type: "preview_ready",
  data: { url: "https://..." }
}
```

## Model Selection

### Default: GPT-4o-mini (OpenAI)
- **Cost**: $0.15/1M input, $0.60/1M output tokens
- **Speed**: Very fast
- **Use for**: Most tasks, rapid prototyping

### Claude 3.5 Sonnet (Anthropic)
- **Cost**: $3/1M input, $15/1M output tokens
- **Speed**: Fast
- **Use for**: Complex reasoning, code generation

### Claude 3.5 Haiku (Anthropic)
- **Cost**: $0.80/1M input, $4/1M output tokens
- **Speed**: Very fast
- **Use for**: Simple tasks, cost-sensitive workloads

### Gemini 2.0 Flash (Google)
- **Cost**: Free tier available, then $0.075/1M input
- **Speed**: Fast
- **Use for**: Cost optimization, experimentation

## Configuration

### Switching Models

You can switch models per request via the frontend, or set a default in `.env`:

```bash
DEFAULT_MODEL=gpt-4o-mini
```

### Adjusting Max Iterations

Control how many agentic loop iterations are allowed:

```bash
DEFAULT_MAX_ITERATIONS=5
```

More iterations = more complex tasks, but higher costs.

### Temperature Settings

Control randomness (0.0 = deterministic, 1.0 = creative):

```bash
DEFAULT_TEMPERATURE=0.7
```

## Troubleshooting

### Module Not Found: llm_wrapper

**Problem**: `ModuleNotFoundError: No module named 'llm_wrapper'`

**Solution**: 
1. Ensure vibe_llm is mounted in docker-compose.yml
2. Rebuild containers: `docker-compose up --build`
3. Check PYTHONPATH includes `/vibe_llm`

### No API Key Errors

**Problem**: "Provider not available" or API key errors

**Solution**:
1. Check your `.env` file has the correct API keys
2. Restart docker-compose: `docker-compose down && docker-compose up`
3. Verify keys are valid and have credits

### Sandbox Connection Failed

**Problem**: Cannot connect to sandbox service

**Solution**:
1. Check sandbox is running: `docker-compose ps`
2. Check sandbox health: `curl http://localhost:8194/health`
3. Restart sandbox: `docker-compose restart sandbox`

### High Costs

**Problem**: Costs accumulating too quickly

**Solution**:
1. Switch to cheaper models (gpt-4o-mini, claude-haiku)
2. Reduce max_iterations (set to 3 instead of 5)
3. Lower temperature (0.3 instead of 0.7)
4. Monitor costs in real-time via WebSocket events

### Preview Server Not Starting

**Problem**: No preview URL after code generation

**Solution**:
1. Check if package.json has dev/start scripts
2. Ensure node_modules was installed (check logs)
3. Verify port is not already in use
4. Check sandbox logs: `docker-compose logs sandbox`

## Development

### Running Backend Locally (without Docker)

```bash
cd codegen-backend

# Set up environment
export PYTHONPATH=$(pwd):$(pwd)/../vibe_llm
export USE_VIBE_LLM=true
export OPENAI_API_KEY=your_key

# Install dependencies
uv sync

# Run
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Testing vibe_llm

```bash
cd vibe_llm

# Test the package
python quick_start.py

# Or run examples
python usage_example.py
```

### Viewing Logs

```bash
# All services
docker-compose logs -f

# Just backend
docker-compose logs -f backend

# Just sandbox
docker-compose logs -f sandbox

# View orchestrator logs
tail -f codegen-backend/data/logs/orchestrator.jsonl
```

## Cost Monitoring

The orchestrator tracks costs in real-time:

```json
{
  "conversation_id": "conv-123",
  "message_id": "msg-456",
  "model": "gpt-4o-mini",
  "input_tokens": 1500,
  "output_tokens": 500,
  "total_cost_usd": 0.000525,
  "total_cost_inr": 0.044
}
```

All costs are logged to `data/logs/orchestrator.jsonl`.

## Performance Tips

1. **Use gpt-4o-mini for most tasks** - It's fast and cheap
2. **Start with 3 iterations** - Most tasks complete in 1-3 iterations
3. **Keep context small** - Only include relevant files
4. **Use read_file on-demand** - Don't load everything upfront
5. **Monitor iteration counts** - If hitting max iterations, the task may be too complex

## Comparison: BAML vs Vibe LLM

| Feature | BAML | Vibe LLM |
|---------|------|----------|
| SDK Access | Indirect | Direct |
| Providers | Limited | All major (OpenAI, Anthropic, Gemini) |
| Tool Calling | BAML format | Native SDK format |
| Cost Tracking | Basic | Real-time USD + INR |
| Streaming | Limited | Full event streaming |
| Error Handling | Basic | Advanced with retry |
| Model Switching | Config-based | Per-request |
| Flexibility | Schema-locked | Fully dynamic |

## Next Steps

1. ✅ Start the services: `docker-compose up --build`
2. ✅ Open frontend: http://localhost:5173
3. ✅ Try a simple request: "Create a React counter app"
4. ✅ Monitor costs in the WebSocket events
5. ✅ Experiment with different models

## Support

- Check logs: `docker-compose logs -f backend`
- Review documentation: `codegen-backend/VIBE_ORCHESTRATOR_README.md`
- Inspect vibe_llm: `vibe_llm/README.md`

## License

Same as main project.

