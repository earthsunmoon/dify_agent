/* ─── Dify Agent Web 前端 ─────────────────────────────────── */

const DEFAULT_USER = "web-user-" + Math.random().toString(36).substring(2, 8);
let currentConversationId = "";
let isStreaming = false;

/* ─── 初始化 ─────────────────────────────────────────────── */

document.addEventListener("DOMContentLoaded", () => {
    loadConversations();
    loadTools();
});

/* ─── 侧边栏 ─────────────────────────────────────────────── */

function toggleSidebar() {
    document.getElementById("sidebar").classList.toggle("closed");
}

/* ─── 对话管理 ───────────────────────────────────────────── */

async function loadConversations() {
    try {
        const resp = await fetch(`/api/conversations?user_id=${DEFAULT_USER}`);
        const data = await resp.json();
        const list = document.getElementById("conversationList");
        list.innerHTML = data.data?.map(conv => `
            <div class="conversation-item ${conv.id === currentConversationId ? 'active' : ''}"
                 onclick="selectConversation('${conv.id}')">
                <span class="conv-name">${escapeHtml(conv.name || '新对话')}</span>
                <span class="conv-delete" onclick="event.stopPropagation();deleteConversation('${conv.id}')">
                    <i class="ri-close-line"></i>
                </span>
            </div>
        `).join("") || '<div style="padding:12px;color:var(--text-tertiary);font-size:13px;text-align:center">暂无对话</div>';
    } catch (e) {
        console.error("加载对话列表失败:", e);
    }
}

async function selectConversation(id) {
    currentConversationId = id;
    clearMessages();
    try {
        const resp = await fetch(`/api/conversations/${id}/messages?user_id=${DEFAULT_USER}`);
        const data = await resp.json();
        const msgs = data.data || [];
        msgs.sort((a, b) => a.created_at - b.created_at);
        msgs.forEach(msg => {
            if (msg.role === "user") appendMessage("user", msg.content || msg.query);
            else appendMessage("assistant", msg.content || msg.answer);
        });
    } catch (e) {
        console.error("加载消息历史失败:", e);
    }
    loadConversations();
}

async function deleteConversation(id) {
    try {
        await fetch(`/api/conversations/${id}?user_id=${DEFAULT_USER}`, { method: "DELETE" });
        if (currentConversationId === id) newChat();
        loadConversations();
    } catch (e) {
        console.error("删除对话失败:", e);
    }
}

function newChat() {
    currentConversationId = "";
    clearMessages();
    loadConversations();
}

/* ─── 工具列表 ───────────────────────────────────────────── */

async function loadTools() {
    try {
        const resp = await fetch("/api/tools");
        const data = await resp.json();
        const list = document.getElementById("toolList");
        data.tools?.forEach(tool => {
            const item = document.createElement("div");
            item.className = "tool-item";
            item.innerHTML = `<i class="ri-tools-line"></i> ${tool.name}`;
            item.title = tool.description;
            list.appendChild(item);
        });
    } catch (e) {
        console.error("加载工具列表失败:", e);
    }
}

/* ─── 消息发送 ───────────────────────────────────────────── */

function handleKeyDown(e) {
    if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
}

function autoResize(el) {
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 120) + "px";
}

function sendQuick(text) {
    document.getElementById("messageInput").value = text;
    sendMessage();
}

async function sendMessage() {
    if (isStreaming) return;

    const input = document.getElementById("messageInput");
    const text = input.value.trim();
    if (!text) return;

    // 隐藏欢迎消息
    const welcome = document.getElementById("welcomeMessage");
    if (welcome) welcome.style.display = "none";

    // 添加用户消息
    appendMessage("user", text);
    input.value = "";
    input.style.height = "auto";

    // 添加 AI 占位
    const aiMsg = appendMessage("assistant", "", true);
    const bubble = aiMsg.querySelector(".message-bubble");

    // 发送
    const sendBtn = document.getElementById("sendBtn");
    isStreaming = true;
    sendBtn.disabled = true;

    try {
        const resp = await fetch("/api/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                message: text,
                user_id: DEFAULT_USER,
                conversation_id: currentConversationId,
                stream: true,
            }),
        });

        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let fullText = "";
        let convId = "";

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            const chunk = decoder.decode(value, { stream: true });
            fullText += chunk;

            // 提取会话ID
            const convMatch = fullText.match(/对话ID:\s*([a-f0-9-]+)/);
            if (convMatch) {
                convId = convMatch[1];
            }

            // 清理显示文本
            let displayText = fullText.replace(/\n\n\[---.*?---\]/, "");
            bubble.innerHTML = renderMarkdown(displayText);
            scrollToBottom();
        }

        if (convId && !currentConversationId) {
            currentConversationId = convId;
            loadConversations();
        }
    } catch (e) {
        bubble.innerHTML = `<span style="color:#ff3b30">请求失败: ${escapeHtml(e.message)}</span>`;
    } finally {
        isStreaming = false;
        sendBtn.disabled = false;
        // 移除打字指示器
        aiMsg.querySelector(".typing-indicator")?.remove();
        aiMsg.classList.remove("typing");
        scrollToBottom();
    }
}

/* ─── 消息渲染 ───────────────────────────────────────────── */

function appendMessage(role, text, isStreaming = false) {
    const container = document.getElementById("messagesContainer");
    const div = document.createElement("div");
    div.className = `message ${role}`;

    const avatarIcon = role === "user" ? "ri-user-line" : "ri-robot-2-line";
    let bubbleContent = role === "assistant" && isStreaming
        ? `<div class="typing-indicator"><span></span><span></span><span></span></div>`
        : renderMarkdown(text);

    div.innerHTML = `
        <div class="message-avatar"><i class="${avatarIcon}"></i></div>
        <div class="message-bubble">${bubbleContent}</div>
    `;
    container.appendChild(div);
    scrollToBottom();
    return div;
}

function clearChat() {
    newChat();
}

function clearMessages() {
    const container = document.getElementById("messagesContainer");
    container.querySelectorAll(".message").forEach(m => m.remove());
    const welcome = document.getElementById("welcomeMessage");
    if (welcome) welcome.style.display = "";
}

/* ─── Markdown 简单渲染 ───────────────────────────────────── */

function renderMarkdown(text) {
    if (!text) return "";
    // 代码块
    text = text.replace(/```(\w*)\n([\s\S]*?)```/g, '<pre><code>$2</code></pre>');
    // 行内代码
    text = text.replace(/`([^`]+)`/g, '<code>$1</code>');
    // 粗体
    text = text.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    // 斜体
    text = text.replace(/\*([^*]+)\*/g, '<em>$1</em>');
    // 链接
    text = text.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank">$1</a>');
    // 换行
    text = text.replace(/\n/g, "<br>");
    return text;
}

/* ─── 工具函数 ────────────────────────────────────────────── */

function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
}

function scrollToBottom() {
    const container = document.getElementById("messagesContainer");
    requestAnimationFrame(() => {
        container.scrollTop = container.scrollHeight;
    });
}
