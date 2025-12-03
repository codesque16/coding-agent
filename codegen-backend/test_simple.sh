#!/bin/bash
# Simple test script for the orchestrator

cd "$(dirname "$0")"

echo "🚀 Testing Vibe Orchestrator"
echo ""

# Check for .env file
if [ -f "../.env" ]; then
    echo "Loading environment from .env..."
    export $(cat ../.env | grep -v '^#' | xargs)
fi

# Set Python path
export PYTHONPATH="$(pwd):$(pwd)/../vibe_llm:$PYTHONPATH"

# Set sandbox API URL to use the docker-compose service
export SANDBOX_API_URL="http://localhost:8194"
export SANDBOX_BACKEND="auto"

echo "Using sandbox service at: $SANDBOX_API_URL"
echo ""

# Check for API keys
if [ -z "$OPENAI_API_KEY" ] && [ -z "$ANTHROPIC_API_KEY" ] && [ -z "$GOOGLE_API_KEY" ]; then
    echo "⚠️  Warning: No API keys found!"
    echo "Please set one of: OPENAI_API_KEY, ANTHROPIC_API_KEY, GOOGLE_API_KEY"
    echo ""
fi

# Run the test with uv
uv run python test_orchestrator_cli.py

