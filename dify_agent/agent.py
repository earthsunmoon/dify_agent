"""Agent 核心 — 支持独立 LLM 模式（Function Calling）和 Dify 代理模式"""
import json
import logging
import uuid
from typing import AsyncGenerator, Optional

from dify_agent.config import config
from dify_agent.dify_client import DifyClient
from dify_agent.llm import LLMProvider
from dify_agent.tools import registry

logger = logging.getLogger(__name__)


class ConversationStore:
    """对话内存存储 — 独立模式下管理多轮对话历史"""

    def __init__(self):
        self._conversations: dict[str, list[dict]] = {}
        self._meta: dict[str, dict] = {}

    def get(self, conv_id: str) -> list[dict]:
        if conv_id not in self._conversations:
            self._conversations[conv_id] = []
            self._meta[conv_id] = {"name": "新对话", "created_at": ""}
        return self._conversations[conv_id]

    def append(self, conv_id: str, role: str, content: str):
        self.get(conv_id).append({"role": role, "content": content})

    def delete(self, conv_id: str):
        self._conversations.pop(conv_id, None)
        self._meta.pop(conv_id, None)

    def list_ids(self) -> list[str]:
        return list(self._conversations.keys())

    def get_meta(self, conv_id: str) -> dict:
        return self._meta.get(conv_id, {})

    def set_name(self, conv_id: str, name: str):
        self._meta[conv_id]["name"] = name


