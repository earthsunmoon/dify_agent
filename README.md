# Dify Agent — 智能助手

基于 Function Calling 的多功能智能 Agent，支持**独立 LLM 模式**和 **Dify 代理模式**双模式运行。

## 架构

```
┌─────────────────────────────────────────────────┐
│                 Web Chat UI                     │
│          (HTML / CSS / JavaScript)              │
├─────────────────────────────────────────────────┤
│              FastAPI Server                     │
│          /api/chat  /api/tools  ...             │
├─────────────────────────────────────────────────┤
│              Agent Core                         │
│  ┌─────────────────────────────────────────┐   │
│  │  独立 LLM 模式（默认）                    │   │
│  │  System Prompt → LLM → Function Call →  │   │
│  │  工具执行 → 结果汇总 → 流式输出          │   │
│  │  支持: OpenAI / DeepSeek / 智谱 /       │   │
│  │       通义千问 / Ollama / SiliconFlow    │   │
│  ├─────────────────────────────────────────┤   │
│  │  Dify 代理模式（可选）                    │   │
│  │  对接 Dify Chat API，复用其编排能力      │   │
│  └─────────────────────────────────────────┘   │
├─────────────────────────────────────────────────┤
│  工具系统: search_web / calculate /            │
│            get_current_time / format_json       │
└─────────────────────────────────────────────────┘
```

## 快速开始

### 1. 配置 LLM API Key

复制配置文件：
```bash
cp .env.example .env
```

编辑 `.env`，填入你的大模型 API Key。**无需 Dify，直接对接任何 OpenAI 兼容接口：**

| 模型提供商 | LLM_BASE_URL | LLM_MODEL 示例 |
|-----------|-------------|---------------|
| **OpenAI** | `https://api.openai.com/v1` | `gpt-4o-mini` |
| **DeepSeek** | `https://api.deepseek.com/v1` | `deepseek-chat` |
| **智谱AI** | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-flash` |
| **通义千问** | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |
| **Ollama 本地** | `http://localhost:11434/v1` | `qwen2.5:7b` |
| **SiliconFlow** | `https://api.siliconflow.cn/v1` | `Qwen/Qwen2.5-7B-Instruct` |

```env
AGENT_MODE=llm
LLM_API_KEY=sk-your-api-key-here
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
```

> 💡 推荐使用 **DeepSeek**，国内可直接访问，价格极低。注册地址：https://platform.deepseek.com

### 2. 安装 & 启动

```bash
pip install -r requirements.txt
python main.py
# 访问 http://localhost:8000
```

### 3. Docker 部署

```bash
docker compose up -d
```

## API 接口

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/chat` | POST | 对话（支持流式 SSE） |
| `/api/tools` | GET | 获取工具列表 |
| `/api/tools/execute` | POST | 执行工具 |
| `/api/conversations` | GET | 对话列表 |
| `/api/conversations/{id}/messages` | GET | 对话消息 |
| `/api/conversations/{id}` | DELETE | 删除对话 |
| `/api/feedback` | POST | 消息反馈 |
| `/api/health` | GET | 健康检查 |

## 自定义工具

在 `dify_agent/tools.py` 中注册新工具，两步即可：

**Step 1** — 实现工具函数：
```python
async def tool_translate(text: str, target_lang: str = "英文") -> dict:
    # 调用翻译 API
    return {"original": text, "translated": "...", "target_lang": target_lang}
```

**Step 2** — 在 `dify_agent/agent.py` 的 `TOOL_OPENAI_MAP` 中注册 Function Calling 定义，`dify_agent/tools.py` 的 `registry` 中注册执行函数。

## 运行模式切换

- **独立 LLM 模式**（默认）：设置 `AGENT_MODE=llm`，使用 Function Calling 实现 Agent 能力
- **Dify 代理模式**：设置 `AGENT_MODE=dify`，填入 `DIFY_API_KEY`，通过 Dify 编排

## 项目结构

```
├── main.py                  # FastAPI 服务入口
├── dify_agent/
│   ├── config.py            # 配置管理（双模式）
│   ├── llm.py               # LLM Provider（OpenAI 兼容）
│   ├── dify_client.py       # Dify API 客户端
│   ├── agent.py             # Agent 核心（Function Calling）
│   └── tools.py             # 自定义工具系统
├── web/
│   ├── index.html           # 聊天界面
│   ├── style.css            # 样式
│   └── app.js               # 前端逻辑
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

## License

MIT
