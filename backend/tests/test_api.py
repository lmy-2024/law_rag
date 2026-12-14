"""API 端到端测试（mock LLM）：知识库、案件分析、文书、助手 SSE。"""
import json


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["llm_provider"] == "mock"


def test_knowledge_upload_search_delete(client, sample_statute):
    with sample_statute.open("rb") as f:
        r = client.post("/api/knowledge/documents",
                        files={"file": (sample_statute.name, f, "text/plain")},
                        data={"collection": "laws"})
    assert r.status_code == 200, r.text
    doc_id = r.json()["id"]
    assert r.json()["chunk_count"] == 2

    r = client.post("/api/knowledge/search", json={"query": "逾期利息", "collections": ["laws"]})
    assert r.status_code == 200
    assert r.json()["hits"]

    assert client.delete(f"/api/knowledge/documents/{doc_id}").status_code == 200


def test_case_analysis_flow(client):
    text = ("申请人张某与被申请人李某民间借贷纠纷：2024年3月李某向张某借款50000元，"
            "出具借条约定2025年3月还清，未约定利息。到期仅还5000元，张某要求偿还余款并支付逾期利息。")
    r = client.post("/api/cases", json={"title": "测试借贷纠纷", "raw_text": text})
    assert r.status_code == 200, r.text
    cid = r.json()["id"]

    e = client.post(f"/api/analysis/{cid}/extract")
    assert e.status_code == 200
    assert e.json()["dispute_type"] == "民间借贷纠纷"

    d = client.post(f"/api/analysis/{cid}/disputes")
    assert d.status_code == 200
    assert d.json()["focuses"]

    s = client.post(f"/api/analysis/{cid}/similar")
    assert s.status_code == 200

    # 人工修正要素
    elements = e.json()
    elements["dispute_type"] = "民间借贷纠纷（修正）"
    u = client.put(f"/api/cases/{cid}", json={"elements": elements})
    assert u.json()["elements"]["dispute_type"] == "民间借贷纠纷（修正）"


def test_docgen_and_download(client):
    r = client.post("/api/cases", json={"title": "文书测试", "raw_text": "李某欠张某借款50000元到期未还，双方同意分期偿还。"})
    cid = r.json()["id"]
    g = client.post("/api/docs/generate", json={"case_id": cid, "doc_type": "mediation_agreement"})
    assert g.status_code == 200, g.text
    doc_id = g.json()["id"]
    assert g.json()["content"]["sections"]
    dl = client.get(f"/api/docs/{doc_id}/download")
    assert dl.status_code == 200
    assert dl.content[:2] == b"PK"  # docx 为 zip 容器


def test_assistant_sse(client):
    sess = client.post("/api/assistant/sessions", json={}).json()
    events, tokens = [], []
    with client.stream("POST", "/api/assistant/chat",
                       json={"session_id": sess["id"], "message": "调解协议如何申请司法确认？"}) as r:
        assert r.status_code == 200
        event = None
        for line in r.iter_lines():
            if line.startswith("event: "):
                event = line[7:]
                events.append(event)
            elif line.startswith("data: ") and event == "token":
                tokens.append(json.loads(line[6:]))
    assert "refs" in events and "done" in events
    assert "".join(tokens)
    msgs = client.get(f"/api/assistant/sessions/{sess['id']}/messages").json()
    assert len(msgs) == 2
    assert msgs[1]["role"] == "assistant"