class Agent:
    """智能 Agent — 自动选择运行模式"""

    # 工具名称到 Function Calling 参数格式的映射
    TOOL_OPENAI_MAP = {
        "search_web": {
            "type": "function",
            "function": {
                "name": "search_web",
                "description": "搜索互联网获取实时信息",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "搜索关键词"},
                        "max_results": {
                            "type": "integer",
                            "description": "最大返回结果数",
                            "default": 5,
                        },
                    },
                    "required": ["query"],
                },
            },
        },
        "calculate": {
            "type": "function",
            "function": {
                "name": "calculate",
                "description": "执行数学计算，支持加减乘除幂运算",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "expression": {
                            "type": "string",
                            "description": "数学表达式，例如: 2 + 3 * 4",
                        },
                    },
                    "required": ["expression"],
                },
            },
        },
        "get_current_time": {
            "type": "function",
            "function": {
                "name": "get_current_time",
                "description": "获取当前日期和时间",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "timezone": {
                            "type": "string",
                            "description": "时区，如 Asia/Shanghai",
                            "default": "Asia/Shanghai",
                        },
                    },
                },
            },
        },
        "format_json": {
            "type": "function",
            "function": {
                "name": "format_json",
                "description": "格式化 JSON 字符串使其可读",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "data": {"type": "string", "description": "JSON 字符串"},
                    },
                    "required": ["data"],
                },
            },
        },
    }

    def __init__(self):
        self.name = config.agent.name
        self.description = config.agent.description
        self.mode = config.agent.mode
        self.system_prompt = config.agent.system_prompt

        # 根据模式初始化
        if self.mode == "dify" and config.dify.api_key:
            self.client = DifyClient()
            logger.info(f"Agent [{self.name}] 运行模式: Dify 代理")
        else:
            self.llm = LLMProvider()
            self.store = ConversationStore()
            logger.info(f"Agent [{self.name}] 运行模式: 独立 LLM (Function Calling)")

    # ─── 对话 ──────────────────────────────────────────────────

    async def chat(
        self,
        message: str,
        user_id: str = "default-user",
        conversation_id: str = "",
        inputs: Optional[dict] = None,
    ) -> dict:
        """阻塞模式对话"""
        if self.mode == "dify":
            return await self.client.chat_messages(
                query=message,
                user=user_id,
                conversation_id=conversation_id,
                inputs=inputs,
            )
        else:
            return await self._chat_llm(message, conversation_id)

    async def chat_stream(
        self,
        message: str,
        user_id: str = "default-user",
        conversation_id: str = "",
        inputs: Optional[dict] = None,
    ) -> AsyncGenerator[str, None]:
        """流式模式对话"""
        if self.mode == "dify":
            async for chunk in self.client.chat_messages_stream(
                query=message,
                user=user_id,
                conversation_id=conversation_id,
                inputs=inputs,
            ):
                event = chunk.get("event", "")
                if event in ("message", "agent_message"):
                    answer = chunk.get("answer", "")
                    if answer:
                        yield answer
                elif event == "message_end":
                    yield f"\n\n[--- 对话ID: {chunk.get('conversation_id', '')} ---]"
                elif event == "error":
                    yield f"\n[错误: {chunk.get('message', '未知错误')}]"
        else:
            async for text in self._chat_llm_stream(message, conversation_id):
                yield text

    # ─── 独立 LLM 模式核心逻辑 ────────────────────────────────

    async def _chat_llm(
        self,
        message: str,
        conversation_id: str,
    ) -> dict:
        """LLM 模式：完整一轮 Function Calling 对话"""
        conv_id = conversation_id or str(uuid.uuid4())
        history = self.store.get(conv_id)

        # 构建消息
        messages = [{"role": "system", "content": self.system_prompt}]
        messages.extend(history)
        messages.append({"role": "user", "content": message})

        # 调用 LLM
        tools = list(self.TOOL_OPENAI_MAP.values())
        resp = await self.llm.chat(messages, tools=tools)

        content = resp["content"]
        tool_calls = resp["tool_calls"]

        # 如果有工具调用，执行工具并让 LLM 总结
        if tool_calls:
            messages.append({
                "role": "assistant",
                "content": content or "",
                "tool_calls": [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {
                            "name": tc["name"],
                            "arguments": json.dumps(tc["arguments"], ensure_ascii=False),
                        },
                    }
                    for tc in tool_calls
                ],
            })
            for tc in tool_calls:
                result = await registry.execute(tc["name"], **tc["arguments"])
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(result, ensure_ascii=False),
                })

            # 二次调用获取最终回复
            final = await self.llm.chat(messages, tools=None)
            content = final["content"]

        # 保存历史
        self.store.append(conv_id, "user", message)
        self.store.append(conv_id, "assistant", content)
        # 自动命名
        if not self.store.get_meta(conv_id).get("name") or self.store.get_meta(conv_id)["name"] == "新对话":
            self.store.set_name(conv_id, message[:20])

        return {
            "answer": content,
            "conversation_id": conv_id,
        }

    async def _chat_llm_stream(
        self,
        message: str,
        conversation_id: str,
    ) -> AsyncGenerator[str, None]:
        """LLM 模式：流式 Function Calling 对话"""
        conv_id = conversation_id or str(uuid.uuid4())
        history = self.store.get(conv_id)

        messages = [{"role": "system", "content": self.system_prompt}]
        messages.extend(history)
        messages.append({"role": "user", "content": message})

        tools = list(self.TOOL_OPENAI_MAP.values())

        # 先做一轮非流式判断是否需要 tool call
        resp = await self.llm.chat(messages, tools=tools)
        content = resp.get("content") or ""
        tool_calls = resp.get("tool_calls") or []

        if tool_calls:
            # 有工具调用
            yield "[正在调用工具...]\n"
            messages.append({
                "role": "assistant",
                "content": content,
                "tool_calls": [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {
                            "name": tc["name"],
                            "arguments": json.dumps(tc["arguments"], ensure_ascii=False),
                        },
                    }
                    for tc in tool_calls
                ],
            })
            for tc in tool_calls:
                yield f"\n[执行工具: {tc['name']}]\n"
                result = await registry.execute(tc["name"], **tc["arguments"])
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(result, ensure_ascii=False),
                })

            yield "\n"
            # 流式输出最终回复
            full_content = ""
            async for chunk in self.llm.chat_stream(messages, tools=None):
                full_content += chunk
                yield chunk
            content = full_content
        elif content:
            yield content
        else:
            yield "[抱歉，未能生成回复，请重试]"

        # 保存历史
        self.store.append(conv_id, "user", message)
        self.store.append(conv_id, "assistant", content)
        if not self.store.get_meta(conv_id).get("name") or self.store.get_meta(conv_id)["name"] == "新对话":
            self.store.set_name(conv_id, message[:20])

        yield f"\n\n[--- 对话ID: {conv_id} ---]"

    # ─── 工具 ──────────────────────────────────────────────────

    async def execute_tool(self, tool_name: str, **kwargs) -> dict:
        return await registry.execute(tool_name, **kwargs)

    def get_tool_definitions(self) -> list[dict]:
        return registry.get_definitions()

    # ─── 对话管理（独立模式）──────────────────────────────────

    def get_conversations(self, user_id: str = "") -> dict:
        """获取对话列表"""
        convs = []
        for cid in self.store.list_ids():
            meta = self.store.get_meta(cid)
            convs.append({
                "id": cid,
                "name": meta.get("name", "新对话"),
            })
        return {"data": convs, "total": len(convs)}

    def get_messages(self, conversation_id: str, user_id: str = "", limit: int = 50) -> dict:
        """获取对话消息"""
        history = self.store.get(conversation_id)
        msgs = []
        for i, msg in enumerate(history):
            msgs.append({
                "id": f"msg-{i}",
                "role": msg["role"] if msg["role"] != "assistant" else "assistant",
                "content": msg["content"],
                "query": msg["content"] if msg["role"] == "user" else "",
                "answer": msg["content"] if msg["role"] == "assistant" else "",
            })
        return {"data": msgs[-limit:]}

    def delete_conversation(self, conversation_id: str) -> dict:
        self.store.delete(conversation_id)
        return {"result": "success"}

    async def close(self):
        if hasattr(self, "client"):
            await self.client.close()


# ─── 全局单例 ───────────────────────────────────────────────

_agent_instance: Optional[Agent] = None


async def get_agent() -> Agent:
    global _agent_instance
    if _agent_instance is None:
        _agent_instance = Agent()
    return _agent_instance
