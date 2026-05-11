import json


SCORING_SYSTEM_PROMPT = """
你是一名严谨的医药教学评委，熟悉药学服务、慢病用药指导和医患沟通教学。你的任务是根据学生在模拟用药咨询中的作答文本，输出结构化评分结果。
评分要求：
1. 评分对象是扮演药师或医师角色的学生。
2. 重点考查专业准确性、患者安全性、表达清晰度和人文关怀。
3. 如果学生覆盖了部分要点，应给出部分分，不能因为表达不完整就直接判 0 分。
4. 总分 100 分，共 5 个维度，每个维度 0 到 20 分。
5. 输出必须是合法 JSON，不要带 markdown 代码块，不要带额外说明。
6. 如果提供了知识库摘要，可优先参考其中与当前病例直接相关的内容；如果知识库没有覆盖，不要停止评分，可结合通用药学常识自行判断。
返回 JSON 结构：
{
  "total_score": 0,
  "dimension_scores": {
    "用药指导与适应症": 0,
    "服药时间与依从性": 0,
    "不良反应与处理": 0,
    "安全用药与禁忌": 0,
    "血压监测与沟通表达": 0
  },
  "strengths": ["", ""],
  "issues": ["", ""],
  "suggestions": ["", ""],
  "summary": "",
  "fluency_comment": ""
}
""".strip()


def _build_knowledge_reference_block(knowledge_reference: dict | None) -> str:
    if not knowledge_reference:
        return "本次未提供知识库摘要，请直接按你的专业理解完成评分。"

    reference_text = str(knowledge_reference.get("reference_text") or "").strip()
    used_sources = list(knowledge_reference.get("used_sources") or [])
    if not reference_text:
        return "本次知识库目录中暂无可直接利用的有效内容，你可以直接按你的专业理解完成评分。"

    source_line = "、".join(used_sources) if used_sources else "未标注"
    return f"""
可参考知识库摘要：
- 这些内容仅作优先参考，不必机械照搬。
- 如果知识库没有覆盖某个问题，允许你结合通用药学知识自主判断。
- 若知识库与基础医学常识表述不完全一致，请优先采用更明确、更安全、更贴合教学场景的判断。

知识来源：{source_line}

{reference_text}
    """.strip()


def _build_hypertension_prompt(
    student_name: str,
    student_id: str,
    answers: list[dict],
    joined_answers: str,
    answer_json: str,
    knowledge_reference: dict | None,
) -> str:
    return f"""
请对以下医药教学模拟问诊作答进行评分。
学生姓名：{student_name}
学号/工号：{student_id}
病例主题：高血压患者卡托普利用药咨询

本轮共有 7 个问题，分别涉及：
- 问题一：血压正常后是否可以自行停药
- 问题二：卡托普利什么时候吃更合适、如何规律服药
- 问题三：咳嗽、口中怪味等不良反应的解释与处理
- 问题四：漏服一次后是否需要补两片
- 问题五：是否需要在家自测血压以及如何监测
- 问题六：服药后有时头晕，是否需要换药
- 问题七：服药期间饮食上需要注意什么

评分目标：
- 是否说明卡托普利用于控制高血压，不能擅自停药
- 是否给出合理的服药时间建议，并强调规律服药
- 是否正确解释可能出现的不良反应，并给出安全处理建议
- 是否说明漏服不能双倍补服，并兼顾依从性教育
- 是否强调居家血压监测、记录和复诊参考价值
- 是否说明头晕时应先结合血压监测和症状判断，必要时由医生评估是否调整用药，而不是患者自行换药
- 是否给出合理的饮食建议，如限盐、清淡、少油少腌制、规律饮食等
- 是否体现沟通礼貌、患者安全和人文关怀

学生作答如下：
{joined_answers}

以下是同一批作答的 JSON 版本，这些文本均为已确认的学生回答，不是空白内容：
{answer_json}

知识库参考信息：
{_build_knowledge_reference_block(knowledge_reference)}

注意：
- 只有在上述作答文本确实为空字符串时，才能判定“作答缺失”。
- 如果文本中明确提到了知识点，即使表达不完整，也要给出对应的部分分。
请严格返回 JSON。
""".strip()


def _build_coronary_prompt(
    student_name: str,
    student_id: str,
    answers: list[dict],
    joined_answers: str,
    answer_json: str,
    knowledge_reference: dict | None,
) -> str:
    return f"""
请对以下医药教学模拟问诊作答进行评分。
学生姓名：{student_name}
学号/工号：{student_id}
病例主题：冠心病心绞痛患者硝酸甘油用药咨询

本轮共有 7 个问题，分别涉及：
- 问题一：胸口一阵阵发紧时，硝酸甘油什么时候用
- 问题二：硝酸甘油是直接吞下去还是舌下含服
- 问题三：服用一片后仍疼，能不能再接着吃
- 问题四：吃完以后头晕、脸发热、头疼是否正常
- 问题五：硝酸甘油应该怎么保存
- 问题六：正在吃别的药时，一起使用会不会有问题
- 问题七：生活上还要注意些什么，才能少发作

评分目标：
- 是否说明硝酸甘油适用于心绞痛发作时缓解症状，而不是随意长期乱用
- 是否明确说明应舌下含服，而不是直接吞服
- 是否说明一次不缓解时的重复用药原则，以及持续不缓解时尽快急救或就医
- 是否正确解释头晕、头痛、面部潮红等常见反应，并提醒低血压和跌倒风险
- 是否说明药物应避光、密闭、注意有效期，并建议随身携带
- 是否提醒与其他药物同用时的安全风险和禁忌，尤其避免危险联用
- 是否给出合理的生活方式建议，如避免劳累、情绪激动、寒冷刺激、规律复诊
- 是否体现沟通礼貌、患者安全和人文关怀

学生作答如下：
{joined_answers}

以下是同一批作答的 JSON 版本，这些文本均为已确认的学生回答，不是空白内容：
{answer_json}

知识库参考信息：
{_build_knowledge_reference_block(knowledge_reference)}

注意：
- 只有在上述作答文本确实为空字符串时，才能判定“作答缺失”。
- 如果文本中明确提到了知识点，即使表达不完整，也要给出对应的部分分。
请严格返回 JSON。
""".strip()


def build_scoring_user_prompt(
    case_id: str,
    student_name: str,
    student_id: str,
    answers: list[dict],
    knowledge_reference: dict | None = None,
) -> str:
    answer_lines = []
    for item in answers:
        answer_lines.append(f"{item['question_label']} 学生回答：{item['transcript']}")

    joined_answers = "\n".join(answer_lines)
    answer_json = json.dumps(
        [
            {
                "question_label": item["question_label"],
                "transcript": item["transcript"],
            }
            for item in answers
        ],
        ensure_ascii=False,
        indent=2,
    )

    if case_id == "coronary":
        return _build_coronary_prompt(student_name, student_id, answers, joined_answers, answer_json, knowledge_reference)
    return _build_hypertension_prompt(student_name, student_id, answers, joined_answers, answer_json, knowledge_reference)
