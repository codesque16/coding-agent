"""Configuration management for the LLM unified wrapper."""

from typing import Dict, Any, Optional
from dataclasses import dataclass
import os
import json
from pathlib import Path

try:
    from dotenv import load_dotenv
    DOTENV_AVAILABLE = True
except ImportError:
    DOTENV_AVAILABLE = False


@dataclass
class RetryConfig:
    max_retries: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    backoff_factor: float = 2.0


@dataclass
class ProviderConfig:
    timeout: int = 60
    max_retries: int = 3
    base_url: Optional[str] = None
    api_key: Optional[str] = None


class ConfigManager:
    """Configuration manager for LLM providers."""
    
    def __init__(self, config_file: Optional[str] = None, env_file: Optional[str] = None):
        self.config_file = config_file
        self.env_file = env_file
        self._load_env_file()
        self.config = self._load_config()
    
    def _load_env_file(self):
        """Load environment variables from .env file."""
        if not DOTENV_AVAILABLE:
            return
        
        # Try to load .env file from multiple locations
        env_paths = []
        
        if self.env_file:
            env_paths.append(self.env_file)
        
        # Look for .env in current directory and parent directories
        current_dir = Path.cwd()
        for path in [current_dir] + list(current_dir.parents):
            env_paths.append(path / ".env")
        
        for env_path in env_paths:
            if Path(env_path).exists():
                load_dotenv(env_path)
                print(f"📄 Loaded environment variables from: {env_path}")
                break
    
    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from file or defaults."""
        default_config = {
            "anthropic": {
                "timeout": 60,
                "max_retries": 3,
                "api_key": os.getenv("ANTHROPIC_API_KEY"),
                "base_url": os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
            },
            "openai": {
                "timeout": 60,
                "max_retries": 3,
                "api_key": os.getenv("OPENAI_API_KEY"),
                "base_url": os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
            },
            "gemini": {
                "timeout": 60,
                "max_retries": 3,
                "api_key": os.getenv("GOOGLE_API_KEY")
            },
            "general": {
                "default_temperature": 0.7,
                "default_max_tokens": 4096,
                "usd_to_inr_rate": 83.0
            }
        }
        
        if self.config_file and os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    file_config = json.load(f)
                    # Merge with defaults
                    for provider in default_config:
                        if provider in file_config:
                            default_config[provider].update(file_config[provider])
            except Exception as e:
                print(f"Warning: Could not load config file {self.config_file}: {e}")
        
        return default_config
    
    def get_provider_config(self, provider: str) -> ProviderConfig:
        """Get configuration for a specific provider."""
        provider_config = self.config.get(provider, {})
        return ProviderConfig(
            timeout=provider_config.get("timeout", 60),
            max_retries=provider_config.get("max_retries", 3),
            base_url=provider_config.get("base_url"),
            api_key=provider_config.get("api_key")
        )
    
    def get_general_config(self, key: str, default: Any = None) -> Any:
        """Get general configuration value."""
        return self.config.get("general", {}).get(key, default)


# Default global configuration instance
default_config = ConfigManager()