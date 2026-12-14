"""API 冒烟脚本：案件创建 → 要素抽取 → 争议焦点 → 类案检索（需后端已启动）。"""
import sys
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8000"
REPO_ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    c = httpx.Client(base_url=BASE, timeout=180, trust_env=False)  # 绕开沙箱/系统代理，直连本机
    print("health:", c.get("/api/health").json())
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
    return 0


if __name__ == "__main__":
    sys.exit(main())