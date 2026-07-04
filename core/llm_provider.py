"""
core/llm_provider.py
---------------------
Thin abstraction so the app can run on either free LLM API:

  - Groq   (https://console.groq.com)    -> fast, generous free tier, no card needed
  - Gemini (https://aistudio.google.com) -> free tier via Google AI Studio

Pick one via the .env file: LLM_PROVIDER=groq  or  LLM_PROVIDER=gemini
"""

import os


class LLMError(RuntimeError):
    pass


class LLMProvider:
    def __init__(self):
        self.provider = os.getenv("LLM_PROVIDER", "groq").strip().lower()

        if self.provider == "groq":
            api_key = os.getenv("GROQ_API_KEY")
            if not api_key:
                raise LLMError(
                    "GROQ_API_KEY is not set. Get a free key at https://console.groq.com/keys "
                    "and add it to your .env file."
                )
            from groq import Groq
            self._client = Groq(api_key=api_key)
            self._model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

        elif self.provider == "gemini":
            api_key = os.getenv("GOOGLE_API_KEY")
            if not api_key:
                raise LLMError(
                    "GOOGLE_API_KEY is not set. Get a free key at https://aistudio.google.com/apikey "
                    "and add it to your .env file."
                )
            import google.generativeai as genai
            genai.configure(api_key=api_key)
            self._model_name = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
            self._genai = genai

        else:
            raise LLMError(f"Unknown LLM_PROVIDER '{self.provider}'. Use 'groq' or 'gemini'.")

    def complete(self, system_prompt: str, user_prompt: str, temperature: float = 0.1) -> str:
        """Returns the raw text completion from whichever provider is configured."""
        if self.provider == "groq":
            resp = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
            )
            return resp.choices[0].message.content

        else:  # gemini
            model = self._genai.GenerativeModel(
                self._model_name, system_instruction=system_prompt
            )
            resp = model.generate_content(
                user_prompt,
                generation_config={"temperature": temperature},
            )
            return resp.text
