"""Agent 工具系统 — 可扩展的自定义工具集合"""
import json
import logging
from datetime import datetime
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class ToolRegistry:
    """工具注册中心 — 管理 Agent 所有可用工具"""

    def __init__(self):
        self._tools: dict[str, dict] = {}

    def register(
        self,
        name: str,
        func: callable,
        description: str,
        parameters: dict,
    ):
        """注册一个工具"""
        self._tools[name] = {
            "name": name,
            "func": func,
            "description": description,
            "parameters": parameters,
        }
        logger.info(f"工具已注册: {name}")

    def get_definitions(self) -> list[dict]:
        """获取所有工具定义（用于 Dify 自定义工具）"""
        return [
            {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["parameters"],
            }
            for t in self._tools.values()
        ]

    async def execute(self, name: str, **kwargs) -> Any:
        """执行指定工具"""
        tool = self._tools.get(name)
        if not tool:
            return {"error": f"工具 '{name}' 不存在"}
        try:
            result = tool["func"](**kwargs)
            # 支持异步函数
            import asyncio
            if asyncio.iscoroutine(result):
                result = await result
            return result
        except Exception as e:
            logger.error(f"工具执行失败 [{name}]: {e}")
            return {"error": str(e)}


# ─── 内置工具 ──────────────────────────────────────────────────

async def tool_search_web(query: str, max_results: int = 5) -> dict:
    """网页搜索（使用 DuckDuckGo）"""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                "https://api.duckduckgo.com/",
                params={"q": query, "format": "json", "no_html": 1},
            )
            data = resp.json()
            results = []
            for item in data.get("RelatedTopics", [])[:max_results]:
                if "Text" in item:
                    results.append({
                        "title": item.get("FirstURL", ""),
                        "snippet": item["Text"],
                    })
            return {"results": results, "count": len(results)}
    except Exception as e:
        return {"error": str(e), "results": []}


def tool_calculate(expression: str) -> dict:
    """安全计算数学表达式"""
    import ast
    import operator

    allowed_ops = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Pow: operator.pow,
        ast.USub: operator.neg,
    }

    def _eval(node):
        if isinstance(node, ast.Constant):
            return node.value
        elif isinstance(node, ast.BinOp):
            left = _eval(node.left)
            right = _eval(node.right)
            op_type = type(node.op)
            if op_type not in allowed_ops:
                raise ValueError(f"不支持的操作: {op_type}")
            return allowed_ops[op_type](left, right)
        elif isinstance(node, ast.UnaryOp):
            operand = _eval(node.operand)
            return allowed_ops[type(node.op)](operand)
        else:
            raise ValueError("表达式包含不支持的内容")

    try:
        tree = ast.parse(expression, mode="eval")
        result = _eval(tree.body)
        return {"expression": expression, "result": result}
    except Exception as e:
        return {"expression": expression, "error": str(e)}


def tool_get_current_time(timezone: str = "Asia/Shanghai") -> dict:
    """获取当前时间"""
    from datetime import timezone as tz_mod, timedelta
    now = datetime.now(tz_mod.utc)
    # 简单时区处理
    tz_map = {
        "Asia/Shanghai": 8,
        "America/New_York": -5,
        "Europe/London": 0,
        "Asia/Tokyo": 9,
    }
    offset = tz_map.get(timezone, 8)
    local = now + timedelta(hours=offset)
    return {
        "datetime": local.strftime("%Y-%m-%d %H:%M:%S"),
        "weekday": local.strftime("%A"),
        "timezone": timezone,
        "timestamp": local.timestamp(),
    }


def tool_format_json(data: str) -> dict:
    """格式化 JSON 字符串"""
    try:
        parsed = json.loads(data)
        formatted = json.dumps(parsed, ensure_ascii=False, indent=2)
        return {"success": True, "formatted": formatted, "parsed": parsed}
    except json.JSONDecodeError as e:
        return {"success": False, "error": str(e)}


# ─── 注册所有内置工具 ──────────────────────────────────────────

registry = ToolRegistry()

registry.register(
    name="search_web",
    func=tool_search_web,
    description="搜索互联网获取实时信息",
    parameters={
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
)

registry.register(
    name="calculate",
    func=tool_calculate,
    description="执行数学计算",
    parameters={
        "type": "object",
        "properties": {
            "expression": {
                "type": "string",
                "description": "数学表达式，例如: 2 + 3 * 4",
            },
        },
        "required": ["expression"],
    },
)

registry.register(
    name="get_current_time",
    func=tool_get_current_time,
    description="获取当前日期时间",
    parameters={
        "type": "object",
        "properties": {
            "timezone": {
                "type": "string",
                "description": "时区，如 Asia/Shanghai",
                "default": "Asia/Shanghai",
            },
        },
    },
)

registry.register(
    name="format_json",
    func=tool_format_json,
    description="格式化 JSON 字符串",
    parameters={
        "type": "object",
        "properties": {
            "data": {"type": "string", "description": "JSON 字符串"},
        },
        "required": ["data"],
    },
)
