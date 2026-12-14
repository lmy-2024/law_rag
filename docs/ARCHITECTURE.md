# 工程架构说明

> 本文档基于仓库当前实现撰写，配套学习路线见 [LEARNING_GUIDE.md](LEARNING_GUIDE.md)。

## 1. 系统总体架构

```mermaid
flowchart LR
  subgraph Browser["浏览器 (Vue3 + Element Plus)"]
    KB[知识库管理页]
    CW[案件工作台页]
    DG[文书生成页]
    AS[调解助手页]
  end
  subgraph Backend["FastAPI 后端 (:8000)"]
    API[api/ 路由层]
    SVC[services/ 业务层]
    RAG[rag/ 检索管线]
    CORE[core/ 模型与存储工厂]
  end
  subgraph Storage["本地存储 data/"]
    SQL[(SQLite 元数据)]
    CH[(Chroma 向量库)]
    FS[上传原文件 / 生成 docx]
  end
  subgraph Models["模型通道 (.env 切换)"]
    CLOUD[云 API: DeepSeek/通义/SiliconFlow]
    OLLAMA[本地 Ollama]
    MOCK[mock 离线演示]
    EMB[本地 bge-m3 embedding]
  end
  Browser -->|/api REST + SSE| API
  API --> SVC --> RAG
  SVC --> CORE
  RAG --> CORE
  CORE --> SQL & CH & FS
  CORE -->|OpenAI 兼容| CLOUD & OLLAMA & MOCK
  CORE --> EMB
```

私有化要点：文档原文、向量、案件、文书、会话全部落在本机 `data/`；默认 embedding 本地推理不出网；LLM 可选全本地 Ollama 实现完全离线。

## 2. 前后端分层

```mermaid
flowchart TB
  subgraph FE["frontend/src"]
    V[views/ 四个页面] --> ST[stores/case.js Pinia 共享当前案件]
    V --> AJ[api.js axios 实例 + chatStream SSE 解析]
    V --> RP[components/RefsPanel.vue 引用面板]
  end
  subgraph BE["backend/app"]
    MAIN[main.py 入口/CORS/Token 守卫] --> RT[api/ 五个路由模块]
    RT --> SV[services/ 六个业务服务]
    SV --> RG[rag/ loader·splitter·retriever]
    SV --> PR[prompts/ 中文提示词模板]
    RG --> CO[core/ llm·embeddings·vectorstore·db]
    SV --> MD[models/ SQLAlchemy 实体]
  end
  AJ -->|Vite proxy /api| MAIN
```

依赖方向单向向下：`api → services → rag/core/models`；`core` 不反向依赖业务层。提示词与代码分离（`backend/prompts/*.txt`，`<<占位符>>` 渲染），便于非开发人员调优话术。

## 3. RAG 数据流

### 3.1 文档入库流水线

```mermaid
flowchart LR
  U[上传/导入脚本] --> L[loader.load_file<br/>PDF/DOCX/TXT/MD]
  L --> S{doc_type?}
  S -->|statute| SP[splitter.split_statute<br/>正则按"第X条"切分<br/>附 law_name/article 元数据]
  S -->|case| SC[splitter.split_case<br/>递归切分 500/80<br/>中文分隔符优先]
  SP --> E[embeddings 本地 bge]
  SC --> E
  E --> C[(Chroma kb_集合<br/>chunk id: doc_id_i)]
  U --> D[(SQLite documents<br/>status/chunk_count)]
```

### 3.2 混合检索链路

```mermaid
flowchart LR
  Q[查询文本] --> V[Chroma 向量相似度 top-k]
  Q --> B[BM25Okapi + jieba 分词 top-k<br/>索引按集合缓存, chunk 数变化重建]
  V --> R[RRF 融合: score += 1/(k+rank)<br/>按 chunk_id 去重]
  B --> R
  R --> RK{RERANK_ENABLED?}
  RK -->|是| X[bge-reranker-v2-m3 交叉编码器<br/>前 20 候选 (query,chunk) 成对打分重排]
  RK -->|否| O
  X --> O[排序截断 top_k<br/>附 source 法名+条号/文件名]
```

### 3.3 助手对话时序

```mermaid
sequenceDiagram
  participant F as 前端 Assistant.vue
  participant A as api/assistant.py
  participant S as services/assistant.py
  participant R as rag/retriever
  participant L as LLM(流式)
  participant D as SQLite
  F->>A: POST /chat {session_id, message}
  A->>S: stream_answer(db, session, message)
  S->>R: hybrid_search(message, 全集合, 5)
  S-->>F: SSE event: refs (引用列表)
  S->>D: 落库 user 消息
  S->>L: system(案件上下文+检索资料)+历史+question
  loop 每个 token
    L-->>S: chunk
    S-->>F: SSE event: token
  end
  S->>D: 落库 assistant 消息(含 refs)
  S-->>F: SSE event: done
```

## 4. 模块职责表

### 后端 backend/app

