"""
Enhanced logging setup for vibe_llm with IST timezone support and Rich formatting.
"""

import logging
from rich.logging import RichHandler
from rich.console import Console
from datetime import datetime, timezone, timedelta
import time

class LoggerWrapper:
    """
    Wrapper around standard Python logger that converts string level names to numeric levels.
    This maintains compatibility with the existing codebase that uses logger.log("INFO", ...).
    """
    
    def __init__(self, logger):
        self._logger = logger
        self._level_mapping = {
            "DEBUG": logging.DEBUG,
            "INFO": logging.INFO,
            "WARNING": logging.WARNING,
            "ERROR": logging.ERROR,
            "CRITICAL": logging.CRITICAL
        }
    
    def log(self, level, message, *args, **kwargs):
        """
        Log method that accepts both string and numeric levels.
        """
        if isinstance(level, str):
            numeric_level = self._level_mapping.get(level.upper(), logging.INFO)
        else:
            # Ensure level is an integer
            try:
                numeric_level = int(level)
            except (ValueError, TypeError):
                numeric_level = logging.INFO
        
        self._logger.log(numeric_level, message, *args, **kwargs)
    
    def debug(self, message, *args, **kwargs):
        self._logger.debug(message, *args, **kwargs)
    
    def info(self, message, *args, **kwargs):
        self._logger.info(message, *args, **kwargs)
    
    def warning(self, message, *args, **kwargs):
        self._logger.warning(message, *args, **kwargs)
    
    def error(self, message, *args, **kwargs):
        self._logger.error(message, *args, **kwargs)
    
    def critical(self, message, *args, **kwargs):
        self._logger.critical(message, *args, **kwargs)
    
    def exception(self, message, *args, **kwargs):
        self._logger.exception(message, *args, **kwargs)
    
    def setLevel(self, level):
        self._logger.setLevel(level)
    
    def getEffectiveLevel(self):
        return self._logger.getEffectiveLevel()
    
    def isEnabledFor(self, level):
        return self._logger.isEnabledFor(level)
    
    def addHandler(self, handler):
        self._logger.addHandler(handler)
    
    def removeHandler(self, handler):
        self._logger.removeHandler(handler)
    
    def hasHandlers(self):
        return self._logger.hasHandlers()
    
    @property
    def name(self):
        return self._logger.name
    
    @property
    def level(self):
        return self._logger.level
    
    @property
    def propagate(self):
        return self._logger.propagate
    
    @propagate.setter
    def propagate(self, value):
        self._logger.propagate = value

class ISTRichHandler(RichHandler):
    """Custom RichHandler that displays time in Indian Standard Time"""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Create IST timezone (UTC+5:30)
        self.ist_timezone = timezone(timedelta(hours=5, minutes=30))
        # Calculate IST offset in seconds (5.5 hours = 19800 seconds)
        self.ist_offset = 19800
        
        # Configure to show only time, not date
        if hasattr(self, '_log_render'):
            self._log_render.time_format = "[%X]"  # Only time, no date
    
    def emit(self, record):
        """Override emit to adjust timestamp to IST before processing"""
        # Adjust the record's created timestamp to IST
        # Add IST offset to convert from UTC to IST
        original_created = record.created
        record.created = original_created + self.ist_offset
        
        # Call parent's emit method with adjusted timestamp
        try:
            super().emit(record)
        except Exception as e:
            # Fallback in case of any issues
            record.created = original_created
            super().emit(record)
        
        # Restore original timestamp (good practice)
        record.created = original_created

def setup_logging(logger_name="VIBE_LLM"):
    """
    Set up Rich colored logging for the given logger name.
    Only sets up if no handlers are present. Forces color for Docker logs.
    Shows time in Indian Standard Time (IST - UTC+5:30).
    """
    logger = logging.getLogger(logger_name)
    if not logger.hasHandlers():
        logger.setLevel(logging.INFO)
        
        # Create a console that forces terminal colors (works in Docker)
        console = Console(force_terminal=True, width=120)
        
        # Use our custom IST handler instead of the standard RichHandler
        handler = ISTRichHandler(
            console=console,
            show_time=True,
            show_path=True,
            show_level=True,
            rich_tracebacks=True,
        )
        
        # Try to configure time format to show only time, not date
        if hasattr(handler, '_log_render') and handler._log_render:
            handler._log_render.time_format = "[%X]"
        
        # Custom formatter to include logger name
        formatter = logging.Formatter("[%(name)s] %(message)s")
        handler.setFormatter(formatter)
        
        logger.addHandler(handler)
        # Optionally, avoid propagation to root logger if you want only this logger's output
        logger.propagate = False
    
    # Wrap the logger to support string level names
    return LoggerWrapper(logger)

# Create loggers for different components
def get_vibe_llm_logger():
    """Get the main vibe_llm logger."""
    return setup_logging("VIBE_LLM")

def get_provider_logger(provider_name: str):
    """Get a logger for a specific provider (anthropic, openai, gemini)."""
    return setup_logging(f"VIBE_LLM.{provider_name.upper()}")

def get_bridge_logger():
    """Get the bridge server logger."""
    return setup_logging("1XN_BRIDGE")

def get_cli_logger():
    """Get the CLI logger.""" 
    return setup_logging("1XN_CLI")

# Default logger instance
default_logger = get_vibe_llm_logger()