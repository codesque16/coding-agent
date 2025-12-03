# error_handling.py
"""
Error handling utilities for the LLM Unified Wrapper
"""

from typing import Optional, Dict, Any, Callable
import asyncio
import time
from dataclasses import dataclass
from enum import Enum
import re

class ErrorType(str, Enum):
    API_ERROR = "api_error"
    RATE_LIMIT = "rate_limit"
    INVALID_MODEL = "invalid_model"
    INVALID_REQUEST = "invalid_request"
    AUTHENTICATION = "authentication"
    QUOTA_EXCEEDED = "quota_exceeded"
    NETWORK_ERROR = "network_error"
    TIMEOUT = "timeout"
    UNKNOWN = "unknown"


@dataclass
class LLMError:
    error_type: ErrorType
    message: str
    provider: str
    model: Optional[str] = None
    status_code: Optional[int] = None
    retry_after: Optional[int] = None
    details: Optional[Dict[str, Any]] = None


class LLMException(Exception):
    """Base exception for LLM wrapper errors"""
    
    def __init__(self, error: LLMError):
        self.error = error
        super().__init__(error.message)


class RetryConfig:
    """Configuration for retry logic"""
    
    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        exponential_base: float = 2.0,
        jitter: bool = True
    ):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.jitter = jitter


