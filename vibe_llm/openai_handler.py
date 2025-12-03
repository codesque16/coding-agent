import openai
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


class OpenAIHandler(LLMProvider):
    def __init__(self, logger=None):
        self.client = openai.AsyncOpenAI()
        #self.client = openai.OpenAI()
        self.logger = logger
        
        # OpenAI model pricing (USD per million tokens)
        self.pricing = {
            # GPT-4.1 series
            "gpt-4.1": {"input": 2.0, "cached_input": 0.5, "output": 8.0},
            "gpt-4.1-2025-04-14": {"input": 2.0, "cached_input": 0.5, "output": 8.0},
            "gpt-4.1-mini": {"input": 0.4, "cached_input": 0.1, "output": 1.6},
            "gpt-4.1-mini-2025-04-14": {"input": 0.4, "cached_input": 0.1, "output": 1.6},
            "gpt-4.1-nano": {"input": 0.1, "cached_input": 0.025, "output": 0.4},
            "gpt-4.1-nano-2025-04-14": {"input": 0.1, "cached_input": 0.025, "output": 0.4},
            
            # GPT-4.5 series
            "gpt-4.5-preview": {"input": 75.0, "cached_input": 37.5, "output": 150.0},
            "gpt-4.5-preview-2025-02-27": {"input": 75.0, "cached_input": 37.5, "output": 150.0},
            
            # GPT-4o series
            "gpt-4o": {"input": 2.5, "cached_input": 1.25, "output": 10.0},
            "gpt-4o-2024-08-06": {"input": 2.5, "cached_input": 1.25, "output": 10.0},
            "gpt-4o-audio-preview": {"input": 2.5, "output": 10.0, "audio_input": 40.0, "audio_output": 80.0},
            "gpt-4o-realtime-preview": {"input": 5.0, "cached_input": 2.5, "output": 20.0, "audio_input": 40.0, "audio_output": 80.0},
            "gpt-4o-mini": {"input": 0.15, "cached_input": 0.075, "output": 0.6},
            "gpt-4o-mini-2024-07-18": {"input": 0.15, "cached_input": 0.075, "output": 0.6},
            "gpt-4o-mini-audio-preview": {"input": 0.15, "output": 0.6, "audio_input": 10.0, "audio_output": 20.0},
            "gpt-4o-mini-realtime-preview": {"input": 0.6, "cached_input": 0.3, "output": 2.4, "audio_input": 10.0, "audio_output": 20.0},
            
            # O series (reasoning models)
            "o1": {"input": 15.0, "cached_input": 7.5, "output": 60.0},
            "o1-2024-12-17": {"input": 15.0, "cached_input": 7.5, "output": 60.0},
            "o1-pro": {"input": 150.0, "output": 600.0},
            "o1-pro-2025-03-19": {"input": 150.0, "output": 600.0},
            "o3-pro": {"input": 20.0, "output": 80.0},
            "o3-pro-2025-06-10": {"input": 20.0, "output": 80.0},
            "o3": {"input": 2.0, "cached_input": 0.5, "output": 8.0},
            "o3-2025-04-16": {"input": 2.0, "cached_input": 0.5, "output": 8.0},
            "o4-mini": {"input": 1.1, "cached_input": 0.275, "output": 4.4},
            "o4-mini-2025-04-16": {"input": 1.1, "cached_input": 0.275, "output": 4.4},
            "o3-mini": {"input": 1.1, "cached_input": 0.55, "output": 4.4},
            "o3-mini-2025-01-31": {"input": 1.1, "cached_input": 0.55, "output": 4.4},
            "o1-mini": {"input": 1.1, "cached_input": 0.55, "output": 4.4},
            "o1-mini-2024-09-12": {"input": 1.1, "cached_input": 0.55, "output": 4.4},
            
            # Other models
            "codex-mini-latest": {"input": 1.5, "cached_input": 0.375, "output": 6.0},
            "gpt-4o-mini-search-preview": {"input": 0.15, "output": 0.6},
            "gpt-4o-search-preview": {"input": 2.5, "output": 10.0},
            "computer-use-preview": {"input": 3.0, "output": 12.0},
            "gpt-image-1": {"input": 5.0, "cached_input": 1.25, "image_input": 10.0, "image_output": 40.0},
            
            # Legacy models
            "gpt-3.5-turbo": {"input": 0.5, "output": 1.5},
            "gpt-3.5-turbo-0125": {"input": 0.5, "output": 1.5},
            "gpt-4": {"input": 30.0, "output": 60.0},
            "gpt-4-turbo": {"input": 10.0, "output": 30.0},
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
        """Generate response using OpenAI API"""
        
        if self.logger:
            self.logger.log("INFO", f"Generating with OpenAI model: {model}")
        
        # Convert messages to OpenAI format
        openai_messages = self._convert_messages_to_provider_format(messages)
        
        # Check if this is a reasoning model that has constraints
        is_reasoning_model = any(model.startswith(prefix) for prefix in ["o1", "o3", "o4"])
        
        # Prepare request parameters
        request_params = {
            "model": model,
            "messages": openai_messages,
            **kwargs
        }
        
        # Handle temperature for reasoning models
        if is_reasoning_model:
            # Reasoning models only support default temperature (1.0)
            if temperature != 1.0:
                if self.logger:
                    self.logger.log("WARNING", f"Model {model} only supports temperature=1.0, ignoring temperature={temperature}")
            # Don't set temperature parameter for reasoning models
        else:
            # Regular models support custom temperature
            request_params["temperature"] = temperature
        
        # Handle max_tokens vs max_completion_tokens for reasoning models
        if is_reasoning_model:
            request_params["max_completion_tokens"] = max_tokens
        else:
            request_params["max_tokens"] = max_tokens
        
        # Handle tools - reasoning models have limited tool support
        if tools:
            if is_reasoning_model:
                if self.logger:
                    self.logger.log("WARNING", f"Model {model} has limited tool support")
            openai_tools = self._convert_tools_to_openai_format(tools)
            request_params["tools"] = openai_tools
            
            if tool_choice:
                request_params["tool_choice"] = self._convert_tool_choice(tool_choice, tools)
        
        # Handle structured output - may not be supported by all reasoning models
        if response_format:
            if is_reasoning_model:
                if self.logger:
                    self.logger.log("WARNING", f"Model {model} may not support structured output")
            if self.logger:
                self.logger.log("INFO", "Adding structured output format for OpenAI")
            request_params["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "structured_response",
                    "schema": response_format,
                    "strict": True
                }
            }
        
        try:
            # Create LLM request span
            async with safe_chat_logger_context(self.logger, "span", "OpenAI LLM Request", {
                "request_params": request_params
            }):
                # Make API call
                # Log using logger
                if self.logger:
                    self.logger.log("INFO", f"OpenAI API call parameters: {request_params}")
                response = await self.client.chat.completions.create(**request_params)
                # Log using logger
                if self.logger:
                    self.logger.log("INFO", f"OpenAI API call response: {response}")
            
            common_format_response = self._convert_response_to_common_format(response, model, messages)
            async with safe_chat_logger_context(self.logger, "span", "OpenAI LLM Response", {
                "model": model,
                "inr_cost": common_format_response.cost.total_cost_inr,
                "id": response.id,
                "object": response.object,
                "created": response.created,
                "model": response.model,
                "choices": [
                    {
                        "index": choice.index,
                        "message": {
                            "role": choice.message.role,
                            "content": choice.message.content,
                            "tool_calls": [
                                {
                                    "id": tc.id,
                                    "type": tc.type,
                                    "function": {
                                        "name": tc.function.name,
                                        "arguments": tc.function.arguments
                                    }
                                } for tc in choice.message.tool_calls
                            ] if hasattr(choice.message, 'tool_calls') and choice.message.tool_calls else None
                        },
                        "finish_reason": choice.finish_reason
                    } for choice in response.choices
                ],
                "usage": {
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
                    "completion_tokens_details": {
                        "reasoning_tokens": getattr(response.usage.completion_tokens_details, 'reasoning_tokens', None)
                    } if hasattr(response.usage, 'completion_tokens_details') else None,
                    "prompt_tokens_details": {
                        "cached_tokens": getattr(response.usage.prompt_tokens_details, 'cached_tokens', None)
                    } if hasattr(response.usage, 'prompt_tokens_details') else None
                }
            }):
                pass
                
                
            if self.logger:
                self.logger.log("INFO", f"OpenAI API call successful. Usage: {response.usage}")
                
            return common_format_response
        
        except Exception as e:
            if self.logger:
                self.logger.log("ERROR", f"OpenAI API call failed: {str(e)}")
            raise

    def _convert_messages_to_provider_format(self, messages: List[Message]) -> List[Dict]:
        """Convert common format messages to OpenAI format"""
        openai_messages = []
        
        for message in messages:
            # Convert message content
            openai_content = []
            
            for content in message.content:
                if content.type == MessageType.TEXT:
                    openai_content.append({
                        "type": "text",
                        "text": content.data
                    })
                elif content.type == MessageType.IMAGE:
                    # Handle image content
                    image_data = content.data
                    if not image_data.startswith("data:"):
                        # Add data URL prefix if missing
                        mime_type = content.metadata.get("mime_type", "image/jpeg")
                        image_data = f"data:{mime_type};base64,{image_data}"
                    
                    openai_content.append({
                        "type": "image_url",
                        "image_url": {
                            "url": image_data,
                            "detail": content.metadata.get("detail", "auto")
                        }
                    })
                elif content.type == MessageType.AUDIO:
                    openai_content.append({
                        "type": "input_audio",
                        "input_audio": {
                            "data": content.data,
                            "format": content.metadata.get("format", "wav")
                        }
                    })
                elif content.type == MessageType.TOOL_RESULT:
                    tool_result = content.data
                    # OpenAI uses separate tool message role
                    openai_messages.append({
                        "role": "tool",
                        "tool_call_id": tool_result.tool_use_id,
                        "content": str(tool_result.content)
                    })
                    continue
            
            # Handle tool use content (added to assistant messages)
            tool_calls = []
            for content in message.content:
                if content.type == MessageType.TOOL_USE:
                    tool_use = content.data
                    tool_calls.append({
                        "id": tool_use.id,
                        "type": "function",
                        "function": {
                            "name": tool_use.name,
                            "arguments": json.dumps(tool_use.input)
                        }
                    })
            
            # Map roles
            role_mapping = {
                Role.SYSTEM: "system",
                Role.USER: "user", 
                Role.ASSISTANT: "assistant",
                Role.TOOL: "tool"  # Handled separately above
            }
            
            if message.role in role_mapping and message.role != Role.TOOL:
                openai_message = {
                    "role": role_mapping[message.role],
                }
                
                # Handle content format
                if len(openai_content) == 1 and openai_content[0]["type"] == "text":
                    # Simple text content
                    openai_message["content"] = openai_content[0]["text"]
                elif openai_content:
                    # Multi-modal content
                    openai_message["content"] = openai_content
                
                # Add tool calls for assistant messages
                if tool_calls:
                    openai_message["tool_calls"] = tool_calls
                
                if openai_content or tool_calls:  # Only add if there's content
                    openai_messages.append(openai_message)
        
        return openai_messages

    def _convert_tools_to_openai_format(self, tools: List[Tool]) -> List[Dict]:
        """Convert common tool format to OpenAI format"""
        openai_tools = []
        
        for tool in tools:
            openai_tool = {
                "type": "function",
                "function": {
                    "name": tool.function.name,
                    "description": tool.function.description,
                    "parameters": tool.function.parameters,
                    "strict": tool.function.strict
                }
            }
            openai_tools.append(openai_tool)
        
        # Fix OpenAI tool schemas
        return self._fix_openai_tool_schema(openai_tools)

    @staticmethod
    def _fix_openai_tool_schema(tools: Optional[List[Dict]]) -> Optional[List[Dict]]:
        """Fix OpenAI tool schema compatibility issues"""
        if not tools:
            return None
        
        def fix_schema_recursively(schema):
            """Recursively fix schema to ensure OpenAI compatibility"""
            if not isinstance(schema, dict):
                return schema
                
            fixed_schema = dict(schema)  # Create a copy
            
            # If this is an object schema, ensure it has the required OpenAI properties
            if fixed_schema.get("type") == "object":
                # Ensure properties exist
                if "properties" not in fixed_schema:
                    fixed_schema["properties"] = {}
                
                # Ensure additionalProperties is set to false
                fixed_schema["additionalProperties"] = False
                
                # OpenAI strict mode requires ALL properties to be in required array
                if "properties" in fixed_schema and fixed_schema["properties"]:
                    # Get all property keys
                    all_property_keys = list(fixed_schema["properties"].keys())
                    # Set required to include all properties (OpenAI strict mode requirement)
                    fixed_schema["required"] = all_property_keys
                
                # Recursively fix nested properties
                if "properties" in fixed_schema:
                    fixed_properties = {}
                    for key, prop_schema in fixed_schema["properties"].items():
                        fixed_properties[key] = fix_schema_recursively(prop_schema)
                    fixed_schema["properties"] = fixed_properties
            
            # Fix array items if present
            if "items" in fixed_schema:
                fixed_schema["items"] = fix_schema_recursively(fixed_schema["items"])
            
            # Fix anyOf, oneOf, allOf if present
            for schema_type in ["anyOf", "oneOf", "allOf"]:
                if schema_type in fixed_schema:
                    fixed_schema[schema_type] = [
                        fix_schema_recursively(sub_schema) 
                        for sub_schema in fixed_schema[schema_type]
                    ]
            
            return fixed_schema
        
        fixed_tools = []
        for tool in tools:
            if "type" in tool and tool["type"] == "function":
                # Handle OpenAI format tools
                fn = dict(tool["function"])  # Copy function
                params = fn.get("parameters", {})
                
                # Fix the parameters schema
                fn["parameters"] = fix_schema_recursively(params)
                
                # Create fixed tool
                fixed_tool = dict(tool)
                fixed_tool["function"] = fn
                fixed_tools.append(fixed_tool)
                
            elif "name" in tool:
                # Convert MCP format to OpenAI format and fix schema
                params = tool.get("input_schema", {})
                fixed_params = fix_schema_recursively(params)
                
                fixed_tools.append({
                    "type": "function",
                    "function": {
                        "name": tool["name"],
                        "description": tool.get("description", ""),
                        "parameters": fixed_params,
                    }
                })
            else:
                # Pass through unknown tool formats
                fixed_tools.append(tool)
                
        return fixed_tools

    def _convert_tool_choice(self, tool_choice: str, tools: List[Tool]) -> Union[str, Dict]:
        """Convert tool choice to OpenAI format"""
        if tool_choice == "auto":
            return "auto"
        elif tool_choice == "required" or tool_choice == "any":
            return "required"
        elif tool_choice == "none":
            return "none"
        else:
            # Specific tool
            return {
                "type": "function",
                "function": {"name": tool_choice}
            }

    def _convert_response_to_common_format(self, response: Any, model: str, original_messages: List[Message]) -> GenerateResponse:
        """Convert OpenAI response to common format"""
        
        choice = response.choices[0]
        message = choice.message
        
        # Extract content and tool calls
        content = message.content or ""
        tool_calls = []
        
        if hasattr(message, 'tool_calls') and message.tool_calls:
            for tool_call in message.tool_calls:
                tool_calls.append(ToolUse(
                    id=tool_call.id,
                    name=tool_call.function.name,
                    input=json.loads(tool_call.function.arguments)
                ))
        
        # Calculate usage and cost
        usage = Usage(
            input_tokens=response.usage.prompt_tokens,
            output_tokens=response.usage.completion_tokens,
            reasoning_tokens=getattr(response.usage.completion_tokens_details, 'reasoning_tokens', None) if hasattr(response.usage, 'completion_tokens_details') else None,
            cached_tokens=getattr(response.usage.prompt_tokens_details, 'cached_tokens', None) if hasattr(response.usage, 'prompt_tokens_details') else None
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
            finish_reason=choice.finish_reason,
            model_used=model
        )

    def _calculate_cost(self, usage: Usage, model: str) -> Cost:
        """Calculate cost for OpenAI model usage"""
        pricing = self.pricing.get(model, {"input": 2.0, "output": 8.0})  # Default to GPT-4.1 pricing
        
        # Calculate base input/output costs
        input_cost = (usage.input_tokens / 1_000_000) * pricing["input"]
        output_cost = (usage.output_tokens / 1_000_000) * pricing["output"]
        
        # Handle reasoning tokens (for o-series models)
        reasoning_cost = 0.0
        if usage.reasoning_tokens and usage.reasoning_tokens > 0:
            reasoning_cost = (usage.reasoning_tokens / 1_000_000) * pricing["output"]  # Reasoning tokens billed at output rate
        
        # Handle cached tokens
        cached_cost = 0.0
        if usage.cached_tokens and usage.cached_tokens > 0 and "cached_input" in pricing:
            cached_cost = (usage.cached_tokens / 1_000_000) * pricing["cached_input"]
        
        total_cost_usd = input_cost + output_cost + reasoning_cost + cached_cost
        total_cost_inr = total_cost_usd * self.usd_to_inr
        
        return Cost(
            input_cost_usd=input_cost,
            output_cost_usd=output_cost,
            total_cost_usd=total_cost_usd,
            total_cost_inr=total_cost_inr,
            reasoning_cost_usd=reasoning_cost if reasoning_cost > 0 else None,
            cached_cost_usd=cached_cost if cached_cost > 0 else None
        )

    def get_available_models(self) -> List[str]:
        """Get list of available OpenAI models"""
        return list(self.pricing.keys())