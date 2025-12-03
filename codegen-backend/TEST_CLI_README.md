# CLI Test for Vibe Orchestrator

**Multi-Turn Conversational Interface** - Keep chatting until you type `exit`!

## Prerequisites

1. **Start the sandbox service** (required):
```bash
cd /Users/apple/Projects/lovable_for_x
docker-compose up -d sandbox
```

2. **Set API keys** (at least one required):
```bash
export OPENAI_API_KEY=sk-xxx
# or
export ANTHROPIC_API_KEY=sk-ant-xxx
# or
export GOOGLE_API_KEY=xxx
```

Or create a `.env` file in the project root.

## Running the Test

```bash
cd codegen-backend
./test_simple.sh
```

## What It Does

The test CLI will:
1. ✅ Check if sandbox service is accessible
2. 🚀 Initialize the orchestrator
3. 🔄 **Keep a continuous conversation** - multi-turn chat!
4. 🤖 Let you choose a model
5. 📊 Stream all events in real-time
6. 💾 **Save conversation history** to `data/conversations/last_conversation.json`
7. 🔁 **Resume previous conversations** if you want
8. 📝 Show turn-by-turn and session summaries

## New Features

### 🔄 Multi-Turn Conversations

The CLI now supports continuous conversations:
- Type your messages and get responses
- Full context is maintained across turns
- Type `exit`, `quit`, `bye`, or `q` to end the session

### 💾 Conversation Persistence

- Automatically saves to `data/conversations/last_conversation.json`
- Resume your last conversation when you restart
- Full conversation history available for context

### 📊 Cost Tracking

- Per-turn cost tracking
- Session total cost
- Token usage per iteration

## Example Multi-Turn Session

```bash
🚀 VIBE ORCHESTRATOR CLI TEST
============================================================

Sandbox service: http://localhost:8194
✅ Sandbox service is running
Initializing orchestrator...
✅ Orchestrator initialized

Continue from previous conversation? (y/n, default: n): n

Available models:
1. gpt-4o-mini (default, fast, cheap)
Select model (1-5, default: 1): 1
🤖 Using model: gpt-4o-mini

💬 You: Hi

============================================================
🔄 GENERATING RESPONSE
============================================================

💰 Cost Update (Iteration 1):
   Tokens: 1789 → 10
   Cost: $0.000274 USD
   This turn: $0.000274 USD
   Session total: $0.000274 USD

💬 Hello! How can I assist you today?

✅ Response complete!
------------------------------------------------------------
📊 Turn Summary:
   Cost: $0.000274 USD
   Iterations: 1
------------------------------------------------------------

💬 You: Create a simple counter app

============================================================
🔄 GENERATING RESPONSE
============================================================

🔧 Tool Call: text_response
   💬 Message: I'll create a React counter app for you...
   ✅ text_response succeeded

🔧 Tool Call: create_file
   📄 File: package.json
   ✅ create_file succeeded

💰 Cost Update (Iteration 1):
   Tokens: 1820 → 850
   Cost: $0.000400 USD
   This turn: $0.000400 USD
   Session total: $0.000674 USD

🌐 Preview Ready: https://sandbox-abc123.preview.com

✅ Response complete!
------------------------------------------------------------
📊 Turn Summary:
   Cost: $0.000400 USD
   Iterations: 2
   Tools: text_response, create_file, execute_bash
------------------------------------------------------------

💬 You: Add a reset button

============================================================
🔄 GENERATING RESPONSE
============================================================

🔧 Tool Call: update_file
   📄 File: src/App.tsx
   ✅ update_file succeeded

💰 Cost Update (Iteration 1):
   Tokens: 2456 → 320
   Cost: $0.000416 USD
   This turn: $0.000416 USD
   Session total: $0.001090 USD

✅ Response complete!
------------------------------------------------------------
📊 Turn Summary:
   Cost: $0.000416 USD
   Iterations: 1
   Tools: update_file
------------------------------------------------------------

💬 You: exit

👋 Goodbye!

============================================================
📊 SESSION SUMMARY
============================================================
Model: gpt-4o-mini
Total messages: 6
Total cost: $0.001090 USD
Preview URL: https://sandbox-abc123.preview.com

✅ Done!
```

## Troubleshooting

### "Cannot connect to sandbox service"

Make sure the sandbox service is running:

```bash
# Check if it's running
docker-compose ps sandbox

# If not, start it
docker-compose up -d sandbox

# Check logs
docker-compose logs -f sandbox

# Test health endpoint
curl http://localhost:8194/health
```

### "No API keys found"

Set at least one API key:

```bash
export OPENAI_API_KEY=sk-xxx
```

Or create a `.env` file in the project root.

### ModuleNotFoundError

Make sure you're using `uv run`:

```bash
cd codegen-backend
uv run python test_orchestrator_cli.py
```

## Interrupting

Press `Ctrl+C` at any time to stop the test.

## Logs

Check the logs at:
- `data/logs/test_orchestrator.jsonl` - Complete LLM interaction logs
- `data/logs/orchestrator.jsonl` - Orchestrator events

## Testing Different Scenarios

### Conversational Flow
```
You: Hi
Bot: Hello! How can I assist you today?
You: Create a counter app
Bot: [Creates the app with tools]
You: Add dark mode
Bot: [Updates the app]
You: Make it responsive
Bot: [Further updates]
You: exit
```

### Resume Previous Conversation
```bash
Continue from previous conversation? (y/n): y
✅ Loaded 6 previous messages

💬 You: Add a footer
Bot: [Continues from where you left off]
```

### Commands
- Type your message normally to continue conversation
- Type `exit`, `quit`, `bye`, or `q` to end the session
- Press Ctrl+C to interrupt mid-generation

### Cost Comparison
Track costs across multiple turns:
- Each turn shows its own cost
- Session total accumulates
- Compare different models for same task

## Conversation Files

All conversations are saved to:
- `data/conversations/last_conversation.json` - Latest conversation
- Resume by selecting "y" when prompted

Format:
```json
[
  {
    "role": "user",
    "content": "Hi"
  },
  {
    "role": "assistant",
    "content": "Hello! How can I assist you today?"
  },
  {
    "role": "user",
    "content": "Create a counter app"
  },
  {
    "role": "assistant",
    "content": "I'll create a React counter app for you..."
  }
]
```

## Tips for Best Experience

1. **Start Simple**: Begin with "Hi" to test the conversational flow
2. **Build Iteratively**: Make small changes in each turn
3. **Check Costs**: Watch the session total to stay within budget
4. **Save Progress**: The conversation auto-saves after each turn
5. **Resume Anytime**: Come back later and continue where you left off

## Next Steps

Once the CLI test works, the WebSocket endpoint at `http://localhost:8000/ws/generate` will work the same way - multi-turn conversations with full context!