class ErrorHandler:
    """Centralized error handling for all providers"""
    
    def __init__(self, logger=None):
        self.logger = logger
        
    def classify_error(self, exception: Exception, provider: str) -> LLMError:
        """Classify an exception into our standard error types"""
        
        if provider == "anthropic":
            return self._classify_anthropic_error(exception)
        elif provider == "openai":
            return self._classify_openai_error(exception)
        elif provider == "gemini":
            return self._classify_gemini_error(exception)
        else:
            return LLMError(
                error_type=ErrorType.UNKNOWN,
                message=str(exception),
                provider=provider
            )
    
    def _classify_anthropic_error(self, exception: Exception) -> LLMError:
        """Classify Anthropic-specific errors"""
        error_message = str(exception)
        
        # Check for specific Anthropic error types
        if "rate limit" in error_message.lower():
            return LLMError(
                error_type=ErrorType.RATE_LIMIT,
                message=error_message,
                provider="anthropic"
            )
        elif "authentication" in error_message.lower() or "api key" in error_message.lower():
            return LLMError(
                error_type=ErrorType.AUTHENTICATION,
                message=error_message,
                provider="anthropic"
            )
        elif "model" in error_message.lower() and "not found" in error_message.lower():
            return LLMError(
                error_type=ErrorType.INVALID_MODEL,
                message=error_message,
                provider="anthropic"
            )
        elif hasattr(exception, 'status_code'):
            status_code = exception.status_code
            if status_code == 429:
                return LLMError(
                    error_type=ErrorType.RATE_LIMIT,
                    message=error_message,
                    provider="anthropic",
                    status_code=status_code
                )
            elif status_code == 401:
                return LLMError(
                    error_type=ErrorType.AUTHENTICATION,
                    message=error_message,
                    provider="anthropic",
                    status_code=status_code
                )
            elif status_code == 400:
                return LLMError(
                    error_type=ErrorType.INVALID_REQUEST,
                    message=error_message,
                    provider="anthropic",
                    status_code=status_code
                )
        
        return LLMError(
            error_type=ErrorType.API_ERROR,
            message=error_message,
            provider="anthropic"
        )
    
    def _classify_openai_error(self, exception: Exception) -> LLMError:
        """Classify OpenAI-specific errors"""
        error_message = str(exception)
        
        # Check for specific OpenAI error types
        if "rate limit" in error_message.lower():
            return LLMError(
                error_type=ErrorType.RATE_LIMIT,
                message=error_message,
                provider="openai"
            )
        elif "quota" in error_message.lower() and "exceeded" in error_message.lower():
            return LLMError(
                error_type=ErrorType.QUOTA_EXCEEDED,
                message=error_message,
                provider="openai"
            )
        elif "api key" in error_message.lower() or "authentication" in error_message.lower():
            return LLMError(
                error_type=ErrorType.AUTHENTICATION,
                message=error_message,
                provider="openai"
            )
        elif "model" in error_message.lower() and ("not found" in error_message.lower() or "does not exist" in error_message.lower()):
            return LLMError(
                error_type=ErrorType.INVALID_MODEL,
                message=error_message,
                provider="openai"
            )
        
        return LLMError(
            error_type=ErrorType.API_ERROR,
            message=error_message,
            provider="openai"
        )
    
    def _classify_gemini_error(self, exception: Exception) -> LLMError:
        """Classify Gemini-specific errors"""
        error_message = str(exception)
        
        # Check for specific Gemini error types
        if "quota" in error_message.lower() or "rate limit" in error_message.lower():
            return LLMError(
                error_type=ErrorType.RATE_LIMIT,
                message=error_message,
                provider="gemini"
            )
        elif "api key" in error_message.lower() or "authentication" in error_message.lower():
            return LLMError(
                error_type=ErrorType.AUTHENTICATION,
                message=error_message,
                provider="gemini"
            )
        elif "model" in error_message.lower() and "not found" in error_message.lower():
            return LLMError(
                error_type=ErrorType.INVALID_MODEL,
                message=error_message,
                provider="gemini"
            )
        
        return LLMError(
            error_type=ErrorType.API_ERROR,
            message=error_message,
            provider="gemini"
        )
    
    def should_retry(self, error: LLMError) -> bool:
        """Determine if an error should trigger a retry"""
        retryable_errors = {
            ErrorType.RATE_LIMIT,
            ErrorType.NETWORK_ERROR,
            ErrorType.TIMEOUT,
            ErrorType.API_ERROR  # Some API errors are transient
        }
        return error.error_type in retryable_errors
    
    async def retry_with_backoff(
        self,
        func: Callable,
        retry_config: RetryConfig,
        *args,
        **kwargs
    ):
        """Retry a function with exponential backoff"""
        
        last_exception = None
        
        for attempt in range(retry_config.max_retries + 1):
            try:
                return await func(*args, **kwargs)
            
            except Exception as e:
                last_exception = e
                
                if attempt == retry_config.max_retries:
                    # Last attempt, don't retry
                    break
                
                # Classify the error
                provider = kwargs.get('provider', 'unknown')
                error = self.classify_error(e, provider)
                
                if not self.should_retry(error):
                    # Don't retry for non-retryable errors
                    break
                
                # Calculate delay
                delay = min(
                    retry_config.base_delay * (retry_config.exponential_base ** attempt),
                    retry_config.max_delay
                )
                
                # Add jitter to prevent thundering herd
                if retry_config.jitter:
                    import random
                    delay *= (0.5 + random.random() * 0.5)
                
                if self.logger:
                    self.logger.log(
                        "WARNING",
                        f"Attempt {attempt + 1} failed: {str(e)}. Retrying in {delay:.2f}s"
                    )
                
                await asyncio.sleep(delay)
        
        # If we get here, all retries failed
        raise last_exception


# utils.py
"""
Utility functions for the LLM Unified Wrapper
"""

import json
import base64
from typing import Any, Dict, List, Optional, Union
from pathlib import Path
import mimetypes


def encode_image_to_base64(image_path: Union[str, Path]) -> str:
    """Encode an image file to base64 string"""
    path = Path(image_path)
    
    if not path.exists():
        raise FileNotFoundError(f"Image file not found: {image_path}")
    
    with open(path, "rb") as image_file:
        encoded = base64.b64encode(image_file.read()).decode('utf-8')
    
    # Detect MIME type
    mime_type, _ = mimetypes.guess_type(str(path))
    if not mime_type or not mime_type.startswith('image/'):
        mime_type = 'image/jpeg'  # Default fallback
    
    return f"data:{mime_type};base64,{encoded}"


