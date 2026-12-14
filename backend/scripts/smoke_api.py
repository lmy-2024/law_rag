"""API 冒烟脚本：案件创建 → 要素抽取 → 争议焦点 → 类案检索（需后端已启动）。"""
import sys
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8000"
REPO_ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    c = httpx.Client(base_url=BASE, timeout=300, trust_env=False)  # 绕开沙箱/系统代理，直连本机；推理模型长文书需充足超时
    print("health:", c.get("/api/health").json())
    # 知识库混合检索（RERANK_ENABLED=true 时附精排分数）
    sr = c.post("/api/knowledge/search", json={"query": "借款逾期利息", "top_k": 3})
    sr.raise_for_status()
    hits = sr.json()["hits"]
    print("search:", len(hits), "hits | top:", hits[0]["source"] if hits else "-",
          "| rerank:", [h.get("rerank_score") for h in hits])
    text = (REPO_ROOT / "sample_data" / "mediation" / "民间借贷纠纷调解案例.txt").read_text(encoding="utf-8")
    case = c.post("/api/cases", json={"title": "张某与李某民间借贷纠纷", "raw_text": text})
    case.raise_for_status()
    cid = case.json()["id"]
    e = c.post(f"/api/analysis/{cid}/extract")
    e.raise_for_status()
    d = c.post(f"/api/analysis/{cid}/disputes")
    d.raise_for_status()
    s = c.post(f"/api/analysis/{cid}/similar")
    s.raise_for_status()
    print("case:", cid, "| dispute_type:", e.json().get("dispute_type"))
    print("focuses:", [f["focus"] for f in d.json().get("focuses", [])], "| refs:", len(d.json().get("refs", [])))
    print("similar:", s.json().get("summary", "")[:60], "| comparisons:", len(s.json().get("comparisons", [])))
    # M4: 文书生成 + docx 下载
    g = c.post("/api/docs/generate", json={"case_id": cid, "doc_type": "mediation_agreement"})
    g.raise_for_status()
    doc_id = g.json()["id"]
    dl = c.get(f"/api/docs/{doc_id}/download")
    dl.raise_for_status()
    print("doc:", g.json()["title"], "| docx bytes:", len(dl.content), "| sections:", len(g.json()["content"]["sections"]))
    # M4: 助手 SSE 流式对话
    sess = c.post("/api/assistant/sessions", json={"case_id": cid}).json()
    tokens, refs = [], None
    with c.stream("POST", "/api/assistant/chat",
                  json={"session_id": sess["id"], "message": "民间借贷未约定利息，逾期利息怎么算？"}) as r:
        r.raise_for_status()
        event = None
        for line in r.iter_lines():
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                import json as _json
                data = _json.loads(line[6:])
                if event == "token":
                    tokens.append(data)
                elif event == "refs":
                    refs = data
    msgs = c.get(f"/api/assistant/sessions/{sess['id']}/messages").json()
    print("assistant: refs", len(refs or []), "| answer chars:", len("".join(tokens)), "| history:", len(msgs))
    return 0


if __name__ == "__main__":
    sys.exit(main())