# enhanced_llm_wrapper.py
"""
Enhanced LLM Unified Wrapper with error handling, configuration, and advanced features
"""

from typing import List, Dict, Any, Optional, Union, Callable, Type, AsyncGenerator
from dataclasses import dataclass, asdict
from abc import ABC, abstractmethod
import json
import asyncio
from contextlib import asynccontextmanager

from llm_wrapper import (
    UnifiedLLM as BaseUnifiedLLM, Message, MessageContent, MessageType, Role, 
    Tool, ToolUse, ToolResult, GenerateResponse, Usage, Cost, LLMProvider
)
from error_handling import ErrorHandler, RetryConfig, LLMException
from config import ConfigManager, default_config
from utils import (
    estimate_tokens, format_cost_display, calculate_context_usage,
    get_model_family, compare_model_costs
)


class EnhancedUnifiedLLM(BaseUnifiedLLM):
    """Enhanced version of UnifiedLLM with advanced features"""
    
    def __init__(self, config_manager: Optional[ConfigManager] = None, logger=None):
        self.config_manager = config_manager or default_config
        
        # Use provided logger or create default one
        if logger is None:
            from logger import get_vibe_llm_logger
            self.logger = get_vibe_llm_logger()
        else:
            self.logger = logger
            
        self.logger.info("🚀 Initializing EnhancedUnifiedLLM")
        self.error_handler = ErrorHandler(self.logger)
        self._conversation_cache = {}
        self._model_stats = {}
        
        super().__init__(self.logger)
        
        # Apply configuration to providers
        self._configure_providers()
    
    def _configure_providers(self):
        """Configure providers based on config manager settings"""
        for provider_name, provider in self.providers.items():
            config = self.config_manager.get_provider_config(provider_name)
            
            # Apply configuration to provider
            if hasattr(provider, 'configure'):
                provider.configure(config)
    
    async def generate_with_retry(
        self,
        messages: List[Message],
        model: str,
        temperature: float = None,
        max_tokens: int = None,
        tools: Optional[List[Tool]] = None,
        tool_choice: Optional[str] = None,
        response_format: Optional[Dict[str, Any]] = None,
        retry_config: Optional[RetryConfig] = None,
        **kwargs
    ) -> GenerateResponse:
        """Generate response with automatic retry logic"""
        
        # Use defaults from config if not specified
        temperature = temperature or self.config_manager.config.default_temperature
        max_tokens = max_tokens or self.config_manager.config.default_max_tokens
        retry_config = retry_config or RetryConfig()
        
        # Check context usage before making request
        context_usage = self._check_context_usage(messages, model)
        if context_usage["usage_percentage"] > 90:
            if self.logger:
                self.logger.log("WARNING", f"Context usage at {context_usage['usage_percentage']:.1f}%")
        
        # Get provider for error handling
        provider_name = self._get_provider_for_model(model)[0]
        
        # Define the generation function that will be retried
        # Note: We need to use BaseUnifiedLLM explicitly because super() doesn't work in nested functions
        async def _generate():
            return await BaseUnifiedLLM.generate(
                self,
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                tools=tools,
                tool_choice=tool_choice,
                response_format=response_format,
                **kwargs
            )
        
        try:
            response = await self.error_handler.retry_with_backoff(
                _generate,
                retry_config
            )
            
            # Update model statistics
            self._update_model_stats(model, response)
            
            return response
            
        except Exception as e:
            error = self.error_handler.classify_error(e, provider_name)
            
            if self.logger:
                self.logger.log("ERROR", f"Generation failed: {error.message}")
            
            raise LLMException(error)
    
    def _check_context_usage(self, messages: List[Message], model: str) -> Dict[str, Any]:
        """Check context window usage"""
        # Convert messages to simple format for token estimation
        simple_messages = []
        for msg in messages:
            content_parts = []
            for content in msg.content:
                if content.type == MessageType.TEXT:
                    content_parts.append(content.data)
            if content_parts:
                simple_messages.append({
                    "role": msg.role.value,
                    "content": " ".join(content_parts)
                })
        
        return calculate_context_usage(simple_messages, model)
    
    def _update_model_stats(self, model: str, response: GenerateResponse):
        """Update statistics for model usage"""
        if model not in self._model_stats:
            self._model_stats[model] = {
                "total_requests": 0,
                "total_cost_usd": 0.0,
                "total_input_tokens": 0,
                "total_output_tokens": 0,
                "average_cost_per_request": 0.0,
                "success_rate": 1.0,
                "failures": 0
            }
        
        stats = self._model_stats[model]
        stats["total_requests"] += 1
        stats["total_cost_usd"] += response.cost.total_cost_usd
        stats["total_input_tokens"] += response.usage.input_tokens
        stats["total_output_tokens"] += response.usage.output_tokens
        stats["average_cost_per_request"] = stats["total_cost_usd"] / stats["total_requests"]
    
    async def batch_generate(
        self,
        requests: List[Dict[str, Any]],
        max_concurrent: int = 5
    ) -> List[GenerateResponse]:
        """Generate responses for multiple requests concurrently"""
        
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def _generate_with_semaphore(request):
            async with semaphore:
                return await self.generate_with_retry(**request)
        
        if self.logger:
            self.logger.log("INFO", f"Starting batch generation for {len(requests)} requests")
        
        tasks = [_generate_with_semaphore(req) for req in requests]
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Separate successful responses from exceptions
        successful_responses = []
        for i, response in enumerate(responses):
            if isinstance(response, Exception):
                if self.logger:
                    self.logger.log("ERROR", f"Batch request {i} failed: {str(response)}")
                # Create error response
                error_response = GenerateResponse(
                    content=f"Error: {str(response)}",
                    usage=Usage(input_tokens=0, output_tokens=0),
                    cost=Cost(0, 0, 0, 0),
                    messages=[],
                    finish_reason="error"
                )
                successful_responses.append(error_response)
            else:
                successful_responses.append(response)
        
        if self.logger:
            self.logger.log("INFO", f"Batch generation completed. {len([r for r in responses if not isinstance(r, Exception)])} successful")
        
        return successful_responses
    
    async def compare_models(
        self,
        messages: List[Message],
        models: List[str],
        temperature: float = 0.7,
        **kwargs
    ) -> Dict[str, Any]:
        """Compare responses across multiple models"""
        
        requests = []
        for model in models:
            requests.append({
                "messages": messages,
                "model": model,
                "temperature": temperature,
                **kwargs
            })
        
        responses = await self.batch_generate(requests)
        
        # Create comparison data
        comparison = {
            "models": models,
            "responses": [],
            "cost_analysis": {},
            "performance_analysis": {}
        }
        
        for i, (model, response) in enumerate(zip(models, responses)):
            comparison["responses"].append({
                "model": model,
                "response": response,
                "family": get_model_family(model),
                "content_length": len(response.content),
                "cost_usd": response.cost.total_cost_usd,
                "tokens": {
                    "input": response.usage.input_tokens,
                    "output": response.usage.output_tokens
                }
            })
        
        # Cost analysis
        costs = [r["cost_usd"] for r in comparison["responses"]]
        comparison["cost_analysis"] = compare_model_costs(comparison["responses"])
        
        # Performance analysis
        response_lengths = [len(r["response"].content) for r in comparison["responses"]]
        comparison["performance_analysis"] = {
            "avg_response_length": sum(response_lengths) / len(response_lengths),
            "shortest_response": min(response_lengths),
            "longest_response": max(response_lengths),
            "total_tokens_used": sum(r["tokens"]["input"] + r["tokens"]["output"] for r in comparison["responses"])
        }
        
        return comparison
    
    @asynccontextmanager
    async def conversation_session(
        self, 
        session_id: str, 
        model: str,
        **default_params
    ) -> AsyncGenerator['ConversationSession', None]:
        """Create a conversation session with persistent history"""
        
        session = ConversationSession(
            session_id=session_id,
            model=model,
            llm=self,
            logger=self.logger,
            **default_params
        )
        
        try:
            yield session
        finally:
            # Save session to cache
            self._conversation_cache[session_id] = session.get_history()
    
    def get_model_statistics(self, model: Optional[str] = None) -> Dict[str, Any]:
        """Get usage statistics for models"""
        if model:
            return self._model_stats.get(model, {})
        return self._model_stats.copy()
    
    def estimate_cost(
        self, 
        messages: List[Message], 
        model: str,
        estimated_output_tokens: int = 100
    ) -> Dict[str, float]:
        """Estimate cost before making a request"""
        
        # Estimate input tokens
        total_chars = 0
        for message in messages:
            for content in message.content:
                if content.type == MessageType.TEXT:
                    total_chars += len(content.data)
        
        estimated_input_tokens = estimate_tokens(str(total_chars), model)
        
        # Get pricing for model
        provider_name, provider = self._get_provider_for_model(model)
        
        if hasattr(provider, 'pricing') and model in provider.pricing:
            pricing = provider.pricing[model]
            
            # Calculate estimated costs
            input_cost = (estimated_input_tokens / 1_000_000) * pricing.get("input", 0)
            output_cost = (estimated_output_tokens / 1_000_000) * pricing.get("output", 0)
            total_cost_usd = input_cost + output_cost
            total_cost_inr = total_cost_usd * provider.usd_to_inr
            
            return {
                "estimated_input_tokens": estimated_input_tokens,
                "estimated_output_tokens": estimated_output_tokens,
                "estimated_input_cost_usd": input_cost,
                "estimated_output_cost_usd": output_cost,
                "estimated_total_cost_usd": total_cost_usd,
                "estimated_total_cost_inr": total_cost_inr
            }
        
        return {"error": "Pricing information not available for this model"}