| 模块 | 关键文件 | 职责 |
| --- | --- | --- |
| 入口 | `main.py` | FastAPI 实例、CORS、可选 X-API-Token 守卫、lifespan 初始化目录与建表、路由注册 |
| 配置 | `config.py` | pydantic-settings 读根目录 `.env`；数据目录派生属性；`get_settings()` 缓存 |
| core | `core/llm.py` | LLM 工厂（openai_compat/ollama/mock）、`extract_json` 容错解析、MockChatModel |
| core | `core/embeddings.py` | embedding 工厂：本地 ModelScope 下载的 bge-m3 / 云端 OpenAI 兼容；`core/model_hub.py` 负责模型下载 |
| core | `core/reranker.py` | 精排工厂：bge-reranker-v2-m3 CrossEncoder 懒加载单例，CPU 推理，模型来源沿用 EMBEDDING_LOCAL_SOURCE |
| core | `core/vectorstore.py` | 四集合注册表 COLLECTIONS、Chroma PersistentClient、按 doc_id 删向量、统计 |
| core | `core/db.py` | SQLAlchemy engine/SessionLocal/Base/init_db/get_db |
| models | `models/entities.py` | Document/Case/GeneratedDoc/ChatSession/ChatMessage 五实体 |
| rag | `rag/loader.py` | PyMuPDF/python-docx/文本解析 |
| rag | `rag/splitter.py` | 法条按条切分（中文数字条号转换）、案例递归切分、法名推断 |
| rag | `rag/retriever.py` | 向量+BM25 双路召回、RRF 融合、可选交叉编码器精排、来源标签、`format_context` 拼提示词上下文 |
| services | `services/ingest.py` | 入库编排（存原文件→解析→切分→向量化→状态落库）、删除清理 |
| services | `services/extraction.py` | 要素抽取、`elements_summary` 摘要 |
| services | `services/dispute.py` | 争议焦点：要素+法条检索→LLM→附 refs 落库 |
| services | `services/similar_case.py` | 类案检索：案例库混合检索→LLM 对比→落库 |
| services | `services/docgen.py` | DOC_TYPES 三类文书、LLM 结构化生成、python-docx 导出 |
| services | `services/assistant.py` | 案件上下文拼装、SSE 生成器（refs/token/done）、历史落库 |
| services | `services/prompts.py` | 提示词模板加载与 `<<占位符>>` 渲染 |
| api | `api/knowledge.py` | 集合/文档 CRUD/检索测试 |
| api | `api/cases.py` | 案件 CRUD（含要素人工修正）、`get_case_or_404` |
| api | `api/analysis.py` | 三个分析端点，统一异常→503/502 |
| api | `api/docs.py` | 文书类型/生成/列表/预览/docx 下载 |
| api | `api/assistant.py` | 会话 CRUD + SSE chat（独立 db 会话随流关闭） |
| 提示词 | `backend/prompts/*.txt` | 要素抽取/争议焦点/类案分析/文书生成/助手系统提示 |
| 脚本 | `backend/scripts/` | `import_samples.py` 示例导入、`reindex.py` 换 embedding 后重建索引、`smoke_api.py` 全链路冒烟 |
| 测试 | `backend/tests/` | conftest 隔离数据目录+mock LLM+假 embedding+关精排；24 项测试 |

### 前端 frontend/src

| 文件 | 职责 |
| --- | --- |
| `App.vue` | 侧边菜单布局 + 路由出口；keep-alive 缓存四页面实例，切页不丢输入/结果，流式回答后台继续 |
| `router.js` | 四路由懒加载 |
| `api.js` | axios 实例（错误统一 ElMessage）、`chatStream` fetch+ReadableStream 解析 SSE |
| `stores/case.js` | Pinia：案件列表、当前案件详情、刷新 |
| `views/KnowledgeBase.vue` | 集合切换、拖拽上传、文档表格、检索测试（RRF/精排分数展示）；onActivated 切回刷新列表保留检索状态 |
| `views/CaseWorkbench.vue` | 案件选择/新建/删除；要素可编辑表单；焦点卡片；类案对比表；切回不覆盖未保存编辑 |
| `views/DocGen.vue` | 类型选择、补充材料、生成预览（仿纸排版）、下载、历史；切回保留已选案件与预览 |
| `views/Assistant.vue` | 会话列表、流式气泡、引用侧栏、窄屏响应式；流式进行中切回不重拉历史 |
| `components/RefsPanel.vue` | 通用知识库引用折叠面板 |

## 5. 数据模型

### SQLite（data/law_rag.db）

| 表 | 关键字段 | 说明 |
| --- | --- | --- |
| documents | id, collection, filename, filepath, doc_type(statute/case), chunk_count, status(parsing/ready/failed), error | 知识库文档元数据 |
| cases | id, title, raw_text, elements(JSON), disputes(JSON), similar_cases(JSON) | 案件原文与三类 AI 结果 |
| generated_docs | id, case_id(FK), doc_type, title, content(JSON), filepath | 生成文书结构与 docx 路径 |
| chat_sessions | id, case_id(可空), title | 助手会话 |
| chat_messages | id, session_id(FK), role, content, refs(JSON) | 对话历史与引用快照 |

