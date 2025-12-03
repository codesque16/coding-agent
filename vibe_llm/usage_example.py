import asyncio
from typing import Dict, Any
from llm_wrapper import UnifiedLLM, Role, MessageType, MessageContent


# Example usage with logger (optional)
from logger_reference import ChatLogger  # Your logging implementation
from dotenv import load_dotenv
load_dotenv()

async def main():
    # Initialize logger (optional)
    logger = ChatLogger("./logs")
    logger.reset_chat()
    
    # Initialize the unified LLM wrapper
    llm = UnifiedLLM(logger=logger)
    
    # Example 1: Basic text generation across different providers
    print("=== Example 1: Basic Text Generation ===")
    
    # Test with different models
    models = [
        "claude-3-5-sonnet-latest",  # Anthropic
        "gpt-4.1",                   # OpenAI
        "gemini-2.0-flash"          # Google
    ]
    
    for model in models:
        try:
            messages = [
                llm.create_message(Role.SYSTEM, "You are a helpful AI assistant."),
                llm.create_message(Role.USER, "Explain quantum computing in simple terms.")
            ]
            
            async with logger.conversation_turn({"model": model}) if logger else None:
                response = await llm.generate(
                    messages=messages,
                    model=model,
                    temperature=0.7,
                    max_tokens=150
                )
                
                print(f"\nModel: {model}")
                print(f"Content: {response.content[:100]}...")
                print(f"Cost: ${response.cost.total_cost_usd:.6f} USD (₹{response.cost.total_cost_inr:.4f} INR)")
                print(f"Tokens: {response.usage.input_tokens} input, {response.usage.output_tokens} output")
                
        except Exception as e:
            print(f"Error with {model}: {str(e)}")
    
    print("\n" + "="*60)
    
    # Example 2: Structured Output
    print("=== Example 2: Structured Output ===")
    
    # Define JSON schema for structured output
    person_schema = {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "age": {"type": "integer"},
            "occupation": {"type": "string"},
            "skills": {
                "type": "array",
                "items": {"type": "string"}
            }
        },
        "required": ["name", "age", "occupation", "skills"],
        "additionalProperties": False
    }
    
    messages = [
        llm.create_message(Role.SYSTEM, "Extract person information and return as JSON."),
        llm.create_message(Role.USER, "John is a 30-year-old software engineer who knows Python, JavaScript, and machine learning.")
    ]
    
    try:
        async with logger.conversation_turn({"example": "structured_output"}) if logger else None:
            response = await llm.generate(
                messages=messages,
                model="gpt-4.1",  # OpenAI supports structured outputs well
                response_format=person_schema,
                temperature=0.1
            )
            
            print(f"Structured Response: {response.content}")
            print(f"Cost: ${response.cost.total_cost_usd:.6f} USD")
            
    except Exception as e:
        print(f"Structured output error: {str(e)}")
    
    print("\n" + "="*60)
    
    # Example 3: Tool Usage
    print("=== Example 3: Tool Usage ===")
    
    # Define tools
    def get_weather(location: str, unit: str = "celsius") -> str:
        """Mock weather function"""
        return f"The weather in {location} is 22°{unit[0].upper()}, sunny with light clouds."
    
    def calculate_tip(bill_amount: float, tip_percentage: float = 15.0) -> Dict[str, float]:
        """Calculate tip and total"""
        tip = bill_amount * (tip_percentage / 100)
        total = bill_amount + tip
        return {"tip": tip, "total": total, "bill": bill_amount}
    
    # Create tool definitions
    weather_tool = llm.create_tool(
        name="get_weather",
        description="Get current weather for a specific location",
        parameters={
            "type": "object",
            "properties": {
                "location": {
                    "type": "string",
                    "description": "City and state/country, e.g. 'San Francisco, CA'"
                },
                "unit": {
                    "type": "string",
                    "enum": ["celsius", "fahrenheit"],
                    "description": "Temperature unit"
                }
            },
            "required": ["location"],
            "additionalProperties": False
        }
    )
    
    tip_tool = llm.create_tool(
        name="calculate_tip",
        description="Calculate tip and total amount for a bill",
        parameters={
            "type": "object",
            "properties": {
                "bill_amount": {
                    "type": "number",
                    "description": "The bill amount in dollars"
                },
                "tip_percentage": {
                    "type": "number",
                    "description": "Tip percentage (default 15%)"
                }
            },
            "required": ["bill_amount"],
            "additionalProperties": False
        }
    )
    
    tools = [weather_tool, tip_tool]
    tool_functions = {
        "get_weather": get_weather,
        "calculate_tip": calculate_tip
    }
    
    messages = [
        llm.create_message(Role.SYSTEM, "You are a helpful assistant that can check weather and calculate tips."),
        llm.create_message(Role.USER, "What's the weather like in Paris? Also, if my dinner bill is $85, what would be a 20% tip?")
    ]
    
    try:
        async with logger.conversation_turn({"example": "tool_usage"}) if logger else None:
            response = await llm.handle_tool_workflow(
                messages=messages,
                model="claude-3-5-sonnet-latest",  # Anthropic is good with tools
                tools=tools,
                tool_functions=tool_functions,
                temperature=0.7
            )
            
            print(f"Tool Response: {response.content}")
            print(f"Cost: ${response.cost.total_cost_usd:.6f} USD")
            print(f"Tool calls made: {len(response.tool_calls) if response.tool_calls else 0}")
            
    except Exception as e:
        print(f"Tool usage error: {str(e)}")
    
    print("\n" + "="*60)
    
    # Example 4: Multi-modal with Images
    print("=== Example 4: Multi-modal (Image Analysis) ===")
    
    # Create a message with both text and image
    image_content = [
        llm.create_text_content("What do you see in this image? Describe it in detail."),
        llm.create_image_content(
            "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD...",  # Your base64 image
            mime_type="image/jpeg"
        )
    ]
    
    messages = [
        llm.create_message(Role.SYSTEM, "You are an expert at analyzing images and providing detailed descriptions."),
        llm.create_message(Role.USER, image_content)
    ]
    
    try:
        # Note: Using a placeholder image, in real usage you'd have actual base64 data
        async with logger.conversation_turn({"example": "multimodal"}) if logger else None:
            # This would work with actual image data
            print("Skipping image analysis example (no actual image data provided)")
            # response = await llm.generate(
            #     messages=messages,
            #     model="gpt-4o",  # Good for vision tasks
            #     max_tokens=200
            # )
            
    except Exception as e:
        print(f"Multi-modal error: {str(e)}")
    
    print("\n" + "="*60)
    
    # Example 5: Advanced Tool Workflow with Error Handling
    print("=== Example 5: Advanced Tool Workflow ===")
    
    def search_database(query: str) -> Dict[str, Any]:
        """Mock database search"""
        if "error" in query.lower():
            raise Exception("Database connection failed")
        return {
            "results": [
                {"id": 1, "title": f"Result for '{query}'", "relevance": 0.95},
                {"id": 2, "title": f"Another result for '{query}'", "relevance": 0.87}
            ],
            "count": 2
        }
    
    def send_email(to: str, subject: str, body: str) -> str:
        """Mock email sending"""
        return f"Email sent successfully to {to} with subject '{subject}'"
    
    search_tool = llm.create_tool(
        name="search_database",
        description="Search the knowledge database for information",
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query string"
                }
            },
            "required": ["query"],
            "additionalProperties": False
        }
    )
    
    email_tool = llm.create_tool(
        name="send_email",
        description="Send an email to a specified recipient",
        parameters={
            "type": "object",
            "properties": {
                "to": {
                    "type": "string",
                    "description": "Email address of recipient"
                },
                "subject": {
                    "type": "string", 
                    "description": "Email subject line"
                },
                "body": {
                    "type": "string",
                    "description": "Email body content"
                }
            },
            "required": ["to", "subject", "body"],
            "additionalProperties": False
        }
    )
    
    advanced_tools = [search_tool, email_tool]
    advanced_functions = {
        "search_database": search_database,
        "send_email": send_email
    }
    
    messages = [
        llm.create_message(Role.SYSTEM, "You are an assistant that can search databases and send emails. Always search before providing information."),
        llm.create_message(Role.USER, "Search for information about 'machine learning algorithms' and then send a summary email to john@example.com")
    ]
    
    try:
        async with logger.conversation_turn({"example": "advanced_workflow"}) if logger else None:
            response = await llm.handle_tool_workflow(
                messages=messages,
                model="gpt-4.1",
                tools=advanced_tools,
                tool_functions=advanced_functions,
                max_tool_rounds=3,
                temperature=0.7
            )
            
            print(f"Advanced Workflow Response: {response.content}")
            print(f"Cost: ${response.cost.total_cost_usd:.6f} USD")
            print(f"Final message count: {len(response.messages)}")
            
    except Exception as e:
        print(f"Advanced workflow error: {str(e)}")
    
    print("\n" + "="*60)
    
    # Example 6: Model Comparison
    print("=== Example 6: Model Comparison ===")
    
    comparison_prompt = "Solve this math problem step by step: If a train travels 120 km in 1.5 hours, what is its average speed in km/h and m/s?"
    
    test_models = [
        ("claude-3-5-sonnet-latest", "Anthropic"),
        ("gpt-4.1", "OpenAI"), 
        ("o4-mini", "OpenAI Reasoning"),
        ("gemini-2.0-flash", "Google")
    ]
    
    results = []
    
    for model, provider in test_models:
        try:
            messages = [
                llm.create_message(Role.USER, comparison_prompt)
            ]
            
            async with logger.conversation_turn({"comparison_model": model}) if logger else None:
                response = await llm.generate(
                    messages=messages,
                    model=model,
                    temperature=0.1,  # Low temperature for consistent math
                    max_tokens=300
                )
                
                results.append({
                    "model": model,
                    "provider": provider,
                    "cost_usd": response.cost.total_cost_usd,
                    "cost_inr": response.cost.total_cost_inr,
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                    "response_length": len(response.content)
                })
                
                print(f"\n{provider} - {model}:")
                print(f"Cost: ${response.cost.total_cost_usd:.6f} USD")
                print(f"Tokens: {response.usage.input_tokens}→{response.usage.output_tokens}")
                print(f"Response: {response.content[:100]}...")
                
        except Exception as e:
            print(f"Error with {model}: {str(e)}")
    
    # Cost comparison
    if results:
        print(f"\n--- Cost Comparison ---")
        sorted_results = sorted(results, key=lambda x: x["cost_usd"])
        for result in sorted_results:
            print(f"{result['model']}: ${result['cost_usd']:.6f} USD (₹{result['cost_inr']:.4f} INR)")
    
    print("\n" + "="*60)
    
    # Show available models
    print("=== Available Models ===")
    available_models = llm.get_available_models()
    for provider, models in available_models.items():
        print(f"\n{provider.upper()}:")
        for model in models[:5]:  # Show first 5 models
            print(f"  - {model}")
        if len(models) > 5:
            print(f"  ... and {len(models) - 5} more")


if __name__ == "__main__":
    asyncio.run(main())