class ConversationSession:
    """Manages a persistent conversation session"""
    
    def __init__(
        self, 
        session_id: str, 
        model: str, 
        llm: EnhancedUnifiedLLM,
        logger=None,
        **default_params
    ):
        self.session_id = session_id
        self.model = model
        self.llm = llm
        self.logger = logger
        self.default_params = default_params
        self.history: List[Message] = []
        self.metadata = {"created_at": asyncio.get_event_loop().time()}
    
    async def send_message(
        self, 
        content: Union[str, List[MessageContent]], 
        role: Role = Role.USER,
        **kwargs
    ) -> GenerateResponse:
        """Send a message and get response"""
        
        # Create message
        if isinstance(content, str):
            message = self.llm.create_message(role, content)
        else:
            message = Message(role=role, content=content)
        
        # Add to history
        self.history.append(message)
        
        # Merge default params with provided params
        params = {**self.default_params, **kwargs}
        
        # Generate response
        response = await self.llm.generate_with_retry(
            messages=self.history,
            model=self.model,
            **params
        )
        
        # Update history with the response messages
        self.history = response.messages
        
        return response
    
    async def send_tool_message(
        self,
        content: str,
        tools: List[Tool],
        tool_functions: Dict[str, Callable],
        **kwargs
    ) -> GenerateResponse:
        """Send a message that can use tools"""
        
        # Add user message to history
        user_message = self.llm.create_message(Role.USER, content)
        self.history.append(user_message)
        
        # Handle tool workflow
        response = await self.llm.handle_tool_workflow(
            messages=self.history,
            model=self.model,
            tools=tools,
            tool_functions=tool_functions,
            **kwargs
        )
        
        # Update history
        self.history = response.messages
        
        return response
    
    def add_system_message(self, content: str):
        """Add a system message to the conversation"""
        system_message = self.llm.create_message(Role.SYSTEM, content)
        # Insert at the beginning if no system message exists
        if not self.history or self.history[0].role != Role.SYSTEM:
            self.history.insert(0, system_message)
        else:
            # Replace existing system message
            self.history[0] = system_message
    
    def clear_history(self, keep_system: bool = True):
        """Clear conversation history"""
        if keep_system and self.history and self.history[0].role == Role.SYSTEM:
            system_msg = self.history[0]
            self.history = [system_msg]
        else:
            self.history = []
    
    def get_history(self) -> List[Message]:
        """Get conversation history"""
        return self.history.copy()
    
    def get_cost_summary(self) -> Dict[str, float]:
        """Get cost summary for this session"""
        # This would need to be tracked during the session
        # For now, return placeholder
        return {
            "total_cost_usd": 0.0,
            "total_cost_inr": 0.0,
            "total_messages": len(self.history)
        }
    
    def export_conversation(self, format: str = "json") -> str:
        """Export conversation in specified format"""
        if format == "json":
            data = {
                "session_id": self.session_id,
                "model": self.model,
                "metadata": self.metadata,
                "history": [
                    {
                        "role": msg.role.value,
                        "content": [
                            {
                                "type": content.type.value,
                                "data": content.data,
                                "metadata": content.metadata
                            }
                            for content in msg.content
                        ],
                        "metadata": msg.metadata
                    }
                    for msg in self.history
                ]
            }
            return json.dumps(data, indent=2)
        
        elif format == "markdown":
            lines = [f"# Conversation: {self.session_id}", f"**Model:** {self.model}", ""]
            
            for msg in self.history:
                role_name = msg.role.value.title()
                lines.append(f"## {role_name}")
                
                for content in msg.content:
                    if content.type == MessageType.TEXT:
                        lines.append(content.data)
                    elif content.type == MessageType.TOOL_USE:
                        tool_use = content.data
                        lines.append(f"**Tool Call:** {tool_use.name}")
                        lines.append(f"```json\n{json.dumps(tool_use.input, indent=2)}\n```")
                    elif content.type == MessageType.TOOL_RESULT:
                        tool_result = content.data
                        lines.append(f"**Tool Result:** {tool_result.content}")
                
                lines.append("")
            
            return "\n".join(lines)
        
        else:
            raise ValueError(f"Unsupported export format: {format}")