### Chroma（data/chroma/）

集合：`kb_laws` / `kb_interpretations` / `kb_cases` / `kb_mediation`。
chunk id：`doc_{文档id}_{序号}`；metadata：`doc_id, chunk_id, filename, doc_type, collection`，法条另含 `law_name, article, article_no`。删除文档按 `where={"doc_id": id}` 清理向量。

### 文件布局（data/，gitignore）

```
data/
├── law_rag.db          SQLite
├── chroma/             向量持久化
├── uploads/            上传原文件（uuid 前缀防重名）
├── generated/          生成的 docx
└── models_cache/       模型缓存（modelscope/ 下 bge-m3 与 bge-reranker-v2-m3）
```

## 6. 关键技术决策

| 决策 | 理由 | 备选与取舍 |
| --- | --- | --- |
| Chroma 嵌入式向量库 | 单机私有化零运维、无需 Docker；PersistentClient 进程内共享 | Milvus/Qdrant 需独立服务，规模上来后可替换（vectorstore 层隔离） |
| 向量 + BM25 + RRF | 法条检索关键词命中至关重要（条号/专有名词），纯向量易漏；RRF 无需调权重融合两路排名 | 纯向量简单但召回不稳；加权分数需归一化调参 |
| 可选交叉编码器精排 | RRF 只用排名丢失相关性强度；bge-reranker-v2-m3 对 (query,chunk) 成对编码分辨细微差异，上下文更准 | CPU 每次检索多 0.5~2s、模型 2.2GB；故做成 RERANK_ENABLED 开关，小库可关 |
| keep-alive 页面缓存 | 切页保留输入/结果/流式回答，Vue 官方机制 3 行解决；onActivated 只刷列表不覆盖编辑态 | 状态全部搬 Pinia 重构面大；sessionStorage 需序列化且丢流式状态 |
| 法条按"条"切分 | 条是法律引用最小语义单元，保留法名+条号元数据实现精确溯源 | 固定窗口切分会切断条文、丢失引用粒度 |
| OpenAI 兼容双通道 + mock | 云/本地 Ollama 同一 ChatOpenAI 客户端切换；mock 使无 Key 也能演示与测试 | 各厂商 SDK 碎片化 |
| 本地 bge-m3 embedding | 私有化数据不出网、CPU 可跑、1024 维 + 8192 上下文，长法条不截断 | 比 small 模型慢，首次需下载 2.3 GB |
| SSE 而非 WebSocket | 单向流式足够、HTTP 基础设施友好、前端 fetch 流解析简单 | WebSocket 双向能力此处用不到 |
| 提示词外置 txt | 业务话术可由调解专家直接修订，无需改代码 | 硬编码字符串不利于迭代 |
| SQLite + JSON 列 | 单机零运维；AI 结果结构多变用 JSON 列免迁移 | PostgreSQL 适合多用户并发场景 |

## 7. API 一览

| 方法 | 路径 | 入参 | 出参 |
| --- | --- | --- | --- |
| GET | /api/health | - | 状态与当前 provider |
| GET | /api/knowledge/collections | - | 四集合 label/description/chunk_count |
| GET | /api/knowledge/documents | ?collection | 文档元数据列表 |
| POST | /api/knowledge/documents | multipart: file, collection, doc_type? | 入库结果（status/chunk_count） |
| DELETE | /api/knowledge/documents/{id} | - | ok |
| POST | /api/knowledge/search | {query, collections?, top_k?} | hits[]（content/source/rrf_score/rerank_score?/metadata） |
| GET/POST | /api/cases | POST {title, raw_text} | 列表 / 新建详情 |
| GET/PUT/DELETE | /api/cases/{id} | PUT {title?, raw_text?, elements?} | 详情 / 更新 / ok |
| POST | /api/analysis/{id}/extract | - | elements JSON |
| POST | /api/analysis/{id}/disputes | - | {focuses[], refs[]} |
| POST | /api/analysis/{id}/similar | - | {summary, comparisons[], refs[]} |
| GET | /api/docs/types | - | 三类文书 key/label |
| POST | /api/docs/generate | {case_id, doc_type, extra_text?} | 文书 id + content |
| GET | /api/docs | ?case_id | 生成历史 |
| GET | /api/docs/{id} | - | 文书 content |
| GET | /api/docs/{id}/download | - | docx 文件流 |
| GET/POST | /api/assistant/sessions | POST {case_id?, title?} | 会话列表 / 新建 |
| GET | /api/assistant/sessions/{id}/messages | - | 历史消息（含 refs） |
| DELETE | /api/assistant/sessions/{id} | - | ok |
| POST | /api/assistant/chat | {session_id, message} | SSE: refs → token* → done |

错误约定：404 资源不存在；400 入参/类型错误；422 解析失败；503 LLM 未配置；502 模型调用或结果解析失败。设置 `API_TOKEN` 后除 health 外需 `X-API-Token` 头。