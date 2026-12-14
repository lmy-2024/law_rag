# 法律 RAG 知识库 · 调解员智能助手

私有化部署的法律 RAG 知识库系统：文档与向量数据全部本地存储，落地**案件要素抽取、争议焦点识别、类案检索、智能笔录与调解文书生成、调解员智能助手**等 AI 功能。

## 功能一览

| 模块 | 能力 |
| --- | --- |
| 知识库管理 | 法律法规 / 司法解释 / 类案案例 / 调解案例四集合；PDF/DOCX/TXT/MD 上传解析；法条按"条"切分；向量 + BM25 混合检索（RRF 融合）+ 可选 bge-reranker-v2-m3 精排 |
| 案件工作台 | 案情录入 → AI 要素抽取（可人工修正）→ 争议焦点识别（附法条引用）→ 类案检索对比 |
| 文书生成 | 人民调解协议书 / 调解笔录 / 笔录要点归纳，在线预览 + docx 下载 |
| 调解助手 | SSE 流式对话，自动携带案件上下文与知识库引用，会话历史持久化 |

页面切换不丢状态：四页面由 keep-alive 缓存，输入、检索结果、未保存编辑、预览与流式回答切回均保留。

## 技术栈

- 后端：Python 3.12 + FastAPI + LangChain + Chroma（嵌入式向量库）+ SQLAlchemy(SQLite)
- 检索：bge-m3 本地 embedding（ModelScope 下载）+ BM25(jieba) + RRF + 可选 bge-reranker-v2-m3 交叉编码器精排
- 前端：Vue 3 + Vite + Element Plus + Pinia
- 模型：OpenAI 兼容接口统一接入，`.env` 一键切换云 API（DeepSeek/通义/SiliconFlow）/ 本地 Ollama / mock 离线演示

## 快速开始

```powershell
# 1. 后端环境（uv 自动下载 Python 3.12，依赖走清华镜像）
python -m pip install uv
cd backend
python -m uv sync

# 2. 配置模型（复制后编辑 .env；无 Key 可先设 LLM_PROVIDER=mock 体验全流程）
copy ..\.env.example ..\.env

# 3. 导入示例法条与案例（首次经 ModelScope 下载 bge-m3，约 2.3 GB）
.venv\Scripts\python.exe scripts\import_samples.py

# 4. 启动后端
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 5. 前端（另开终端）
cd ..\frontend
npm install --registry=https://registry.npmmirror.com
npm run dev
```

或直接用根目录一键脚本：`powershell -ExecutionPolicy Bypass -File start.ps1`

浏览器打开 http://localhost:5173 （端口被占用时 Vite 会自动顺延，见终端输出）。
请用 `localhost` 而非 `127.0.0.1` 访问：Vite 开发服务器可能仅绑定 IPv6(::1)，后者会拒绝连接。

## 切换大模型

编辑根目录 `.env`：

- 云 API：`LLM_PROVIDER=openai_compat` + `OPENAI_BASE_URL/OPENAI_API_KEY/LLM_MODEL`
- 阿里云百炼 Token Plan：`sk-sp-` 专属密钥必须配套专属 Base URL `https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1`（`.env.example` 附完整示例，模型如 `qwen3.8-max`）
- 本地 Ollama：`LLM_PROVIDER=ollama`（先 `ollama pull qwen2.5:7b`）
- 离线演示：`LLM_PROVIDER=mock`（无需任何模型，返回固定样例）

推理模型（如 qwen3.8-max）生成长文书可能超过 2 分钟，建议 `LLM_TIMEOUT=300`（示例配置已默认）。

Embedding 默认本地 `BAAI/bge-m3`（数据不出网），首次启动经 ModelScope 下载到 `data/models_cache/modelscope`；
换模型或换来源后索引必须重建（`python scripts/reindex.py`）。也可设 `EMBEDDING_PROVIDER=openai_compat` 走云端。

精排默认开启（`RERANK_ENABLED=true`）：RRF 融合后用 `BAAI/bge-reranker-v2-m3` 对前 20 候选成对打分重排，
首次检索经 ModelScope 下载约 2.2GB；CPU 每次检索约多 0.5~2s，小库或低配机器可设 `RERANK_ENABLED=false` 关闭。

## 测试与冒烟

```powershell
cd backend
.venv\Scripts\python.exe -m pytest -q          # 24 项单元/集成测试（mock LLM + 假 embedding + 假 reranker）
.venv\Scripts\python.exe scripts\smoke_api.py  # 需后端已启动：全链路 API 冒烟
```

## 文档

- [工程架构说明](docs/ARCHITECTURE.md)：架构图、模块职责、数据模型、技术决策、API 一览
- [系统学习指南](docs/LEARNING_GUIDE.md)：阅读路线、六大功能端到端调用链、RAG 概念落地、动手实验

## 目录结构

```
backend/    FastAPI 后端（app/core 模型与存储、app/rag 检索管线、app/services 业务、prompts 提示词、scripts 导入/重建索引/冒烟）
frontend/   Vue3 前端（四个业务页面）
sample_data/ 示例法条与案例（节选/虚构，仅供演示）
docs/       架构与学习文档
data/       运行时数据（SQLite/Chroma/上传/生成文书/模型缓存，不入库）
```

## 说明

- 示例法条为普法节选、案例为虚构演示数据，正式使用请上传权威来源文本。
- 对外部署时可在 `.env` 设置 `API_TOKEN`，所有 `/api` 请求需携带 `X-API-Token` 头。
- AI 输出仅供调解工作参考，不构成正式法律意见。