from typing import List, Dict, Any, Optional, Union, Callable, Type
from dataclasses import dataclass, asdict
from abc import ABC, abstractmethod
import json
from enum import Enum


class Provider(str, Enum):
    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    GEMINI = "gemini"


class Role(str, Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class MessageType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    TOOL_USE = "tool_use"
    TOOL_RESULT = "tool_result"


@dataclass
class MessageContent:
    type: MessageType
    data: Any  # text string, base64 encoded media, or tool data
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class Message:
    role: Role
    content: List[MessageContent]
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class ToolFunction:
    name: str
    description: str
    parameters: Dict[str, Any]  # JSON Schema
    strict: bool = True


@dataclass
class Tool:
    type: str = "function"
    function: ToolFunction = None


@dataclass
class ToolUse:
    id: str
    name: str
    input: Dict[str, Any]


@dataclass
class ToolResult:
    tool_use_id: str
    content: Any
    is_error: bool = False


@dataclass
class Usage:
    input_tokens: int
    output_tokens: int
    reasoning_tokens: Optional[int] = None
    cached_tokens: Optional[int] = None
    
    @property
    def total_tokens(self) -> int:
        """Calculate total tokens from input and output tokens."""
        total = self.input_tokens + self.output_tokens
        if self.reasoning_tokens:
            total += self.reasoning_tokens
        if self.cached_tokens:
            total += self.cached_tokens
        return total


@dataclass
class Cost:
    input_cost_usd: float
    output_cost_usd: float
    total_cost_usd: float
    total_cost_inr: float
    reasoning_cost_usd: Optional[float] = None
    cached_cost_usd: Optional[float] = None


@dataclass
class GenerateResponse:
    content: str
    usage: Usage
    cost: Cost
    messages: List[Message]  # Updated conversation history
    tool_calls: Optional[List[ToolUse]] = None
    finish_reason: Optional[str] = None
    model_used: Optional[str] = None


class LLMProvider(ABC):
    @abstractmethod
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
        pass

    @abstractmethod
    def _convert_messages_to_provider_format(self, messages: List[Message]) -> Any:
        pass

    @abstractmethod
    def _convert_response_to_common_format(self, response: Any, model: str) -> GenerateResponse:
        pass

    @abstractmethod
    def _calculate_cost(self, usage: Usage, model: str) -> Cost:
        pass


class UnifiedLLM:
    def __init__(self, logger=None):
        self.providers = {}
        # Use provided logger or create default one
        if logger is None:
            from logger import get_vibe_llm_logger
            self.logger = get_vibe_llm_logger()
        else:
            self.logger = logger
        
        self.logger.info("🚀 Initializing UnifiedLLM")
        self._initialize_providers()
        
    def _initialize_providers(self):
        """Initialize all provider handlers"""
        try:
            from anthropic_handler import AnthropicHandler
            from logger import get_provider_logger
            provider_logger = get_provider_logger("anthropic")
            self.providers[Provider.ANTHROPIC] = AnthropicHandler(provider_logger)
            self.logger.info("✅ Anthropic provider initialized")
        except ImportError as e:
            self.logger.warning(f"⚠️  Anthropic SDK not available: {e}")
        except Exception as e:
            self.logger.error(f"❌ Error initializing Anthropic provider: {str(e)}")
        
        try:
            from openai_handler import OpenAIHandler
            from logger import get_provider_logger
            provider_logger = get_provider_logger("openai")
            self.providers[Provider.OPENAI] = OpenAIHandler(provider_logger)
            self.logger.info("✅ OpenAI provider initialized")
        except ImportError as e:
            self.logger.warning(f"⚠️  OpenAI SDK not available: {e}")
        except Exception as e:
            self.logger.error(f"❌ Error initializing OpenAI provider: {str(e)}")
        
        try:
            from gemini_handler import GeminiHandler
            from logger import get_provider_logger
            provider_logger = get_provider_logger("gemini")
            self.providers[Provider.GEMINI] = GeminiHandler(provider_logger)
            self.logger.info("✅ Gemini provider initialized")
        except ImportError as e:
            self.logger.warning(f"⚠️  Google GenAI SDK not available: {e}")
        except Exception as e:
            self.logger.error(f"❌ Error initializing Gemini provider: {str(e)}")

        self.logger.info(f"🔗 Providers initialized: {list(self.providers.keys())}")

    def _get_provider_for_model(self, model: str) -> tuple[Provider, LLMProvider]:
        """Determine which provider to use based on model name"""
        # Anthropic models
        if model.startswith("claude"):
            if Provider.ANTHROPIC not in self.providers:
                raise ValueError(f"Anthropic provider not available. Please install anthropic SDK and set ANTHROPIC_API_KEY")
            return Provider.ANTHROPIC, self.providers[Provider.ANTHROPIC]
        
        # OpenAI models
        openai_models = ["gpt-", "o1", "o3", "o4", "davinci", "babbage", "text-embedding", "whisper", "tts", "dall-e", "codex", "computer-use"]
        if any(model.startswith(prefix) for prefix in openai_models):
            if Provider.OPENAI not in self.providers:
                raise ValueError(f"OpenAI provider not available. Please install openai SDK and set OPENAI_API_KEY")
            return Provider.OPENAI, self.providers[Provider.OPENAI]
        
        # Gemini models
        gemini_models = ["gemini", "imagen", "veo", "gemma"]
        if any(model.startswith(prefix) for prefix in gemini_models):
            if Provider.GEMINI not in self.providers:
                raise ValueError(f"Gemini provider not available. Please install google-genai SDK and set GOOGLE_API_KEY")
            return Provider.GEMINI, self.providers[Provider.GEMINI]
        
        raise ValueError(f"Unknown model: {model}")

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
        """
        Unified generate method that works across all providers
        
        Args:
            messages: List of messages in common format
            model: Model name (will auto-detect provider)
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            tools: List of tools available to the model
            tool_choice: How to use tools ("auto", "required", "none", or specific tool)
            response_format: For structured outputs (JSON schema)
            **kwargs: Additional provider-specific parameters
        
        Returns:
            GenerateResponse with unified format
        """
        provider_type, provider = self._get_provider_for_model(model)
        
        if self.logger:
            self.logger.log("INFO", f"Using {provider_type} for model {model}")
        
        if provider_type not in self.providers:
            raise ValueError(f"Provider {provider_type} not available")
        
        return await provider.generate(
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            tools=tools,
            tool_choice=tool_choice,
            response_format=response_format,
            **kwargs
        )

    def create_message(self, role: Role, content: Union[str, List[MessageContent]]) -> Message:
        """Helper to create a message in common format"""
        if isinstance(content, str):
            content = [MessageContent(type=MessageType.TEXT, data=content)]
        return Message(role=role, content=content)

    def create_tool(self, name: str, description: str, parameters: Dict[str, Any], strict: bool = True) -> Tool:
        """Helper to create a tool definition"""
        return Tool(
            type="function",
            function=ToolFunction(
                name=name,
                description=description,
                parameters=parameters,
                strict=strict
            )
        )

    def create_text_content(self, text: str) -> MessageContent:
        """Helper to create text content"""
        return MessageContent(type=MessageType.TEXT, data=text)

    def create_image_content(self, image_data: str, mime_type: str = "image/jpeg") -> MessageContent:
        """Helper to create image content"""
        return MessageContent(
            type=MessageType.IMAGE, 
            data=image_data,
            metadata={"mime_type": mime_type}
        )

    def create_tool_use_content(self, tool_use: ToolUse) -> MessageContent:
        """Helper to create tool use content"""
        return MessageContent(type=MessageType.TOOL_USE, data=tool_use)

    def create_tool_result_content(self, tool_result: ToolResult) -> MessageContent:
        """Helper to create tool result content"""
        return MessageContent(type=MessageType.TOOL_RESULT, data=tool_result)

    def get_available_models(self) -> Dict[Provider, List[str]]:
        """Get list of available models per provider"""
        models = {}
        for provider_type, provider in self.providers.items():
            if hasattr(provider, 'get_available_models'):
                models[provider_type] = provider.get_available_models()
        return models

    async def handle_tool_workflow(
        self,
        messages: List[Message],
        model: str,
        tools: List[Tool],
        tool_functions: Dict[str, Callable],
        max_tool_rounds: int = 5,
        **kwargs
    ) -> GenerateResponse:
        """
        Handle complete tool workflow including function execution
        
        Args:
            messages: Initial conversation messages
            model: Model to use
            tools: Available tools
            tool_functions: Dict mapping tool names to actual functions
            max_tool_rounds: Maximum rounds of tool use
            **kwargs: Additional generate parameters
        
        Returns:
            Final response after tool execution
        """
        current_messages = messages.copy()
        
        for round_num in range(max_tool_rounds):
            if self.logger:
                self.logger.log("INFO", f"Tool workflow round {round_num + 1}")
            
            response = await self.generate(
                messages=current_messages,
                model=model,
                tools=tools,
                **kwargs
            )
            
            # Update conversation with assistant response
            current_messages = response.messages
            
            # Check if model wants to use tools
            if not response.tool_calls:
                # No tool calls, return final response
                return response
            
            # Execute tool calls
            for tool_call in response.tool_calls:
                if tool_call.name in tool_functions:
                    try:
                        if self.logger:
                            self.logger.log("INFO", f"Executing tool: {tool_call.name}")
                        
                        # Execute the function
                        func = tool_functions[tool_call.name]
                        result = await func(**tool_call.input) if asyncio.iscoroutinefunction(func) else func(**tool_call.input)
                        
                        # Add tool result to conversation
                        tool_result = ToolResult(
                            tool_use_id=tool_call.id,
                            content=str(result),
                            is_error=False
                        )
                        tool_result_msg = Message(
                            role=Role.TOOL,
                            content=[self.create_tool_result_content(tool_result)]
                        )
                        current_messages.append(tool_result_msg)
                        
                    except Exception as e:
                        if self.logger:
                            self.logger.log("ERROR", f"Tool execution failed: {str(e)}")
                        
                        # Add error result
                        tool_result = ToolResult(
                            tool_use_id=tool_call.id,
                            content=f"Error: {str(e)}",
                            is_error=True
                        )
                        tool_result_msg = Message(
                            role=Role.TOOL,
                            content=[self.create_tool_result_content(tool_result)]
                        )
                        current_messages.append(tool_result_msg)
                else:
                    if self.logger:
                        self.logger.log("WARNING", f"Unknown tool: {tool_call.name}")
        
        # If we've exhausted max rounds, make final call
        return await self.generate(
            messages=current_messages,
            model=model,
            tools=[],  # No tools to prevent infinite loop
            **kwargs
        )


# Import asyncio for async function checking
import asyncio