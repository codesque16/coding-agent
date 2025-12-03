# LLM Unified Wrapper

A comprehensive Python wrapper that provides a unified interface for Anthropic Claude, OpenAI GPT, and Google Gemini models. This library simplifies LLM integration by offering consistent APIs across providers while maintaining full access to provider-specific features.

## 🚀 Features

- **🔗 Unified Interface**: Single API for all three major LLM providers
- **🤖 Auto Provider Detection**: Automatically selects provider based on model name
- **🛠️ Tool Usage**: Consistent function calling across all providers
- **📋 Structured Outputs**: JSON schema validation for all providers
- **🎭 Multi-modal Support**: Images, audio, video (where supported)
- **💰 Cost Tracking**: Automatic cost calculation in USD and INR
- **📝 Conversation Management**: Maintains conversation history in common format
- **🔄 Error Handling**: Robust retry logic and error classification
- **⚡ Async Support**: Full async/await support throughout
- **🎯 Type Safety**: Complete type hints and Pydantic models
- **📊 Analytics**: Usage statistics and model comparison tools

## 📦 Installation

```bash
pip install -r requirements.txt
```

### Prerequisites

- Python 3.8 or higher
- API keys for the providers you want to use

### Environment Setup

```bash
# Set API keys as environment variables
export ANTHROPIC_API_KEY="your-anthropic-api-key"
export OPENAI_API_KEY="your-openai-api-key"
export GOOGLE_API_KEY="your-google-api-key"
```

Or create a `.env` file:
```env
ANTHROPIC_API_KEY=your-anthropic-api-key
OPENAI_API_KEY=your-openai-api-key
GOOGLE_API_KEY=your-google-api-key
```

## 🏗️ Project Structure

```
llm_unified_wrapper/
├── __init__.py                 # Package initialization
├── llm_wrapper.py             # Main unified interface
├── anthropic_handler.py       # Anthropic Claude handler
├── openai_handler.py          # OpenAI GPT handler
├── gemini_handler.py          # Google Gemini handler
├── enhanced_llm_wrapper.py    # Enhanced features
├── error_handling.py          # Error handling utilities
├── config.py                  # Configuration management
├── utils.py                   # Utility functions
├── usage_example.py           # Example usage
├── requirements.txt           # Dependencies
├── setup.py                   # Package setup
└── README.md                  # This file
```

## 🚦 Quick Start

```python
import asyncio
from llm_unified_wrapper import UnifiedLLM, Role

async def main():
    # Initialize the wrapper
    llm = UnifiedLLM()
    
    # Create a simple conversation
    messages = [
        llm.create_message(Role.USER, "Hello, how are you?")
    ]
    
    # Generate response (auto-detects provider from model name)
    response = await llm.generate(
        messages=messages,
        model="claude-3-5-sonnet-latest",  # or "gpt-4.1" or "gemini-2.0-flash"
        temperature=0.7,
        max_tokens=100
    )
    
    print(f"Response: {response.content}")
    print(f"Cost: ${response.cost.total_cost_usd:.6f} USD")
    print(f"Tokens: {response.usage.input_tokens} → {response.usage.output_tokens}")

if __name__ == "__main__":
    asyncio.run(main())
```

## 📖 Basic Usage Examples

### 1. Simple Text Generation

```python
import asyncio
from llm_unified_wrapper import UnifiedLLM, Role

async def simple_generation():
    llm = UnifiedLLM()
    
    messages = [
        llm.create_message(Role.SYSTEM, "You are a helpful AI assistant."),
        llm.create_message(Role.USER, "Explain quantum computing in simple terms.")
    ]
    
    response = await llm.generate(
        messages=messages,
        model="gpt-4.1",
        temperature=0.7,
        max_tokens=200
    )
    
    print(response.content)
```

### 2. Structured Output

```python
async def structured_output_example():
    llm = UnifiedLLM()
    
    # Define JSON schema
    person_schema = {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "age": {"type": "integer"},
            "skills": {"type": "array", "items": {"type": "string"}}
        },
        "required": ["name", "age", "skills"],
        "additionalProperties": False
    }
    
    messages = [
        llm.create_message(Role.USER, "Extract info: John is 30, knows Python and ML")
    ]
    
    response = await llm.generate(
        messages=messages,
        model="gpt-4.1",
        response_format=person_schema
    )
    
    print(response.content)  # JSON formatted output
```

### 3. Tool Usage

```python
async def tool_usage_example():
    llm = UnifiedLLM()
    
    # Define a tool
    def get_weather(location: str) -> str:
        return f"Weather in {location}: 22°C, sunny"
    
    weather_tool = llm.create_tool(
        name="get_weather",
        description="Get current weather for a location",
        parameters={
            "type": "object",
            "properties": {
                "location": {"type": "string", "description": "City name"}
            },
            "required": ["location"],
            "additionalProperties": False
        }
    )
    
    messages = [
        llm.create_message(Role.USER, "What's the weather like in Paris?")
    ]
    
    response = await llm.handle_tool_workflow(
        messages=messages,
        model="claude-3-5-sonnet-latest",
        tools=[weather_tool],
        tool_functions={"get_weather": get_weather}
    )
    
    print(response.content)
```

