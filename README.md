# AI Code Generation App

A full-stack AI code generation platform similar to Lovable/Bolt.

## Architecture

- **Frontend**: React, Vite, TypeScript, Tailwind CSS, Monaco Editor.
- **Backend**: Python, FastAPI, WebSocket, Anthropic Claude 3.5 Sonnet.
- **Sandbox**: Docker-based isolation for running generated code.

## Prerequisites

- Docker & Docker Compose
- Anthropic API Key

## Getting Started

1. Set your Anthropic API Key:
   ```bash
   export ANTHROPIC_API_KEY=sk-...
   ```

2. Start the services:
   ```bash
   docker-compose up --build
   ```

3. Open the app:
   - Frontend: http://localhost:3000
   - Backend API: http://localhost:8000
   - Sandbox Service: http://localhost:8194

## Development

- **Frontend**: `cd codegen-frontend && npm install && npm run dev`
- **Backend**: `cd codegen-backend && uv sync && uv run uvicorn app.main:app --reload`
- **Sandbox**: `cd sandbox-service && docker-compose up`
