from __future__ import annotations

from datetime import datetime
from pathlib import Path

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)


PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_ROOT / "output" / "pdf"
OUTPUT_PATH = OUTPUT_DIR / "medical_teaching_agent_documentation.pdf"

PROJECT_TITLE = "《实用药物学》课程模拟用药咨询智能体平台"
PROJECT_SHORT = "medical_teaching_agent"
AUTHOR = "黄依韵"
ORGANIZATION = "广州市医药职业学校"

FONT_TEXT = "MicrosoftYaHei"
FONT_BOLD = "SimHei"


def ensure_dirs() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def register_fonts() -> None:
    pdfmetrics.registerFont(TTFont(FONT_TEXT, r"C:\Windows\Fonts\msyh.ttc"))
    pdfmetrics.registerFont(TTFont(FONT_BOLD, r"C:\Windows\Fonts\simhei.ttf"))


class ManualDocTemplate(BaseDocTemplate):
    def __init__(self, filename: str, **kwargs):
        super().__init__(filename, **kwargs)
        frame = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="normal")
        self.addPageTemplates([PageTemplate(id="manual", frames=[frame], onPage=self._draw_page)])

    def _draw_page(self, canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#D8E4F0"))
        canvas.setLineWidth(0.8)
        canvas.line(doc.leftMargin, A4[1] - 12 * mm, A4[0] - doc.rightMargin, A4[1] - 12 * mm)
        canvas.setFont(FONT_TEXT, 9)
        canvas.setFillColor(colors.HexColor("#475569"))
        canvas.drawString(doc.leftMargin, A4[1] - 9 * mm, PROJECT_TITLE)
        canvas.drawRightString(A4[0] - doc.rightMargin, 8 * mm, f"Page {canvas.getPageNumber()}")
        canvas.restoreState()


def make_styles():
    base = getSampleStyleSheet()
    base.add(
        ParagraphStyle(
            name="CoverTitle",
            parent=base["Title"],
            fontName=FONT_BOLD,
            fontSize=24,
            leading=30,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#0F172A"),
            spaceAfter=10,
        )
    )
    base.add(
        ParagraphStyle(
            name="SubTitle",
            parent=base["Normal"],
            fontName=FONT_TEXT,
            fontSize=12,
            leading=18,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#334155"),
        )
    )
    base.add(
        ParagraphStyle(
            name="H1CN",
            parent=base["Heading1"],
            fontName=FONT_BOLD,
            fontSize=18,
            leading=24,
            textColor=colors.HexColor("#0F172A"),
            spaceBefore=8,
            spaceAfter=8,
        )
    )
    base.add(
        ParagraphStyle(
            name="H2CN",
            parent=base["Heading2"],
            fontName=FONT_BOLD,
            fontSize=13,
            leading=18,
            textColor=colors.HexColor("#0F172A"),
            spaceBefore=6,
            spaceAfter=6,
        )
    )
    base.add(
        ParagraphStyle(
            name="BodyCN",
            parent=base["BodyText"],
            fontName=FONT_TEXT,
            fontSize=10,
            leading=17,
            alignment=TA_LEFT,
            textColor=colors.HexColor("#334155"),
            spaceAfter=5,
            wordWrap="CJK",
        )
    )
    base.add(
        ParagraphStyle(
            name="Caption",
            parent=base["BodyText"],
            fontName=FONT_BOLD,
            fontSize=9.5,
            leading=14,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#0F172A"),
            spaceAfter=4,
            spaceBefore=4,
        )
    )
    base.add(
        ParagraphStyle(
            name="Small",
            parent=base["BodyText"],
            fontName=FONT_TEXT,
            fontSize=9,
            leading=14,
            textColor=colors.HexColor("#475569"),
            wordWrap="CJK",
        )
    )
    base.add(
        ParagraphStyle(
            name="TableHead",
            parent=base["BodyText"],
            fontName=FONT_BOLD,
            fontSize=9,
            leading=12,
            textColor=colors.white,
            alignment=TA_CENTER,
            wordWrap="CJK",
        )
    )
    base.add(
        ParagraphStyle(
            name="TableCell",
            parent=base["BodyText"],
            fontName=FONT_TEXT,
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#0F172A"),
            alignment=TA_LEFT,
            wordWrap="CJK",
        )
    )
    base.add(
        ParagraphStyle(
            name="TableCellCenter",
            parent=base["BodyText"],
            fontName=FONT_TEXT,
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#0F172A"),
            alignment=TA_CENTER,
            wordWrap="CJK",
        )
    )
    return base


def make_para(text: str, style) -> Paragraph:
    return Paragraph(str(text).replace("\n", "<br/>"), style)


def info_table(styles) -> Table:
    rows = [
        [make_para("作者", styles["TableCell"]), make_para(AUTHOR, styles["TableCell"])],
        [make_para("单位", styles["TableCell"]), make_para(ORGANIZATION, styles["TableCell"])],
        [make_para("项目名称", styles["TableCell"]), make_para(PROJECT_TITLE, styles["TableCell"])],
        [make_para("项目代号", styles["TableCell"]), make_para(PROJECT_SHORT, styles["TableCell"])],
        [make_para("文档类型", styles["TableCell"]), make_para("使用手册、安装手册、开发记录与复现说明", styles["TableCell"])],
        [make_para("生成时间", styles["TableCell"]), make_para(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), styles["TableCell"])],
    ]
    table = Table(rows, colWidths=[34 * mm, 126 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FBFF")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D7E3F1")),
                ("FONTNAME", (0, 0), (0, -1), FONT_BOLD),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    return table


