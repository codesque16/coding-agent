#!/usr/bin/env python3
"""
Test CLI for Vibe Orchestrator
================================
Simple command-line interface to test the orchestrator
"""

import asyncio
import sys
import os
import json
import logging
from pathlib import Path

# Add paths
sys.path.append(str(Path(__file__).parent))
sys.path.append(str(Path(__file__).parent.parent / 'vibe_llm'))

from app.vibe_orchestrator import VibeAgenticOrchestrator

logger = logging.getLogger(__name__)


async def main():
    print("=" * 60)
    print("🚀 VIBE ORCHESTRATOR CLI TEST")
    print("=" * 60)
    print()
    
    # Check if sandbox service is running
    sandbox_url = os.getenv("SANDBOX_API_URL", "http://localhost:8194")
    print(f"Sandbox service: {sandbox_url}")
    
    # Check if sandbox is accessible
    try:
        import httpx
        response = httpx.get(f"{sandbox_url}/health", timeout=2.0)
        if response.status_code == 200:
            print("✅ Sandbox service is running")
        else:
            print(f"⚠️  Sandbox service returned status {response.status_code}")
    except Exception as e:
        print(f"⚠️  Warning: Cannot connect to sandbox service: {e}")
        print("   Make sure docker-compose is running:")
        print("   cd .. && docker-compose up -d sandbox")
        print()
    
    # Initialize orchestrator
    print("Initializing orchestrator...")
    orchestrator = VibeAgenticOrchestrator(
        log_file_path="data/logs/test_orchestrator.jsonl"
    )
    print("✅ Orchestrator initialized")
    print()
    
    # Ask if user wants to continue from a previous conversation
    continue_conv = input("Continue from previous conversation? (y/n, default: n): ").strip().lower()
    conversation_history = []
    
    if continue_conv == 'y':
        # Try to load from the last conversation file
        history_file = Path("data/conversations/last_conversation.json")
        if history_file.exists():
            with open(history_file, 'r') as f:
                conversation_history = json.load(f)
            print(f"✅ Loaded {len(conversation_history)} previous messages")
        else:
            print("⚠️  No previous conversation found, starting fresh")
    
    print()
    
    # Select model
    print("Available models:")
    print("1. gpt-4o-mini (default, fast, cheap)")
    print("2. gpt-4o (more capable)")
    print("3. claude-3-5-sonnet-latest (Anthropic)")
    print("4. claude-3-5-haiku-latest (Anthropic, fast)")
    print("5. gemini-2.0-flash (Google)")
    
    model_choice = input("\nSelect model (1-5, default: 1): ").strip()
    model_map = {
        "1": "gpt-4o-mini",
        "2": "gpt-4o",
        "3": "claude-3-5-sonnet-latest",
        "4": "claude-3-5-haiku-latest",
        "5": "gemini-2.0-flash",
        "": "gpt-4o-mini"
    }
    model = model_map.get(model_choice, "gpt-4o-mini")
    print(f"🤖 Using model: {model}")
    print()
    
    # Parameters
    files = {}
    temperature = 0.7
    max_iterations = 5
    
    # Session state
    session_total_cost = 0.0
    session_preview_url = None
    
    # Multi-turn conversation loop
    while True:
        # Get user message
        user_message = input("\n💬 You: ").strip()
        
        if not user_message:
            print("⚠️  Empty message, skipping...")
            continue
        
        # Check for exit commands
        if user_message.lower() in ['exit', 'quit', 'bye', 'q']:
            print("\n👋 Goodbye!")
            break
        
        # Add user message to history
        conversation_history.append({
            "role": "user",
            "content": user_message
        })
        
        print()
        print("=" * 60)
        print("🔄 GENERATING RESPONSE")
        print("=" * 60)
        print()
        
        # Track current turn state
        turn_cost_usd = 0.0
        iteration_count = 0
        tools_called = []
        assistant_response = ""
        
        try:
            # Stream events
            async for event in orchestrator.generate(
                user_message=user_message,
                files=files,
                history=conversation_history[:-1],  # Don't include the message we just added
                model=model,
                temperature=temperature,
                max_iterations=max_iterations
            ):
                event_type = event.get("type")
                data = event.get("data")
            
                # Handle different event types
                if event_type == "status":
                    print(f"📊 {data}")
                    
                elif event_type == "sandbox_created":
                    sandbox_id = data.get("id")
                    print(f"📦 Sandbox created: {sandbox_id}")
                    
                elif event_type == "tool_call":
                    tool_name = data.get("tool")
                    params = data.get("params", {})
                    print(f"\n🔧 Tool Call: {tool_name}")
                    
                    # Show relevant parameters
                    if tool_name == "text_response":
                        print(f"   💬 Message: {params.get('message', '')[:100]}...")
                    elif tool_name in ["create_file", "update_file"]:
                        print(f"   📄 File: {params.get('path')}")
                        print(f"   📝 Content length: {len(params.get('content', ''))} chars")
                    elif tool_name == "read_file":
                        print(f"   📖 Reading: {params.get('path')}")
                    elif tool_name == "execute_bash":
                        print(f"   ⚡ Command: {params.get('command')}")
                    elif tool_name == "list_files":
                        print(f"   📂 Path: {params.get('path')}")
                    
                    tools_called.append(tool_name)
                    
                elif event_type == "tool_result":
                    tool_name = data.get("tool")
                    status = data.get("status")
                    output = data.get("output", "")
                    
                    if status == "success":
                        print(f"   ✅ {tool_name} succeeded")
                        if tool_name == "execute_bash":
                            print(f"      Output: {output[:200]}...")
                        elif tool_name == "read_file":
                            print(f"      Read {len(output)} bytes")
                    else:
                        print(f"   ❌ {tool_name} failed: {output[:100]}")
                    
                elif event_type == "cost_update":
                    iteration = data.get("iteration")
                    input_tokens = data.get("input_tokens")
                    output_tokens = data.get("output_tokens")
                    cost_usd = data.get("cost_usd", 0)
                    cost_inr = data.get("cost_inr", 0)
                    
                    turn_cost_usd += cost_usd
                    session_total_cost += cost_usd
                    iteration_count = iteration
                    
                    print(f"\n💰 Cost Update (Iteration {iteration}):")
                    print(f"   Tokens: {input_tokens} → {output_tokens}")
                    print(f"   Cost: ${cost_usd:.6f} USD (₹{cost_inr:.4f} INR)")
                    print(f"   This turn: ${turn_cost_usd:.6f} USD")
                    print(f"   Session total: ${session_total_cost:.6f} USD")
                    
                elif event_type == "token":
                    # Text content from LLM or tools
                    content = data
                    print(f"💬 {content}")
                    assistant_response += content
                    
                elif event_type == "preview_ready":
                    session_preview_url = data.get("url")
                    print(f"\n🌐 Preview Ready: {session_preview_url}")
                    
                elif event_type == "error":
                    print(f"\n❌ Error: {data}")
                    
                elif event_type == "warning":
                    print(f"\n⚠️  Warning: {data}")
                    
                elif event_type == "done":
                    print("\n✅ Response complete!")
            
            # Add assistant response to history
            if assistant_response:
                conversation_history.append({
                    "role": "assistant",
                    "content": assistant_response
                })
            
            # Save conversation history
            Path("data/conversations").mkdir(parents=True, exist_ok=True)
            with open("data/conversations/last_conversation.json", "w") as f:
                json.dump(conversation_history, f, indent=2)
            
            # Turn summary
            print()
            print("-" * 60)
            print(f"📊 Turn Summary:")
            print(f"   Cost: ${turn_cost_usd:.6f} USD")
            print(f"   Iterations: {iteration_count}")
            if tools_called:
                print(f"   Tools: {', '.join(set(tools_called))}")
            print("-" * 60)
            
        except KeyboardInterrupt:
            print("\n\n⚠️  Interrupted by user")
            break
        except Exception as e:
            print(f"\n\n❌ Error: {e}")
            import traceback
            traceback.print_exc()
            
            # Ask if user wants to continue despite error
            retry = input("\nContinue conversation? (y/n): ").strip().lower()
            if retry != 'y':
                break
    
    # Final Summary
    print()
    print("=" * 60)
    print("📊 SESSION SUMMARY")
    print("=" * 60)
    print(f"Model: {model}")
    print(f"Total messages: {len(conversation_history)}")
    print(f"Total cost: ${session_total_cost:.6f} USD")
    if session_preview_url:
        print(f"Preview URL: {session_preview_url}")
    print()
    
    # Cleanup
    print("Cleaning up...")
    try:
        # Just clean up the dev server if running
        if orchestrator.dev_server_process and orchestrator.active_sandbox:
            try:
                await orchestrator.active_sandbox.kill_process(orchestrator.dev_server_process.id)
                print("✅ Killed dev server process")
            except Exception as e:
                print(f"⚠️  Failed to kill dev server: {e}")
    except Exception as e:
        print(f"⚠️  Cleanup warning: {e}")
    
    print("✅ Done!")


if __name__ == "__main__":
    # Ensure data directories exist
    Path("data/logs").mkdir(parents=True, exist_ok=True)
    
    # Check for API keys
    if not os.getenv("OPENAI_API_KEY") and not os.getenv("ANTHROPIC_API_KEY") and not os.getenv("GOOGLE_API_KEY"):
        print("⚠️  Warning: No API keys found in environment")
        print("Please set at least one of:")
        print("  - OPENAI_API_KEY")
        print("  - ANTHROPIC_API_KEY")
        print("  - GOOGLE_API_KEY")
        print()
    
    # Run
    asyncio.run(main())

