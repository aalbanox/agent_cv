import os
import json
from typing import Type, TypeVar, Dict, Any, Optional
from pydantic import BaseModel
from google import genai
from google.genai import types
from groq import Groq

from agente_cv.ports.llm import LLMPort

T = TypeVar("T", bound=BaseModel)

class LLMAdapter(LLMPort):
    """
    Adaptador de LLM que utiliza Groq como principal (rápido)
    y Gemini como respaldo (fallback).
    """

    def __init__(self):
        self.gemini_api_key = os.getenv("GEMINI_API_KEY")
        self.groq_api_key = os.getenv("GROQ_API_KEY")

        self.client_gemini = genai.Client(api_key=self.gemini_api_key) if self.gemini_api_key else None
        self.client_groq = Groq(api_key=self.groq_api_key) if self.groq_api_key else None

    def generar(
        self, 
        prompt: str, 
        esquema: Type[T], 
        system_instruction: Optional[str] = None
    ) -> Dict[str, Any]:
        
        # 1. Intentar con Groq (Modelo Principal por ahora)
        if self.client_groq:
            try:
                json_schema_prompt = (
                    f"{system_instruction or ''}\n\n"
                    f"Responde EXCLUSIVAMENTE en formato JSON que cumpla con este esquema Pydantic: "
                    f"{esquema.model_json_schema()}\n\n"
                    f"Prompt: {prompt}"
                )
                chat_completion = self.client_groq.chat.completions.create(
                    messages=[{"role": "user", "content": json_schema_prompt}],
                    model="openai/gpt-oss-120b",  # <--- MODELO CAMBIADO AQUÍ
                    response_format={"type": "json_object"}
                )
                content = chat_completion.choices[0].message.content
                return json.loads(content)
            except Exception as e:
                print(f"[LLMAdapter] Falló Groq, pasando a respaldo Gemini: {repr(e)}")

        # 2. Respaldo (Fallback) con Gemini
        if self.client_gemini:
            try:
                config = types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=esquema,
                    system_instruction=system_instruction
                )
                response = self.client_gemini.models.generate_content(
                    model="gemini-2.5-flash",  # <--- Modelo estándar de Gemini
                    contents=prompt,
                    config=config
                )
                return json.loads(response.text)
            except Exception as e:
                raise RuntimeError(f"[LLMAdapter] Fallaron tanto Groq como Gemini: {repr(e)}")

        raise ValueError("[LLMAdapter] No se han configurado API keys para Gemini ni para Groq.")