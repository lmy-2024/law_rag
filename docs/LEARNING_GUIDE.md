# 系统学习指南

面向想读懂、改造本系统的开发者与调解业务信息化人员。建议配合 [ARCHITECTURE.md](ARCHITECTURE.md) 的架构图阅读源码。

## 1. 推荐阅读路线

按"请求从哪来、数据到哪去"的顺序读，约 2-3 小时可通读核心：

1. **入口与配置**：`backend/app/main.py`（路由注册、Token 守卫、lifespan）→ `backend/app/config.py`（.env 如何变成 Settings）
2. **模型工厂**：`backend/app/core/llm.py`（三种 provider、`extract_json` 容错、MockChatModel）→ `core/embeddings.py` → `core/reranker.py`（精排懒加载）→ `core/vectorstore.py`（集合注册表）→ `core/db.py`
3. **RAG 管线**：`rag/loader.py` → `rag/splitter.py`（重点：`ARTICLE_RE` 与 `_cn_to_int`）→ `rag/retriever.py`（重点：`hybrid_search` 的 RRF 累加、`_rerank` 精排与 `_get_bm25` 缓存失效）
4. **入库编排**：`services/ingest.py`（一个文件如何变成 SQLite 行 + Chroma 向量）
5. **业务服务**：`services/extraction.py` → `dispute.py` → `similar_case.py` → `docgen.py` → `assistant.py`，对照 `backend/prompts/*.txt` 看提示词如何拼装
6. **路由层**：`api/*.py`（薄封装：参数校验、异常转 HTTP 码）
7. **前端调用链**：`frontend/src/api.js` → `stores/case.js` → 四个 `views/*.vue`
8. **测试**：`backend/tests/conftest.py`（如何不依赖真实模型做集成测试）→ 三个测试文件

## 2. 六大功能端到端调用链

### 2.1 知识库入库与检索

```
KnowledgeBase.vue upload()
  → api.js POST /api/knowledge/documents (FormData)
  → api/knowledge.py upload_document()
  → services/ingest.py ingest_file()
      loader.load_file → splitter.split_document → core/embeddings → Chroma.add_texts
  → SQLite documents 状态落库
检索：KnowledgeBase.vue search() → POST /api/knowledge/search
  → rag/retriever.py hybrid_search()（向量路 + BM25 路 → RRF → 可选 _rerank 精排）
  → 前端渲染来源标签 + RRF/精排分数
```

学习点：为什么法条要按条切分？看 `split_statute` 的 metadata（law_name/article），再看 `_source_label` 如何拼出"中华人民共和国民法典第六百七十六条"这样的引用。

### 2.2 案件要素抽取

```
CaseWorkbench.vue run('extract')
  → POST /api/analysis/{id}/extract → api/analysis.py _run()
  → services/extraction.py extract_elements()
  → prompts/extraction.txt 渲染 <<case_text>>
  → core/llm.py get_llm().invoke() → extract_json()
  → Case.elements 落库 → 前端 watch(cur) 生成可编辑表单
人工修正：saveElements() → PUT /api/cases/{id} {elements}
```

学习点：LLM 输出不可信——`extract_json` 兼容围栏/前后缀；schema 约束写在提示词里；人工修正闭环保证业务可用。

### 2.3 争议焦点识别

```
CaseWorkbench.vue run('disputes')
  → services/dispute.py identify_disputes()
      无要素先自动抽取 → 以纠纷类型+诉求为 query
      hybrid_search(["laws","interpretations"]) → format_context
  → prompts/dispute.txt（要素 + 法条上下文）→ LLM → focuses[]
  → result["refs"] = 检索命中快照 → Case.disputes 落库
  → 前端焦点卡片 + RefsPanel 引用折叠
```

学习点：RAG 的"检索增强"体现在哪——焦点的 legal_basis 被要求优先引用检索到的条文，refs 让结论可溯源。

### 2.4 类案检索

```
CaseWorkbench.vue run('similar')
  → services/similar_case.py search_similar()
      elements_summary 作为 query → hybrid_search(["cases","mediation"])
      空库时直接返回提示（不调 LLM）
  → prompts/similar_case.txt → LLM 对比 → comparisons[]
  → 前端四列对比表（类案/相似点/要旨/借鉴）
```

学习点：检索 query 的构造（要素 JSON 摘要 vs 原文截断）直接影响召回质量，可做对比实验。

### 2.5 笔录与调解文书生成

```
DocGen.vue generate()
  → POST /api/docs/generate → services/docgen.py generate_doc()
  → prompts/docgen.txt（类型要求 + 案件信息 + 补充材料）
  → LLM 输出 {title, sections[]} → build_docx() python-docx 排版落盘
  → GeneratedDoc 落库 → 前端仿纸预览
下载：window.open(/api/docs/{id}/download) → FileResponse
```

