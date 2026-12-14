"""提示词模板加载与渲染：<<name>> 占位符替换。"""
from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parents[2] / "prompts"


def render(name: str, **kwargs: str) -> str:
    text = (PROMPT_DIR / f"{name}.txt").read_text(encoding="utf-8")
    for key, value in kwargs.items():
        text = text.replace(f"<<{key}>>", str(value))
    return text