"""Dify Agent 配置管理 — 支持 Dify 模式和独立 LLM 模式"""
import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


@dataclass
class LLMConfig:
    """大模型 API 配置（独立模式，OpenAI 兼容接口）"""
    provider: str = os.getenv("LLM_PROVIDER", "openai")  # openai / deepseek / zhipu / qwen / ollama
    api_key: str = os.getenv("LLM_API_KEY", "")
    base_url: str = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
    model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")


@dataclass
class DifyConfig:
    """Dify API 连接配置"""
    api_base_url: str = os.getenv("DIFY_API_BASE_URL", "https://cloud.dify.ai")
    api_key: str = os.getenv("DIFY_API_KEY", "")


@dataclass
class AgentConfig:
    """Agent 配置"""
    name: str = os.getenv("AGENT_NAME", "智能助手")
    description: str = os.getenv("AGENT_DESCRIPTION", "多功能智能助手，支持搜索、计算、时间查询等")
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8000"))
    debug: bool = os.getenv("DEBUG", "false").lower() == "true"
    # 运行模式: "llm" = 独立 LLM 模式, "dify" = Dify 代理模式
    mode: str = os.getenv("AGENT_MODE", "llm")
    system_prompt: str = os.getenv(
        "SYSTEM_PROMPT",
        "你是一个智能助手，可以调用工具来帮助用户解决问题。"
        "你可以搜索信息、执行数学计算、查询时间、格式化JSON等。"
        "回答时请用中文，简洁清晰。",
    )


@dataclass
class AppConfig:
    """应用总配置"""
    llm: LLMConfig = field(default_factory=LLMConfig)
    dify: DifyConfig = field(default_factory=DifyConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)


config = AppConfig()
