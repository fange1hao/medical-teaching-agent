from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
AUDIO_ARCHIVE_DIR = DATA_DIR / "audio_archive"
EXPORT_DIR = DATA_DIR / "exports"
DB_PATH = DATA_DIR / "teaching_agent.db"
SETTINGS_PATH = PROJECT_ROOT / "local_settings.json"


DEFAULT_SETTINGS: dict[str, Any] = {
    "speech": {
        "api_base": "https://api.siliconflow.cn/v1/audio/transcriptions",
        "api_key": "",
        "model": "FunAudioLLM/SenseVoiceSmall",
    },
    "chat": {
        "api_base": "https://api.siliconflow.cn/v1/chat/completions",
        "api_key": "",
        "model": "deepseek-ai/DeepSeek-V3.2",
    },
    "knowledge_base": {
        "enabled": True,
        "sources": [
            r"C:\Users\Fan\Desktop\智能体案例\知识库\《实用药物学》课程标准.docx",
            r"C:\Users\Fan\Desktop\智能体案例\知识库\《实用药物学》电子教材.pdf",
            r"C:\Users\Fan\Desktop\智能体案例\知识库\《实用药物学》课件资料",
        ],
        "max_reference_chars": 4200,
    },
    "assets": {
        "root_dir": r"C:\Users\Fan\Desktop\智能体案例",
        "hypertension_question_1": r"C:\Users\Fan\Desktop\智能体案例\案例1 问题一.mp4",
        "hypertension_question_2": r"C:\Users\Fan\Desktop\智能体案例\案例1 问题二.mp4",
        "hypertension_question_3": r"C:\Users\Fan\Desktop\智能体案例\案例1 问题三.mp4",
        "hypertension_question_4": r"C:\Users\Fan\Desktop\智能体案例\案例1 问题四.mp4",
        "hypertension_question_5": r"C:\Users\Fan\Desktop\智能体案例\案例1 问题五.mp4",
        "hypertension_question_6": r"C:\Users\Fan\Desktop\智能体案例\案例1 问题六.mp4",
        "hypertension_question_7": r"C:\Users\Fan\Desktop\智能体案例\案例1 问题七.mp4",
        "patient_idle": r"C:\Users\Fan\Desktop\智能体案例\待机状态.mp4",
        "coronary_idle": r"C:\Users\Fan\Desktop\智能体案例\案例2 待机状态.mp4",
        "coronary_question_1": r"C:\Users\Fan\Desktop\智能体案例\案例2 问题一.mp4",
        "coronary_question_2": r"C:\Users\Fan\Desktop\智能体案例\案例2 问题二.mp4",
        "coronary_question_3": r"C:\Users\Fan\Desktop\智能体案例\案例2 问题三.mp4",
        "coronary_question_4": r"C:\Users\Fan\Desktop\智能体案例\案例2 问题四.mp4",
        "coronary_question_5": r"C:\Users\Fan\Desktop\智能体案例\案例2 问题五.mp4",
        "coronary_question_6": r"C:\Users\Fan\Desktop\智能体案例\案例2 问题六.mp4",
        "coronary_question_7": r"C:\Users\Fan\Desktop\智能体案例\案例2 问题七.mp4",
    },
}


def ensure_directories() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    AUDIO_ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)


def _merge_dict(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge_dict(result[key], value)
        else:
            result[key] = value
    return result


def load_settings() -> dict[str, Any]:
    ensure_directories()
    if not SETTINGS_PATH.exists():
        return deepcopy(DEFAULT_SETTINGS)
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return deepcopy(DEFAULT_SETTINGS)
    return _merge_dict(DEFAULT_SETTINGS, data)


def save_settings(settings: dict[str, Any]) -> None:
    ensure_directories()
    SETTINGS_PATH.write_text(
        json.dumps(settings, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def asset_path(path_text: str) -> str:
    return str(Path(path_text))