# Advanced usage example
async def advanced_example():
    """Advanced usage example with enhanced features"""
    
    # Initialize enhanced wrapper
    llm = EnhancedUnifiedLLM()
    
    # Example 1: Conversation session
    async with llm.conversation_session("user_123", "claude-3-5-sonnet-latest") as session:
        session.add_system_message("You are a helpful programming tutor.")
        
        response1 = await session.send_message("Explain Python decorators")
        print(f"Response 1: {response1.content[:100]}...")
        
        response2 = await session.send_message("Can you give me a practical example?")
        print(f"Response 2: {response2.content[:100]}...")
        
        # Export conversation
        markdown_export = session.export_conversation("markdown")
        print("Exported conversation:", markdown_export[:200], "...")
    
    # Example 2: Model comparison
    messages = [llm.create_message(Role.USER, "Write a haiku about programming")]
    
    comparison = await llm.compare_models(
        messages=messages,
        models=["claude-3-5-sonnet-latest", "gpt-4.1", "gemini-2.0-flash"],
        temperature=0.8
    )
    
    print("Model Comparison Results:")
    for response_data in comparison["responses"]:
        model = response_data["model"]
        cost = response_data["cost_usd"]
        print(f"  {model}: ${cost:.6f} USD")
    
    # Example 3: Cost estimation
    test_messages = [
        llm.create_message(Role.SYSTEM, "You are a creative writing assistant."),
        llm.create_message(Role.USER, "Write a short story about a robot learning to love.")
    ]
    
    cost_estimate = llm.estimate_cost(test_messages, "gpt-4.1", estimated_output_tokens=500)
    print(f"Estimated cost: ${cost_estimate.get('estimated_total_cost_usd', 0):.6f} USD")
    
    # Example 4: Batch processing
    batch_requests = [
        {
            "messages": [llm.create_message(Role.USER, f"Summarize the benefits of {topic}")],
            "model": "gpt-4.1-mini",
            "max_tokens": 100
        }
        for topic in ["exercise", "reading", "meditation", "learning new skills"]
    ]
    
    batch_responses = await llm.batch_generate(batch_requests, max_concurrent=2)
    print(f"Processed {len(batch_responses)} batch requests")
    
    # Example 5: Statistics
    stats = llm.get_model_statistics()
    for model, model_stats in stats.items():
        print(f"{model}: {model_stats['total_requests']} requests, ${model_stats['total_cost_usd']:.4f} total cost")


if __name__ == "__main__":
    asyncio.run(advanced_example())