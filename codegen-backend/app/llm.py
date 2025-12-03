import os
from typing import AsyncIterator, List, Dict, Any, Optional
from anthropic import AsyncAnthropic
from openai import AsyncOpenAI
import google.generativeai as genai

class LLMClient:
    def __init__(self, provider: str = "anthropic"):
        self.provider = provider
        
        if provider == "anthropic":
            api_key = os.getenv("ANTHROPIC_API_KEY")
            if not api_key:
                print("Warning: ANTHROPIC_API_KEY not set")
            self.client = AsyncAnthropic(api_key=api_key)
            
        elif provider == "openai":
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                print("Warning: OPENAI_API_KEY not set")
            self.client = AsyncOpenAI(api_key=api_key)
            
        elif provider == "gemini":
            api_key = os.getenv("GEMINI_API_KEY")
            if not api_key:
                print("Warning: GEMINI_API_KEY not set")
            genai.configure(api_key=api_key)
            self.client = genai.GenerativeModel('gemini-2.0-flash-exp')
            
        else:
            raise ValueError(f"Unsupported provider: {provider}")
        
    async def stream(
        self, 
        messages: List[Dict[str, str]], 
        system_prompt: str
    ) -> AsyncIterator[str]:
        """
        Stream text response from the configured provider.
        """
        if self.provider == "anthropic":
            async for token in self._stream_anthropic(messages, system_prompt):
                yield token
        elif self.provider == "openai":
            async for token in self._stream_openai(messages, system_prompt):
                yield token
        elif self.provider == "gemini":
            async for token in self._stream_gemini(messages, system_prompt):
                yield token

    async def _stream_anthropic(self, messages: List[Dict[str, str]], system_prompt: str) -> AsyncIterator[str]:
        async with self.client.messages.stream(
            model="claude-3-5-sonnet-20240620",
            max_tokens=8192,
            system=system_prompt,
            messages=messages,
        ) as stream:
            async for text in stream.text_stream:
                yield text

    async def _stream_openai(self, messages: List[Dict[str, str]], system_prompt: str) -> AsyncIterator[str]:
        # Convert messages to OpenAI format (system prompt is a message)
        openai_messages = [{"role": "system", "content": system_prompt}] + messages
        
        stream = await self.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=openai_messages,
            stream=True,
            max_tokens=4096
        )
        
        async for chunk in stream:
            if chunk.choices[0].delta.content is not None:
                yield chunk.choices[0].delta.content

    async def _stream_gemini(self, messages: List[Dict[str, str]], system_prompt: str) -> AsyncIterator[str]:
        # Convert messages to Gemini format
        # Gemini expects history + last message. System prompt is set on model init or generate_content
        # For simplicity in this stream wrapper, we'll prepend system prompt or use it as instruction
        
        # Note: Gemini python SDK chat history format is slightly different.
        # It expects [{'role': 'user', 'parts': [...]}, {'role': 'model', 'parts': [...]}]
        
        gemini_history = []
        for msg in messages[:-1]: # All but last
            role = "user" if msg["role"] == "user" else "model"
            gemini_history.append({"role": role, "parts": [msg["content"]]})
            
        last_message = messages[-1]["content"]
        
        # We need to configure the model with system instruction if possible, or prepend it.
        # gemini-1.5-pro supports system_instruction.
        # Re-initializing client here might be inefficient but safest for changing system prompts per request if needed.
        # However, we initialized in __init__. Let's try to use the client we have.
        # Actually, `GenerativeModel` is stateless regarding system prompt unless set in init.
        # Let's re-instantiate or just prepend to the first message if we want to be simple, 
        # but system_instruction is better.
        
        # Let's create a new model instance with the system prompt for this request
        # or just prepend it to the user message if it's the first one.
        # To be proper, let's use system_instruction.
        
        api_key = os.getenv("GEMINI_API_KEY")
        model = genai.GenerativeModel(
            'gemini-2.0-flash-exp',
            system_instruction=system_prompt
        )
        
        chat = model.start_chat(history=gemini_history)
        response = await chat.send_message_async(last_message, stream=True)
        
        async for chunk in response:
            if chunk.text:
                yield chunk.text
