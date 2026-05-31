"""LLM Provider — 统一大模型调用层（OpenAI 兼容接口）"""
import json
import logging
from typing import AsyncGenerator, Optional

from openai import AsyncOpenAI

from dify_agent.config import config

logger = logging.getLogger(__name__)


class LLMProvider:
    """大模型调用封装，支持 OpenAI / DeepSeek / 智谱 / 通义千问 / Ollama 等"""

    def __init__(self):
        self.api_key = config.llm.api_key or "sk-placeholder"
        self.base_url = config.llm.base_url
        self.model = config.llm.model
        self.client = AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
        )
        logger.info(
            f"LLM Provider 初始化: model={self.model}, base_url={self.base_url}"
        )

    async def chat(
        self,
        messages: list[dict],
        tools: Optional[list[dict]] = None,
        temperature: float = 0.7,
    ) -> dict:
        """非流式对话"""
        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            kwargs["tools"] = tools

        resp = await self.client.chat.completions.create(**kwargs)
        choice = resp.choices[0]
        return {
            "content": choice.message.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "name": tc.function.name,
                    "arguments": json.loads(tc.function.arguments),
                }
                for tc in (choice.message.tool_calls or [])
            ],
            "finish_reason": choice.finish_reason,
        }

    async def chat_stream(
        self,
        messages: list[dict],
        tools: Optional[list[dict]] = None,
        temperature: float = 0.7,
    ) -> AsyncGenerator[str, None]:
        """流式对话"""
        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
        }
        if tools:
            kwargs["tools"] = tools

        stream = await self.client.chat.completions.create(**kwargs)
        async for chunk in stream:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                yield delta.content
