"""笔录与调解文书生成：LLM 结构化生成 → python-docx 导出 → 落库。"""
import json
import uuid
from pathlib import Path

from docx import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.llm import extract_json, get_llm
from app.models import Case, GeneratedDoc
from app.services.prompts import render

DOC_TYPES: dict[str, dict] = {
    "mediation_agreement": {
        "label": "人民调解协议书",
        "requirements": "生成完整的人民调解协议书：当事人基本情况、纠纷主要事实与争议事项、"
                        "协议内容（逐条编号）、履行方式与期限、司法确认提示（三十日内共同申请）、"
                        "签名盖章落款栏（当事人、人民调解员、调委会、日期）。",
    },
    "mediation_record": {
        "label": "人民调解笔录",
        "requirements": "生成调解笔录：时间地点调解员记录人（留空待填）、当事人到场情况、"
                        "调解经过（按步骤记录告知权利义务、双方陈述、质证、疏导协商）、"
                        "双方陈述要点、达成协议情况或调解不成记录、签名栏。",
    },
    "transcript_summary": {
        "label": "笔录要点归纳",
        "requirements": "对补充材料中的笔录/陈述文本做要点归纳：当事人主张、认可事实、分歧点、"
                        "证据情况、情绪与态度、下一步调解建议，分条列出，忠实原文不添加事实。",
    },
}


def build_docx(content: dict, path: Path) -> None:
    doc = DocxDocument()
    style = doc.styles["Normal"]
    style.font.name = "宋体"
    style.font.size = Pt(12)
    title = doc.add_paragraph(content.get("title", "调解文书"))
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.runs[0].bold = True
    title.runs[0].font.size = Pt(16)
    for section in content.get("sections", []):
        if section.get("heading"):
            doc.add_heading(section["heading"], level=2)
        for para in section.get("paragraphs", []):
            doc.add_paragraph(para)
    doc.save(str(path))


def generate_doc(db: Session, case: Case, doc_type: str, extra_text: str = "") -> GeneratedDoc:
    if doc_type not in DOC_TYPES:
        raise ValueError(f"未知文书类型: {doc_type}")
    meta = DOC_TYPES[doc_type]
    case_info = json.dumps({"标题": case.title, "案情原文": case.raw_text,
                            "案件要素": case.elements or {}}, ensure_ascii=False)
    prompt = render("docgen", doc_type_label=meta["label"], doc_requirements=meta["requirements"],
                    case_info=case_info, extra_text=extra_text or "（无）")
    content = extract_json(get_llm().invoke(prompt).content)
    if not isinstance(content, dict) or "sections" not in content:
        raise ValueError("文书生成结果格式异常")
    s = get_settings()
    path = s.generated_dir / f"{uuid.uuid4().hex}_{doc_type}.docx"
    build_docx(content, path)
    record = GeneratedDoc(case_id=case.id, doc_type=doc_type,
                          title=content.get("title", meta["label"]),
                          content=content, filepath=str(path))
    db.add(record)
    db.commit()
    db.refresh(record)
    return record