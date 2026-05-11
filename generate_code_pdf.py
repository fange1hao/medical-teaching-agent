from __future__ import annotations

import math
import os
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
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
    Preformatted,
    Spacer,
    Table,
    TableStyle,
)


PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_ROOT / "output" / "pdf"
TMP_DIR = PROJECT_ROOT / "tmp" / "pdfs"
OUTPUT_PATH = OUTPUT_DIR / "medical_teaching_agent_v1_code_catalog.pdf"
PROJECT_DISPLAY_NAME = "《实用药物学》课程模拟用药咨询智能体平台"
PROJECT_SHORT_NAME = "medical_teaching_agent"


FONT_TEXT = "MicrosoftYaHei"
FONT_TEXT_BOLD = "SimHei"
FONT_CODE = "SimSun"


@dataclass
class FileEntry:
    category: str
    title: str
    rel_path: str
    description: str
    path: Path
    line_count: int
    size_bytes: int
    content: str


def ensure_dirs() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)


def register_fonts() -> None:
    pdfmetrics.registerFont(TTFont(FONT_TEXT, r"C:\Windows\Fonts\msyh.ttc"))
    pdfmetrics.registerFont(TTFont(FONT_TEXT_BOLD, r"C:\Windows\Fonts\simhei.ttf"))
    pdfmetrics.registerFont(TTFont(FONT_CODE, r"C:\Windows\Fonts\simsun.ttc"))


def build_entries() -> list[FileEntry]:
    file_map = [
        ("一、核心入口", "主应用入口", "app.py", "Gradio 主界面、页面跳转、会话流程、后台成绩页与双端口启动。"),
        ("一、核心入口", "示例脚本", "example.py", "轻量示例或调试入口文件。"),
        ("一、核心入口", "代码汇编导出脚本", "generate_code_pdf.py", "将项目全部 Python 源码按分类整理并导出为 PDF 文档。"),
        ("二、配置与案例", "应用配置", "app_config.py", "目录、数据库、音频归档、本地设置和素材路径基础配置。"),
        ("二、配置与案例", "案例目录", "case_data.py", "案例标题、患者角色、问题列表、视频路径与评分关注点。"),
        ("三、提示词与评估", "评分提示词", "prompts.py", "不同案例的评分 system prompt 与 user prompt 生成逻辑。"),
        ("三、提示词与评估", "评分服务", "services/scoring.py", "AI 评分、归一化处理与兜底评分逻辑。"),
        ("四、平台接入与存储", "SiliconFlow 接口", "services/siliconflow_client.py", "语音转写和聊天补全接口调用封装。"),
        ("四、平台接入与存储", "知识库服务", "services/knowledge_base.py", "课程标准、教材和课件文本抽取、筛选与参考摘要生成。"),
        ("四、平台接入与存储", "数据存储服务", "services/storage.py", "SQLite 表结构、成绩写入、查询、更新与删除逻辑。"),
        ("四、平台接入与存储", "服务包初始化", "services/__init__.py", "服务层包标识文件。"),
    ]

    entries: list[FileEntry] = []
    for category, title, rel_path, description in file_map:
        path = PROJECT_ROOT / rel_path
        content = path.read_text(encoding="utf-8")
        entries.append(
            FileEntry(
                category=category,
                title=title,
                rel_path=rel_path.replace("\\", "/"),
                description=description,
                path=path,
                line_count=len(content.splitlines()),
                size_bytes=path.stat().st_size,
                content=content,
            )
        )
    return entries


def byte_to_kb(size_bytes: int) -> str:
    return f"{size_bytes / 1024:.1f} KB"


def east_asian_width_units(text: str) -> int:
    total = 0
    for ch in text:
        total += 2 if unicodedata.east_asian_width(ch) in {"W", "F"} else 1
    return total


