FROM python:3.12-slim

WORKDIR /app

# Install uv
RUN pip install uv

# Copy vibe_llm first (needed for imports)
COPY vibe_llm /vibe_llm

# Copy project files
COPY codegen-backend/pyproject.toml .
COPY codegen-backend/uv.lock .

# Install dependencies
RUN uv sync

# Copy the rest of the backend code
COPY codegen-backend .

# Set PYTHONPATH to include vibe_llm
ENV PYTHONPATH=/app:/vibe_llm

CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
