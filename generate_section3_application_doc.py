from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt


PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_ROOT / "output" / "doc"
OUTPUT_PATH = OUTPUT_DIR / "section3_application_process_effect_fixed.docx"
IMG_BASE = PROJECT_ROOT / "tmp" / "survey_charts"

FIGURES = [
    ("fig5.png", "图5 全部量表作答总体分布"),
    ("fig3.png", "图3 AI赋能教学的核心维度表现"),
    ("fig1.png", "图1 AI赋能教学各量表题平均分"),
    ("fig8.png", "图8 关键指标热力图"),
    ("fig4.png", "图4 各量表题Likert结构分布"),
]


def set_cn_font(run_or_style, size: int | None = None, bold: bool | None = None) -> None:
    font = run_or_style.font if hasattr(run_or_style, "font") else run_or_style
    font.name = "Microsoft YaHei"
    if hasattr(run_or_style, "_element"):
        run_or_style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    if size is not None:
        font.size = Pt(size)
    if bold is not None:
        font.bold = bold


def add_page_border(section) -> None:
    sect_pr = section._sectPr
    pg_borders = OxmlElement("w:pgBorders")
    pg_borders.set(qn("w:offsetFrom"), "page")
    for edge in ("top", "left", "bottom", "right"):
        elem = OxmlElement(f"w:{edge}")
        elem.set(qn("w:val"), "single")
        elem.set(qn("w:sz"), "8")
        elem.set(qn("w:space"), "18")
        elem.set(qn("w:color"), "D9E4EE")
        pg_borders.append(elem)
    sect_pr.append(pg_borders)


def add_body_paragraph(doc: Document, text: str, *, first_line_chars: int = 2, center: bool = False) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = 1.5
    if first_line_chars:
        p.paragraph_format.first_line_indent = Cm(first_line_chars * 0.74)
    run = p.add_run(text)
    set_cn_font(run, size=12)


