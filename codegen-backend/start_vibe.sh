#!/bin/bash
# Start the backend with vibe_llm orchestrator

echo "🚀 Starting backend with vibe_llm orchestrator..."

# Ensure required environment variables are set
if [ -z "$ANTHROPIC_API_KEY" ] && [ -z "$OPENAI_API_KEY" ] && [ -z "$GOOGLE_API_KEY" ]; then
    echo "⚠️  Warning: No API keys found. Please set at least one of:"
    echo "   - ANTHROPIC_API_KEY"
    echo "   - OPENAI_API_KEY"
    echo "   - GOOGLE_API_KEY"
    echo ""
fi

# Set USE_VIBE_LLM to true
export USE_VIBE_LLM=true

# Create data directories if they don't exist
mkdir -p data/logs
mkdir -p data/conversations

# Start the server
echo "Starting FastAPI server..."
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

