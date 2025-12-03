import anthropic
from typing import List, Dict, Any, Optional, Union
from llm_wrapper import (
    LLMProvider, Message, MessageContent, MessageType, Role, Tool, ToolUse, ToolResult,
    GenerateResponse, Usage, Cost
)
import json
import base64
from contextlib import asynccontextmanager


@asynccontextmanager
async def safe_chat_logger_context(chat_logger, method_name, *args, **kwargs):
    """Safe context manager for chat logger operations"""
    if chat_logger and hasattr(chat_logger, method_name):
        async with getattr(chat_logger, method_name)(*args, **kwargs):
            yield
    else:
        yield


class AnthropicHandler(LLMProvider):
    def __init__(self, logger=None):
        self.client = anthropic.AsyncAnthropic()
        #self.client = anthropic.Anthropic()
        self.logger = logger
        
        # Anthropic model pricing (USD per million tokens)
        self.pricing = {
            "claude-opus-4-20250514": {"input": 15.0, "output": 75.0},
            "claude-sonnet-4-20250514": {"input": 3.0, "output": 15.0},
            "claude-3-7-sonnet-20250219": {"input": 3.0, "output": 15.0},
            "claude-3-7-sonnet-latest": {"input": 3.0, "output": 15.0},
            "claude-3-5-sonnet-20241022": {"input": 3.0, "output": 15.0},
            "claude-3-5-sonnet-latest": {"input": 3.0, "output": 15.0},
            "claude-3-5-sonnet-20240620": {"input": 3.0, "output": 15.0},
            "claude-3-5-haiku-20241022": {"input": 0.8, "output": 4.0},
            "claude-3-5-haiku-latest": {"input": 0.8, "output": 4.0},
            "claude-3-opus-20240229": {"input": 15.0, "output": 75.0},
            "claude-3-opus-latest": {"input": 15.0, "output": 75.0},
            "claude-3-sonnet-20240229": {"input": 3.0, "output": 15.0},
            "claude-3-haiku-20240307": {"input": 0.25, "output": 1.25}
        }
        
        # USD to INR conversion rate (approximate)
        self.usd_to_inr = 83.0

    async def generate(
        self,
        messages: List[Message],
        model: str,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        tools: Optional[List[Tool]] = None,
        tool_choice: Optional[str] = None,
        response_format: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> GenerateResponse:
        """Generate response using Anthropic API"""
        
        if self.logger:
            self.logger.log("INFO", f"Generating with Anthropic model: {model}")
        
        # Convert messages to Anthropic format
        anthropic_messages, system_prompt = self._convert_messages_to_provider_format(messages)
        
        # Prepare request parameters
        request_params = {
            "model": model,
            "messages": anthropic_messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            **kwargs
        }
        
        # Add system prompt if present
        if system_prompt:
            request_params["system"] = system_prompt
        
        # Handle tools
        if tools:
            anthropic_tools = self._convert_tools_to_anthropic_format(tools)
            request_params["tools"] = anthropic_tools
            
            if tool_choice:
                request_params["tool_choice"] = self._convert_tool_choice(tool_choice)
        
        # Handle structured output (for Anthropic, this would be implemented via tools)
        if response_format:
            if self.logger:
                self.logger.log("INFO", "Converting structured output to tool format for Anthropic")
            # For Anthropic, we implement structured output as a tool
            structured_tool = self._create_structured_output_tool(response_format)
            if "tools" not in request_params:
                request_params["tools"] = []
            request_params["tools"].append(structured_tool)
            request_params["tool_choice"] = {"type": "tool", "name": "structured_response"}
        
        try:
            # Create LLM request span
            async with safe_chat_logger_context(self.logger, "span", "Anthropic LLM Request", {
                "request_params": request_params
            }):
                # Before making the API call (insert this before the actual API request)
                if hasattr(self, 'logger') and self.logger:
                    self.logger.log("INFO", f"Anthropic API request: {request_params}")
                # Make API call
                response = await self.client.messages.create(**request_params)
                
                # After receiving the response (insert this after the API response is received)
                if hasattr(self, 'logger') and self.logger:
                    self.logger.log("INFO", f"Anthropic API response: {response}")
                
            common_format_response = self._convert_response_to_common_format(response, model, messages)
            async with safe_chat_logger_context(self.logger, "span", "Anthropic LLM Response", {
                "model": model,
                "inr_cost": common_format_response.cost.total_cost_inr,
                "id": response.id,
                "type": response.type,
                "role": response.role,
                "content": [
                    {
                        "type": block.type,
                        "text": block.text if hasattr(block, 'text') else None,
                        "name": getattr(block, 'name', None),
                        "input": getattr(block, 'input', None),
                        "id": getattr(block, 'id', None)
                    } for block in response.content
                ],
                "stop_reason": response.stop_reason,
                "stop_sequence": response.stop_sequence,
                "usage": {
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens
                }
            }):
                pass
                
            if self.logger:
                self.logger.log("INFO", f"Anthropic API call successful. Usage: {response.usage}")
            
            
            return common_format_response
        
        except Exception as e:
            if self.logger:
                self.logger.log("ERROR", f"Anthropic API call failed: {str(e)}")
            raise

    def _convert_messages_to_provider_format(self, messages: List[Message]) -> tuple[List[Dict], Optional[str]]:
        """Convert common format messages to Anthropic format"""
        anthropic_messages = []
        system_prompt = None
        
        for message in messages:
            if message.role == Role.SYSTEM:
                # Extract system prompt
                system_parts = []
                for content in message.content:
                    if content.type == MessageType.TEXT:
                        system_parts.append(content.data)
                system_prompt = "\n".join(system_parts)
                continue
            
            # Convert message content
            anthropic_content = []
            
            for content in message.content:
                if content.type == MessageType.TEXT:
                    anthropic_content.append({
                        "type": "text",
                        "text": content.data
                    })
                elif content.type == MessageType.IMAGE:
                    # Handle image content
                    image_data = content.data
                    if image_data.startswith("data:"):
                        # Extract base64 data
                        media_type, data = image_data.split(",", 1)
                        media_type = media_type.split(":")[1].split(";")[0]
                    else:
                        data = image_data
                        media_type = content.metadata.get("mime_type", "image/jpeg")
                    
                    anthropic_content.append({
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": data
                        }
                    })
                elif content.type == MessageType.TOOL_USE:
                    tool_use = content.data
                    anthropic_content.append({
                        "type": "tool_use",
                        "id": tool_use.id,
                        "name": tool_use.name,
                        "input": tool_use.input
                    })
                elif content.type == MessageType.TOOL_RESULT:
                    tool_result = content.data
                    anthropic_content.append({
                        "type": "tool_result",
                        "tool_use_id": tool_result.tool_use_id,
                        "content": str(tool_result.content),
                        "is_error": tool_result.is_error
                    })
            
            # Map roles
            role_mapping = {
                Role.USER: "user",
                Role.ASSISTANT: "assistant",
                Role.TOOL: "user"  # Tool results go in user messages in Anthropic
            }
            
            if message.role in role_mapping:
                anthropic_messages.append({
                    "role": role_mapping[message.role],
                    "content": anthropic_content
                })
        
        return anthropic_messages, system_prompt

    def _convert_tools_to_anthropic_format(self, tools: List[Tool]) -> List[Dict]:
        """Convert common tool format to Anthropic format"""
        anthropic_tools = []
        
        for tool in tools:
            anthropic_tool = {
                "name": tool.function.name,
                "description": tool.function.description,
                "input_schema": tool.function.parameters
            }
            anthropic_tools.append(anthropic_tool)
        
        return anthropic_tools

    def _convert_tool_choice(self, tool_choice: str) -> Dict:
        """Convert tool choice to Anthropic format"""
        if tool_choice == "auto":
            return {"type": "auto"}
        elif tool_choice == "required" or tool_choice == "any":
            return {"type": "any"}
        elif tool_choice == "none":
            return {"type": "none"}
        else:
            # Specific tool
            return {"type": "tool", "name": tool_choice}

    def _create_structured_output_tool(self, response_format: Dict[str, Any]) -> Dict:
        """Create a tool for structured output"""
        return {
            "name": "structured_response",
            "description": "Provide a structured response according to the specified schema",
            "input_schema": response_format
        }

    def _convert_response_to_common_format(self, response: Any, model: str, original_messages: List[Message]) -> GenerateResponse:
        """Convert Anthropic response to common format"""
        
        # Extract content and tool calls
        content_parts = []
        tool_calls = []
        
        for content_block in response.content:
            if content_block.type == "text":
                content_parts.append(content_block.text)
            elif content_block.type == "tool_use":
                tool_calls.append(ToolUse(
                    id=content_block.id,
                    name=content_block.name,
                    input=content_block.input
                ))
        
        content = "\n".join(content_parts)
        
        # Calculate usage and cost
        usage = Usage(
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens
        )
        
        cost = self._calculate_cost(usage, model)
        
        # Update conversation history
        updated_messages = original_messages.copy()
        
        # Add assistant response
        assistant_content = []
        
        if content:
            assistant_content.append(MessageContent(type=MessageType.TEXT, data=content))
        
        for tool_call in tool_calls:
            assistant_content.append(MessageContent(type=MessageType.TOOL_USE, data=tool_call))
        
        if assistant_content:
            assistant_message = Message(role=Role.ASSISTANT, content=assistant_content)
            updated_messages.append(assistant_message)
        
        return GenerateResponse(
            content=content,
            usage=usage,
            cost=cost,
            messages=updated_messages,
            tool_calls=tool_calls if tool_calls else None,
            finish_reason=response.stop_reason,
            model_used=model
        )

    def _calculate_cost(self, usage: Usage, model: str) -> Cost:
        """Calculate cost for Anthropic model usage"""
        pricing = self.pricing.get(model, {"input": 3.0, "output": 15.0})  # Default to Sonnet pricing
        
        input_cost = (usage.input_tokens / 1_000_000) * pricing["input"]
        output_cost = (usage.output_tokens / 1_000_000) * pricing["output"]
        total_cost_usd = input_cost + output_cost
        total_cost_inr = total_cost_usd * self.usd_to_inr
        
        return Cost(
            input_cost_usd=input_cost,
            output_cost_usd=output_cost,
            total_cost_usd=total_cost_usd,
            total_cost_inr=total_cost_inr
        )

    def get_available_models(self) -> List[str]:
        """Get list of available Anthropic models"""
        return list(self.pricing.keys())