学习点：结构化 JSON 作为"LLM ↔ 排版引擎"的契约，同一 content 既能网页预览又能导出 docx。

### 2.6 调解员智能助手

```
Assistant.vue send() → api.js chatStream() fetch POST /api/assistant/chat
  → api/assistant.py chat()（独立 SessionLocal，随流关闭）
  → services/assistant.py stream_answer()
      hybrid_search 全集合 → SSE refs
      落库 user 消息 → system(案件上下文+资料) + 近10条历史 + 问题
      build_llm(streaming=True).stream() → SSE token*
      finally 落库 assistant 消息(含 refs) → SSE done
  → 前端逐 token 追加气泡、右侧引用面板更新
```

学习点：SSE 协议格式（`event:`/`data:` 空行分隔）；为什么用独立 db 会话（生成器生命周期长于请求依赖注入）；历史窗口截断策略；App.vue 的 keep-alive 如何让流式回答在切页后继续（onActivated 遇 streaming 不重拉历史）。

## 3. RAG 核心概念在本项目的落地

| 概念 | 本项目落地 | 源码位置 |
| --- | --- | --- |
| Chunking | 法条按条（语义单元）；案例递归 500 字/重叠 80，中文标点优先 | `rag/splitter.py` |
| Embedding | bge-m3，1024 维归一化向量，CPU 推理，ModelScope 下载 | `core/embeddings.py`、`core/model_hub.py` |
| 向量检索 | Chroma 余弦距离 top-k | `rag/retriever.py` 路一 |
| 关键词检索 | jieba 分词 + BM25Okapi，索引按 chunk 数缓存失效 | `rag/retriever.py` 路二 |
| 融合排序 | RRF：`score += 1/(60+rank)`，双路命中叠加 | `hybrid_search` |
| 精排 Rerank | bge-reranker-v2-m3 交叉编码器，前 20 候选 (query,chunk) 成对打分重排，RERANK_ENABLED 开关 | `core/reranker.py`、`retriever._rerank` |
| 引用溯源 | metadata 法名+条号 → source 标签；refs 快照落库 | `_source_label`、各 service |
| 上下文工程 | `format_context` 编号引用 + 6000 字截断；案件上下文拼装 | `retriever.format_context`、`assistant.case_context` |
| 流式输出 | LangChain stream + SSE 三事件 | `services/assistant.py` |
| 可测试性 | mock LLM 按任务标签返回样例；假 embedding 字符直方图；假 reranker 确定性打分 | `core/llm.py`、`tests/conftest.py`、`tests/test_reranker.py` |

## 4. 动手实验建议

1. **新增知识库集合**：在 `core/vectorstore.py` 的 `COLLECTIONS` 加一项（如"行业规范"），前端集合按钮自动出现；上传一份 txt 验证检索。
2. **替换模型**：`.env` 改 `LLM_PROVIDER=ollama` + `OLLAMA_MODEL`，重启后端，对比同一案件要素抽取质量；再试 `mock` 观察离线行为。
3. **调整切分策略**：改 `.env` 的 `CHUNK_SIZE/CHUNK_OVERLAP`，重新导入案例，用检索测试页对比召回差异；思考法条为何不受这两个参数影响。
4. **扩展文书模板**：`services/docgen.py` 的 `DOC_TYPES` 加一类（如"司法确认申请书"），写 requirements；前端类型下拉自动出现。
5. **调优提示词**：直接编辑 `backend/prompts/dispute.txt`（如要求焦点不超过 3 个），无需改代码，重启即生效。
6. **精排对比实验**：精排已内置（`RERANK_ENABLED`）。同一批查询开/关各跑一遍，对比命中排序与分数；再调 `RERANK_CANDIDATES`（10/20/40）与 `RERANK_MAX_LENGTH`（256/512/1024）观察精度与延迟的权衡。
7. **安全加固**：`.env` 设置 `API_TOKEN`，验证无 `X-API-Token` 头的请求被 401；思考多用户场景还需哪些改造（权限、审计、PostgreSQL）。

## 5. 常见排查

| 现象 | 原因与处理 |
| --- | --- |
| 分析接口 503 | 未配置 LLM：`.env` 填 Key 或改 ollama/mock |
| 首次入库慢 | 正在经 ModelScope 下载 bge-m3（约 2.3 GB），看 `data/models_cache/modelscope` |
| 首次开启精排的检索慢 | 正在下载 bge-reranker-v2-m3（约 2.2 GB）并加载进内存；之后每次检索 CPU 精排约多 0.5~2s，小库可设 RERANK_ENABLED=false |
| 检索无结果 | 对应集合为空：先上传/导入文档；检查 collections 的 chunk_count |
| 前端请求失败 | 后端未启动或端口不符：确认 8000 监听，Vite proxy 指向一致 |
| 推送 GitHub 失败 | 镜像重写/认证问题：参考 README 与 hosts 修复（github-accelerator） |