def wrap_code_line(text: str, max_units: int = 120) -> list[str]:
    if not text:
        return [""]

    lines: list[str] = []
    current = ""
    current_units = 0
    for ch in text:
        char_units = 2 if unicodedata.east_asian_width(ch) in {"W", "F"} else 1
        if current and current_units + char_units > max_units:
            lines.append(current)
            current = ch
            current_units = char_units
        else:
            current += ch
            current_units += char_units
    if current or not lines:
        lines.append(current)
    return lines


def format_code_blocks(content: str, chunk_size: int = 62) -> list[str]:
    display_lines: list[str] = []
    for idx, raw_line in enumerate(content.splitlines(), start=1):
        expanded = raw_line.expandtabs(4)
        wrapped = wrap_code_line(expanded, max_units=120)
        prefix = f"{idx:04d} | "
        for sub_idx, part in enumerate(wrapped):
            if sub_idx == 0:
                display_lines.append(prefix + part)
            else:
                display_lines.append(" " * len(prefix) + "> " + part)

    blocks: list[str] = []
    for start in range(0, len(display_lines), chunk_size):
        blocks.append("\n".join(display_lines[start : start + chunk_size]))
    return blocks


class CodeCatalogDocTemplate(BaseDocTemplate):
    def __init__(self, filename: str, **kwargs):
        super().__init__(filename, **kwargs)
        frame = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="normal")
        self.addPageTemplates([PageTemplate(id="catalog", frames=[frame], onPage=self.draw_page)])
        self._current_section = ""

    def afterFlowable(self, flowable):
        if hasattr(flowable, "_toc_level") and hasattr(flowable, "_bookmark_name"):
            level = flowable._toc_level
            text = flowable.getPlainText()
            self.notify("TOCEntry", (level, text, self.page, flowable._bookmark_name))
            self.canv.bookmarkPage(flowable._bookmark_name)
            self.canv.addOutlineEntry(text, flowable._bookmark_name, level=level, closed=False)

    def draw_page(self, canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#D7E3F1"))
        canvas.setLineWidth(0.8)
        canvas.line(doc.leftMargin, A4[1] - 12 * mm, landscape(A4)[0] - doc.rightMargin, A4[1] - 12 * mm)
        canvas.setFont(FONT_TEXT, 9)
        canvas.setFillColor(colors.HexColor("#475569"))
        canvas.drawString(doc.leftMargin, landscape(A4)[1] - 9 * mm, PROJECT_DISPLAY_NAME)
        canvas.drawRightString(landscape(A4)[0] - doc.rightMargin, 8 * mm, f"Page {canvas.getPageNumber()}")
        canvas.restoreState()


def make_styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="CoverTitle",
            parent=styles["Title"],
            fontName=FONT_TEXT_BOLD,
            fontSize=25,
            leading=31,
            textColor=colors.HexColor("#0F172A"),
            alignment=TA_CENTER,
            spaceAfter=8,
        )
    )
    styles.add(
        ParagraphStyle(
            name="CoverSubTitle",
            parent=styles["Normal"],
            fontName=FONT_TEXT,
            fontSize=12,
            leading=18,
            textColor=colors.HexColor("#334155"),
            alignment=TA_CENTER,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SectionTitle",
            parent=styles["Heading1"],
            fontName=FONT_TEXT_BOLD,
            fontSize=18,
            leading=24,
            textColor=colors.HexColor("#0F172A"),
            spaceBefore=8,
            spaceAfter=10,
        )
    )
    styles.add(
        ParagraphStyle(
            name="FileTitle",
            parent=styles["Heading2"],
            fontName=FONT_TEXT_BOLD,
            fontSize=14,
            leading=20,
            textColor=colors.HexColor("#0F172A"),
            spaceBefore=10,
            spaceAfter=8,
        )
    )
    styles.add(
        ParagraphStyle(
            name="BodyCN",
            parent=styles["BodyText"],
            fontName=FONT_TEXT,
            fontSize=10,
            leading=16,
            textColor=colors.HexColor("#334155"),
            alignment=TA_LEFT,
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            name="MetaText",
            parent=styles["BodyText"],
            fontName=FONT_TEXT,
            fontSize=9,
            leading=14,
            textColor=colors.HexColor("#334155"),
            alignment=TA_LEFT,
        )
    )
    styles.add(
        ParagraphStyle(
            name="TOCEntry",
            parent=styles["BodyText"],
            fontName=FONT_TEXT,
            fontSize=10,
            leading=15,
            textColor=colors.HexColor("#0F172A"),
        )
    )
    styles.add(
        ParagraphStyle(
            name="CodeStyle",
            parent=styles["Code"],
            fontName=FONT_CODE,
            fontSize=7.5,
            leading=10.2,
            leftIndent=4,
            rightIndent=4,
            textColor=colors.HexColor("#0F172A"),
        )
    )
    return styles


