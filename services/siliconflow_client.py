from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import requests


class SiliconFlowError(RuntimeError):
    pass


def transcribe_audio(
    api_base: str,
    api_key: str,
    model: str,
    audio_path: str,
) -> str:
    if not api_key.strip():
        raise SiliconFlowError("语音转文字 API Key 为空。")

    print(f"[SiliconFlow] transcribe start model={model} path={audio_path}", flush=True)
    with Path(audio_path).open("rb") as file_obj:
        response = requests.post(
            api_base,
            headers={"Authorization": f"Bearer {api_key.strip()}"},
            files={"file": file_obj},
            data={"model": model},
            timeout=120,
        )

    print(
        f"[SiliconFlow] transcribe status={response.status_code} body={response.text[:300]}",
        flush=True,
    )
    if response.status_code >= 400:
        raise SiliconFlowError(
            f"语音转文字请求失败：HTTP {response.status_code} - {response.text[:300]}"
        )

    payload = response.json()
    text = payload.get("text", "").strip()
    if not text:
        raise SiliconFlowError("语音转文字成功返回，但未取得可用文本。")
    return text


def chat_completion_json(
    api_base: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    temperature: float = 0.2,
) -> dict[str, Any]:
    if not api_key.strip():
        raise SiliconFlowError("文本分析 API Key 为空。")

    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "stream": False,
        "response_format": {"type": "json_object"},
    }

    print(f"[SiliconFlow] chat start model={model}", flush=True)
    response = requests.post(
        api_base,
        headers={
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=120,
    )
    print(
        f"[SiliconFlow] chat status={response.status_code} body={response.text[:400]}",
        flush=True,
    )

    if response.status_code >= 400:
        raise SiliconFlowError(
            f"文本分析请求失败：HTTP {response.status_code} - {response.text[:400]}"
        )

    data = response.json()
    choices = data.get("choices") or []
    if not choices:
        raise SiliconFlowError("文本分析成功返回，但没有可用的 choices 内容。")

    content = (choices[0].get("message") or {}).get("content", "").strip()
    if not content:
        raise SiliconFlowError("文本分析成功返回，但 content 为空。")

    try:
        return json.loads(content)
    except json.JSONDecodeError:
        cleaned = content.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise SiliconFlowError(f"模型未返回合法 JSON：{content[:400]}") from exc