def add_caption(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.line_spacing = 1.2
    run = p.add_run(text)
    set_cn_font(run, size=11, bold=True)


def build_doc() -> Document:
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2.3)
    section.bottom_margin = Cm(2.1)
    section.left_margin = Cm(2.4)
    section.right_margin = Cm(2.2)
    add_page_border(section)

    for style_name in ["Normal", "Title", "Heading 1", "Heading 2"]:
        style = doc.styles[style_name]
        set_cn_font(style, size=12 if style_name == "Normal" else None)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(8)
    title_run = title.add_run("三、应用过程与效果")
    set_cn_font(title_run, size=16, bold=True)

    paragraphs = [
        "本项目在《实用药物学》课程“抗高血压药——RAAS抑制药”教学专题中开展应用。课堂实施时，教师先以模拟患者用药咨询任务导入情境，由学生登录平台、选择案例并进入智能体问答界面，随后围绕患者提出的服药时间、不良反应、依从性管理、用药监测等问题进行语音作答。系统自动完成语音转写、智能评分、建议生成和结果留存，学生能够在一次训练中同步看到自己的作答文本、总成绩、分项得分以及针对性改进意见，从而把药理知识学习与岗位沟通训练有机结合起来。",
        "在课堂应用完成后，项目通过超星学习通向学生发布课后问卷，对智能体平台的使用体验、课堂参与、知识掌握、能力迁移和整体教学成效进行追踪调查。问卷共包含15个量表题，有效样本量为131份，能够较为客观地反映学生在使用智能体后的主观感受与学习成效评价。根据问卷统计结果，学生对本次AI结合教学的总体平均评分为4.28分（5分制），整体赞同率达到81.58%，说明平台在真实课堂场景中具有较好的接受度和应用基础。",
        "从整体作答结构来看，学生对本次智能体教学持明显积极态度。图5显示，问卷作答主要集中在“同意”和“非常同意”两个层级，中立评价占比较小，负向评价仅占极少数。其中，“非常同意”占42.1%，“同意”占39.5%，两者合计超过八成。这表明大部分学生能够认可智能体在课程学习中的实际作用，尤其是在模拟真实咨询场景、促进课堂参与和提供即时反馈方面，形成了较为一致的正向体验。",
    ]
    for text in paragraphs:
        add_body_paragraph(doc, text)

    for filename, caption in FIGURES[:2]:
        doc.add_picture(str(IMG_BASE / filename), width=Cm(15.8))
        add_caption(doc, caption)
        add_body_paragraph(doc, "数据来源：超星学习通课后问卷调查（有效样本 n=131）。", first_line_chars=0, center=True)

    more_paragraphs = [
        "从核心维度表现看，学生对“AI体验”维度评价最高，平均分为4.38分，赞同率达到88.0%；“教学成效”维度平均分为4.32分，“课堂参与”维度平均分为4.27分，均处于较高水平。相较之下，“知识掌握”和“能力迁移”两个维度的均分分别为4.16分和4.15分，虽然略低于前述维度，但整体仍保持在4分以上，说明学生不仅认可这种教学方式“好用、好参与”，也普遍认为它对专业知识理解和用药咨询能力提升具有实际帮助。",
        "结合课堂观察来看，智能体平台在应用过程中较好地解决了传统讲授和一般角色扮演中“情境不稳定、反馈不及时、个体练习不足”的问题。学生在面对患者提问时需要主动组织语言、调用专业知识并作出具有解释性的回答，课堂中的学习活动因此从“听讲记忆”转向“带着任务输出”。这种变化有助于激发学生参与意愿，也使药学服务能力训练更贴近真实岗位要求。",
    ]
    for text in more_paragraphs:
        add_body_paragraph(doc, text)

    for filename, caption in FIGURES[2:4]:
        doc.add_picture(str(IMG_BASE / filename), width=Cm(15.8))
        add_caption(doc, caption)
        add_body_paragraph(doc, "数据来源：超星学习通课后问卷调查（有效样本 n=131）。", first_line_chars=0, center=True)

    more_paragraphs = [
        "从具体题项看，学生对平台“操作简单，易于上手”的评价最高，平均分达到4.44分；“AI提供的反馈（如指出不足、给出建议、评分）对我改进学习有帮助”平均分为4.40分；“我对本次AI结合教学的《实用药物学》课程总体感到满意”平均分为4.39分。与此同时，“AI模拟患者的对话情境可更贴近药师与患者真实对话场景”“制作‘如何正确使用降压药’短视频能让我对知识印象更深刻”“我认为这种教学方式有助于提升我的岗位胜任能力”等题项平均分也均达到4.28分以上。这说明学生不仅认可平台的可操作性，更认可其在促进理解、强化练习和提升岗位适应能力方面的价值。",
        "热力图进一步显示，多个关键指标同时呈现出“高均分、低负向比例”的特征。其中，与平台易用性、反馈有效性、课程满意度和职业认同感相关的题项表现尤为突出，说明该成果在“能不能用”“愿不愿用”“用了有没有帮助”三个层面均形成了较强支撑。对于课堂教学而言，这种结果意味着智能体平台不仅是一个展示型工具，更具备转化为常态化教学资源的潜力。",
    ]
    for text in more_paragraphs:
        add_body_paragraph(doc, text)

    for filename, caption in FIGURES[4:]:
        doc.add_picture(str(IMG_BASE / filename), width=Cm(15.8))
        add_caption(doc, caption)
        add_body_paragraph(doc, "数据来源：超星学习通课后问卷调查（有效样本 n=131）。", first_line_chars=0, center=True)

    closing = [
        "从教学效益角度分析，本项目至少在三个方面体现出较为明确的应用价值。第一，提升了课堂训练效率。学生在一次作答中即可同步获得转写结果、评分和建议，教师不再需要完全依赖课后逐条点评，过程性评价效率明显提高。第二，增强了学习兴趣和课堂参与度。围绕真实患者任务展开的问答练习，使学生更愿意主动表达、主动思考，课堂活动的参与感明显增强。第三，强化了知识应用与岗位能力之间的衔接。学生不仅学习药物知识本身，还需要将知识转化为面向患者的解释与指导，这对于培养职业沟通能力、服务意识和岗位胜任力具有直接促进作用。",
        "总体来看，本项目在真实课堂中的应用已形成较完整的“情境导入—智能交互—即时反馈—课后追踪”链条。课后调查数据表明，学生对智能体平台的易用性、教学有效性和岗位价值普遍持积极态度，尤其在AI体验、课堂参与和整体满意度方面表现突出。由此可见，该成果不仅能够作为课堂中的辅助教学工具使用，也具备进一步拓展为药学服务实训资源和课程智能教学支持系统的现实基础。",
    ]
    for text in closing:
        add_body_paragraph(doc, text)

    return doc


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    doc = build_doc()
    doc.save(OUTPUT_PATH)
    print(OUTPUT_PATH)


if __name__ == "__main__":
    main()