def heading_paragraph(text: str, style, level: int, bookmark_name: str) -> Paragraph:
    paragraph = Paragraph(text, style)
    paragraph._toc_level = level
    paragraph._bookmark_name = bookmark_name
    return paragraph


def category_summary_table(category_entries: list[FileEntry]) -> Table:
    rows = [["文件", "相对路径", "行数", "作用说明"]]
    for entry in category_entries:
        rows.append([entry.title, entry.rel_path, str(entry.line_count), entry.description])

    table = Table(rows, colWidths=[38 * mm, 55 * mm, 16 * mm, 120 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), FONT_TEXT_BOLD),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("FONTNAME", (0, 1), (-1, -1), FONT_TEXT),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#D7E3F1")),
                ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F8FBFF")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#FFFFFF"), colors.HexColor("#F7FBFF")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEADING", (0, 1), (-1, -1), 13),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def file_meta_table(entry: FileEntry) -> Table:
    rows = [
        ["文件名称", entry.path.name, "相对路径", entry.rel_path],
        ["所属分类", entry.category, "代码行数", str(entry.line_count)],
        ["文件大小", byte_to_kb(entry.size_bytes), "内容说明", entry.description],
    ]
    table = Table(rows, colWidths=[24 * mm, 68 * mm, 24 * mm, 138 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FBFF")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#0F172A")),
                ("FONTNAME", (0, 0), (-1, -1), FONT_TEXT),
                ("FONTNAME", (0, 0), (0, -1), FONT_TEXT_BOLD),
                ("FONTNAME", (2, 0), (2, -1), FONT_TEXT_BOLD),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#D7E3F1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def cover_info_table(entries: list[FileEntry]) -> Table:
    category_count = len({entry.category for entry in entries})
    total_lines = sum(entry.line_count for entry in entries)
    rows = [
        ["作者", "黄依韵"],
        ["单位", "广州市医药职业学校"],
        ["项目目录", str(PROJECT_ROOT)],
        ["Python 文件数", str(len(entries))],
        ["分类数量", str(category_count)],
        ["总代码行数", str(total_lines)],
        ["生成时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
    ]
    table = Table(rows, colWidths=[34 * mm, 210 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FBFF")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D7E3F1")),
                ("FONTNAME", (0, 0), (0, -1), FONT_TEXT_BOLD),
                ("FONTNAME", (1, 0), (1, -1), FONT_TEXT),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#0F172A")),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    return table


def build_manual_toc(entries: list[FileEntry]) -> Table:
    rows = [["层级", "内容", "说明"]]
    seen_categories: set[str] = set()
    for entry in entries:
        if entry.category not in seen_categories:
            rows.append(["一级目录", entry.category, "分类章节"])
            seen_categories.add(entry.category)
        rows.append(["二级目录", f"{entry.path.name} - {entry.title}", entry.rel_path])

    table = Table(rows, colWidths=[28 * mm, 95 * mm, 140 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), FONT_TEXT_BOLD),
                ("FONTNAME", (0, 1), (-1, -1), FONT_TEXT),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#D7E3F1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#FFFFFF"), colors.HexColor("#F7FBFF")]),
                ("TEXTCOLOR", (0, 1), (0, -1), colors.HexColor("#0369A1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def build_story(entries: list[FileEntry], styles) -> list:
    story: list = []

    story.append(Spacer(1, 24 * mm))
    story.append(Paragraph(PROJECT_SHORT_NAME, styles["CoverSubTitle"]))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(PROJECT_DISPLAY_NAME, styles["CoverTitle"]))
    story.append(Paragraph("代码目录与完整源码汇编 PDF", styles["CoverSubTitle"]))
    story.append(Spacer(1, 10 * mm))
    story.append(
        Paragraph(
            "本文件将项目中的全部 Python 源码按职责分类整理，包含目录、文件概览、元数据与完整代码内容，便于展示、归档、评审和打印。",
            styles["BodyCN"],
        )
    )
    story.append(Spacer(1, 6 * mm))
    story.append(cover_info_table(entries))
    story.append(PageBreak())

    story.append(heading_paragraph("目录", styles["SectionTitle"], 0, "toc"))
    story.append(
        Paragraph(
            "目录页按分类和文件两级结构列出全部 Python 文件，后文按同样顺序展开完整代码。PDF 阅读器左侧书签也会同步显示这些章节，便于快速跳转。",
            styles["BodyCN"],
        )
    )
    story.append(build_manual_toc(entries))
    story.append(PageBreak())

    story.append(heading_paragraph("文件总览", styles["SectionTitle"], 0, "overview"))
    story.append(
        Paragraph(
            f"本项目当前共包含 {len(entries)} 个 Python 文件，分为核心入口、配置与案例、提示词与评估、平台接入与存储四大类。以下总表用于快速定位每个文件的职责。",
            styles["BodyCN"],
        )
    )
    story.append(category_summary_table(entries))
    story.append(PageBreak())

    categories = []
    for entry in entries:
        if entry.category not in categories:
            categories.append(entry.category)

    for category_index, category in enumerate(categories, start=1):
        category_entries = [entry for entry in entries if entry.category == category]
        story.append(heading_paragraph(category, styles["SectionTitle"], 0, f"category_{category_index}"))
        story.append(
            Paragraph(
                f"{category}共包含 {len(category_entries)} 个文件。先给出本类文件清单，再附上每个文件的完整代码，方便逐个查阅。",
                styles["BodyCN"],
            )
        )
        story.append(category_summary_table(category_entries))
        story.append(Spacer(1, 6 * mm))

        for file_index, entry in enumerate(category_entries, start=1):
            bookmark = f"file_{category_index}_{file_index}"
            story.append(
                heading_paragraph(
                    f"{entry.path.name} - {entry.title}",
                    styles["FileTitle"],
                    1,
                    bookmark,
                )
            )
            story.append(file_meta_table(entry))
            story.append(Spacer(1, 3 * mm))

            blocks = format_code_blocks(entry.content)
            for block_index, block in enumerate(blocks, start=1):
                if len(blocks) > 1:
                    story.append(
                        Paragraph(
                            f"代码片段 {block_index} / {len(blocks)}",
                            styles["MetaText"],
                        )
                    )
                story.append(
                    Preformatted(
                        block,
                        style=styles["CodeStyle"],
                        dedent=0,
                        maxLineLength=150,
                    )
                )
                story.append(Spacer(1, 2 * mm))

            if not (category_index == len(categories) and file_index == len(category_entries)):
                story.append(PageBreak())

    return story


def build_pdf(output_path: Path) -> None:
    ensure_dirs()
    register_fonts()
    entries = build_entries()
    styles = make_styles()

    doc = CodeCatalogDocTemplate(
        str(output_path),
        pagesize=landscape(A4),
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=16 * mm,
        bottomMargin=14 * mm,
        title=PROJECT_DISPLAY_NAME,
        author="黄依韵",
    )
    story = build_story(entries, styles)
    doc.multiBuild(story)


if __name__ == "__main__":
    try:
        build_pdf(OUTPUT_PATH)
        print(OUTPUT_PATH)
    except PermissionError:
        fallback_path = OUTPUT_DIR / "medical_teaching_agent_v1_code_catalog_updated.pdf"
        build_pdf(fallback_path)
        print(fallback_path)
