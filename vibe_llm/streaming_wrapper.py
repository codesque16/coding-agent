#!/usr/bin/env python3
"""
Enhanced streaming wrapper for enterprise chat interface.
Provides streaming support with comprehensive logging and cost tracking.
"""

import asyncio
import json
import uuid
from datetime import datetime
from typing import AsyncGenerator, Dict, List, Optional, Any, Union
from dataclasses import dataclass, asdict
from enum import Enum
import traceback

from llm_wrapper import UnifiedLLM, Role, Message, GenerateResponse
from enhanced_llm_wrapper import EnhancedUnifiedLLM
from error_handling import LLMException
from logger import get_bridge_logger

logger = get_bridge_logger()

class StreamEventType(Enum):
    """Types of streaming events."""
    CONTENT_DELTA = "content_delta"
    TOOL_CALL_START = "tool_call_start"
    TOOL_CALL_DELTA = "tool_call_delta"
    TOOL_CALL_END = "tool_call_end"
    TOOL_RESULT = "tool_result"
    MESSAGE_START = "message_start"
    MESSAGE_END = "message_end"
    ERROR = "error"
    COST_UPDATE = "cost_update"

@dataclass
class StreamEvent:
    """A single streaming event."""
    event_type: StreamEventType
    data: Dict[str, Any]
    timestamp: datetime
    conversation_id: str
    message_id: str

@dataclass
class ConversationLog:
    """Comprehensive logging for a conversation."""
    conversation_id: str
    message_id: str
    timestamp: datetime
    model: str
    provider: str
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    reasoning_tokens: Optional[int] = None
    input_cost_usd: Optional[float] = None
    output_cost_usd: Optional[float] = None
    total_cost_usd: Optional[float] = None
    total_cost_inr: Optional[float] = None
    request_payload: Optional[Dict] = None
    response_payload: Optional[Dict] = None
    error: Optional[str] = None
    duration_ms: Optional[int] = None
    tool_calls: Optional[List[Dict]] = None
    tool_results: Optional[List[Dict]] = None

