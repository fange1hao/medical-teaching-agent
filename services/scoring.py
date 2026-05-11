from __future__ import annotations

from typing import Any

from prompts import SCORING_SYSTEM_PROMPT, build_scoring_user_prompt
from services.siliconflow_client import SiliconFlowError, chat_completion_json


DIMENSION_KEYS = [
    "用药指导与适应症",
    "服药时间与依从性",
    "不良反应与处理",
    "安全用药与禁忌",
    "血压监测与沟通表达",
]


def score_case_with_ai(
    api_base: str,
    api_key: str,
    model: str,
    case_id: str,
    student_name: str,
    student_id: str,
    answers: list[dict[str, Any]],
    knowledge_reference: dict[str, Any] | None = None,
) -> dict[str, Any]:
    messages = [
        {"role": "system", "content": SCORING_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": build_scoring_user_prompt(case_id, student_name, student_id, answers, knowledge_reference),
        },
    ]
    result = chat_completion_json(
        api_base=api_base,
        api_key=api_key,
        model=model,
        messages=messages,
        temperature=0.2,
    )
    normalized = normalize_score_payload(result)
    normalized["score_source"] = "ai"
    return normalized


def normalize_score_payload(payload: dict[str, Any]) -> dict[str, Any]:
    raw_dimension_scores = payload.get("dimension_scores") or {}
    normalized_dimensions: dict[str, int] = {}
    for key in DIMENSION_KEYS:
        value = int(round(float(raw_dimension_scores.get(key, 0))))
        normalized_dimensions[key] = max(0, min(20, value))

    total_score = int(round(float(payload.get("total_score", sum(normalized_dimensions.values())))))
    total_score = max(0, min(100, total_score))

    return {
        "total_score": total_score,
        "dimension_scores": normalized_dimensions,
        "strengths": list(payload.get("strengths") or []),
        "issues": list(payload.get("issues") or []),
        "suggestions": list(payload.get("suggestions") or []),
        "summary": str(payload.get("summary") or ""),
        "fluency_comment": str(payload.get("fluency_comment") or ""),
    }


def fallback_score(answers: list[dict[str, Any]]) -> dict[str, Any]:
    combined = " ".join(str(item.get("transcript", "")) for item in answers).strip()
    non_empty_answers = [str(item.get("transcript", "")).strip() for item in answers if str(item.get("transcript", "")).strip()]
    coverage_bonus = min(2, len(non_empty_answers))
    first_len = len(non_empty_answers[0]) if non_empty_answers else 0
    second_len = len(non_empty_answers[1]) if len(non_empty_answers) > 1 else 0
    combined_len = len(combined)

    dimension_scores = {
        "用药指导与适应症": min(20, 6 + coverage_bonus * 3 + first_len // 16),
        "服药时间与依从性": min(20, 5 + coverage_bonus * 3 + second_len // 18),
        "不良反应与处理": min(20, 5 + coverage_bonus * 2 + second_len // 20),
        "安全用药与禁忌": min(20, 4 + coverage_bonus * 2 + combined_len // 30),
        "血压监测与沟通表达": min(20, 5 + coverage_bonus * 3 + combined_len // 26),
    }

    total_score = min(100, sum(dimension_scores.values()))
    return {
        "total_score": total_score,
        "dimension_scores": dimension_scores,
        "strengths": ["已完成全部作答，具备基础沟通与作答能力。"],
        "issues": ["AI 评分服务暂时不可用或返回异常，本次结果为规则兜底评分。"],
        "suggestions": ["建议检查模型提示词或接口状态后重新评分，以获得更细致反馈。"],
        "summary": "当前为系统兜底评分结果，用于保证流程可以完整运行。",
        "fluency_comment": "未启用 AI 精细分析，暂时无法给出完整流利度判断。",
        "score_source": "fallback",
    }


def score_case(
    api_base: str,
    api_key: str,
    model: str,
    case_id: str,
    student_name: str,
    student_id: str,
    answers: list[dict[str, Any]],
    knowledge_reference: dict[str, Any] | None = None,
) -> dict[str, Any]:
    combined_answers = " ".join((item.get("transcript") or "").strip() for item in answers).strip()
    try:
        result = score_case_with_ai(
            api_base=api_base,
            api_key=api_key,
            model=model,
            case_id=case_id,
            student_name=student_name,
            student_id=student_id,
            answers=answers,
            knowledge_reference=knowledge_reference,
        )
        result["knowledge_used_sources"] = list((knowledge_reference or {}).get("used_sources") or [])
        suspicious_zero = (
            combined_answers
            and result["total_score"] == 0
            and (
                "作答内容为空" in result.get("summary", "")
                or "作答内容缺失" in result.get("summary", "")
                or "乱码" in result.get("summary", "")
                or "不可读" in result.get("summary", "")
                or any("缺失" in issue or "为空" in issue for issue in result.get("issues", []))
                or any("乱码" in issue or "不可读" in issue for issue in result.get("issues", []))
            )
        )
        if suspicious_zero:
            fallback = fallback_score(answers)
            fallback["issues"] = [
                "AI 评分结果疑似误判为“无效作答”，系统已自动切换到兜底评分。",
                *fallback["issues"],
            ]
            fallback["knowledge_used_sources"] = list((knowledge_reference or {}).get("used_sources") or [])
            return fallback
        return result
    except SiliconFlowError:
        fallback = fallback_score(answers)
        fallback["knowledge_used_sources"] = list((knowledge_reference or {}).get("used_sources") or [])
        return fallback
