"""切分策略：法条按"第X条"切分并保留法名/条号元数据；案例按语义段落递归切分。"""
import re

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import get_settings

# 匹配"第一条 / 第1条 / 第六百六十七条"等条号（支持中文数字与阿拉伯数字）
ARTICLE_RE = re.compile(r"(第[一二三四五六七八九十百千零〇\d]+条)")

_CN_NUM = {"零": 0, "〇": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
           "六": 6, "七": 7, "八": 8, "九": 9}
_CN_UNIT = {"十": 10, "百": 100, "千": 1000}


def _cn_to_int(s: str) -> int:
    """中文数字转整数（如 六百六十七 -> 667），供条号排序/展示。"""
    if s.isdigit():
        return int(s)
    total, num = 0, 0
    for ch in s:
        if ch in _CN_NUM:
            num = _CN_NUM[ch]
        elif ch in _CN_UNIT:
            unit = _CN_UNIT[ch]
            total += (num or 1) * unit
            num = 0
    return total + num


def guess_law_name(text: str, filename: str) -> str:
    """从首行或文件名推断法名。"""
    first = text.strip().splitlines()[0].strip() if text.strip() else ""
    m = re.search(r"(中华人民共和国[\u4e00-\u9fa5]+法(?:典)?)", first) or re.search(
        r"(中华人民共和国[\u4e00-\u9fa5]+法(?:典)?)", filename)
    if m:
        return m.group(1)
    if first and len(first) <= 40 and "第" not in first[:2]:
        return re.sub(r"[（(].*?[)）]", "", first).strip()
    return _file_stem(filename)


def _file_stem(filename: str) -> str:
    return re.sub(r"\.[^.]+$", "", filename)


def split_statute(text: str, filename: str) -> list[dict]:
    """法条切分：每条一个 chunk，附 law_name/article 元数据；无条号则回退递归切分。"""
    law_name = guess_law_name(text, filename)
    matches = list(ARTICLE_RE.finditer(text))
    if not matches:
        return split_case(text, filename, doc_type="statute")
    chunks = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.start():end].strip()
        article = m.group(1)
        chunks.append({
            "content": f"{law_name} {article}\n{body}",
            "metadata": {"law_name": law_name, "article": article,
                         "article_no": _cn_to_int(article[1:-1])},
        })
    return chunks


def split_case(text: str, filename: str, doc_type: str = "case") -> list[dict]:
    """案例/普通文档：中文友好的递归切分。"""
    s = get_settings()
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=s.chunk_size, chunk_overlap=s.chunk_overlap,
        separators=["\n\n", "\n", "。", "；", "，", ""],
    )
    return [{"content": c, "metadata": {}} for c in splitter.split_text(text) if c.strip()]


def split_document(text: str, filename: str, doc_type: str) -> list[dict]:
    if doc_type == "statute":
        return split_statute(text, filename)
    return split_case(text, filename, doc_type)