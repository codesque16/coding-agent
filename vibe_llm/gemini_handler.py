from google import genai
from google.genai import types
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


class GeminiHandler(LLMProvider):
    def __init__(self, logger=None):
        self.client = genai.Client().aio
        self.logger = logger
        
        # Gemini model pricing (USD per million tokens)
        self.pricing = {
            # Gemini 2.5 series
            "gemini-2.5-flash-preview": {"input": 0.15, "output": 0.60, "thinking_output": 3.50, "cache": 0.0375, "audio_input": 1.0, "audio_cache": 0.25},
            "gemini-2.5-flash-preview-05-20": {"input": 0.15, "output": 0.60, "thinking_output": 3.50, "cache": 0.0375, "audio_input": 1.0, "audio_cache": 0.25},
            "gemini-2.5-pro-preview": {"input_small": 1.25, "input_large": 2.50, "output_small": 10.0, "output_large": 15.0, "cache_small": 0.31, "cache_large": 0.625},
            "gemini-2.5-pro-preview-06-05": {"input_small": 1.25, "input_large": 2.50, "output_small": 10.0, "output_large": 15.0, "cache_small": 0.31, "cache_large": 0.625},
            "gemini-2.5-flash-native-audio": {"input": 0.50, "output": 2.0, "audio_input": 3.0, "audio_output": 12.0},
            "gemini-2.5-flash-preview-tts": {"input": 0.50, "output": 10.0},
            "gemini-2.5-pro-preview-tts": {"input": 1.0, "output": 20.0},
            
            # Gemini 2.0 series
            "gemini-2.0-flash": {"input": 0.10, "output": 0.40, "cache": 0.025, "audio_input": 0.70, "audio_cache": 0.175, "image_gen": 0.039},
            "gemini-2.0-flash-preview-image-generation": {"input": 0.10, "output": 0.40, "cache": 0.025, "audio_input": 0.70, "audio_cache": 0.175, "image_gen": 0.039},
            "gemini-2.0-flash-lite": {"input": 0.075, "output": 0.30},
            "gemini-2.0-flash-live-001": {"input": 0.35, "output": 1.50, "audio_input": 2.10, "audio_output": 8.50},
            
            # Gemini 1.5 series
            "gemini-1.5-flash": {"input_small": 0.075, "input_large": 0.15, "output_small": 0.30, "output_large": 0.60, "cache_small": 0.01875, "cache_large": 0.0375},
            "gemini-1.5-flash-8b": {"input_small": 0.0375, "input_large": 0.075, "output_small": 0.15, "output_large": 0.30, "cache_small": 0.01, "cache_large": 0.02},
            "gemini-1.5-pro": {"input_small": 1.25, "input_large": 2.50, "output_small": 5.0, "output_large": 10.0, "cache_small": 0.3125, "cache_large": 0.625},
            
            # Image and Video generation
            "imagen-3.0-generate-002": {"image": 0.03},
            "veo-2.0-generate-001": {"video_per_second": 0.35},
            
            # Embedding models
            "text-embedding-004": {"input": 0.0, "output": 0.0},  # Free
            
            # Gemma models (free)
            "gemma-3": {"input": 0.0, "output": 0.0},
            "gemma-3n": {"input": 0.0, "output": 0.0},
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
        """Generate response using Google Gemini API"""
        
        if self.logger:
            self.logger.log("INFO", f"Generating with Gemini model: {model}")
        
        # Convert messages to Gemini format
        gemini_contents, system_instruction = self._convert_messages_to_provider_format(messages)
        
        # Prepare request parameters
        request_params = {
            "model": model,
            "contents": gemini_contents,
            "config": types.GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
                **kwargs
            )
        }
        
        # Add system instruction if present
        if system_instruction:
            request_params["config"].system_instruction = system_instruction
        
        # Handle tools
        if tools:
            gemini_tools = self._convert_tools_to_gemini_format(tools)
            request_params["config"].tools = gemini_tools
            
            if tool_choice:
                request_params["config"].tool_config = self._convert_tool_choice(tool_choice)
        
        # Handle structured output
        if response_format:
            if self.logger:
                self.logger.log("INFO", "Adding structured output format for Gemini")
            request_params["config"].response_mime_type = "application/json"
            request_params["config"].response_schema = response_format
        
        try:
            # Create LLM request span with serializable params
            serializable_params = self._make_request_params_serializable(request_params)
            async with safe_chat_logger_context(self.logger, "span", "Gemini LLM Request", {
                "request_params": serializable_params
            }):
                # Make API call
                response = await self.client.models.generate_content(**request_params)
                
            common_format_response = self._convert_response_to_common_format(response, model, messages)
            serializable_response = self._make_response_serializable(response, common_format_response)
            async with safe_chat_logger_context(self.logger, "span", "Gemini LLM Response", serializable_response):
                pass
                
            if self.logger:
                self.logger.log("INFO", f"Gemini API call successful")
            
            return common_format_response
        
        except Exception as e:
            if self.logger:
                self.logger.log("ERROR", f"Gemini API call failed: {str(e)}")
            raise

    def _convert_messages_to_provider_format(self, messages: List[Message]) -> tuple[List, Optional[str]]:
        """Convert common format messages to Gemini format"""
        gemini_contents = []
        system_instruction = None
        
        for message in messages:
            if message.role == Role.SYSTEM:
                # Extract system instruction
                system_parts = []
                for content in message.content:
                    if content.type == MessageType.TEXT:
                        system_parts.append(content.data)
                system_instruction = "\n".join(system_parts)
                continue
            
            # Convert message content
            gemini_parts = []
            
            for content in message.content:
                if content.type == MessageType.TEXT:
                    gemini_parts.append(types.Part.from_text(text=content.data))
                elif content.type == MessageType.IMAGE:
                    # Handle image content
                    image_data = content.data
                    if image_data.startswith("data:"):
                        # Extract base64 data and mime type
                        header, data = image_data.split(",", 1)
                        mime_type = header.split(":")[1].split(";")[0]
                    else:
                        data = image_data
                        mime_type = content.metadata.get("mime_type", "image/jpeg")
                    
                    gemini_parts.append(types.Part.from_bytes(
                        data=base64.b64decode(data),
                        mime_type=mime_type
                    ))
                elif content.type == MessageType.AUDIO:
                    # Handle audio content
                    audio_data = content.data
                    if audio_data.startswith("data:"):
                        header, data = audio_data.split(",", 1)
                        mime_type = header.split(":")[1].split(";")[0]
                    else:
                        data = audio_data
                        mime_type = content.metadata.get("mime_type", "audio/wav")
                    
                    gemini_parts.append(types.Part.from_bytes(
                        data=base64.b64decode(data),
                        mime_type=mime_type
                    ))
                elif content.type == MessageType.VIDEO:
                    # Handle video content
                    video_data = content.data
                    if video_data.startswith("data:"):
                        header, data = video_data.split(",", 1)
                        mime_type = header.split(":")[1].split(";")[0]
                    else:
                        data = video_data
                        mime_type = content.metadata.get("mime_type", "video/mp4")
                    
                    gemini_parts.append(types.Part.from_bytes(
                        data=base64.b64decode(data),
                        mime_type=mime_type
                    ))
                elif content.type == MessageType.TOOL_USE:
                    tool_use = content.data
                    gemini_parts.append(types.Part.from_function_call(
                        name=tool_use.name,
                        args=tool_use.input
                    ))
                elif content.type == MessageType.TOOL_RESULT:
                    tool_result = content.data
                    gemini_parts.append(types.Part.from_function_response(
                        name=tool_result.tool_use_id,  # Gemini uses name for ID
                        response={"result": tool_result.content}
                    ))
            
            # Map roles
            role_mapping = {
                Role.USER: "user",
                Role.ASSISTANT: "model",  # Gemini uses "model" instead of "assistant"
                Role.TOOL: "user"  # Tool results typically go in user messages
            }
            
            if message.role in role_mapping and gemini_parts:
                # Create content based on role
                if message.role == Role.USER or message.role == Role.TOOL:
                    content = types.UserContent(parts=gemini_parts)
                else:  # ASSISTANT/model role
                    content = types.ModelContent(parts=gemini_parts)
                
                gemini_contents.append(content)
        
        return gemini_contents, system_instruction

    def _convert_tools_to_gemini_format(self, tools: List[Tool]) -> List:
        """Convert common tool format to Gemini format"""
        gemini_functions = []
        
        for tool in tools:
            function_declaration = types.FunctionDeclaration(
                name=tool.function.name,
                description=tool.function.description,
                parameters=tool.function.parameters
            )
            gemini_functions.append(function_declaration)
        
        # Create a tool with all function declarations
        gemini_tool = types.Tool(function_declarations=gemini_functions)
        return [gemini_tool]

    def _convert_tool_choice(self, tool_choice: str) -> types.ToolConfig:
        """Convert tool choice to Gemini format"""
        if tool_choice == "auto":
            return types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="AUTO")
            )
        elif tool_choice == "required" or tool_choice == "any":
            return types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="ANY")
            )
        elif tool_choice == "none":
            return types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="NONE")
            )
        else:
            # Specific tool - Gemini doesn't support this directly, use ANY
            return types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="ANY")
            )

    def _convert_response_to_common_format(self, response: Any, model: str, original_messages: List[Message]) -> GenerateResponse:
        """Convert Gemini response to common format"""
        
        # Simple debug print to see response structure
        print(f"\n=== Raw response for {model} ===")
        print(response)
        print("=== End raw response ===\n")
        
        # Extract content and tool calls
        content_parts = []
        tool_calls = []
        
        if hasattr(response, 'candidates') and response.candidates:
            candidate = response.candidates[0]
            
            # Handle different response structures for different model versions
            if hasattr(candidate, 'content') and candidate.content is not None:
                if hasattr(candidate.content, 'parts') and candidate.content.parts:
                    for part in candidate.content.parts:
                        if hasattr(part, 'text') and part.text:
                            content_parts.append(part.text)
                        elif hasattr(part, 'function_call'):
                            tool_calls.append(ToolUse(
                                id=f"gemini_{len(tool_calls)}",  # Gemini doesn't provide IDs
                                name=part.function_call.name,
                                input=dict(part.function_call.args)
                            ))
            
            # Some models might have direct text in different locations
            elif hasattr(candidate, 'text') and candidate.text:
                content_parts.append(candidate.text)
        
        # If no content found, try alternative response structures
        if not content_parts and hasattr(response, 'text') and response.text:
            content_parts.append(response.text)
        
        content = "\n".join(content_parts)
        
        # Calculate usage and cost - Gemini API might not always provide usage
        input_tokens = 0
        output_tokens = 0
        
        if hasattr(response, 'usage_metadata') and response.usage_metadata:
            if hasattr(response.usage_metadata, 'prompt_token_count'):
                input_tokens = response.usage_metadata.prompt_token_count or 0
            
            # Handle different token count fields for different model versions
            if hasattr(response.usage_metadata, 'candidates_token_count') and response.usage_metadata.candidates_token_count:
                output_tokens = response.usage_metadata.candidates_token_count
            elif hasattr(response.usage_metadata, 'thoughts_token_count') and response.usage_metadata.thoughts_token_count:
                # For 2.5 models with thinking capabilities
                output_tokens = response.usage_metadata.thoughts_token_count
            elif hasattr(response.usage_metadata, 'total_token_count') and response.usage_metadata.total_token_count:
                # Fallback: estimate output tokens from total - input
                total_tokens = response.usage_metadata.total_token_count
                output_tokens = max(0, total_tokens - input_tokens)
        
        usage = Usage(
            input_tokens=input_tokens,
            output_tokens=output_tokens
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
        
        # Get finish reason
        finish_reason = None
        if hasattr(response, 'candidates') and response.candidates:
            candidate = response.candidates[0]
            finish_reason = getattr(candidate, 'finish_reason', None)
        
        # If still no content, create a fallback response with error info
        if not content and not tool_calls:
            # Check if the model hit token limits or other issues
            finish_reason = None
            if hasattr(response, 'candidates') and response.candidates:
                candidate = response.candidates[0]
                finish_reason = getattr(candidate, 'finish_reason', None)
            
            if str(finish_reason) == "MAX_TOKENS":
                content = "Response was truncated due to max token limit. Please try with a higher max_tokens value or shorter prompt."
            elif hasattr(response, 'usage_metadata') and hasattr(response.usage_metadata, 'thoughts_token_count'):
                content = f"Model processed the request (used {response.usage_metadata.thoughts_token_count} thinking tokens) but generated no visible output. This may be normal for some 2.5 preview models."
            else:
                content = f"No content received from model {model}. Response structure may have changed."
            
            if self.logger:
                self.logger.log("WARNING", f"Empty response from {model}. Finish reason: {finish_reason}")
        
        return GenerateResponse(
            content=content,
            usage=usage,
            cost=cost,
            messages=updated_messages,
            tool_calls=tool_calls if tool_calls else None,
            finish_reason=str(finish_reason) if 'finish_reason' in locals() else getattr(response.candidates[0], 'finish_reason', None) if hasattr(response, 'candidates') and response.candidates else None,
            model_used=model
        )

    def _calculate_cost(self, usage: Usage, model: str) -> Cost:
        """Calculate cost for Gemini model usage"""
        pricing = self.pricing.get(model, {"input": 0.10, "output": 0.40})  # Default to Gemini 2.0 Flash pricing
        
        input_cost = 0.0
        output_cost = 0.0
        
        # Handle None values for tokens
        input_tokens = usage.input_tokens or 0
        output_tokens = usage.output_tokens or 0
        
        # Handle different pricing structures
        if "input_small" in pricing:
            # Models with different pricing tiers based on prompt size
            # For simplicity, use small pricing (most common case)
            input_cost = (input_tokens / 1_000_000) * pricing["input_small"]
            output_cost = (output_tokens / 1_000_000) * pricing["output_small"]
        elif "input" in pricing:
            # Standard input/output pricing
            input_cost = (input_tokens / 1_000_000) * pricing["input"]
            output_cost = (output_tokens / 1_000_000) * pricing["output"]
        
        total_cost_usd = input_cost + output_cost
        total_cost_inr = total_cost_usd * self.usd_to_inr
        
        return Cost(
            input_cost_usd=input_cost,
            output_cost_usd=output_cost,
            total_cost_usd=total_cost_usd,
            total_cost_inr=total_cost_inr
        )

    def get_available_models(self) -> List[str]:
        """Get list of available Gemini models"""
        return list(self.pricing.keys())

    def _make_request_params_serializable(self, request_params: Dict[str, Any]) -> Dict[str, Any]:
        """Convert request parameters to readable string format for logging"""
        # Create a properly formatted string with nested indentation
        request_str = self._format_object_with_indentation(request_params)
        
        return {
            "model": request_params.get("model"),
            "raw_request_params": request_str
        }

    def _make_response_serializable(self, response: Any, common_format_response) -> Dict[str, Any]:
        """Convert response to readable string format for logging"""
        # Create a properly formatted string with nested indentation
        response_str = self._format_object_with_indentation(response)
        
        return {
            "model": common_format_response.model_used,
            "inr_cost": common_format_response.cost.total_cost_inr,
            "content_preview": common_format_response.content[:200] if common_format_response.content else "",
            "tool_calls_count": len(common_format_response.tool_calls) if common_format_response.tool_calls else 0,
            "finish_reason": str(common_format_response.finish_reason) if common_format_response.finish_reason else None,
            "raw_response": response_str
        }

    def _format_object_with_indentation(self, obj, indent_level=0, max_depth=8):
        """Format an object with proper nested indentation and aligned brackets"""
        if indent_level > max_depth:
            return "..."
        
        indent = "  " * indent_level
        next_indent = "  " * (indent_level + 1)
        
        # Handle None
        if obj is None:
            return "None"
        
        # Handle strings (including enum values)
        if isinstance(obj, str):
            return f"'{obj}'"
        
        # Handle numbers and booleans
        if isinstance(obj, (int, float, bool)):
            return str(obj)
        
        # Handle lists
        if isinstance(obj, (list, tuple)):
            if not obj:
                return "[]" if isinstance(obj, list) else "()"
            
            items = []
            for item in obj:
                formatted_item = self._format_object_with_indentation(item, indent_level + 1, max_depth)
                items.append(f"{next_indent}{formatted_item}")
            
            bracket_open = "[" if isinstance(obj, list) else "("
            bracket_close = "]" if isinstance(obj, list) else ")"
            
            return f"{bracket_open}\n" + ",\n".join(items) + f"\n{indent}{bracket_close}"
        
        # Handle dictionaries
        if isinstance(obj, dict):
            if not obj:
                return "{}"
            
            items = []
            for key, value in obj.items():
                formatted_value = self._format_object_with_indentation(value, indent_level + 1, max_depth)
                items.append(f"{next_indent}'{key}': {formatted_value}")
            
            return "{\n" + ",\n".join(items) + f"\n{indent}}}"
        
        # Handle custom objects (like Gemini response objects)
        if hasattr(obj, '__class__'):
            class_name = obj.__class__.__name__
            
            # Get object attributes
            attrs = []
            if hasattr(obj, '__dict__'):
                # Use __dict__ if available
                obj_dict = obj.__dict__
            else:
                # Try to get attributes via dir() for objects without __dict__
                obj_dict = {}
                for attr_name in dir(obj):
                    if not attr_name.startswith('_') and not callable(getattr(obj, attr_name, None)):
                        try:
                            obj_dict[attr_name] = getattr(obj, attr_name)
                        except:
                            continue
            
            # Special handling for objects that might have specific attributes
            # Try common Gemini object attributes
            gemini_attrs = [
                'candidates', 'usage_metadata', 'model_version', 'content', 'parts', 
                'text', 'function_call', 'function_response', 'finish_reason', 
                'prompt_token_count', 'candidates_token_count', 'total_token_count',
                'name', 'args', 'response', 'role', 'safety_ratings'
            ]
            
            for attr_name in gemini_attrs:
                if hasattr(obj, attr_name) and attr_name not in obj_dict:
                    try:
                        attr_value = getattr(obj, attr_name)
                        # Only include non-None and non-empty values for cleaner output
                        if attr_value is not None and attr_value != []:
                            obj_dict[attr_name] = attr_value
                    except:
                        continue
            
            if not obj_dict:
                return f"{class_name}()"
            
            for key, value in obj_dict.items():
                formatted_value = self._format_object_with_indentation(value, indent_level + 1, max_depth)
                attrs.append(f"{next_indent}{key}={formatted_value}")
            
            return f"{class_name}(\n" + ",\n".join(attrs) + f"\n{indent})"
        
        # Fallback for other types
        return str(obj)