### 4. Multi-modal Input (Images)

```python
async def multimodal_example():
    llm = UnifiedLLM()
    
    # Create message with text and image
    image_content = [
        llm.create_text_content("What's in this image?"),
        llm.create_image_content("data:image/jpeg;base64,/9j/4AAQ...")  # Your base64 image
    ]
    
    messages = [
        llm.create_message(Role.USER, image_content)
    ]
    
    response = await llm.generate(
        messages=messages,
        model="gpt-4o",  # Vision-capable model
        max_tokens=200
    )
    
    print(response.content)
```

## 🔧 Advanced Features

### Enhanced Wrapper with Retry Logic

```python
from llm_unified_wrapper.enhanced_llm_wrapper import EnhancedUnifiedLLM
from llm_unified_wrapper.error_handling import RetryConfig

async def advanced_example():
    llm = EnhancedUnifiedLLM()
    
    # Custom retry configuration
    retry_config = RetryConfig(
        max_retries=5,
        base_delay=2.0,
        max_delay=30.0
    )
    
    response = await llm.generate_with_retry(
        messages=[llm.create_message(Role.USER, "Hello!")],
        model="gpt-4.1",
        retry_config=retry_config
    )
    
    print(response.content)
```

### Conversation Sessions

```python
async def conversation_session_example():
    llm = EnhancedUnifiedLLM()
    
    async with llm.conversation_session("user_123", "claude-3-5-sonnet-latest") as session:
        session.add_system_message("You are a helpful coding assistant.")
        
        response1 = await session.send_message("Explain Python decorators")
        print("Response 1:", response1.content[:100], "...")
        
        response2 = await session.send_message("Show me an example")
        print("Response 2:", response2.content[:100], "...")
        
        # Export conversation
        markdown = session.export_conversation("markdown")
        print("Conversation exported to markdown")
```

### Model Comparison

```python
async def model_comparison_example():
    llm = EnhancedUnifiedLLM()
    
    messages = [llm.create_message(Role.USER, "Write a haiku about AI")]
    
    comparison = await llm.compare_models(
        messages=messages,
        models=["claude-3-5-sonnet-latest", "gpt-4.1", "gemini-2.0-flash"],
        temperature=0.8
    )
    
    print("Cost Analysis:")
    for response_data in comparison["responses"]:
        model = response_data["model"]
        cost = response_data["cost_usd"]
        print(f"  {model}: ${cost:.6f} USD")
    
    print(f"Most economical: {comparison['cost_analysis']['most_economical']}")
    print(f"Most expensive: {comparison['cost_analysis']['most_expensive']}")
```

### Batch Processing

```python
async def batch_processing_example():
    llm = EnhancedUnifiedLLM()
    
    # Create multiple requests
    topics = ["AI", "blockchain", "quantum computing", "robotics"]
    requests = [
        {
            "messages": [llm.create_message(Role.USER, f"Explain {topic} in 50 words")],
            "model": "gpt-4.1-mini",
            "max_tokens": 100
        }
        for topic in topics
    ]
    
    # Process in parallel
    responses = await llm.batch_generate(requests, max_concurrent=2)
    
    for topic, response in zip(topics, responses):
        print(f"{topic}: {response.content[:50]}...")
```

## 🎯 Supported Models

### Anthropic Claude
- `claude-opus-4-20250514` - Most powerful model
- `claude-sonnet-4-20250514` - Balanced performance
- `claude-3-7-sonnet-latest` - Fast and capable
- `claude-3-5-sonnet-latest` - Great for most tasks
- `claude-3-5-haiku-latest` - Fast and economical

### OpenAI
- `gpt-4.1`, `gpt-4.1-mini`, `gpt-4.1-nano` - Latest GPT series
- `gpt-4o`, `gpt-4o-mini` - Optimized models
- `o1`, `o3`, `o4-mini` - Reasoning models
- `gpt-4`, `gpt-3.5-turbo` - Legacy models

### Google Gemini
- `gemini-2.5-flash-preview` - Latest with thinking
- `gemini-2.0-flash` - Fast and efficient
- `gemini-1.5-pro` - Most capable
- `gemini-1.5-flash` - Balanced option
- `imagen-3.0-generate-002` - Image generation
- `veo-2.0-generate-001` - Video generation

## 💰 Cost Tracking

The wrapper automatically calculates costs for all requests:

