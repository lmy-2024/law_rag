"""LLM 工厂：openai_compat / ollama 统一走 ChatOpenAI；mock 供离线演示与测试。"""
import json
import re
from functools import lru_cache
from typing import Any, Iterator, List, Optional

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_openai import ChatOpenAI

from app.config import get_settings


class LLMNotConfiguredError(RuntimeError):
    """未配置可用的 LLM（缺 API Key 或 Ollama 未启动）。"""


def build_llm(streaming: bool = False) -> BaseChatModel:
    s = get_settings()
    if s.llm_provider == "mock":
        return MockChatModel()
    if s.llm_provider == "ollama":
        return ChatOpenAI(
            base_url=s.ollama_base_url, api_key="ollama", model=s.ollama_model,
            temperature=s.llm_temperature, timeout=s.llm_timeout, max_retries=1,
            streaming=streaming,
        )
    if not s.openai_api_key or "替换" in s.openai_api_key:
        raise LLMNotConfiguredError(
            "未配置 LLM：请在 .env 填入 OPENAI_API_KEY，或设 LLM_PROVIDER=ollama / mock"
        )
    return ChatOpenAI(
        base_url=s.openai_base_url, api_key=s.openai_api_key, model=s.llm_model,
        temperature=s.llm_temperature, timeout=s.llm_timeout, max_retries=1,
        streaming=streaming,
    )


@lru_cache
def get_llm() -> BaseChatModel:
    return build_llm()


def extract_json(text: str) -> Any:
    """从 LLM 输出中提取 JSON（兼容 ```json 围栏与前后缀说明文字）。"""
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.+?)\s*```", text, re.S)
    if m:
        text = m.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = min((i for i in (text.find("{"), text.find("[")) if i >= 0), default=-1)
    if start >= 0:
        for end in range(len(text), start, -1):
            try:
                return json.loads(text[start:end])
            except json.JSONDecodeError:
                continue
    raise ValueError(f"LLM 输出无法解析为 JSON: {text[:200]}")


# ---------- mock 模型：按提示词中的任务标签返回固定样例 ----------

_MOCK_RESPONSES: dict[str, str] = {
    "要素抽取": json.dumps({
        "parties": [
            {"name": "张某", "role": "申请人"},
            {"name": "李某", "role": "被申请人"},
        ],
        "dispute_type": "民间借贷纠纷",
        "claims": ["偿还借款本金5万元", "支付逾期利息"],
        "facts": [{"date": "2024-03", "event": "李某向张某借款5万元，约定一年后归还"}],
        "amounts": [{"item": "借款本金", "value": "50000元"}],
        "evidence": ["借条", "银行转账记录"],
    }, ensure_ascii=False),
    "争议焦点": json.dumps({
        "focuses": [
            {"focus": "借贷关系是否成立", "analysis": "需审查借条与转账凭证的真实性与关联性。",
             "legal_basis": "《民法典》第六百六十七条"},
            {"focus": "逾期利息如何计算", "analysis": "未约定利息的，逾期利息可按 LPR 主张。",
             "legal_basis": "《民法典》第六百七十六条"},
        ],
    }, ensure_ascii=False),
    "类案分析": json.dumps({
        "summary": "本案与库内民间借贷案例在借款事实与还款争议上具有相似性。",
        "comparisons": [
            {"case_title": "示例案例", "similarity": "借款金额与逾期情形相近",
             "key_points": "法院支持本金及按 LPR 计算的逾期利息", "reference": "可参照其调解方案分期偿还"},
        ],
    }, ensure_ascii=False),
    "文书生成": json.dumps({
        "title": "人民调解协议书",
        "sections": [
            {"heading": "当事人基本情况", "paragraphs": ["申请人：张某。", "被申请人：李某。"]},
            {"heading": "纠纷主要事实", "paragraphs": ["李某于2024年3月向张某借款5万元，到期未还。"]},
            {"heading": "协议内容", "paragraphs": ["一、李某分三期偿还借款本息。", "二、双方就本纠纷再无其他争议。"]},
            {"heading": "履行方式与期限", "paragraphs": ["自协议生效之日起三个月内履行完毕。"]},
        ],
    }, ensure_ascii=False),
}

_MOCK_DEFAULT = (
    "【离线演示模式】当前未接入真实大模型。根据知识库检索到的相关法条，"
    "建议调解员先核实双方证据的真实性，再围绕争议焦点释法明理，引导双方达成分期履行的调解方案。"
    "配置 .env 中的 LLM_PROVIDER 后可获得真实 AI 回答。"
)


class MockChatModel(BaseChatModel):
    """离线演示模型：依据提示词任务标签返回确定性样例输出。"""

    @property
    def _llm_type(self) -> str:
        return "mock"

    def _reply(self, messages: List[BaseMessage]) -> str:
        text = "\n".join(str(m.content) for m in messages)
        for tag, resp in _MOCK_RESPONSES.items():
            if f"【任务：{tag}】" in text:
                return resp
        return _MOCK_DEFAULT

    def _generate(self, messages: List[BaseMessage], stop: Optional[List[str]] = None,
                  run_manager: Optional[CallbackManagerForLLMRun] = None, **kwargs) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self._reply(messages)))])

    def _stream(self, messages: List[BaseMessage], stop: Optional[List[str]] = None,
                run_manager: Optional[CallbackManagerForLLMRun] = None, **kwargs) -> Iterator[ChatGenerationChunk]:
        reply = self._reply(messages)
        for i in range(0, len(reply), 12):
            yield ChatGenerationChunk(message=AIMessageChunk(content=reply[i:i + 12]))