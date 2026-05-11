from __future__ import annotations

from app_config import asset_path, load_settings


def build_case_catalog() -> dict[str, dict]:
    settings = load_settings()
    assets = settings["assets"]
    return {
        "hypertension": {
            "title": "高血压",
            "subtitle": "卡托普利用药指导",
            "description": "已接入 7 段患者提问视频、语音转写、自动评分与可视化反馈。",
            "enabled": True,
            "patient_name": "老王",
            "patient_profile": "65 岁男性患者，近期正在服用或准备服用卡托普利，对停药、服药时间、不良反应、漏服处理、血压监测和用药生活管理仍有疑问。",
            "scene_goal": "模拟高血压患者咨询卡托普利用药，重点考查适应症、服药时间、不良反应、禁忌、依从性、血压监测和生活方式指导。",
            "question_count": 7,
            "questions": [
                {"id": "q1", "label": "问题一", "video_path": asset_path(assets["hypertension_question_1"]), "scoring_focus": "重点关注是否说明血压正常后也不能擅自停药，应遵医嘱长期规范治疗。"},
                {"id": "q2", "label": "问题二", "video_path": asset_path(assets["hypertension_question_2"]), "scoring_focus": "重点关注是否说明卡托普利应尽量固定时间服用，并结合患者作息给出可执行建议。"},
                {"id": "q3", "label": "问题三", "video_path": asset_path(assets["hypertension_question_3"]), "scoring_focus": "重点关注是否解释咳嗽、口中怪味等可能与药物有关，并提醒不要自行停药。"},
                {"id": "q4", "label": "问题四", "video_path": asset_path(assets["hypertension_question_4"]), "scoring_focus": "重点关注是否说明漏服后不要双倍补服，并给出正确漏服处理原则。"},
                {"id": "q5", "label": "问题五", "video_path": asset_path(assets["hypertension_question_5"]), "scoring_focus": "重点关注是否强调居家血压监测的重要性，以及监测记录与复诊参考价值。"},
                {"id": "q6", "label": "问题六", "video_path": asset_path(assets["hypertension_question_6"]), "scoring_focus": "重点关注是否解释头晕可能与血压变化或药物有关，是否提醒先监测、必要时由医生评估调整用药。"},
                {"id": "q7", "label": "问题七", "video_path": asset_path(assets["hypertension_question_7"]), "scoring_focus": "重点关注是否给出合理饮食建议，如限盐、清淡、规律作息等。"},
            ],
            "idle_video": asset_path(assets["patient_idle"]),
        },
        "coronary": {
            "title": "冠心病",
            "subtitle": "心绞痛与硝酸甘油用药指导",
            "description": "已接入 7 段患者提问视频、语音转写、自动评分与可视化反馈。",
            "enabled": True,
            "patient_name": "王奶奶",
            "patient_profile": "70 岁左右女性患者，既往有冠心病和心绞痛病史，平时备有硝酸甘油，对发作时机、服用方法、不良反应、保存和生活注意事项仍有疑问。",
            "scene_goal": "模拟冠心病心绞痛患者咨询硝酸甘油用药，重点考查适应症、正确使用方法、不良反应、联合用药、安全性和生活管理。",
            "question_count": 7,
            "questions": [
                {"id": "q1", "label": "问题一", "video_path": asset_path(assets["coronary_question_1"]), "scoring_focus": "重点关注是否说明胸痛、胸闷等心绞痛发作时可立即使用硝酸甘油，并提示休息及必要时急救。"},
                {"id": "q2", "label": "问题二", "video_path": asset_path(assets["coronary_question_2"]), "scoring_focus": "重点关注是否说明硝酸甘油应舌下含服，而不是直接吞服。"},
                {"id": "q3", "label": "问题三", "video_path": asset_path(assets["coronary_question_3"]), "scoring_focus": "重点关注是否说明首次含服后若仍疼痛可按间隔重复，但持续不缓解应尽快就医或呼叫急救。"},
                {"id": "q4", "label": "问题四", "video_path": asset_path(assets["coronary_question_4"]), "scoring_focus": "重点关注是否解释头晕、脸热、头痛可能是常见反应，并提醒注意低血压和跌倒风险。"},
                {"id": "q5", "label": "问题五", "video_path": asset_path(assets["coronary_question_5"]), "scoring_focus": "重点关注是否说明硝酸甘油需要避光、密闭、随身携带并注意有效期与保存条件。"},
                {"id": "q6", "label": "问题六", "video_path": asset_path(assets["coronary_question_6"]), "scoring_focus": "重点关注是否提醒某些药物可能与硝酸甘油相互作用，尤其要避免与某些扩血管或治疗勃起功能障碍药物同用。"},
                {"id": "q7", "label": "问题七", "video_path": asset_path(assets["coronary_question_7"]), "scoring_focus": "重点关注是否给出生活管理建议，如避免过度劳累、情绪激动、寒冷刺激，规律复诊并按需随身备药。"},
            ],
            "idle_video": asset_path(assets["coronary_idle"]),
        },
        "diabetes": {
            "title": "糖尿病",
            "subtitle": "接口预留中",
            "description": "后续可补充患者视频、脚本提示词和评分规则。",
            "enabled": False,
        },
    }