```python
response = await llm.generate(...)

print(f"Input cost: ${response.cost.input_cost_usd:.6f}")
print(f"Output cost: ${response.cost.output_cost_usd:.6f}")
print(f"Total cost: ${response.cost.total_cost_usd:.6f} USD")
print(f"Total cost: ₹{response.cost.total_cost_inr:.4f} INR")

# Token usage
print(f"Input tokens: {response.usage.input_tokens}")
print(f"Output tokens: {response.usage.output_tokens}")
if response.usage.reasoning_tokens:
    print(f"Reasoning tokens: {response.usage.reasoning_tokens}")
```

## 🔧 Configuration

### Using Configuration Files

Create `llm_config.json`:

```json
{
  "default_temperature": 0.7,
  "default_max_tokens": 1024,
  "usd_to_inr_rate": 83.0,
  "max_tool_rounds": 5,
  "anthropic": {
    "timeout": 60,
    "max_retries": 3,
    "default_model": "claude-3-5-sonnet-latest"
  },
  "openai": {
    "timeout": 60,
    "max_retries": 3,
    "default_model": "gpt-4.1"
  },
  "gemini": {
    "timeout": 60,
    "max_retries": 3,
    "default_model": "gemini-2.0-flash"
  }
}
```

```python
from llm_unified_wrapper.config import ConfigManager
from llm_unified_wrapper.enhanced_llm_wrapper import EnhancedUnifiedLLM

config = ConfigManager("llm_config.json")
llm = EnhancedUnifiedLLM(config_manager=config)
```

### Environment Variables

```bash
# Global settings
export LLM_DEFAULT_TEMPERATURE=0.8
export LLM_DEFAULT_MAX_TOKENS=2048
export LLM_USD_TO_INR_RATE=83.5

# Provider settings
export ANTHROPIC_BASE_URL=https://api.anthropic.com
export OPENAI_BASE_URL=https://api.openai.com/v1
```

## 🔧 Error Handling

The wrapper provides comprehensive error handling:

```python
from llm_unified_wrapper.error_handling import LLMException, ErrorType

try:
    response = await llm.generate(...)
except LLMException as e:
    if e.error.error_type == ErrorType.RATE_LIMIT:
        print("Rate limited, waiting...")
        await asyncio.sleep(60)
    elif e.error.error_type == ErrorType.AUTHENTICATION:
        print("Authentication failed, check API key")
    else:
        print(f"Error: {e.error.message}")
```

## 📊 Analytics and Statistics

Track usage across models:

```python
# Get statistics for all models
stats = llm.get_model_statistics()
for model, data in stats.items():
    print(f"{model}:")
    print(f"  Requests: {data['total_requests']}")
    print(f"  Total cost: ${data['total_cost_usd']:.4f}")
    print(f"  Avg cost/request: ${data['average_cost_per_request']:.6f}")

# Get statistics for specific model
gpt4_stats = llm.get_model_statistics("gpt-4.1")
print(f"GPT-4.1 usage: {gpt4_stats}")
```

## 🧪 Testing

Run the test suite:

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest tests/

# Run with coverage
pytest tests/ --cov=llm_unified_wrapper
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/amazing-feature`
3. Make your changes and add tests
4. Ensure all tests pass: `pytest`
5. Commit your changes: `git commit -m 'Add amazing feature'`
6. Push to the branch: `git push origin feature/amazing-feature`
7. Open a Pull Request

### Development Setup

```bash
# Clone the repo
git clone https://github.com/yourusername/llm-unified-wrapper.git
cd llm-unified-wrapper

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install in development mode
pip install -e ".[dev]"

# Run pre-commit hooks
pre-commit install
```

## 📚 API Reference

### Core Classes

- **`UnifiedLLM`**: Main wrapper class
- **`EnhancedUnifiedLLM`**: Enhanced version with advanced features
- **`Message`**: Represents a conversation message
- **`MessageContent`**: Content within a message (text, image, etc.)
- **`Tool`**: Tool/function definition
- **`GenerateResponse`**: Response from generation

### Key Methods

- **`generate()`**: Generate a response
- **`generate_with_retry()`**: Generate with retry logic
- **`handle_tool_workflow()`**: Handle complete tool workflow
- **`batch_generate()`**: Process multiple requests
- **`compare_models()`**: Compare responses across models
- **`conversation_session()`**: Create persistent conversation

## 🔒 Security Considerations

- API keys are loaded from environment variables
- Tool inputs are sanitized to prevent injection attacks
- Content filtering can be enabled via configuration
- Rate limiting is handled automatically

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- [Anthropic](https://anthropic.com) for Claude API
- [OpenAI](https://openai.com) for GPT API  
- [Google](https://ai.google.dev) for Gemini API
- All contributors to this project

## 📞 Support

- 📧 Email: your.email@example.com
- 🐛 Issues: [GitHub Issues](https://github.com/yourusername/llm-unified-wrapper/issues)
- 💬 Discussions: [GitHub Discussions](https://github.com/yourusername/llm-unified-wrapper/discussions)

---

**Made with ❤️ by the LLM Unified Wrapper Team**