"""切分与 JSON 解析单元测试。"""
from app.core.llm import extract_json
from app.rag.splitter import _cn_to_int, split_case, split_statute


def test_cn_to_int():
    assert _cn_to_int("六百六十七") == 667
    assert _cn_to_int("一千零七十九") == 1079
    assert _cn_to_int("十七") == 17
    assert _cn_to_int("676") == 676


def test_split_statute_articles(sample_statute):
    chunks = split_statute(sample_statute.read_text(encoding="utf-8"), sample_statute.name)
    assert len(chunks) == 2
    assert chunks[0]["metadata"]["law_name"] == "中华人民共和国民法典"
    assert chunks[0]["metadata"]["article"] == "第六百六十七条"
    assert chunks[0]["metadata"]["article_no"] == 667
    assert "逾期利息" in chunks[1]["content"]


def test_split_statute_fallback():
    chunks = split_statute("没有任何条号的普通文本，应当回退递归切分。", "x.txt")
    assert chunks and chunks[0]["content"]


def test_split_case_respects_size():
    text = "事实陈述。" * 400
    chunks = split_case(text, "case.txt")
    assert len(chunks) > 1
    assert all(len(c["content"]) <= 600 for c in chunks)


def test_extract_json_plain():
    assert extract_json('{"a": 1}') == {"a": 1}


def test_extract_json_fenced():
    assert extract_json('说明文字\n```json\n{"a": [1, 2]}\n```\n后缀') == {"a": [1, 2]}


def test_extract_json_with_prose():
    assert extract_json('结果如下：{"focuses": []} 以上。') == {"focuses": []}