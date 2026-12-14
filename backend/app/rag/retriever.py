"""混合检索：Chroma 向量召回 + BM25 关键词召回，RRF 融合去重，可选交叉编码器精排，返回带来源引用。"""
import jieba
from rank_bm25 import BM25Okapi

from app.config import get_settings
from app.core import vectorstore as vs_module
from app.core.vectorstore import COLLECTIONS, get_vectorstore

# BM25 索引缓存：key=collection，库内 chunk 数变化时自动重建
_bm25_cache: dict[str, tuple] = {}


def _tokenize(text: str) -> list[str]:
    return [t for t in jieba.lcut(text) if t.strip()]


def _get_bm25(key: str):
    vs = get_vectorstore(key)
    data = vs.get(include=["documents", "metadatas"])
    ids = data["ids"]
    cached = _bm25_cache.get(key)
    if cached is None or cached[0] != len(ids):
        docs = data["documents"] or []
        corpus = [_tokenize(d) for d in docs]
        bm25 = BM25Okapi(corpus) if corpus else None
        cached = (len(ids), bm25, ids, docs, data["metadatas"])
        _bm25_cache[key] = cached
    return cached[1:]


def _source_label(meta: dict, fallback: str) -> str:
    if meta.get("law_name") and meta.get("article"):
        return f"{meta['law_name']}{meta['article']}"
    return meta.get("filename") or fallback


def _rerank(query: str, items: list[dict], candidates: int) -> list[dict]:
    """交叉编码器精排：取 RRF 融合后的前 candidates 个，(query, chunk) 成对打分重排。"""
    from app.core.reranker import get_reranker  # 懒导入：关闭精排时不加载模型

    pool = items[:candidates]
    scores = get_reranker().predict(
        [(query, it["content"]) for it in pool], show_progress_bar=False)
    for it, sc in zip(pool, scores):
        it["rerank_score"] = round(float(sc), 4)
    pool.sort(key=lambda x: x["rerank_score"], reverse=True)
    return pool


def hybrid_search(query: str, collections: list[str] | None = None,
                  top_k: int | None = None) -> list[dict]:
    """多集合混合检索，RRF(Reciprocal Rank Fusion) 融合两路排名。"""
    s = get_settings()
    top_k = top_k or s.retrieval_top_k
    keys = collections or list(COLLECTIONS)
    results: dict[str, dict] = {}
    query_vec: list[float] | None = None

    for key in keys:
        if key not in COLLECTIONS:
            continue
        # 路一：向量相似度（查询向量只编码一次，多集合共享）
        if query_vec is None:
            query_vec = vs_module.get_embeddings().embed_query(query)
        vec_hits = vs_module.query_by_vector(key, query_vec, top_k)
        for rank, (doc, score) in enumerate(vec_hits):
            cid = doc.metadata.get("chunk_id") or f"{key}:{hash(doc.page_content)}"
            item = results.setdefault(cid, {
                "content": doc.page_content, "metadata": doc.metadata,
                "collection": key, "rrf_score": 0.0, "vector_score": None,
            })
            item["rrf_score"] += 1.0 / (s.rrf_k + rank + 1)
            item["vector_score"] = round(float(score), 4)
        # 路二：BM25 关键词
        bm25, ids, docs, metas = _get_bm25(key)
        if bm25 is None:
            continue
        scores = bm25.get_scores(_tokenize(query))
        ranked = sorted(range(len(ids)), key=lambda i: scores[i], reverse=True)[:top_k]
        for rank, i in enumerate(ranked):
            if scores[i] <= 0:
                continue
            meta = metas[i] or {}
            cid = meta.get("chunk_id") or f"{key}:{hash(docs[i])}"
            item = results.setdefault(cid, {
                "content": docs[i], "metadata": meta,
                "collection": key, "rrf_score": 0.0, "vector_score": None,
            })
            item["rrf_score"] += 1.0 / (s.rrf_k + rank + 1)

    ranked = sorted(results.values(), key=lambda x: x["rrf_score"], reverse=True)
    if s.rerank_enabled and ranked:
        ranked = _rerank(query, ranked, max(s.rerank_candidates, top_k))
    ranked = ranked[:top_k]
    for item in ranked:
        meta = item["metadata"]
        item["source"] = _source_label(meta, COLLECTIONS[item["collection"]]["label"])
        item["collection_label"] = COLLECTIONS[item["collection"]]["label"]
        item["rrf_score"] = round(item["rrf_score"], 5)
    return ranked


def format_context(hits: list[dict], max_chars: int = 6000) -> str:
    """把检索结果拼成 LLM 上下文（带编号引用）。"""
    parts, total = [], 0
    for i, h in enumerate(hits, 1):
        block = f"[{i}] 来源：{h['source']}（{h['collection_label']}）\n{h['content']}"
        if total + len(block) > max_chars:
            break
        parts.append(block)
        total += len(block)
    return "\n\n".join(parts)