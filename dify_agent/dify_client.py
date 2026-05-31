"""Dify API 客户端 — 对接 Dify Chat / Workflow / Knowledge 接口"""
import json
import logging
from typing import AsyncGenerator, Optional

import httpx

from dify_agent.config import config

logger = logging.getLogger(__name__)


class DifyClient:
    """Dify API 封装客户端"""

    def __init__(self):
        self.base_url = config.dify.api_base_url.rstrip("/")
        self.api_key = config.dify.api_key
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(120.0),
                headers=self.headers,
            )
        return self._client

    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None

    # ─── 对话型应用 (Chat) ─────────────────────────────────────

    async def chat_messages(
        self,
        query: str,
        user: str = "default-user",
        conversation_id: str = "",
        inputs: Optional[dict] = None,
        files: Optional[list] = None,
    ) -> dict:
        """发送阻塞式对话请求 (返回完整结果)"""
        client = await self._get_client()
        payload = {
            "inputs": inputs or {},
            "query": query,
            "response_mode": "blocking",
            "user": user,
        }
        if conversation_id:
            payload["conversation_id"] = conversation_id
        if files:
            payload["files"] = files

        resp = await client.post(
            f"{self.base_url}/v1/chat-messages",
            json=payload,
        )
        resp.raise_for_status()
        return resp.json()

    async def chat_messages_stream(
        self,
        query: str,
        user: str = "default-user",
        conversation_id: str = "",
        inputs: Optional[dict] = None,
        files: Optional[list] = None,
    ) -> AsyncGenerator[str, None]:
        """发送流式对话请求 (SSE)"""
        client = await self._get_client()
        payload = {
            "inputs": inputs or {},
            "query": query,
            "response_mode": "streaming",
            "user": user,
        }
        if conversation_id:
            payload["conversation_id"] = conversation_id
        if files:
            payload["files"] = files

        async with client.stream(
            "POST",
            f"{self.base_url}/v1/chat-messages",
            json=payload,
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line.startswith("data:"):
                    try:
                        chunk = json.loads(line[5:].strip())
                        yield chunk
                    except json.JSONDecodeError:
                        continue

    # ─── Workflow 应用 ─────────────────────────────────────────

    async def run_workflow(
        self,
        inputs: dict,
        user: str = "default-user",
    ) -> dict:
        """执行 Workflow (阻塞模式)"""
        client = await self._get_client()
        payload = {
            "inputs": inputs,
            "response_mode": "blocking",
            "user": user,
        }
        resp = await client.post(
            f"{self.base_url}/v1/workflows/run",
            json=payload,
        )
        resp.raise_for_status()
        return resp.json()

    # ─── 知识库管理 ────────────────────────────────────────────

    async def list_knowledge_bases(
        self, page: int = 1, limit: int = 20
    ) -> dict:
        """列出知识库"""
        client = await self._get_client()
        resp = await client.get(
            f"{self.base_url}/v1/datasets",
            params={"page": page, "limit": limit},
        )
        resp.raise_for_status()
        return resp.json()

    async def upload_file(
        self, file_path: str, user: str = "default-user"
    ) -> dict:
        """上传文件到知识库"""
        client = await self._get_client()
        upload_headers = {"Authorization": f"Bearer {self.api_key}"}
        async with httpx.AsyncClient(headers=upload_headers, timeout=60.0) as uc:
            with open(file_path, "rb") as f:
                files = {"file": (file_path, f)}
                resp = await uc.post(
                    f"{self.base_url}/v1/files/upload",
                    files=files,
                    data={"user": user},
                )
            resp.raise_for_status()
            return resp.json()

    # ─── 对话管理 ──────────────────────────────────────────────

    async def get_conversations(
        self, user: str = "default-user", limit: int = 20
    ) -> dict:
        """获取用户对话列表"""
        client = await self._get_client()
        resp = await client.get(
            f"{self.base_url}/v1/conversations",
            params={"user": user, "limit": limit},
        )
        resp.raise_for_status()
        return resp.json()

    async def get_messages(
        self,
        conversation_id: str,
        user: str = "default-user",
        limit: int = 20,
    ) -> dict:
        """获取对话历史消息"""
        client = await self._get_client()
        resp = await client.get(
            f"{self.base_url}/v1/messages",
            params={
                "conversation_id": conversation_id,
                "user": user,
                "limit": limit,
            },
        )
        resp.raise_for_status()
        return resp.json()

    async def rename_conversation(
        self,
        conversation_id: str,
        name: str,
        user: str = "default-user",
    ) -> dict:
        """重命名对话"""
        client = await self._get_client()
        resp = await client.post(
            f"{self.base_url}/v1/conversations/{conversation_id}/name",
            json={"name": name, "user": user},
        )
        resp.raise_for_status()
        return resp.json()

    async def delete_conversation(
        self,
        conversation_id: str,
        user: str = "default-user",
    ) -> dict:
        """删除对话"""
        client = await self._get_client()
        resp = await client.delete(
            f"{self.base_url}/v1/conversations/{conversation_id}",
            json={"user": user},
        )
        resp.raise_for_status()
        return resp.json()

    # ─── 反馈 ──────────────────────────────────────────────────

    async def message_feedback(
        self,
        message_id: str,
        rating: str,
        user: str = "default-user",
        content: str = "",
    ) -> dict:
        """消息反馈 (like / dislike)"""
        client = await self._get_client()
        resp = await client.post(
            f"{self.base_url}/v1/messages/{message_id}/feedbacks",
            json={"rating": rating, "user": user, "content": content},
        )
        resp.raise_for_status()
        return resp.json()