class StreamingLLMWrapper:
    """Enhanced LLM wrapper with streaming and comprehensive logging."""
    
    def __init__(self, log_file_path: str = "data/logs/llm_calls.jsonl"):
        self.llm = EnhancedUnifiedLLM()
        self.log_file_path = log_file_path
        self._ensure_log_directory()
    
    def _ensure_log_directory(self):
        """Ensure log directory exists."""
        import os
        os.makedirs(os.path.dirname(self.log_file_path), exist_ok=True)
    
    def _log_conversation(self, log_entry: ConversationLog):
        """Log conversation data to file."""
        try:
            with open(self.log_file_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(asdict(log_entry), default=str) + "\n")
        except Exception as e:
            logger.error(f"Failed to log conversation: {e}")
    
    async def stream_generate(
        self,
        messages: List[Message],
        model: str,
        conversation_id: str,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        tools: Optional[List] = None,
        tool_functions: Optional[Dict] = None
    ) -> AsyncGenerator[StreamEvent, None]:
        """Generate streaming response with comprehensive logging."""
        
        message_id = str(uuid.uuid4())
        start_time = datetime.now()
        
        # Initialize logging entry
        log_entry = ConversationLog(
            conversation_id=conversation_id,
            message_id=message_id,
            timestamp=start_time,
            model=model,
            provider=self._get_provider_from_model(model),
            request_payload={
                "messages": [{"role": msg.role.value, "content": msg.content} for msg in messages],
                "model": model,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "tools": tools is not None
            }
        )
        
        try:
            # Emit message start event
            yield StreamEvent(
                event_type=StreamEventType.MESSAGE_START,
                data={"message_id": message_id, "model": model},
                timestamp=datetime.now(),
                conversation_id=conversation_id,
                message_id=message_id
            )
            
            # Handle streaming based on whether tools are present
            if tools and tool_functions:
                async for event in self._stream_with_tools(
                    messages, model, conversation_id, message_id, 
                    temperature, max_tokens, tools, tool_functions, log_entry
                ):
                    yield event
            else:
                async for event in self._stream_without_tools(
                    messages, model, conversation_id, message_id,
                    temperature, max_tokens, log_entry
                ):
                    yield event
                    
        except Exception as e:
            error_msg = f"Streaming error: {str(e)}"
            log_entry.error = error_msg
            logger.error(f"Streaming failed: {e}\n{traceback.format_exc()}")
            
            yield StreamEvent(
                event_type=StreamEventType.ERROR,
                data={"error": error_msg, "traceback": traceback.format_exc()},
                timestamp=datetime.now(),
                conversation_id=conversation_id,
                message_id=message_id
            )
        
        finally:
            # Calculate duration and finalize log
            end_time = datetime.now()
            log_entry.duration_ms = int((end_time - start_time).total_seconds() * 1000)
            self._log_conversation(log_entry)
            
            # Emit message end event
            yield StreamEvent(
                event_type=StreamEventType.MESSAGE_END,
                data={"message_id": message_id, "duration_ms": log_entry.duration_ms},
                timestamp=end_time,
                conversation_id=conversation_id,
                message_id=message_id
            )
    
    async def _stream_without_tools(
        self,
        messages: List[Message],
        model: str,
        conversation_id: str,
        message_id: str,
        temperature: float,
        max_tokens: int,
        log_entry: ConversationLog
    ) -> AsyncGenerator[StreamEvent, None]:
        """Stream response without tools."""
        
        try:
            # For now, we'll simulate streaming by chunking the response
            # In a real implementation, you'd modify the underlying LLM clients to support streaming
            response = await self.llm.generate(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens
            )
            
            # Update log entry with response data
            log_entry.input_tokens = response.usage.input_tokens
            log_entry.output_tokens = response.usage.output_tokens
            log_entry.reasoning_tokens = getattr(response.usage, 'reasoning_tokens', None)
            log_entry.input_cost_usd = response.cost.input_cost_usd
            log_entry.output_cost_usd = response.cost.output_cost_usd
            log_entry.total_cost_usd = response.cost.total_cost_usd
            log_entry.total_cost_inr = response.cost.total_cost_inr
            log_entry.response_payload = {"content": response.content}
            
            # Emit cost update
            yield StreamEvent(
                event_type=StreamEventType.COST_UPDATE,
                data={
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                    "reasoning_tokens": getattr(response.usage, 'reasoning_tokens', None),
                    "total_cost_usd": response.cost.total_cost_usd,
                    "total_cost_inr": response.cost.total_cost_inr
                },
                timestamp=datetime.now(),
                conversation_id=conversation_id,
                message_id=message_id
            )
            
            # Simulate streaming by chunking the response
            content = response.content
            chunk_size = 10  # Characters per chunk
            
            for i in range(0, len(content), chunk_size):
                chunk = content[i:i + chunk_size]
                yield StreamEvent(
                    event_type=StreamEventType.CONTENT_DELTA,
                    data={"delta": chunk},
                    timestamp=datetime.now(),
                    conversation_id=conversation_id,
                    message_id=message_id
                )
                
                # Small delay to simulate real streaming
                await asyncio.sleep(0.02)
                
        except Exception as e:
            log_entry.error = str(e)
            raise
    
    async def _stream_with_tools(
        self,
        messages: List[Message],
        model: str,
        conversation_id: str,
        message_id: str,
        temperature: float,
        max_tokens: int,
        tools: List,
        tool_functions: Dict,
        log_entry: ConversationLog
    ) -> AsyncGenerator[StreamEvent, None]:
        """Stream response with tool calls."""
        
        try:
            # Handle tool workflow with streaming
            response = await self.llm.handle_tool_workflow(
                messages=messages,
                model=model,
                tools=tools,
                tool_functions=tool_functions,
                temperature=temperature,
                max_tokens=max_tokens
            )
            
            # Update log entry
            log_entry.input_tokens = response.usage.input_tokens
            log_entry.output_tokens = response.usage.output_tokens
            log_entry.reasoning_tokens = getattr(response.usage, 'reasoning_tokens', None)
            log_entry.input_cost_usd = response.cost.input_cost_usd
            log_entry.output_cost_usd = response.cost.output_cost_usd
            log_entry.total_cost_usd = response.cost.total_cost_usd
            log_entry.total_cost_inr = response.cost.total_cost_inr
            
            # Extract tool calls and results for logging
            tool_calls = []
            tool_results = []
            
            # Simulate tool call streaming
            if hasattr(response, 'tool_calls') and response.tool_calls:
                for tool_call in response.tool_calls:
                    tool_calls.append({
                        "name": tool_call.get("name"),
                        "arguments": tool_call.get("arguments"),
                        "id": tool_call.get("id")
                    })
                    
                    # Emit tool call start
                    yield StreamEvent(
                        event_type=StreamEventType.TOOL_CALL_START,
                        data={
                            "tool_name": tool_call.get("name"),
                            "tool_id": tool_call.get("id"),
                            "arguments": tool_call.get("arguments")
                        },
                        timestamp=datetime.now(),
                        conversation_id=conversation_id,
                        message_id=message_id
                    )
                    
                    # Simulate tool execution time
                    await asyncio.sleep(0.5)
                    
                    # Emit tool call end with result
                    tool_result = f"Tool {tool_call.get('name')} executed successfully"
                    tool_results.append({"tool_id": tool_call.get("id"), "result": tool_result})
                    
                    yield StreamEvent(
                        event_type=StreamEventType.TOOL_RESULT,
                        data={
                            "tool_id": tool_call.get("id"),
                            "result": tool_result
                        },
                        timestamp=datetime.now(),
                        conversation_id=conversation_id,
                        message_id=message_id
                    )
            
            log_entry.tool_calls = tool_calls
            log_entry.tool_results = tool_results
            log_entry.response_payload = {"content": response.content, "tool_calls": tool_calls}
            
            # Emit cost update
            yield StreamEvent(
                event_type=StreamEventType.COST_UPDATE,
                data={
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                    "reasoning_tokens": getattr(response.usage, 'reasoning_tokens', None),
                    "total_cost_usd": response.cost.total_cost_usd,
                    "total_cost_inr": response.cost.total_cost_inr
                },
                timestamp=datetime.now(),
                conversation_id=conversation_id,
                message_id=message_id
            )
            
            # Stream the final content
            content = response.content
            chunk_size = 10
            
            for i in range(0, len(content), chunk_size):
                chunk = content[i:i + chunk_size]
                yield StreamEvent(
                    event_type=StreamEventType.CONTENT_DELTA,
                    data={"delta": chunk},
                    timestamp=datetime.now(),
                    conversation_id=conversation_id,
                    message_id=message_id
                )
                await asyncio.sleep(0.02)
                
        except Exception as e:
            log_entry.error = str(e)
            raise
    
    def _get_provider_from_model(self, model: str) -> str:
        """Get provider name from model string."""
        if "claude" in model.lower():
            return "anthropic"
        elif "gpt" in model.lower() or "o1" in model.lower() or "o3" in model.lower():
            return "openai"
        elif "gemini" in model.lower():
            return "google"
        else:
            return "unknown"
    
    async def get_conversation_logs(self, conversation_id: str) -> List[ConversationLog]:
        """Get all logs for a specific conversation."""
        logs = []
        try:
            with open(self.log_file_path, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        log_data = json.loads(line.strip())
                        if log_data.get("conversation_id") == conversation_id:
                            logs.append(ConversationLog(**log_data))
                    except json.JSONDecodeError:
                        continue
        except FileNotFoundError:
            pass
        return logs
    
    async def get_cost_analytics(self, date_from: Optional[datetime] = None) -> Dict[str, Any]:
        """Get cost analytics for all conversations."""
        total_cost_usd = 0.0
        total_cost_inr = 0.0
        total_tokens = 0
        model_usage = {}
        provider_usage = {}
        
        try:
            with open(self.log_file_path, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        log_data = json.loads(line.strip())
                        
                        # Filter by date if provided
                        if date_from:
                            log_date = datetime.fromisoformat(log_data.get("timestamp", ""))
                            if log_date < date_from:
                                continue
                        
                        # Aggregate costs
                        cost_usd = log_data.get("total_cost_usd", 0) or 0
                        cost_inr = log_data.get("total_cost_inr", 0) or 0
                        tokens = (log_data.get("input_tokens", 0) or 0) + (log_data.get("output_tokens", 0) or 0)
                        
                        total_cost_usd += cost_usd
                        total_cost_inr += cost_inr
                        total_tokens += tokens
                        
                        # Model usage
                        model = log_data.get("model", "unknown")
                        if model not in model_usage:
                            model_usage[model] = {"count": 0, "cost_usd": 0, "tokens": 0}
                        model_usage[model]["count"] += 1
                        model_usage[model]["cost_usd"] += cost_usd
                        model_usage[model]["tokens"] += tokens
                        
                        # Provider usage
                        provider = log_data.get("provider", "unknown")
                        if provider not in provider_usage:
                            provider_usage[provider] = {"count": 0, "cost_usd": 0, "tokens": 0}
                        provider_usage[provider]["count"] += 1
                        provider_usage[provider]["cost_usd"] += cost_usd
                        provider_usage[provider]["tokens"] += tokens
                        
                    except (json.JSONDecodeError, ValueError):
                        continue
        except FileNotFoundError:
            pass
        
        return {
            "total_cost_usd": total_cost_usd,
            "total_cost_inr": total_cost_inr,
            "total_tokens": total_tokens,
            "model_usage": model_usage,
            "provider_usage": provider_usage
        }