def validate_json_schema(data: Any, schema: Dict[str, Any]) -> bool:
    """Validate data against a JSON schema"""
    try:
        import jsonschema
        jsonschema.validate(data, schema)
        return True
    except ImportError:
        # jsonschema not available, skip validation
        return True
    except jsonschema.ValidationError:
        return False


def estimate_tokens(text: str, model: str = "gpt-4") -> int:
    """Rough estimation of token count for text"""
    # Very rough estimation: ~4 characters per token for most models
    # This is not accurate but gives a ballpark figure
    
    # Different models have different tokenization
    if "gpt" in model.lower():
        # GPT models roughly 4 chars per token
        return len(text) // 4
    elif "claude" in model.lower():
        # Claude is similar to GPT
        return len(text) // 4
    elif "gemini" in model.lower():
        # Gemini might be slightly different
        return len(text) // 3.5
    else:
        # Default estimate
        return len(text) // 4


def format_cost_display(cost_usd: float, cost_inr: float) -> str:
    """Format cost for display"""
    return f"${cost_usd:.6f} USD (₹{cost_inr:.4f} INR)"


def truncate_content(content: str, max_length: int = 100, suffix: str = "...") -> str:
    """Truncate content for display purposes"""
    if len(content) <= max_length:
        return content
    return content[:max_length - len(suffix)] + suffix


def extract_json_from_response(response: str) -> Optional[Dict[str, Any]]:
    """Extract JSON from a response that might contain other text"""
    # Try to find JSON in the response
    import re
    
    # Look for JSON objects
    json_pattern = r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}'
    matches = re.findall(json_pattern, response)
    
    for match in matches:
        try:
            return json.loads(match)
        except json.JSONDecodeError:
            continue
    
    # Try parsing the whole response
    try:
        return json.loads(response.strip())
    except json.JSONDecodeError:
        return None


