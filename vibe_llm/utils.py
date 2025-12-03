"""Utility functions for the LLM unified wrapper."""

from typing import Dict, Any, List, Optional
import re
import json


def estimate_tokens(text: str) -> int:
    """
    Rough estimation of token count for text.
    This is a simple approximation - actual tokenization varies by model.
    """
    # Simple approximation: ~4 characters per token on average
    return max(1, len(text) // 4)


def format_cost_display(cost: float, currency: str = "USD") -> str:
    """Format cost for display."""
    if cost < 0.01:
        return f"<{currency} 0.01"
    return f"{currency} {cost:.4f}"


def get_model_context_limit(model: str) -> int:
    """Get the context window limit for a given model."""
    model_lower = model.lower()
    
    # OpenAI models
    if "gpt-4o" in model_lower:
        return 128000
    elif "gpt-4" in model_lower:
        return 128000
    elif "gpt-3.5" in model_lower:
        return 16385
    elif "o1" in model_lower or "o3" in model_lower:
        return 200000
    
    # Anthropic models
    elif "claude-3" in model_lower or "claude-opus" in model_lower or "claude-sonnet" in model_lower or "claude-haiku" in model_lower:
        return 200000
    
    # Google models
    elif "gemini-2" in model_lower:
        return 1000000
    elif "gemini-1.5-pro" in model_lower:
        return 2000000
    elif "gemini-1.5-flash" in model_lower:
        return 1000000
    elif "gemini" in model_lower:
        return 32000
    
    # Default fallback
    return 128000


def calculate_context_usage(messages: List[Any], model: str) -> Dict[str, Any]:
    """Calculate context window usage statistics."""
    # Get max context for the model
    max_context = get_model_context_limit(model)
    
    total_tokens = 0
    for message in messages:
        if hasattr(message, 'content'):
            content = message.content
            if isinstance(content, str):
                total_tokens += estimate_tokens(content)
            elif isinstance(content, list):
                for item in content:
                    if hasattr(item, 'data') and isinstance(item.data, str):
                        total_tokens += estimate_tokens(item.data)
    
    usage_percentage = (total_tokens / max_context) * 100 if max_context > 0 else 0
    
    return {
        "total_tokens": total_tokens,
        "max_context": max_context,
        "usage_percentage": usage_percentage,
        "remaining_tokens": max(0, max_context - total_tokens)
    }


def get_model_family(model_name: str) -> str:
    """Determine the model family from model name."""
    model_lower = model_name.lower()
    
    if "claude" in model_lower:
        return "anthropic"
    elif "gpt" in model_lower or "o1" in model_lower or "o3" in model_lower:
        return "openai"
    elif "gemini" in model_lower:
        return "gemini"
    else:
        return "unknown"


def compare_model_costs(responses: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compare costs across multiple model responses."""
    if not responses:
        return {}
    
    costs = []
    for response in responses:
        if "cost" in response:
            costs.append({
                "model": response.get("model", "unknown"),
                "cost": response["cost"].get("total_cost_usd", 0)
            })
    
    if not costs:
        return {}
    
    sorted_costs = sorted(costs, key=lambda x: x["cost"])
    
    return {
        "most_economical": sorted_costs[0]["model"],
        "most_expensive": sorted_costs[-1]["model"],
        "cost_range": {
            "min": sorted_costs[0]["cost"],
            "max": sorted_costs[-1]["cost"]
        },
        "all_costs": costs
    }


def sanitize_tool_input(input_data: Any) -> Any:
    """Sanitize tool input to prevent injection attacks."""
    if isinstance(input_data, str):
        # Remove potentially dangerous characters/patterns
        sanitized = re.sub(r'[<>\"\'&]', '', input_data)
        return sanitized
    elif isinstance(input_data, dict):
        return {k: sanitize_tool_input(v) for k, v in input_data.items()}
    elif isinstance(input_data, list):
        return [sanitize_tool_input(item) for item in input_data]
    else:
        return input_data


def validate_json_schema(data: Any, schema: Dict[str, Any]) -> bool:
    """Simple JSON schema validation."""
    try:
        # This is a basic implementation - for production use jsonschema library
        if schema.get("type") == "object":
            if not isinstance(data, dict):
                return False
            
            required = schema.get("required", [])
            for field in required:
                if field not in data:
                    return False
            
            properties = schema.get("properties", {})
            for key, value in data.items():
                if key in properties:
                    prop_schema = properties[key]
                    if not validate_json_schema(value, prop_schema):
                        return False
        
        elif schema.get("type") == "array":
            if not isinstance(data, list):
                return False
            
            items_schema = schema.get("items", {})
            for item in data:
                if not validate_json_schema(item, items_schema):
                    return False
        
        elif schema.get("type") == "string":
            return isinstance(data, str)
        
        elif schema.get("type") == "number":
            return isinstance(data, (int, float))
        
        elif schema.get("type") == "integer":
            return isinstance(data, int)
        
        elif schema.get("type") == "boolean":
            return isinstance(data, bool)
        
        return True
    
    except Exception:
        return False