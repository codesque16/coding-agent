import json
import os
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List, AsyncGenerator, AsyncContextManager
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
import asyncio
from contextlib import asynccontextmanager

class LogLevel(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    DEBUG = "DEBUG"

@dataclass
class LogEntry:
    level: LogLevel
    message: str
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)

@dataclass
class Span:
    """Represents a span for logging"""
    id: str
    name: str
    start_time: datetime
    end_time: Optional[datetime] = None
    duration: Optional[float] = None
    logs: List[LogEntry] = field(default_factory=list)
    children: List['Span'] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    error: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert span to dictionary format"""
        return {
            "id": self.id,
            "name": self.name,
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "duration": self.duration,
            "logs": [log.__dict__ for log in self.logs],
            "children": [child.to_dict() for child in self.children],
            "metadata": self.metadata,
            "error": self.error
        }

class ChatLogger:
    def __init__(self, base_dir: str):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(exist_ok=True)
        self.current_chat_id: Optional[str] = None
        self.current_turn: int = 0
        self.current_span: Optional[Span] = None
        self._span_stack: List[Span] = []

    def reset_chat(self) -> None:
        """Create a new chat session with a new chat ID"""
        # Generate a new UUID for chat ID
        new_chat_id = str(uuid.uuid4())
        # Initialize new chat with the generated ID
        self.init_chat(new_chat_id)

    def switch_chat(self, chat_id: str) -> None:
        """Switch to a different chat ID without deleting existing files"""
        if not chat_id:
            raise ValueError("Chat ID cannot be empty")
            
        # Simply switch to new chat ID without deleting old files
        # This preserves conversation history for traces viewing
        self.current_chat_id = chat_id
        
        # Reset turn counter for new chat
        self.current_turn = 0
        
        # Initialize the new chat if it doesn't exist
        self.init_chat(chat_id)
        return chat_id

    def init_chat(self, chat_id: str) -> None:
        """Initialize a new chat session"""
        self.current_chat_id = chat_id
        
        # Check if chat file already exists
        chat_file = self.base_dir / f"{chat_id}.json"
        if chat_file.exists():
            # Load existing chat state to get current turn number
            try:
                existing_state = self._read_json(chat_file)
                # Find the highest turn number in existing directories
                chat_dir = self.base_dir / chat_id
                if chat_dir.exists():
                    turn_dirs = [d for d in chat_dir.iterdir() if d.is_dir() and d.name.isdigit()]
                    if turn_dirs:
                        self.current_turn = max(int(d.name) for d in turn_dirs)
                    else:
                        self.current_turn = 0
                else:
                    self.current_turn = 0
            except Exception:
                self.current_turn = 0
            return
        
        # Initialize new chat
        self.current_turn = 0
            
        # Create chat directory
        chat_dir = self.base_dir / chat_id
        chat_dir.mkdir(exist_ok=True)
        
        # Create initial chat state file
        initial_state = {
            "chat_id": chat_id,
            "created_at": datetime.now().isoformat(),
            "turns": [],
            "current_state": {}
        }
        self._write_json(chat_file, initial_state)

    def _write_json(self, path: Path, data: Dict[str, Any]) -> None:
        """Write data to a JSON file"""
        with open(path, 'w') as f:
            json.dump(data, f, indent=2)

    def _read_json(self, path: Path) -> Dict[str, Any]:
        """Read data from a JSON file"""
        with open(path, 'r') as f:
            return json.load(f)

    def update_chat_state(self, state: Dict[str, Any]) -> None:
        """Update the current chat state"""
        if not self.current_chat_id:
            raise RuntimeError("Chat not initialized")
        
        chat_file = self.base_dir / f"{self.current_chat_id}.json"
        current_data = self._read_json(chat_file)
        current_data["current_state"] = state
        self._write_json(chat_file, current_data)

    @asynccontextmanager
    async def conversation_turn(self, user_context: Optional[Dict[str, Any]] = None) -> AsyncGenerator[None, None]:
        """Start a new conversation turn as an async context manager"""
        print(f"🚀 ChatLogger: Starting conversation_turn context for chat {self.current_chat_id}")
        self.start_turn(user_context)
        try:
            yield
        except Exception as e:
            print(f"❌ ChatLogger: Exception in conversation_turn context: {e}")
            raise
        finally:
            print(f"🏁 ChatLogger: Ending conversation_turn context for chat {self.current_chat_id}")
            self.end_turn()

    def start_turn(self, user_context: Optional[Dict[str, Any]] = None) -> None:
        """Start a new conversation turn"""
        if not self.current_chat_id:
            raise RuntimeError("Chat not initialized")
        
        self.current_turn += 1
        turn_dir = self.base_dir / self.current_chat_id / str(self.current_turn)
        turn_dir.mkdir(exist_ok=True)
        
        print(f"🔄 ChatLogger: Starting turn {self.current_turn} for chat {self.current_chat_id}")
        print(f"📁 ChatLogger: Created turn directory: {turn_dir}")
        
        # Create turn name with user context if available
        turn_name = f"Turn {self.current_turn}"
        if user_context and user_context.get("phone_number"):
            phone_number = user_context["phone_number"]
            # Use last 4 digits for privacy
            user_id = phone_number[-4:] if len(phone_number) >= 4 else phone_number
            turn_name = f"Turn {self.current_turn} (User: {user_id})"
        
        # Create turn span
        self.current_span = Span(
            id=str(uuid.uuid4()),
            name=turn_name,
            start_time=datetime.now(),
            metadata=user_context or {}
        )
        self._span_stack = [self.current_span]

    def end_turn(self) -> None:
        """End the current conversation turn"""
        if not self.current_span:
            print(f"⚠️ ChatLogger: end_turn() called but no current span exists")
            return

        self.current_span.end_time = datetime.now()
        start = self.current_span.start_time
        end = self.current_span.end_time
        self.current_span.duration = (end - start).total_seconds()

        # Save turn logs
        turn_dir = self.base_dir / self.current_chat_id / str(self.current_turn)
        logs_file = turn_dir / "logs.json"
        self._write_json(logs_file, self.current_span.to_dict())
        
        print(f"✅ ChatLogger: Completed turn {self.current_turn} for chat {self.current_chat_id}")
        print(f"💾 ChatLogger: Saved logs to: {logs_file}")
        print(f"⏱️ ChatLogger: Turn duration: {self.current_span.duration:.2f}s")

        # Update chat state with turn info
        chat_file = self.base_dir / f"{self.current_chat_id}.json"
        current_data = self._read_json(chat_file)
        current_data["turns"].append({
            "turn_number": self.current_turn,
            "start_time": self.current_span.start_time.isoformat(),
            "end_time": self.current_span.end_time.isoformat() if self.current_span.end_time else None,
            "duration": self.current_span.duration
        })
        self._write_json(chat_file, current_data)

        self.current_span = None
        self._span_stack = []

    @asynccontextmanager
    async def span(self, name: str, metadata: Optional[Dict[str, Any]] = None) -> AsyncGenerator[Span, None]:
        """Create a new span for logging"""
        span = Span(
            id=str(uuid.uuid4()),
            name=name,
            start_time=datetime.now(),
            metadata=metadata or {}
        )
        self._span_stack.append(span)
        try:
            yield span
        except Exception as e:
            span.error = {"error": str(e), "traceback": str(e.__traceback__)}
            raise
        finally:
            span.end_time = datetime.now()
            start = span.start_time
            end = span.end_time
            span.duration = (end - start).total_seconds()
            finished_span = self._span_stack.pop()
            # If there is a parent span, add this as a child
            if self._span_stack:
                self._span_stack[-1].children.append(finished_span)

    def log(self, level: LogLevel, message: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        """Add a log entry to the current span"""
        if not self._span_stack:
            return
        
        log_entry = LogEntry(
            level=level,
            message=message,
            metadata=metadata or {}
        )
        self._span_stack[-1].logs.append(log_entry)

    async def log_llm_call(self, 
                    model_name: str,
                    system_prompt: Optional[str],
                    messages: List[Dict[str, str]],
                    temperature: float,
                    top_p: float,
                    response: Any,
                    cost: float,
                    metadata: Optional[Dict[str, Any]] = None) -> None:
        """Log an LLM call with detailed information"""
        llm_metadata = {
            "model_name": model_name,
            "system_prompt": system_prompt,
            "messages": messages,
            "temperature": temperature,
            "top_p": top_p,
            "response": response,
            "cost": cost,
            **(metadata or {})
        }
        self.log(LogLevel.INFO, "LLM Call", llm_metadata)

    def save_pre_state(self, state: Dict[str, Any]) -> None:
        """Save the state before processing a turn"""
        if not self.current_chat_id or not self.current_turn:
            raise RuntimeError("Chat turn not started")
        
        turn_dir = self.base_dir / self.current_chat_id / str(self.current_turn)
        self._write_json(turn_dir / "prestate.json", state)