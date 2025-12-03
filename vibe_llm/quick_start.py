import asyncio
from llm_wrapper import UnifiedLLM, Role
from dotenv import load_dotenv
load_dotenv()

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
        model="o4-mini", #"gemini-2.5-flash-preview-05-20", #"gemini-2.0-flash", #"gpt-4o-mini", # "gemini-2.0-flash", # "claude-3-5-sonnet-latest",  # or "gpt-4o-mini" or 
        temperature=0.7,  # This should be ignored for o4-mini
        max_tokens=1000
    )
    
    print(f"Response: {response.content}")
    print(f"Cost: ${response.cost.total_cost_usd:.6f} USD")
    print(f"Cost: {response.cost.total_cost_inr:.6f} INR")
    print(f"Model: {response.model_used}")
    print(f"Finish Reason: {response.finish_reason}")
    print(f"Tokens: {response.usage.input_tokens} → {response.usage.output_tokens}")

if __name__ == "__main__":
    asyncio.run(main())