def simple_table(title: str, headers: list[str], rows: list[list[str]], widths: list[float], styles) -> list:
    story = [Paragraph(title, styles["Caption"])]
    table_rows = [[make_para(cell, styles["TableHead"]) for cell in headers]]
    for row in rows:
        table_rows.append([make_para(cell, styles["TableCell"]) for cell in row])
    table = Table(table_rows, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#D7E3F1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#FFFFFF"), colors.HexColor("#F8FBFF")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(table)
    return story


def architecture_drawing() -> Drawing:
    d = Drawing(500, 205)
    box_fill = colors.HexColor("#F8FBFF")
    box_stroke = colors.HexColor("#1D9BF0")
    box_shadow = colors.HexColor("#DCEBFA")
    dark = colors.HexColor("#0F172A")
    line_color = colors.HexColor("#334155")

    def arrow(x1: int, y1: int, x2: int, y2: int):
        d.add(Line(x1, y1, x2, y2, strokeColor=line_color, strokeWidth=1.5))
        if x2 >= x1:
            d.add(Line(x2 - 6, y2 + 4, x2, y2, strokeColor=line_color, strokeWidth=1.5))
            d.add(Line(x2 - 6, y2 - 4, x2, y2, strokeColor=line_color, strokeWidth=1.5))
        else:
            d.add(Line(x2 + 6, y2 + 4, x2, y2, strokeColor=line_color, strokeWidth=1.5))
            d.add(Line(x2 + 6, y2 - 4, x2, y2, strokeColor=line_color, strokeWidth=1.5))

    def box(x: int, y: int, w: int, h: int, title: str, body: str):
        d.add(Rect(x + 3, y - 3, w, h, rx=10, ry=10, fillColor=box_shadow, strokeColor=box_shadow, strokeWidth=0))
        d.add(Rect(x, y, w, h, rx=10, ry=10, fillColor=box_fill, strokeColor=box_stroke, strokeWidth=1.6))
        d.add(Line(x + 12, y + h - 24, x + w - 12, y + h - 24, strokeColor=colors.HexColor("#BFDBFE"), strokeWidth=1))
        d.add(String(x + 12, y + h - 17, title, fontName=FONT_BOLD, fontSize=10.5, fillColor=dark))
        body_lines = body.split("\n")
        offset = 39
        for line in body_lines:
            d.add(String(x + 12, y + h - offset, line, fontName=FONT_TEXT, fontSize=8.8, fillColor=dark))
            offset += 12

    box(8, 116, 108, 66, "学生端界面", "登录\n案例选择\n语音作答")
    box(136, 116, 108, 66, "患者交互层", "案例驱动提问\n状态感知\n智能追问")
    box(264, 116, 118, 66, "AI 能力层", "语音转写\nDeepSeek 评分\n知识库参考")
    box(402, 116, 90, 66, "数据层", "SQLite\n成绩留存\nExcel 导出")
    box(136, 26, 246, 66, "课程知识库与规则层", "课程标准、电子教材、课件资料、评分指标\n按案例主题抽取参考片段，作为评分增强输入")

    arrow(116, 149, 136, 149)
    arrow(244, 149, 264, 149)
    arrow(382, 149, 402, 149)
    d.add(Line(323, 116, 323, 102, strokeColor=line_color, strokeWidth=1.5))
    d.add(Line(323, 102, 259, 102, strokeColor=line_color, strokeWidth=1.5))
    d.add(Line(259, 102, 259, 92, strokeColor=line_color, strokeWidth=1.5))
    d.add(Line(255, 98, 259, 92, strokeColor=line_color, strokeWidth=1.5))
    d.add(Line(263, 98, 259, 92, strokeColor=line_color, strokeWidth=1.5))
    return d


def process_drawing() -> Drawing:
    d = Drawing(500, 132)
    dark = colors.HexColor("#0F172A")
    accent = colors.HexColor("#1D9BF0")
    fill = colors.HexColor("#F8FBFF")
    shadow = colors.HexColor("#DCEBFA")
    line_color = colors.HexColor("#334155")

    steps = [
        ("1 登录", "姓名学号录入"),
        ("2 选案", "选择训练案例"),
        ("3 提问", "患者发起提问"),
        ("4 作答", "学生语音回答"),
        ("5 转写", "SiliconFlow STT"),
        ("6 评分", "DeepSeek 评分\n知识库参考"),
        ("7 留存", "结果展示\n成绩入库"),
    ]

    def arrow(x1: int, y1: int, x2: int, y2: int):
        d.add(Line(x1, y1, x2, y2, strokeColor=line_color, strokeWidth=1.4))
        d.add(Line(x2 - 5, y2 + 4, x2, y2, strokeColor=line_color, strokeWidth=1.4))
        d.add(Line(x2 - 5, y2 - 4, x2, y2, strokeColor=line_color, strokeWidth=1.4))

    box_w = 58
    box_h = 58
    gap = 10
    x = 10
    y = 42

    for idx, (title, desc) in enumerate(steps):
        d.add(Rect(x + 2, y - 2, box_w, box_h, rx=10, ry=10, fillColor=shadow, strokeColor=shadow, strokeWidth=0))
        d.add(Rect(x, y, box_w, box_h, rx=10, ry=10, fillColor=fill, strokeColor=accent, strokeWidth=1.5))
        d.add(String(x + 9, y + 39, title, fontName=FONT_BOLD, fontSize=8.5, fillColor=dark))
        desc_lines = desc.split("\n")
        top_y = y + 22
        for line_index, line in enumerate(desc_lines):
            d.add(String(x + 9, top_y - line_index * 10, line, fontName=FONT_TEXT, fontSize=6.9, fillColor=dark))
        if idx < len(steps) - 1:
            arrow(x + box_w, y + box_h / 2, x + box_w + gap, y + box_h / 2)
        x += box_w + gap
    return d


def build_story(styles) -> list:
    story: list = []

    story.append(Spacer(1, 26 * mm))
    story.append(Paragraph(PROJECT_SHORT, styles["SubTitle"]))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(PROJECT_TITLE, styles["CoverTitle"]))
    story.append(Paragraph("使用手册、安装手册、开发记录与复现说明", styles["SubTitle"]))
    story.append(Spacer(1, 10 * mm))
    story.append(
        Paragraph(
            "本文档用于项目提交、技术评审与复现参考，内容覆盖系统定位、部署环境、接口配置、使用流程、开发过程、测试验收与成果留存方案。",
            styles["BodyCN"],
        )
    )
    story.append(Spacer(1, 4 * mm))
    story.append(info_table(styles))
    story.append(PageBreak())

    story.append(Paragraph("1. 项目概述", styles["H1CN"]))
    story.append(
        Paragraph(
            "本平台面向《实用药物学》课程模拟用药咨询教学场景，构建患者提问、学生语音作答、模型评分、知识库参考与成绩留存的一体化训练闭环。",
            styles["BodyCN"],
        )
    )
    story.append(
        Paragraph(
            "系统当前接入高血压用药咨询与冠心病心绞痛用药咨询两类完整案例，适配课堂训练、技能考核、项目展示和课程资源沉淀等多种应用场景。",
            styles["BodyCN"],
        )
    )
    story.extend(
        simple_table(
            "表 1 项目定位与竞赛价值",
            ["维度", "设计说明"],
            [
                ["教学定位", "围绕药学服务核心能力，训练学生的用药指导、风险识别、沟通表达与临床判断能力。"],
                ["展示亮点", "数字患者交互、学生语音作答、自动转写、知识库增强评分、可视化结果展示、后台成绩留存。"],
                ["价值导向", "强调合理用药、患者安全、职业规范与以患者为中心的人文沟通，体现医药教学中的责任意识与服务意识。"],
                ["推广价值", "案例脚本、知识库、评分规则和平台框架均支持扩展，可复制到更多药物学专题与教学任务。"],
            ],
            [28 * mm, 142 * mm],
            styles,
        )
    )
    story.append(PageBreak())

    story.append(Paragraph("2. 系统架构与业务流程", styles["H1CN"]))
    story.append(
        Paragraph(
            "系统采用“前端交互 + 模型能力 + 本地存储”的轻量化结构。前端负责流程编排与交互呈现，模型负责语音理解、评分分析与反馈生成，后台负责成绩留存和管理。",
            styles["BodyCN"],
        )
    )
    story.append(
        Paragraph(
            "患者交互层以案例任务为驱动，根据当前轮次、学生回答内容和评分关注点组织提问与追问，从而形成更接近真实药学服务场景的训练过程。",
            styles["BodyCN"],
        )
    )
    story.append(architecture_drawing())
    story.append(Paragraph("图 1 平台总体架构图", styles["Caption"]))
    story.append(Spacer(1, 4 * mm))
    story.append(process_drawing())
    story.append(Paragraph("图 2 学生端业务流程图", styles["Caption"]))
    story.append(Spacer(1, 4 * mm))
    story.extend(
        simple_table(
            "表 2 核心模块说明",
            ["模块", "职责"],
            [
                ["登录与案例大厅", "录入姓名学号，选择教学案例，管理模型参数与运行入口。"],
                ["患者交互模块", "根据案例脚本与学生回答组织患者提问、追问与交互节奏。"],
                ["语音处理模块", "调用 SiliconFlow 语音转写接口，将麦克风录音转换为文本。"],
                ["评分模块", "结合案例目标、学生回答与知识库参考内容，生成结构化评分、评价与改进建议。"],
                ["知识库模块", "读取 docx、pdf、pptx、txt、md 等教学资料，按案例关键词筛选参考片段。"],
                ["后台成绩模块", "保存学生信息、案例成绩与反馈结果，支持查看、修改、删除和 Excel 导出。"],
            ],
            [34 * mm, 136 * mm],
            styles,
        )
    )
    story.append(PageBreak())

    story.append(Paragraph("3. 安装手册", styles["H1CN"]))
    story.append(
        Paragraph(
            "项目面向本地演示环境设计，推荐部署于 Windows 10 或 Windows 11。Python 3.11 至 3.13 均可运行，整体依赖轻量，不要求额外数据库服务器。",
            styles["BodyCN"],
        )
    )
    story.extend(
        simple_table(
            "表 3 运行环境建议",
            ["项目", "建议配置"],
            [
                ["操作系统", "Windows 10 / Windows 11"],
                ["Python", "3.11 - 3.13"],
                ["依赖组件", "gradio、plotly、requests、python-docx、pypdf"],
                ["网络要求", "可访问 SiliconFlow 接口服务"],
                ["浏览器", "Chrome 或 Edge 最新版本"],
                ["知识库目录", "课程标准、电子教材、课件资料等文件路径可读"],
            ],
            [38 * mm, 132 * mm],
            styles,
        )
    )
    story.append(Paragraph("安装步骤", styles["H2CN"]))
    for line in [
        "1. 准备 Python 环境并创建独立虚拟环境。",
        "2. 在项目根目录执行 `pip install -r requirements.txt` 安装依赖。",
        "3. 核对 `local_settings.json` 中的接口、模型、知识库路径与资源配置。",
        "4. 检查案例资源文件与知识库文件目录是否可访问。",
        "5. 执行 `python app.py`，等待控制台输出学生端与后台端本地 URL。",
    ]:
        story.append(Paragraph(line, styles["BodyCN"]))
    story.append(PageBreak())

    story.append(Paragraph("4. 接口与配置说明", styles["H1CN"]))
    story.append(
        Paragraph(
            "`local_settings.json` 是系统运行的核心配置文件，用于集中管理 SiliconFlow 接口、DeepSeek 模型、知识库来源与案例资源设置。",
            styles["BodyCN"],
        )
    )
    story.extend(
        simple_table(
            "表 4 SiliconFlow 接口配置",
            ["配置项", "说明"],
            [
                [
                    "speech.api_base",
                    "语音转文字接口地址，当前使用 `https://api.siliconflow.cn/v1/audio/transcriptions`。",
                ],
                [
                    "speech.model",
                    "语音转写模型，当前使用 `FunAudioLLM/SenseVoiceSmall`，负责将学生录音转换为可评分文本。",
                ],
                [
                    "speech.api_key",
                    "SiliconFlow 语音转写接口密钥，用于认证 `audio/transcriptions` 请求。",
                ],
                [
                    "chat.api_base",
                    "文本分析与评分接口地址，当前使用 `https://api.siliconflow.cn/v1/chat/completions`。",
                ],
                [
                    "chat.model",
                    "评分模型，当前使用 `deepseek-ai/DeepSeek-V3.2`。该模型通过 SiliconFlow 的 `chat/completions` 端点调用，用于结构化评分、评语生成与改进建议输出。",
                ],
                [
                    "chat.api_key",
                    "SiliconFlow 聊天补全接口密钥，用于 DeepSeek API 调用认证。",
                ],
            ],
            [42 * mm, 128 * mm],
            styles,
        )
    )
    story.extend(
        simple_table(
            "表 5 业务配置项说明",
            ["配置项", "用途"],
            [
                ["knowledge_base.enabled", "控制是否启用知识库增强评分。"],
                ["knowledge_base.sources", "配置课程标准、电子教材、课件目录等知识库来源。"],
                ["knowledge_base.max_reference_chars", "限制单次评分注入的参考文本规模，保证响应效率。"],
                ["assets.*", "管理不同案例的资源路径与案例元数据。"],
            ],
            [52 * mm, 118 * mm],
            styles,
        )
    )
    story.append(
        Paragraph(
            "评分调用链路分为两步。第一步，系统将学生录音发送到 SiliconFlow Speech API 完成语音转写；第二步，系统将案例问题、学生回答、评分规则和可用知识库参考内容一并提交给 SiliconFlow Chat API，由 DeepSeek-V3.2 输出 JSON 结构化评分结果。",
            styles["BodyCN"],
        )
    )
    story.append(
        Paragraph(
            "知识库采用“参考增强”策略。若知识库存在与当前案例相关的课程内容，系统将提取摘要作为评分参考；若未命中相关内容，评分仍可基于模型理解正常完成。",
            styles["BodyCN"],
        )
    )
    story.append(PageBreak())

    story.append(Paragraph("5. 使用手册", styles["H1CN"]))
    story.append(
        Paragraph(
            "平台分为学生端和后台端两个本地页面。学生端负责案例训练与即时评分，后台端负责成绩汇总、数据修订、记录删除与 Excel 导出。",
            styles["BodyCN"],
        )
    )
    story.extend(
        simple_table(
            "表 6 学生端使用流程",
            ["步骤", "操作说明"],
            [
                ["登录", "输入姓名、学号，确认基础信息后进入案例大厅。"],
                ["选案", "选择高血压用药咨询或冠心病用药咨询案例。"],
                ["听题", "患者根据案例轮次发起问题，学生进入当前题目作答准备。"],
                ["作答", "学生开启语音输入，完成口头回答。"],
                ["转写", "系统自动完成录音转写，并展示文字结果。"],
                ["继续答题", "系统依据当前进度进入下一题，直至完成全部问答。"],
                ["查看结果", "展示总分、分项得分、图表化结果、评价与改进建议。"],
            ],
            [22 * mm, 148 * mm],
            styles,
        )
    )
    story.extend(
        simple_table(
            "表 7 后台端使用流程",
            ["步骤", "操作说明"],
            [
                ["查看总表", "查看全部学生记录、案例名称、总分与评价摘要。"],
                ["选中记录", "点击表格中的某一行，将记录加载到编辑区。"],
                ["修改记录", "可直接修订姓名、学号、案例、总分、评价和改进建议。"],
                ["删除记录", "删除当前选中记录，用于清理测试数据或错误成绩。"],
                ["导出成绩", "一键导出 Excel 文件，便于归档、汇总与提交。"],
            ],
            [22 * mm, 148 * mm],
            styles,
        )
    )
    story.append(PageBreak())

    story.append(Paragraph("6. 开发记录", styles["H1CN"]))
    story.append(
        Paragraph(
            "项目开发遵循“需求建模、案例设计、交互实现、模型接入、数据留存、交付优化”的完整流程，确保平台兼顾教学逻辑、技术可行性与展示完整性。",
            styles["BodyCN"],
        )
    )
    story.extend(
        simple_table(
            "表 8 开发阶段记录",
            ["阶段", "目标", "形成成果"],
            [
                ["需求建模", "明确课程场景、目标用户、案例边界与评分结构。", "形成项目定位、功能范围、评分维度与展示路径。"],
                ["案例设计", "构建患者角色、问题链和能力考察点。", "形成高血压与冠心病两类完整案例，并预留扩展接口。"],
                ["交互实现", "完成登录、选案、问答推进、语音作答与结果呈现。", "形成学生端完整训练闭环。"],
                ["模型接入", "接入语音转写、DeepSeek 评分与知识库增强逻辑。", "形成 STT、LLM 与知识库协同评分能力。"],
                ["数据留存", "建立成绩数据库、后台管理页与 Excel 导出能力。", "形成可追踪、可管理、可导出的成绩体系。"],
                ["交付优化", "统一界面风格、文档输出与复现材料结构。", "形成代码 PDF、文档 PDF 与统一配置方案。"],
            ],
            [22 * mm, 38 * mm, 100 * mm],
            styles,
        )
    )
    story.append(
        Paragraph(
            "系统采用前端交互、模型能力与本地存储协同的分层方案。患者交互负责组织问题链，语音与评分接口负责理解与评价，知识库负责提供课程参考，后台负责形成可追溯的结果资产。",
            styles["BodyCN"],
        )
    )
    story.append(PageBreak())

    story.append(Paragraph("7. 测试与验收", styles["H1CN"]))
    story.append(
        Paragraph(
            "验收重点聚焦核心业务链路的完整性与稳定性，即“能启动、能选案、能作答、能转写、能评分、能留存、能导出”。",
            styles["BodyCN"],
        )
    )
    story.extend(
        simple_table(
            "表 9 关键验收项",
            ["验收项", "判定标准"],
            [
                ["启动成功", "学生端和后台端本地 URL 均可正常打开。"],
                ["案例进入成功", "案例大厅可展示已接入的高血压与冠心病案例。"],
                ["患者交互成功", "患者问题可正常触发，问答流程可按轮次推进。"],
                ["语音转写成功", "录音结束后能够返回文本结果，并在界面展示。"],
                ["评分生成成功", "系统可返回总分、分项得分、评价与改进建议。"],
                ["知识库增强成功", "存在匹配资料时，评分过程可结合知识库参考内容。"],
                ["数据落库成功", "成绩记录可在后台查看、编辑、删除与导出。"],
            ],
            [40 * mm, 130 * mm],
            styles,
        )
    )
    story.append(PageBreak())

    story.append(Paragraph("8. 复现与提交说明", styles["H1CN"]))
    story.append(
        Paragraph(
            "为满足“可复现”要求，提交材料应同时覆盖源代码、配置说明、接口说明、文档材料与数据留存方案，从而保证第三方能够基于同类环境快速复建系统。",
            styles["BodyCN"],
        )
    )
    story.extend(
        simple_table(
            "表 10 建议提交清单",
            ["材料", "建议内容"],
            [
                ["代码材料 PDF", "完整 Python 代码、模块分类与文件说明。"],
                ["文档材料 PDF", "安装手册、使用手册、开发记录、测试验收与复现说明。"],
                ["源代码目录", "项目源码、requirements.txt、local_settings.json 示例文件。"],
                ["知识库说明", "课程标准、电子教材、课件资料等知识库来源与组织方式说明。"],
                ["接口说明", "SiliconFlow Speech API、SiliconFlow Chat API、DeepSeek-V3.2 模型与认证配置说明。"],
            ],
            [34 * mm, 136 * mm],
            styles,
        )
    )
    story.append(
        Paragraph(
            "当前平台已形成可运行、可评分、可留存、可扩展的课程智能体原型。后续可继续扩充病例专题、补充知识库材料，并沉淀为面向药学服务教学的系列化智能训练平台。",
            styles["BodyCN"],
        )
    )
    return story


def build_pdf(output_path: Path) -> None:
    ensure_dirs()
    register_fonts()
    styles = make_styles()

    doc = ManualDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=17 * mm,
        rightMargin=17 * mm,
        topMargin=16 * mm,
        bottomMargin=14 * mm,
        title=PROJECT_TITLE,
        author=AUTHOR,
    )
    story = build_story(styles)
    doc.build(story)


if __name__ == "__main__":
    build_pdf(OUTPUT_PATH)
    print(OUTPUT_PATH)
