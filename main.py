"""Agent 服务入口 — FastAPI REST + SSE 流式接口"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pathlib import Path

from dify_agent.agent import get_agent
from dify_agent.config import config
from dify_agent.tools import registry

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    mode_label = "Dify 代理" if config.agent.mode == "dify" else "独立 LLM (Function Calling)"
    logger.info(f"Agent 服务启动中... 运行模式: {mode_label}")
    agent = await get_agent()
    logger.info(f"Agent [{agent.name}] 已就绪 — {agent.description}")
    yield
    await agent.close()
    logger.info("Agent 服务已关闭")


app = FastAPI(
    title="Dify Agent",
    description=config.agent.description,
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 静态文件
_web_dir = Path(__file__).parent / "web"
app.mount("/static", StaticFiles(directory="web"), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    return (_web_dir / "index.html").read_text(encoding="utf-8")


# ─── 请求模型 ──────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str = Field(..., description="用户消息")
    user_id: str = Field(default="default-user")
    conversation_id: str = Field(default="")
    inputs: dict = Field(default_factory=dict)
    stream: bool = Field(default=True)


class ToolRequest(BaseModel):
    name: str = Field(..., description="工具名称")
    params: dict = Field(default_factory=dict)


class FeedbackRequest(BaseModel):
    message_id: str
    rating: str
    content: str = ""
    user_id: str = "default-user"


# ─── API 路由 ──────────────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "name": config.agent.name,
        "description": config.agent.description,
        "version": "2.0.0",
        "mode": config.agent.mode,
        "model": config.llm.model if config.agent.mode == "llm" else "Dify",
        "endpoints": {
            "chat": "/api/chat",
            "tools": "/api/tools",
            "conversations": "/api/conversations",
            "health": "/api/health",
        },
    }


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "mode": config.agent.mode,
        "model": config.llm.model,
    }


@app.post("/api/chat")
async def chat(req: ChatRequest):
    """对话接口 — 支持流式和非流式"""
    agent = await get_agent()

    if req.stream:
        async def generate():
            async for text in agent.chat_stream(
                message=req.message,
                user_id=req.user_id,
                conversation_id=req.conversation_id,
                inputs=req.inputs,
            ):
                yield text

        return StreamingResponse(
            generate(),
            media_type="text/plain; charset=utf-8",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    else:
        result = await agent.chat(
            message=req.message,
            user_id=req.user_id,
            conversation_id=req.conversation_id,
            inputs=req.inputs,
        )
        return result


@app.get("/api/tools")
async def list_tools():
    return {"tools": registry.get_definitions()}


@app.post("/api/tools/execute")
async def execute_tool(req: ToolRequest):
    agent = await get_agent()
    result = await agent.execute_tool(req.name, **req.params)
    return {"tool": req.name, "result": result}


@app.get("/api/conversations")
async def list_conversations(user_id: str = "default-user", limit: int = 20):
    agent = await get_agent()
    try:
        if agent.mode == "dify":
            return await agent.client.get_conversations(user_id, limit)
        else:
            return agent.get_conversations(user_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/conversations/{conversation_id}/messages")
async def get_messages(
    conversation_id: str,
    user_id: str = "default-user",
    limit: int = 50,
):
    agent = await get_agent()
    try:
        if agent.mode == "dify":
            return await agent.client.get_messages(conversation_id, user_id, limit)
        else:
            return agent.get_messages(conversation_id, user_id, limit)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    user_id: str = "default-user",
):
    agent = await get_agent()
    try:
        if agent.mode == "dify":
            return await agent.client.delete_conversation(conversation_id, user_id)
        else:
            return agent.delete_conversation(conversation_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/feedback")
async def message_feedback(req: FeedbackRequest):
    agent = await get_agent()
    if agent.mode == "dify":
        try:
            return await agent.client.message_feedback(
                message_id=req.message_id,
                rating=req.rating,
                user=req.user_id,
                content=req.content,
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
    return {"result": "ok", "note": "独立模式下反馈仅作记录"}


# ─── 启动 ─────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=config.agent.host,
        port=config.agent.port,
        reload=config.agent.debug,
    )