def merge_conversation_history(
    base_messages: List[Dict[str, Any]], 
    new_messages: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """Merge conversation histories, avoiding duplicates"""
    # Simple implementation - just append new messages
    # In a more sophisticated version, you might want to check for duplicates
    return base_messages + new_messages


def calculate_context_usage(messages: List[Dict[str, Any]], model: str) -> Dict[str, int]:
    """Calculate approximate context window usage"""
    total_chars = 0
    
    for message in messages:
        if isinstance(message.get('content'), str):
            total_chars += len(message['content'])
        elif isinstance(message.get('content'), list):
            for content_part in message['content']:
                if isinstance(content_part, dict) and 'text' in content_part:
                    total_chars += len(content_part['text'])
    
    estimated_tokens = estimate_tokens(str(total_chars), model)
    
    # Get context window size for model
    context_windows = {
        # OpenAI models
        "gpt-4.1": 128000,
        "gpt-4o": 128000,
        "o1": 200000,
        "o3": 1000000,
        
        # Anthropic models  
        "claude-3-5-sonnet": 200000,
        "claude-opus-4": 200000,
        
        # Gemini models
        "gemini-2.0-flash": 1000000,
        "gemini-1.5-pro": 2000000,
    }
    
    # Find matching context window
    context_limit = 128000  # Default
    for model_key, limit in context_windows.items():
        if model_key in model:
            context_limit = limit
            break
    
    usage_percentage = (estimated_tokens / context_limit) * 100
    
    return {
        "estimated_tokens": estimated_tokens,
        "context_limit": context_limit,
        "usage_percentage": min(usage_percentage, 100.0),
        "remaining_tokens": max(0, context_limit - estimated_tokens)
    }


def sanitize_tool_input(tool_input: Dict[str, Any]) -> Dict[str, Any]:
    """Sanitize tool input to prevent injection attacks"""
    # Basic sanitization - remove potentially dangerous keys/values
    sanitized = {}
    
    for key, value in tool_input.items():
        # Only allow alphanumeric keys with underscores
        if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', key):
            continue
            
        # Sanitize string values
        if isinstance(value, str):
            # Remove potentially dangerous characters/patterns
            value = re.sub(r'[<>"\']', '', value)
            value = value.strip()
        
        sanitized[key] = value
    
    return sanitized


def get_model_family(model: str) -> str:
    """Get the model family for a given model name"""
    model_lower = model.lower()
    
    if "claude" in model_lower:
        if "opus" in model_lower:
            return "claude-opus"
        elif "sonnet" in model_lower:
            return "claude-sonnet"
        elif "haiku" in model_lower:
            return "claude-haiku"
        else:
            return "claude"
    
    elif "gpt" in model_lower:
        if "4.1" in model_lower:
            return "gpt-4.1"
        elif "4o" in model_lower:
            return "gpt-4o"
        elif "4.5" in model_lower:
            return "gpt-4.5"
        elif "4" in model_lower:
            return "gpt-4"
        elif "3.5" in model_lower:
            return "gpt-3.5"
        else:
            return "gpt"
    
    elif model_lower.startswith(("o1", "o3", "o4")):
        return "openai-reasoning"
    
    elif "gemini" in model_lower:
        if "2.5" in model_lower:
            return "gemini-2.5"
        elif "2.0" in model_lower:
            return "gemini-2.0"
        elif "1.5" in model_lower:
            return "gemini-1.5"
        else:
            return "gemini"
    
    elif "imagen" in model_lower:
        return "imagen"
    
    elif "veo" in model_lower:
        return "veo"
    
    else:
        return "unknown"


def compare_model_costs(responses: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compare costs across multiple model responses"""
    if not responses:
        return {}
    
    costs = [r.get('cost', {}) for r in responses]
    
    # Find min, max, average costs
    usd_costs = [c.get('total_cost_usd', 0) for c in costs]
    
    return {
        "min_cost_usd": min(usd_costs),
        "max_cost_usd": max(usd_costs),
        "avg_cost_usd": sum(usd_costs) / len(usd_costs),
        "total_cost_usd": sum(usd_costs),
        "cost_variance": max(usd_costs) - min(usd_costs),
        "most_expensive": responses[usd_costs.index(max(usd_costs))].get('model'),
        "most_economical": responses[usd_costs.index(min(usd_costs))].get('model')
    }


# config.py
"""
Configuration management for the LLM Unified Wrapper
"""

import os
from typing import Dict, Any, Optional
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ProviderConfig:
    """Configuration for a specific provider"""
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    timeout: int = 60
    max_retries: int = 3
    default_model: Optional[str] = None
    enabled: bool = True


@dataclass
class GlobalConfig:
    """Global configuration for the LLM wrapper"""
    # Provider configurations
    anthropic: ProviderConfig = field(default_factory=ProviderConfig)
    openai: ProviderConfig = field(default_factory=ProviderConfig)
    gemini: ProviderConfig = field(default_factory=ProviderConfig)
    
    # Global settings
    default_temperature: float = 0.7
    default_max_tokens: int = 1024
    enable_logging: bool = True
    log_level: str = "INFO"
    
    # Cost tracking
    usd_to_inr_rate: float = 83.0
    
    # Safety settings
    max_tool_rounds: int = 5
    enable_content_filtering: bool = True
    
    # Performance settings
    enable_caching: bool = True
    cache_ttl: int = 3600  # 1 hour


class ConfigManager:
    """Manages configuration for the LLM wrapper"""
    
    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path or os.getenv("LLM_CONFIG_PATH", "llm_config.json")
        self.config = self._load_config()
    
    def _load_config(self) -> GlobalConfig:
        """Load configuration from file and environment"""
        config = GlobalConfig()
        
        # Load from file if it exists
        config_file = Path(self.config_path)
        if config_file.exists():
            import json
            try:
                with open(config_file, 'r') as f:
                    file_config = json.load(f)
                self._update_config_from_dict(config, file_config)
            except Exception as e:
                print(f"Warning: Could not load config file {self.config_path}: {e}")
        
        # Override with environment variables
        self._load_from_environment(config)
        
        return config
    
    def _update_config_from_dict(self, config: GlobalConfig, config_dict: Dict[str, Any]):
        """Update config object from dictionary"""
        for key, value in config_dict.items():
            if hasattr(config, key):
                if key in ['anthropic', 'openai', 'gemini']:
                    # Update provider config
                    provider_config = getattr(config, key)
                    for provider_key, provider_value in value.items():
                        if hasattr(provider_config, provider_key):
                            setattr(provider_config, provider_key, provider_value)
                else:
                    # Update global config
                    setattr(config, key, value)
    
    def _load_from_environment(self, config: GlobalConfig):
        """Load configuration from environment variables"""
        
        # API Keys
        config.anthropic.api_key = os.getenv("ANTHROPIC_API_KEY")
        config.openai.api_key = os.getenv("OPENAI_API_KEY") 
        config.gemini.api_key = os.getenv("GOOGLE_API_KEY")
        
        # Global settings from environment
        if os.getenv("LLM_DEFAULT_TEMPERATURE"):
            config.default_temperature = float(os.getenv("LLM_DEFAULT_TEMPERATURE"))
        
        if os.getenv("LLM_DEFAULT_MAX_TOKENS"):
            config.default_max_tokens = int(os.getenv("LLM_DEFAULT_MAX_TOKENS"))
        
        if os.getenv("LLM_USD_TO_INR_RATE"):
            config.usd_to_inr_rate = float(os.getenv("LLM_USD_TO_INR_RATE"))
        
        # Provider-specific settings
        if os.getenv("ANTHROPIC_BASE_URL"):
            config.anthropic.base_url = os.getenv("ANTHROPIC_BASE_URL")
        
        if os.getenv("OPENAI_BASE_URL"):
            config.openai.base_url = os.getenv("OPENAI_BASE_URL")
        
        # Disable providers if no API key
        config.anthropic.enabled = bool(config.anthropic.api_key)
        config.openai.enabled = bool(config.openai.api_key)
        config.gemini.enabled = bool(config.gemini.api_key)
    
    def save_config(self):
        """Save current configuration to file"""
        import json
        
        config_dict = {
            "anthropic": {
                "base_url": self.config.anthropic.base_url,
                "timeout": self.config.anthropic.timeout,
                "max_retries": self.config.anthropic.max_retries,
                "default_model": self.config.anthropic.default_model,
                "enabled": self.config.anthropic.enabled
            },
            "openai": {
                "base_url": self.config.openai.base_url,
                "timeout": self.config.openai.timeout,
                "max_retries": self.config.openai.max_retries,
                "default_model": self.config.openai.default_model,
                "enabled": self.config.openai.enabled
            },
            "gemini": {
                "base_url": self.config.gemini.base_url,
                "timeout": self.config.gemini.timeout,
                "max_retries": self.config.gemini.max_retries,
                "default_model": self.config.gemini.default_model,
                "enabled": self.config.gemini.enabled
            },
            "default_temperature": self.config.default_temperature,
            "default_max_tokens": self.config.default_max_tokens,
            "enable_logging": self.config.enable_logging,
            "log_level": self.config.log_level,
            "usd_to_inr_rate": self.config.usd_to_inr_rate,
            "max_tool_rounds": self.config.max_tool_rounds,
            "enable_content_filtering": self.config.enable_content_filtering,
            "enable_caching": self.config.enable_caching,
            "cache_ttl": self.config.cache_ttl
        }
        
        with open(self.config_path, 'w') as f:
            json.dump(config_dict, f, indent=2)
    
    def get_provider_config(self, provider: str) -> ProviderConfig:
        """Get configuration for a specific provider"""
        return getattr(self.config, provider.lower())


# Default global config manager instance
default_config = ConfigManager()