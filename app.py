from __future__ import annotations

import asyncio
import shutil
import socket
import sys
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import gradio as gr
import pandas as pd
import plotly.graph_objects as go

from app_config import AUDIO_ARCHIVE_DIR, EXPORT_DIR, ensure_directories, load_settings, save_settings
from case_data import build_case_catalog
from services.knowledge_base import load_knowledge_reference
from services.scoring import score_case
from services.siliconflow_client import SiliconFlowError, transcribe_audio
from services.storage import delete_session_result, init_db, list_session_results, save_session_result, update_session_result


APP_TITLE = "《实用药物学》课程模拟用药咨询智能体平台"
APP_THEME = gr.themes.Base(
    primary_hue="cyan",
    neutral_hue="slate",
)

RECORD_TABLE_HEADERS = ["记录ID", "完成时间", "姓名", "学号", "案例", "总分", "总体评价", "改进建议"]

FORCE_DARK_JS = """
() => {
  const html = document.documentElement;
  const body = document.body;
  html.classList.add("dark");
  body.classList.add("dark");
  html.style.colorScheme = "dark";
  body.style.colorScheme = "dark";
  html.style.background = "#050914";
  body.style.background = "#050914";
  return [];
}
"""

SWITCH_TO_IDLE_JS = """
() => {
  const frame = document.querySelector(".patient-frame");
  const video = frame?.querySelector(".patient-video");
  const launch = frame?.querySelector(".patient-launch");
  if (!video) return [];
  const idleSrc = video.dataset.idle || "";
  if (!idleSrc) return [];
  if (video.dataset.currentSrc !== idleSrc) {
    video.src = idleSrc;
    video.dataset.currentSrc = idleSrc;
  }
  video.muted = true;
  video.loop = true;
  video.controls = false;
  video.setAttribute("muted", "muted");
  video.setAttribute("autoplay", "autoplay");
  video.setAttribute("loop", "loop");
  video.load();
  video.play().catch(() => null);
  if (launch) launch.hidden = true;
  return [];
}
"""

PATIENT_MEDIA_JS = """
() => {
  window.__medicalAgentStart = async (trigger) => {
    const frame = trigger?.closest(".patient-frame");
    const video = frame?.querySelector(".patient-video");
    const launch = frame?.querySelector(".patient-launch");
    if (!video) return;

    const primarySrc = video.dataset.primary || "";
    if (primarySrc && video.dataset.currentSrc !== primarySrc) {
      video.src = primarySrc;
      video.dataset.currentSrc = primarySrc;
    }

    video.loop = false;
    video.muted = false;
    video.controls = false;
    video.load();

    try {
      video.currentTime = 0;
    } catch (error) {
      console.warn("reset currentTime failed", error);
    }

    try {
      await video.play();
      if (launch) launch.hidden = true;
    } catch (error) {
      console.warn("manual play blocked", error);
      if (launch) launch.hidden = false;
      video.controls = true;
    }
  };

  const boot = () => {
    const video = element.querySelector(".patient-video");
    const launch = element.querySelector(".patient-launch");
    const launchBtn = element.querySelector(".patient-launch-btn");
    if (!video) return;

    const primarySrc = video.dataset.primary || "";
    const idleSrc = video.dataset.idle || "";
    const shouldSwitch = video.dataset.switchToIdle === "1";
    const initialSrc = primarySrc || idleSrc;
    const launchLabel = video.dataset.launchLabel || "开始播放";

    const showLaunch = () => {
      if (!launch || !launchBtn || !primarySrc) return;
      launch.hidden = false;
      launchBtn.textContent = launchLabel;
    };

    const hideLaunch = () => {
      if (!launch) return;
      launch.hidden = true;
    };

    if (!initialSrc) {
      video.removeAttribute("src");
      hideLaunch();
      return;
    }

    if (video.dataset.currentSrc !== initialSrc) {
      video.src = initialSrc;
      video.dataset.currentSrc = initialSrc;
      video.load();
    }

    video.controls = false;
    video.autoplay = true;
    video.playsInline = true;
    video.loop = !primarySrc;
    video.muted = !primarySrc;
    video.onended = null;
    video.controls = false;
    if (launchBtn) launchBtn.textContent = launchLabel;

    if (primarySrc && shouldSwitch && idleSrc) {
      video.onended = () => {
        if (video.dataset.currentSrc === idleSrc) return;
        video.src = idleSrc;
        video.dataset.currentSrc = idleSrc;
        video.loop = true;
        video.muted = true;
        video.setAttribute("muted", "muted");
        video.setAttribute("autoplay", "autoplay");
        video.setAttribute("loop", "loop");
        video.load();
        hideLaunch();
        video.play().catch(() => null);
      };
    }

    const playSafely = async () => {
      try {
        await video.play();
        if (primarySrc) {
          hideLaunch();
        }
      } catch (error) {
        if (primarySrc) {
          showLaunch();
        }
      }
    };

    if (primarySrc) {
      showLaunch();
    } else {
      hideLaunch();
      video.muted = true;
      video.loop = true;
      video.setAttribute("muted", "muted");
      video.setAttribute("autoplay", "autoplay");
      video.setAttribute("loop", "loop");
    }

    setTimeout(playSafely, 80);
  };

  boot();
  watch("value", () => setTimeout(boot, 40));
}
"""



def choose_server_port(start: int = 7860, end: int = 7875) -> int:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise OSError(f"Cannot find empty port in range: {start}-{end}.")


def configure_windows_asyncio() -> None:
    if sys.platform.startswith("win") and hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def create_initial_state() -> dict[str, Any]:
    return {
        "logged_in": False,
        "student_name": "",
        "student_id": "",
        "selected_case_id": "",
        "selected_case_title": "",
        "question_index": 0,
        "awaiting_answer": False,
        "answers": [],
        "chat_model": "",
        "speech_model": "",
        "chat_api_key": "",
        "speech_api_key": "",
        "score_payload": None,
        "is_recording": False,
        "awaiting_transcription": False,
        "backend_logs": [],
    }


def make_debug_log(message: str) -> str:
    timestamp = datetime.now().strftime("%H:%M:%S")
    return f"[{timestamp}] {message}"


def append_debug_log(state: dict[str, Any], message: str) -> None:
    line = make_debug_log(message)
    print(line, flush=True)
    logs = list(state.get("backend_logs") or [])
    logs.append(line)
    state["backend_logs"] = logs[-80:]


def debug_log_text(state: dict[str, Any]) -> str:
    logs = state.get("backend_logs") or []
    return "\n".join(logs) if logs else "暂无后台日志。"


def refresh_runtime() -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    settings = load_settings()
    cases = build_case_catalog()
    return settings, cases


def resolve_audio_path(audio_input: Any) -> str | None:
    if audio_input is None:
        return None
    if isinstance(audio_input, (str, Path)):
        value = str(audio_input)
        return value if value else None
    if isinstance(audio_input, dict):
        for key in ("path", "name", "orig_name", "audio", "value"):
            candidate = resolve_audio_path(audio_input.get(key))
            if candidate:
                return candidate
        return None
    if isinstance(audio_input, (tuple, list)):
        for item in audio_input:
            candidate = resolve_audio_path(item)
            if candidate:
                return candidate
    return None


def archive_audio(audio_path: str, student_name: str, student_id: str, question_id: str) -> str:
    ensure_directories()
    suffix = Path(audio_path).suffix or ".wav"
    filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{student_name}_{student_id}_{question_id}{suffix}"
    destination = AUDIO_ARCHIVE_DIR / filename.replace(" ", "_")
    shutil.copy2(audio_path, destination)
    return str(destination)


def media_url(path_text: str | None) -> str:
    if not path_text:
        return ""
    path = Path(path_text).resolve()
    normalized = path.as_posix()
    return f"/gradio_api/file={quote(normalized, safe='/:._-()')}"


def build_login_error_html(message: str) -> str:
    return f"""
<div class="inline-error">
  <div class="inline-error-title">请先完善登录信息</div>
  <div class="inline-error-text">{message}</div>
</div>
""".strip()


def build_lobby_header_html(student_name: str, student_id: str) -> str:
    return f"""
<section class="hero-banner">
  <div class="hero-copy">
    <div class="eyebrow">Case Lobby</div>
    <h2>选择一个教学案例，进入模拟用药咨询</h2>
    <p>当前登录：<strong>{student_name}</strong> / <strong>{student_id}</strong>。当前已完整接入高血压与冠心病 2 个案例，糖尿病入口暂预留扩展。</p>
  </div>
  <div class="hero-side">
    <div class="hero-side-kicker">当前版本</div>
    <div class="hero-side-value">V1</div>
    <div class="hero-side-note">视频提问、语音转写、自动评分、结果留存</div>
  </div>
</section>
""".strip()


def build_case_card_html(case_info: dict[str, Any], status_text: str, status_class: str) -> str:
    return f"""
<div class="case-card-body">
  <div class="case-card-topline">{case_info["subtitle"]}</div>
  <div class="case-card-title">{case_info["title"]}</div>
  <div class="case-card-desc">{case_info["description"]}</div>
  <div class="case-card-status {status_class}">{status_text}</div>
</div>
""".strip()


def build_case_header_html(case_info: dict[str, Any], question_index: int) -> str:
    total = case_info["question_count"]
    current = min(question_index + 1, total)
    return f"""
<section class="case-header">
  <div>
    <div class="eyebrow">Case Session</div>
    <h2>{case_info["title"]} / {case_info["subtitle"]}</h2>
    <p>{case_info["scene_goal"]}</p>
  </div>
  <div class="case-progress-pill">第 {current} / {total} 题</div>
</section>
""".strip()


def build_case_info_html(case_info: dict[str, Any], question: dict[str, Any]) -> str:
    return f"""
<section class="meta-grid">
  <article class="meta-card">
    <div class="meta-label">患者角色</div>
    <div class="meta-value">{case_info["patient_name"]}</div>
    <div class="meta-text">{case_info["patient_profile"]}</div>
  </article>
  <article class="meta-card">
    <div class="meta-label">当前问题</div>
    <div class="meta-value">{question["label"]}</div>
    <div class="meta-text">{question["scoring_focus"]}</div>
  </article>
</section>
""".strip()


def build_patient_media_html(
    primary_video: str | None,
    idle_video: str | None,
    *,
    switch_to_idle_on_end: bool,
) -> str:
    primary_src = media_url(primary_video)
    idle_src = media_url(idle_video)
    initial_src = primary_src or idle_src
    launch_label = "开始本题提问" if primary_video else ""
    launch_handler = (
        "const frame=this.closest('.patient-frame');"
        "const video=frame&&frame.querySelector('.patient-video');"
        "const overlay=frame&&frame.querySelector('.patient-launch');"
        "if(!video){return false;}"
        "const primary=video.dataset.primary||'';"
        "if(primary){video.src=primary;video.dataset.currentSrc=primary;}"
        "video.loop=false;"
        "video.muted=false;"
        "video.controls=false;"
        "video.load();"
        "try{video.currentTime=0;}catch(e){}"
        "const played=video.play();"
        "if(played&&played.then){played.then(()=>{if(overlay){overlay.hidden=true;}}).catch(()=>{video.controls=true;if(overlay){overlay.hidden=false;}});}"
        "else{if(overlay){overlay.hidden=true;}}"
        "return false;"
    )
    return f"""
<div class="patient-stage">
  <div class="stage-caption">
    <div class="stage-badge">患者视频</div>
    <div class="stage-note">系统会先自动尝试播放；如果浏览器拦截，请点击中间的大按钮开始提问视频。</div>
  </div>
  <div class="patient-frame">
    <video
      class="patient-video"
      src="{initial_src}"
      data-primary="{primary_src}"
      data-idle="{idle_src}"
      data-current-src="{initial_src}"
      data-switch-to-idle="{"1" if switch_to_idle_on_end else "0"}"
      data-launch-label="{launch_label}"
      preload="auto"
      autoplay
      muted
      loop
      playsinline
      webkit-playsinline
    ></video>
    <div class="patient-launch" {"hidden" if not primary_video else ""}>
      <button type="button" class="patient-launch-btn" onclick="{launch_handler}">{launch_label}</button>
    </div>
  </div>
</div>
""".strip()


def build_conversation_status_html(title: str, detail: str, tone: str = "info") -> str:
    return f"""
<section class="conversation-card conversation-{tone}">
  <div class="conversation-kicker">语音作答</div>
  <div class="conversation-title">{title}</div>
  <div class="conversation-detail">{detail}</div>
</section>
""".strip()


def build_history_markdown(answers: list[dict[str, Any]]) -> str:
    if not answers:
        return "暂未提交任何回答。"
    chunks = []
    for item in answers:
        source = "手动修正" if item.get("transcript_source") == "manual" else "语音转写"
        chunks.append(f"### {item['question_label']}\n\n{item['transcript']}\n\n来源：`{source}`")
    return "\n\n".join(chunks)


def build_score_cards_html(score_payload: dict[str, Any]) -> str:
    chips = []
    for label, score in score_payload["dimension_scores"].items():
        chips.append(
            f"""
<div class="score-chip">
  <div class="score-chip-label">{label}</div>
  <div class="score-chip-value">{score}<span>/20</span></div>
</div>
""".strip()
        )
    return f"""
<section class="score-summary">
  <div class="score-total">
    <div class="score-total-label">总成绩</div>
    <div class="score-total-value">{score_payload["total_score"]}<span>/100</span></div>
  </div>
  <div class="score-chip-grid">{"".join(chips)}</div>
</section>
""".strip()


def build_feedback_markdown(score_payload: dict[str, Any]) -> str:
    strengths = score_payload.get("strengths") or ["暂无"]
    issues = score_payload.get("issues") or ["暂无"]
    suggestions = score_payload.get("suggestions") or ["暂无"]
    summary = score_payload.get("summary") or "暂无总结。"
    fluency = score_payload.get("fluency_comment") or "暂无流利度点评。"
    source = "AI 评分" if score_payload.get("score_source") == "ai" else "兜底评分"
    strengths_text = "\n- ".join(strengths)
    issues_text = "\n- ".join(issues)
    suggestions_text = "\n- ".join(suggestions)
    return f"""
### 结果解读

**评分来源：** {source}

**总体评价：** {summary}

**表达流利度：** {fluency}

**表现亮点**
- {strengths_text}

**待改进问题**
- {issues_text}

**建议动作**
- {suggestions_text}
""".strip()


def build_result_header_html(student_name: str, student_id: str, case_title: str) -> str:
    return f"""
<section class="hero-banner">
  <div class="hero-copy">
    <div class="eyebrow">Result</div>
    <h2>答题成绩与改进建议</h2>
    <p>学生：<strong>{student_name}</strong> / <strong>{student_id}</strong>，案例：<strong>{case_title}</strong>。</p>
  </div>
  <div class="hero-side">
    <div class="hero-side-kicker">结果状态</div>
    <div class="hero-side-value">已生成</div>
    <div class="hero-side-note">包含总成绩、分项表现、分析反馈与改进建议。</div>
  </div>
</section>
""".strip()


def build_records_header_html(record_count: int) -> str:
    return f"""
<section class="hero-banner">
  <div class="hero-copy">
    <div class="eyebrow">Records</div>
    <h2>后台成绩查看页</h2>
    <p>这里汇总了系统自动保存的学生姓名、学号、案例成绩、总体评价和改进建议。</p>
  </div>
  <div class="hero-side">
    <div class="hero-side-kicker">当前记录</div>
    <div class="hero-side-value">{record_count} 条</div>
    <div class="hero-side-note">默认展示最近 200 条评分记录</div>
  </div>
</section>
""".strip()


def build_records_summary_html(records: list[dict[str, Any]]) -> str:
    if not records:
        return """
<section class="meta-grid">
  <article class="meta-card">
    <div class="meta-label">后台状态</div>
    <div class="meta-value">暂无成绩</div>
    <div class="meta-text">学生完成答题并生成评分后，成绩会自动写入本地数据库，这里会同步显示。</div>
  </article>
  <article class="meta-card">
    <div class="meta-label">查看方式</div>
    <div class="meta-value">实时刷新</div>
    <div class="meta-text">点击下方“刷新成绩列表”即可重新读取最新记录，不需要手动打开 .db 文件。</div>
  </article>
</section>
        """.strip()

    latest = records[0]
    high_score_count = sum(1 for item in records if int(item["total_score"]) >= 85)
    return f"""
<section class="meta-grid">
  <article class="meta-card">
    <div class="meta-label">最近一次提交</div>
    <div class="meta-value">{latest["student_name"]} / {latest["student_no"]}</div>
    <div class="meta-text">{latest["case_title"]}，总分 {latest["total_score"]}，完成时间 {latest["completed_at"]}。</div>
  </article>
  <article class="meta-card">
    <div class="meta-label">数据概览</div>
    <div class="meta-value">{len(records)} 条记录</div>
    <div class="meta-text">其中 {high_score_count} 条成绩达到 85 分及以上。</div>
  </article>
</section>
""".strip()


def format_record_rows(records: list[dict[str, Any]]) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for item in records:
        rows.append(
            [
                item["session_id"],
                item["completed_at"],
                item["student_name"],
                item["student_no"],
                item["case_title"],
                item["total_score"],
                item["summary"],
                item["suggestions"],
            ]
        )
    return rows


def load_backend_records():
    records = list_session_results(limit=200)
    return (
        build_records_header_html(len(records)),
        build_records_summary_html(records),
        format_record_rows(records),
    )


def save_backend_records(table_data: Any):
    rows = table_data.values.tolist() if hasattr(table_data, "values") else list(table_data or [])
    saved_count = 0
    for raw_row in rows:
        if not raw_row or all(str(item).strip() == "" for item in raw_row):
            continue
        padded = list(raw_row) + [""] * max(0, len(RECORD_TABLE_HEADERS) - len(raw_row))
        session_id = int(str(padded[0]).strip())
        completed_at = str(padded[1]).strip()
        student_name = str(padded[2]).strip()
        student_no = str(padded[3]).strip()
        case_title = str(padded[4]).strip()
        total_score_text = str(padded[5]).strip()
        summary = str(padded[6]).strip()
        suggestions_text = str(padded[7]).strip()

        if not completed_at or not student_name or not student_no or not case_title:
            raise gr.Error(f"记录 ID {session_id} 存在必填项为空，请补全后再保存。")

        try:
            total_score = int(float(total_score_text))
        except ValueError as exc:
            raise gr.Error(f"记录 ID {session_id} 的总分不是有效数字。") from exc

        total_score = max(0, min(100, total_score))
        update_session_result(
            session_id,
            completed_at=completed_at,
            student_name=student_name,
            student_no=student_no,
            case_title=case_title,
            total_score=total_score,
            summary=summary,
            suggestions_text=suggestions_text,
        )
        saved_count += 1

    header_html, summary_html, rows = load_backend_records()
    return (
        header_html,
        summary_html,
        rows,
        f"已保存 {saved_count} 条后台记录修改。",
    )


def select_record_row(table_data: Any, evt: gr.SelectData):
    rows = table_data.values.tolist() if hasattr(table_data, "values") else list(table_data or [])
    index = evt.index[0] if isinstance(evt.index, (tuple, list)) else int(evt.index)
    if index < 0 or index >= len(rows):
        return None, "", "", "", "", None, "", "", "未选中有效记录。"
    row = rows[index]
    session_id = int(str(row[0]).strip())
    student_name = str(row[2]).strip()
    case_title = str(row[4]).strip()
    return (
        session_id,
        str(row[1]).strip(),
        student_name,
        str(row[3]).strip(),
        case_title,
        int(float(row[5])),
        str(row[6]).strip(),
        str(row[7]).strip(),
        f"已选中记录 ID {session_id}：{student_name} / {case_title}。",
    )


def save_selected_record(
    selected_session_id: int | None,
    completed_at: str,
    student_name: str,
    student_no: str,
    case_title: str,
    total_score: int | float,
    summary: str,
    suggestions_text: str,
):
    if not selected_session_id:
        raise gr.Error("请先在上方总表中点中一条记录。")

    try:
        score_value = int(float(total_score))
    except (TypeError, ValueError) as exc:
        raise gr.Error("总分必须是有效数字。") from exc

    score_value = max(0, min(100, score_value))
    update_session_result(
        int(selected_session_id),
        completed_at=str(completed_at).strip(),
        student_name=str(student_name).strip(),
        student_no=str(student_no).strip(),
        case_title=str(case_title).strip(),
        total_score=score_value,
        summary=str(summary).strip(),
        suggestions_text=str(suggestions_text).strip(),
    )
    header_html, summary_html, rows = load_backend_records()
    return (
        header_html,
        summary_html,
        rows,
        score_value,
        f"记录 ID {selected_session_id} 已保存。",
    )


def delete_selected_record(selected_session_id: int | None):
    if not selected_session_id:
        raise gr.Error("请先在表格里点击一行，再删除。")
    delete_session_result(int(selected_session_id))
    header_html, summary_html, rows = load_backend_records()
    return (
        header_html,
        summary_html,
        rows,
        None,
        "",
        "",
        "",
        "",
        None,
        "",
        "",
        f"已删除记录 ID {selected_session_id}。",
    )


def export_backend_records_to_excel():
    records = list_session_results(limit=5000)
    rows = format_record_rows(records)
    export_name = f"teaching_agent_scores_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    export_path = EXPORT_DIR / export_name
    dataframe = pd.DataFrame(rows, columns=RECORD_TABLE_HEADERS)
    dataframe.to_excel(export_path, index=False)
    return (
        build_records_header_html(len(records)),
        build_records_summary_html(records),
        rows,
        str(export_path),
        f"已导出 Excel：{export_path.name}",
    )


def build_gauge(score: int) -> go.Figure:
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=score,
            title={"text": "综合总分"},
            gauge={
                "axis": {"range": [0, 100]},
                "bar": {"color": "#22d3ee"},
                "steps": [
                    {"range": [0, 60], "color": "rgba(127, 29, 29, 0.55)"},
                    {"range": [60, 85], "color": "rgba(120, 53, 15, 0.50)"},
                    {"range": [85, 100], "color": "rgba(6, 78, 59, 0.52)"},
                ],
                "borderwidth": 0,
            },
        )
    )
    fig.update_layout(
        height=265,
        paper_bgcolor="rgba(0,0,0,0)",
        font={"color": "#e8f2ff"},
        margin=dict(l=16, r=16, t=42, b=16),
    )
    return fig


def build_radar(dimension_scores: dict[str, int]) -> go.Figure:
    labels = list(dimension_scores.keys())
    values = list(dimension_scores.values())
    if labels and values:
        labels.append(labels[0])
        values.append(values[0])

    fig = go.Figure(
        data=go.Scatterpolar(
            r=values,
            theta=labels,
            fill="toself",
            line={"color": "#38bdf8", "width": 3},
            fillcolor="rgba(56, 189, 248, 0.18)",
            name="分项得分",
        )
    )
    fig.update_layout(
        polar={
            "bgcolor": "rgba(0,0,0,0)",
            "radialaxis": {
                "visible": True,
                "range": [0, 20],
                "gridcolor": "rgba(148, 163, 184, 0.22)",
                "linecolor": "rgba(148, 163, 184, 0.22)",
                "tickfont": {"color": "#cbd5e1"},
            },
            "angularaxis": {
                "tickfont": {"color": "#e2e8f0", "size": 12},
                "gridcolor": "rgba(148, 163, 184, 0.16)",
            },
        },
        showlegend=False,
        height=345,
        paper_bgcolor="rgba(0,0,0,0)",
        font={"color": "#e8f2ff"},
        margin=dict(l=16, r=16, t=18, b=16),
    )
    return fig


def validate_assets(cases: dict[str, dict[str, Any]]) -> list[str]:
    problems: list[str] = []
    for case_info in cases.values():
        if not case_info.get("enabled"):
            continue
        for question in case_info["questions"]:
            if not Path(question["video_path"]).exists():
                problems.append(f"未找到视频：{question['video_path']}")
        idle_path = Path(case_info["idle_video"])
        if not idle_path.exists():
            problems.append(f"未找到待机视频：{idle_path}")
    return problems


def login_to_lobby(
    student_name: str,
    student_id: str,
    chat_api_key: str,
    chat_model: str,
    speech_api_key: str,
    speech_model: str,
    state: dict[str, Any],
):
    if not student_name.strip() or not student_id.strip():
        return (
            state,
            gr.update(selected="login"),
            "",
            gr.update(value=build_login_error_html("请输入姓名和学号后再进入系统。"), visible=True),
        )

    settings, cases = refresh_runtime()
    settings["chat"]["api_key"] = chat_api_key.strip()
    settings["chat"]["model"] = chat_model.strip() or settings["chat"]["model"]
    settings["speech"]["api_key"] = speech_api_key.strip() or settings["chat"]["api_key"]
    settings["speech"]["model"] = speech_model.strip() or settings["speech"]["model"]
    save_settings(settings)

    asset_problems = validate_assets(cases)
    if asset_problems:
        return (
            state,
            gr.update(selected="login"),
            "",
            gr.update(
                value=build_login_error_html("素材路径检查失败：<br>" + "<br>".join(asset_problems)),
                visible=True,
            ),
        )

    next_state = deepcopy(state)
    next_state.update(
        {
            "logged_in": True,
            "student_name": student_name.strip(),
            "student_id": student_id.strip(),
            "chat_api_key": settings["chat"]["api_key"],
            "chat_model": settings["chat"]["model"],
            "speech_api_key": settings["speech"]["api_key"],
            "speech_model": settings["speech"]["model"],
        }
    )

    return (
        next_state,
        gr.update(selected="lobby"),
        build_lobby_header_html(next_state["student_name"], next_state["student_id"]),
        gr.update(value="", visible=False),
    )


def back_to_login(state: dict[str, Any]):
    del state
    settings, _ = refresh_runtime()
    return (
        create_initial_state(),
        gr.update(selected="login"),
        settings["chat"]["api_key"],
        settings["chat"]["model"],
        settings["speech"]["api_key"],
        settings["speech"]["model"],
        gr.update(value="", visible=False),
    )


def enter_case(case_id: str, state: dict[str, Any]):
    _, cases = refresh_runtime()
    case_info = cases[case_id]
    if not case_info.get("enabled"):
        raise gr.Error("该案例入口已预留，但当前版本尚未接入完整流程。")

    next_state = deepcopy(state)
    next_state.update(
        {
            "selected_case_id": case_id,
            "selected_case_title": case_info["title"],
            "question_index": 0,
            "awaiting_answer": True,
            "answers": [],
            "score_payload": None,
            "is_recording": False,
            "awaiting_transcription": False,
            "backend_logs": [],
        }
    )
    question = case_info["questions"][0]
    append_debug_log(next_state, f"进入案例：{case_info['title']}。")
    append_debug_log(next_state, f"当前题目：{question['label']}。等待患者提问结束后开始录音。")

    return (
        next_state,
        gr.update(selected="session"),
        build_case_header_html(case_info, 0),
        build_case_info_html(case_info, question),
        build_patient_media_html(
            primary_video=question["video_path"],
            idle_video=case_info["idle_video"],
            switch_to_idle_on_end=True,
        ),
        "患者将开始第 1 题提问。若视频未自动播放，请点击视频中央的大按钮开始；患者说完后，再点击右侧“开始对话”进行作答，完成后点“完成对话”即可自动转写。",
        build_conversation_status_html(
            "准备开始第 1 题",
            "先听完患者提问，再点击“开始对话”进行口头作答。作答完成后点击“完成对话”，系统会自动转写并进入下一题。",
        ),
        gr.update(interactive=True),
        gr.update(interactive=False),
        gr.update(value=None, interactive=True, recording=False),
        "",
        "",
        "暂未提交任何回答。",
        gr.update(visible=False),
        "",
        None,
        None,
        "",
        debug_log_text(next_state),
        "",
        "",
        None,
        None,
        "",
    )


def back_to_lobby(state: dict[str, Any]):
    if not state.get("logged_in"):
        raise gr.Error("当前没有有效登录状态，请重新进入系统。")

    next_state = deepcopy(state)
    next_state.update(
        {
            "selected_case_id": "",
            "selected_case_title": "",
            "question_index": 0,
            "awaiting_answer": False,
            "answers": [],
            "score_payload": None,
            "is_recording": False,
            "awaiting_transcription": False,
        }
    )

    return (
        next_state,
        gr.update(selected="lobby"),
        build_lobby_header_html(next_state["student_name"], next_state["student_id"]),
    )

def start_conversation(state: dict[str, Any]):
    if not state.get("selected_case_id"):
        raise gr.Error("请先进入一个案例，再开始作答。")
    if state.get("score_payload"):
        raise gr.Error("当前案例已经完成评分。")
    if not state.get("awaiting_answer"):
        raise gr.Error("当前没有可作答的问题。")

    _, cases = refresh_runtime()
    case_info = cases[state["selected_case_id"]]
    next_state = deepcopy(state)
    next_state["is_recording"] = False
    next_state["awaiting_transcription"] = False
    current_question = next_state["question_index"] + 1
    append_debug_log(next_state, f"开始作答：第 {current_question} 题。")
    append_debug_log(next_state, "请在下方录音波形区点击录音，结束录音后再点击“完成对话”。")
    return (
        next_state,
        build_conversation_status_html(
            f"第 {current_question} 题作答中",
            "患者已切换到待机状态。请先在下方录音区开始录音，录完后点击“完成对话”。",
            tone="active",
        ),
        gr.update(interactive=False),
        gr.update(interactive=True),
        gr.update(value=None, recording=False, interactive=True),
        "",
        "患者已切换到待机状态。请在右侧录音区完成录音后，再点击“完成对话”。",
        gr.skip(),
        "患者已切换到待机状态，请继续口头作答。",
        debug_log_text(next_state),
    )


def finish_conversation(audio_input: Any, state: dict[str, Any]):
    if not state.get("selected_case_id"):
        raise gr.Error("请先进入一个案例。")
    next_state = deepcopy(state)
    current_question = next_state["question_index"] + 1
    next_state["is_recording"] = False
    next_state["awaiting_transcription"] = False
    append_debug_log(next_state, f"点击完成对话：第 {current_question} 题。")
    append_debug_log(next_state, "开始检查录音文件并提交转写。")
    return process_recorded_answer(audio_input, next_state)


def build_failed_recording_response(state: dict[str, Any], error_message: str):
    _, cases = refresh_runtime()
    case_info = cases[state["selected_case_id"]]
    question = case_info["questions"][state["question_index"]]
    current_question = state["question_index"] + 1
    next_state = deepcopy(state)
    next_state["is_recording"] = False
    next_state["awaiting_transcription"] = False
    append_debug_log(next_state, f"本题处理失败：{error_message}")
    current_history = build_history_markdown(next_state["answers"])
    return (
        next_state,
        gr.update(selected="session"),
        build_case_header_html(case_info, state["question_index"]),
        build_case_info_html(case_info, question),
        build_patient_media_html(
            primary_video=None,
            idle_video=case_info["idle_video"],
            switch_to_idle_on_end=False,
        ),
        f"第 {current_question} 题暂未成功提交，请重新点击“开始对话”录制本题回答。",
        build_conversation_status_html(
            "本题提交失败",
            error_message,
            tone="error",
        ),
        gr.update(interactive=True),
        gr.update(interactive=False),
        gr.update(recording=False, interactive=True),
        f"转写失败：{error_message}",
        current_history,
        gr.update(visible=bool(next_state.get('score_payload'))),
        build_score_cards_html(next_state["score_payload"]) if next_state.get("score_payload") else "",
        build_gauge(next_state["score_payload"]["total_score"]) if next_state.get("score_payload") else None,
        build_radar(next_state["score_payload"]["dimension_scores"]) if next_state.get("score_payload") else None,
        build_feedback_markdown(next_state["score_payload"]) if next_state.get("score_payload") else "",
        "",
        "",
        None,
        None,
        "",
        debug_log_text(next_state),
    )


def skip_session_updates() -> tuple[Any, ...]:
    return tuple(gr.skip() for _ in range(17))


def keep_waiting_for_audio_capture(state: dict[str, Any]) -> tuple[Any, ...]:
    return (state, *[gr.skip() for _ in range(16)])


def capture_audio_file(audio_input: Any, state: dict[str, Any]):
    next_state = deepcopy(state)
    append_debug_log(next_state, f"录音组件更新，audio_input 类型：{type(audio_input).__name__}")
    resolved_path = resolve_audio_path(audio_input)
    append_debug_log(next_state, f"录音组件当前路径：{resolved_path or '空'}")
    if resolved_path:
        transcript_hint = "已检测到录音文件，可以点击“完成对话”开始转写。"
    else:
        transcript_hint = "录音文件尚未就绪，请先在录音区完成录音。"
    return next_state, resolved_path or "", debug_log_text(next_state), transcript_hint


def process_recorded_answer(audio_input: Any, state: dict[str, Any]):
    next_state = deepcopy(state)
    next_state["is_recording"] = False
    next_state["awaiting_transcription"] = False
    append_debug_log(next_state, f"收到录音处理请求，audio_input 类型：{type(audio_input).__name__}")

    resolved_path = resolve_audio_path(audio_input)
    append_debug_log(next_state, f"解析录音路径：{resolved_path or '空'}")

    if not resolved_path:
        return build_failed_recording_response(
            next_state,
            "没有检测到已完成的录音文件。请先在录音波形区点击录音并停止后，再点击“完成对话”。",
        )

    append_debug_log(next_state, "录音文件已就绪，开始提交转写。")

    try:
        result = submit_answer(audio_input, "", next_state)
    except Exception as exc:
        message = str(exc).strip() or "录音处理失败，请重试。"
        return build_failed_recording_response(next_state, message)

    result_state = result[0]
    append_debug_log(result_state, "转写流程已返回结果。")
    finished = bool(result_state.get("score_payload"))

    if finished:
        page_update = gr.update(selected="result")
        conversation_status = build_conversation_status_html(
            "案例已完成",
            "所有问题均已完成作答，系统已生成评分、建议并保存后台记录。",
            tone="success",
        )
        start_update = gr.update(interactive=False)
        finish_update = gr.update(interactive=False)
        audio_update = gr.update(recording=False, interactive=False)
        result_page_header = build_result_header_html(
            result_state["student_name"],
            result_state["student_id"],
            result_state["selected_case_title"],
        )
        result_page_cards = result[8]
        result_page_total_plot = result[9]
        result_page_radar = result[10]
        result_page_feedback = result[11]
    else:
        page_update = gr.update(selected="session")
        current_question = result_state["question_index"] + 1
        conversation_status = build_conversation_status_html(
            f"准备开始第 {current_question} 题",
            "患者下一题已就绪。请先听患者提问，再点击“开始对话”继续作答。",
            tone="info",
        )
        start_update = gr.update(interactive=True)
        finish_update = gr.update(interactive=False)
        audio_update = gr.update(recording=False, interactive=True)
        result_page_header = ""
        result_page_cards = ""
        result_page_total_plot = None
        result_page_radar = None
        result_page_feedback = ""

    return (
        result[0],
        page_update,
        result[1],
        result[2],
        result[3],
        result[4],
        conversation_status,
        start_update,
        finish_update,
        audio_update,
        result[5],
        result[6],
        result[7],
        result[8],
        result[9],
        result[10],
        result[11],
        result_page_header,
        result_page_cards,
        result_page_total_plot,
        result_page_radar,
        result_page_feedback,
        debug_log_text(result_state),
    )


def submit_answer(audio_input: Any, manual_transcript: str, state: dict[str, Any]):
    if not state.get("selected_case_id"):
        raise gr.Error("当前没有激活案例。")
    if not state.get("awaiting_answer"):
        raise gr.Error("当前还没有可提交的作答。")

    settings, cases = refresh_runtime()
    case_info = cases[state["selected_case_id"]]
    question = case_info["questions"][state["question_index"]]
    append_debug_log(state, f"开始处理题目：{question['label']}。")

    typed_text = (manual_transcript or "").strip()
    raw_audio_path = resolve_audio_path(audio_input)
    archived_audio_path = ""
    transcript_source = "manual" if typed_text else "stt"
    transcript_note = ""
    append_debug_log(state, f"原始录音路径：{raw_audio_path or '空'}")

    if raw_audio_path:
        archived_audio_path = archive_audio(
            raw_audio_path,
            state["student_name"],
            state["student_id"],
            question["id"],
        )
        append_debug_log(state, f"录音已归档：{archived_audio_path}")

    if typed_text:
        transcript = typed_text
        transcript_note = "本次结果使用了手动录入或修正文稿。"
        append_debug_log(state, "检测到手动文本，跳过语音转写接口。")
    else:
        if not archived_audio_path:
            raise gr.Error("没有读取到录音文件，请重新点击“开始对话”后作答。")
        try:
            append_debug_log(state, f"正在请求 SiliconFlow 转写，模型：{state['speech_model']}")
            transcript = transcribe_audio(
                api_base=settings["speech"]["api_base"],
                api_key=state["speech_api_key"],
                model=state["speech_model"],
                audio_path=archived_audio_path,
            )
            append_debug_log(state, f"语音转写成功：{transcript[:120]}")
        except SiliconFlowError as exc:
            append_debug_log(state, f"语音转写失败：{exc}")
            raise gr.Error(f"{exc}\n\n请重新录制一次本题回答后再提交。") from exc

    next_state = deepcopy(state)
    next_state["answers"].append(
        {
            "question_id": question["id"],
            "question_label": question["label"],
            "transcript": transcript,
            "audio_path": archived_audio_path,
            "transcript_source": transcript_source,
        }
    )

    transcript_text = transcript
    if transcript_note:
        transcript_text = f"{transcript_text}\n\n备注：{transcript_note}"
    history_markdown = build_history_markdown(next_state["answers"])
    append_debug_log(next_state, f"当前累计回答数：{len(next_state['answers'])}")

    if next_state["question_index"] < case_info["question_count"] - 1:
        completed_question = next_state["question_index"] + 1
        next_state["question_index"] += 1
        next_state["awaiting_answer"] = True
        next_question = case_info["questions"][next_state["question_index"]]
        append_debug_log(next_state, f"进入下一题：{next_question['label']}")
        return (
            next_state,
            build_case_header_html(case_info, next_state["question_index"]),
            build_case_info_html(case_info, next_question),
            build_patient_media_html(
                primary_video=next_question["video_path"],
                idle_video=case_info["idle_video"],
                switch_to_idle_on_end=True,
            ),
            f"第 {completed_question} 题已完成。系统会自动尝试播放第 {next_state['question_index'] + 1} 题；若未自动播放，请点击视频中央的大按钮开始。患者说完后，再点击“开始对话”作答，完成时点“完成对话”。",
            transcript_text,
            history_markdown,
            gr.update(visible=False),
            "",
            None,
            None,
            "",
        )

    next_state["awaiting_answer"] = False
    append_debug_log(next_state, "所有问题回答完成，开始生成评分。")
    knowledge_reference = load_knowledge_reference(
        state["selected_case_id"],
        settings.get("knowledge_base"),
    )
    if knowledge_reference.get("used_sources"):
        append_debug_log(
            next_state,
            "已加载知识库参考："
            + "、".join(str(item) for item in knowledge_reference.get("used_sources", [])),
        )
    else:
        append_debug_log(next_state, "当前未检索到可用知识库内容，评分将主要依赖大模型自身理解。")
    score_payload = score_case(
        api_base=settings["chat"]["api_base"],
        api_key=state["chat_api_key"],
        model=state["chat_model"],
        case_id=state["selected_case_id"],
        student_name=state["student_name"],
        student_id=state["student_id"],
        answers=next_state["answers"],
        knowledge_reference=knowledge_reference,
    )
    next_state["score_payload"] = score_payload
    append_debug_log(next_state, f"评分完成：总分 {score_payload['total_score']}")

    save_session_result(
        student_name=state["student_name"],
        student_no=state["student_id"],
        case_id=state["selected_case_id"],
        case_title=case_info["title"],
        chat_model=state["chat_model"],
        speech_model=state["speech_model"],
        answers=next_state["answers"],
        score_payload=score_payload,
    )
    append_debug_log(next_state, "结果已写入后台数据库。")

    return (
        next_state,
        build_case_header_html(case_info, case_info["question_count"] - 1),
        build_case_info_html(case_info, question),
        build_patient_media_html(
            primary_video=None,
            idle_video=case_info["idle_video"],
            switch_to_idle_on_end=False,
        ),
        "全部问题已完成，系统已自动生成评分结果并保存到后台。下方可直接查看总成绩、分项得分和建议。",
        transcript_text,
        history_markdown,
        gr.update(visible=True),
        build_score_cards_html(score_payload),
        build_gauge(score_payload["total_score"]),
        build_radar(score_payload["dimension_scores"]),
        build_feedback_markdown(score_payload),
    )


CUSTOM_CSS = """
:root {
  --bg: #050914;
  --bg-2: #091120;
  --panel: rgba(9, 16, 30, 0.88);
  --panel-2: rgba(11, 19, 34, 0.78);
  --line: rgba(148, 163, 184, 0.16);
  --line-strong: rgba(34, 211, 238, 0.34);
  --text: #e8f2ff;
  --muted: #8fa5c2;
  --accent: #22d3ee;
  --accent-2: #0ea5e9;
  --success: #34d399;
  --danger: #fb7185;
}

html,
body {
  background: var(--bg) !important;
  color-scheme: dark !important;
  width: 100% !important;
  min-height: 100% !important;
  margin: 0 !important;
  overflow-x: hidden !important;
}

body,
.gradio-container,
.dark,
.dark body,
.dark .gradio-container {
  background:
    radial-gradient(circle at top left, rgba(34, 211, 238, 0.12), transparent 30%),
    radial-gradient(circle at top right, rgba(14, 165, 233, 0.10), transparent 24%),
    linear-gradient(180deg, #040812 0%, #07101d 36%, #050914 100%) !important;
  color: var(--text) !important;
}

.gradio-container {
  width: 100% !important;
  max-width: none !important;
  min-height: 100vh !important;
  padding: 26px 28px 40px !important;
  margin: 0 !important;
  font-family: "MiSans", "PingFang SC", "Microsoft YaHei", sans-serif !important;
  box-sizing: border-box !important;
}

.page-tabs [role="tablist"],
.page-tabs .tab-nav,
.page-tabs .tabs {
  display: none !important;
}

.gradio-container .block,
.gradio-container .form,
.gradio-container .wrap,
.gradio-container .contain,
.gradio-container .gr-panel,
.gradio-container .gr-box,
.gradio-container .gr-form {
  background: transparent !important;
  box-shadow: none !important;
}

.gradio-container,
.gradio-container * {
  color: var(--text);
}

.gradio-container label,
.gradio-container .gr-markdown,
.gradio-container .gr-html,
.gradio-container p,
.gradio-container h1,
.gradio-container h2,
.gradio-container h3,
.gradio-container span,
.gradio-container div {
  color: var(--text) !important;
}

.gradio-container input,
.gradio-container textarea {
  background: rgba(7, 13, 25, 0.92) !important;
  color: var(--text) !important;
  border: 1px solid var(--line) !important;
  border-radius: 16px !important;
}

.gradio-container input::placeholder,
.gradio-container textarea::placeholder {
  color: #6f84a0 !important;
}

.gradio-container .prose,
.gradio-container .prose p,
.gradio-container .prose li,
.gradio-container .prose strong,
.gradio-container .prose code,
.gradio-container .prose h1,
.gradio-container .prose h2,
.gradio-container .prose h3 {
  color: var(--text) !important;
}

.gradio-container .prose code {
  background: rgba(15, 23, 42, 0.65) !important;
}

.top-shell {
  margin-bottom: 20px;
  padding: 20px 24px;
  border: 1px solid var(--line);
  border-radius: 28px;
  background: linear-gradient(145deg, rgba(7, 13, 25, 0.96), rgba(10, 18, 34, 0.72));
  box-shadow: 0 24px 80px rgba(2, 6, 23, 0.36);
}

.top-shell h1 {
  margin: 0;
  font-size: 2.05rem;
  letter-spacing: -0.04em;
}

.top-shell p {
  margin: 10px 0 0;
  max-width: 860px;
  color: var(--muted) !important;
  line-height: 1.7;
}

.eyebrow {
  display: inline-flex;
  align-items: center;
  height: 32px;
  padding: 0 12px;
  border-radius: 999px;
  background: rgba(34, 211, 238, 0.12);
  color: #d9fbff !important;
  font-size: 0.78rem;
  letter-spacing: 0.14em;
  text-transform: uppercase;
}

.hero-banner {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) 240px;
  gap: 18px;
  padding: 22px;
  border: 1px solid var(--line);
  border-radius: 26px;
  background: linear-gradient(145deg, rgba(9, 16, 30, 0.96), rgba(8, 15, 29, 0.76));
}

.hero-banner h2,
.case-header h2 {
  margin: 10px 0 8px;
  font-size: 1.8rem;
  letter-spacing: -0.04em;
}

.hero-banner p,
.case-header p {
  margin: 0;
  color: var(--muted) !important;
  line-height: 1.7;
}

.hero-side,
.panel-shell,
.meta-card,
.score-total,
.score-chip {
  border: 1px solid var(--line);
  border-radius: 24px;
  background: linear-gradient(155deg, rgba(10, 17, 31, 0.92), rgba(10, 18, 34, 0.76));
  box-shadow: 0 18px 55px rgba(2, 6, 23, 0.24);
}

.hero-side {
  padding: 18px;
}

.hero-side-kicker,
.meta-label,
.score-total-label,
.stage-badge,
.case-card-topline {
  color: var(--muted) !important;
  font-size: 0.78rem;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

.hero-side-value,
.score-total-value {
  margin-top: 12px;
  font-size: 1.8rem;
  font-weight: 700;
}

.hero-side-note {
  margin-top: 10px;
  color: var(--muted) !important;
  line-height: 1.6;
}

.login-layout,
.lobby-layout,
.session-layout {
  gap: 16px;
}

.login-layout {
  align-items: stretch !important;
}

.login-layout > div {
  display: flex !important;
  align-items: stretch !important;
}

.login-layout > div > div {
  width: 100% !important;
}

.panel-shell {
  padding: 18px;
  height: 100%;
}

.login-left-shell,
.login-right-shell {
  display: flex !important;
  flex-direction: column !important;
}

.login-left-shell > div,
.login-right-shell > div {
  width: 100%;
  height: 100%;
}

.login-left-shell .hero-banner {
  height: 100%;
  min-height: 560px;
  align-items: center;
}

.login-left-shell .hero-copy {
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.login-right-shell .login-submit-btn {
  margin-top: auto !important;
}

.login-right-shell .gr-accordion,
.login-right-shell .gr-group,
.login-right-shell .gr-block {
  width: 100%;
}

.login-right-shell .gr-accordion {
  flex: 1 1 auto;
}

.login-right-shell .login-submit-btn button {
  width: 100% !important;
}

.session-layout {
  align-items: stretch !important;
}

.session-layout > div {
  display: flex !important;
  align-items: stretch !important;
}

.session-layout > div > div {
  width: 100% !important;
}

.case-card-body {
  min-height: 176px;
  padding: 6px 2px 4px;
}

.case-card-title {
  margin-top: 8px;
  font-size: 1.45rem;
  font-weight: 700;
}

.case-card-desc {
  margin-top: 14px;
  color: var(--muted) !important;
  line-height: 1.65;
}

.case-card-status {
  display: inline-flex;
  align-items: center;
  margin-top: 18px;
  padding: 7px 12px;
  border-radius: 999px;
  font-size: 0.88rem;
}

.case-card-status.ready {
  color: #d1fae5 !important;
  border: 1px solid rgba(16, 185, 129, 0.28);
  background: rgba(16, 185, 129, 0.12);
}

.case-card-status.pending {
  color: #fde68a !important;
  border: 1px solid rgba(245, 158, 11, 0.24);
  background: rgba(245, 158, 11, 0.12);
}

.case-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
}

.case-progress-pill {
  flex: none;
  padding: 10px 14px;
  border-radius: 999px;
  border: 1px solid var(--line-strong);
  background: rgba(34, 211, 238, 0.10);
  color: #d7fbff !important;
  white-space: nowrap;
}

.meta-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 12px;
}

.meta-card {
  padding: 14px 16px;
}

.meta-value {
  margin-top: 9px;
  font-size: 1.1rem;
  font-weight: 700;
}

.meta-text {
  margin-top: 8px;
  color: var(--muted) !important;
  line-height: 1.55;
  font-size: 0.94rem;
}

.patient-stage {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.stage-caption {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.stage-note {
  color: var(--muted) !important;
  font-size: 0.92rem;
  line-height: 1.5;
}

.patient-frame {
  position: relative;
  width: min(100%, 320px);
  aspect-ratio: 9 / 16;
  margin: 0 auto;
  border-radius: 24px;
  overflow: hidden;
  border: 1px solid rgba(148, 163, 184, 0.20);
  background:
    linear-gradient(180deg, rgba(2, 6, 23, 0.12), rgba(2, 6, 23, 0.4)),
    #020617;
  box-shadow: 0 24px 70px rgba(2, 6, 23, 0.38);
}

.patient-video {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
  background: #020617;
}

.patient-launch {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 18px;
  background: linear-gradient(180deg, rgba(2, 6, 23, 0.28), rgba(2, 6, 23, 0.52));
}

.patient-launch[hidden] {
  display: none !important;
}

.patient-launch-btn {
  min-width: 190px;
  min-height: 64px;
  padding: 0 28px;
  border: 1px solid rgba(34, 211, 238, 0.38);
  border-radius: 999px;
  background: linear-gradient(135deg, rgba(34, 211, 238, 0.92), rgba(14, 165, 233, 0.92));
  color: #04111b !important;
  font-size: 1.05rem;
  font-weight: 700;
  letter-spacing: 0.02em;
  box-shadow: 0 18px 48px rgba(14, 165, 233, 0.28);
  cursor: pointer;
}

.conversation-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 18px;
  border: 1px solid var(--line);
  border-radius: 22px;
  background: rgba(8, 15, 28, 0.76);
  margin-top: 10px;
}

.conversation-kicker {
  color: var(--muted) !important;
  font-size: 0.78rem;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

.conversation-title {
  font-size: 1.08rem;
  font-weight: 700;
}

.conversation-detail {
  color: var(--muted) !important;
  line-height: 1.6;
}

.conversation-active {
  border-color: rgba(34, 211, 238, 0.28);
  box-shadow: inset 0 0 0 1px rgba(34, 211, 238, 0.08);
}

.conversation-pending {
  border-color: rgba(245, 158, 11, 0.28);
}

.conversation-success {
  border-color: rgba(52, 211, 153, 0.28);
}

.conversation-error {
  border-color: rgba(251, 113, 133, 0.34);
}

.conversation-action-row {
  margin-top: 14px;
}

.answer-audio-shell {
  margin-top: 14px;
  border: 1px solid var(--line) !important;
  border-radius: 22px !important;
  background: rgba(8, 15, 28, 0.82) !important;
  padding: 12px !important;
}

.answer-audio-shell,
.answer-audio-shell * {
  color: var(--text) !important;
}

.answer-audio-shell label,
.answer-audio-shell .block-title {
  color: #d8e8fb !important;
  font-weight: 600 !important;
}

.answer-audio-shell audio,
.answer-audio-shell canvas,
.answer-audio-shell .waveform-container,
.answer-audio-shell [data-testid="waveform"] {
  width: 100% !important;
  border-radius: 16px !important;
}

.answer-audio-shell .record,
.answer-audio-shell .stop,
.answer-audio-shell button {
  border-radius: 14px !important;
}

.answer-audio-shell button,
.answer-audio-shell select,
.answer-audio-shell input,
.answer-audio-shell [role="button"] {
  color: #0f172a !important;
}

.answer-audio-shell button *,
.answer-audio-shell select *,
.answer-audio-shell [role="button"] * {
  color: #0f172a !important;
}

.answer-audio-shell button,
.answer-audio-shell select,
.answer-audio-shell input[type="text"],
.answer-audio-shell input[type="search"],
.answer-audio-shell [role="button"] {
  background: #f8fafc !important;
  border-color: #dbe5f1 !important;
  color: #0f172a !important;
}

.answer-audio-shell svg,
.answer-audio-shell path {
  stroke: #0f172a !important;
}

.status-box {
  margin-top: 12px;
  border: 1px solid var(--line);
  border-radius: 18px;
  background: rgba(8, 15, 28, 0.72);
  padding: 14px 16px;
}

.results-shell {
  margin-top: 16px;
  border: 1px solid var(--line);
  border-radius: 28px;
  background: linear-gradient(180deg, rgba(8, 15, 28, 0.96), rgba(10, 18, 34, 0.78));
  padding: 20px;
}

.records-table {
  margin-top: 10px;
}

.records-table,
.records-table * {
  color: var(--text) !important;
}

.records-table .table-wrap,
.records-table .scrollable,
.records-table .table-container,
.records-table [data-testid="datatable"] {
  background: rgba(8, 15, 28, 0.96) !important;
  border-radius: 18px !important;
}

.records-table table,
.records-table thead,
.records-table tbody,
.records-table tr {
  border-color: rgba(148, 163, 184, 0.14) !important;
}

.records-table thead th,
.records-table thead td,
.records-table th {
  background: #0b1220 !important;
  color: #f8fbff !important;
  border-color: rgba(148, 163, 184, 0.22) !important;
  font-weight: 700 !important;
}

.records-table tbody td {
  background: #f8fafc !important;
  color: #0f172a !important;
  border-color: rgba(203, 213, 225, 0.92) !important;
}

.records-table tbody td *,
.records-table tbody td div,
.records-table tbody td span,
.records-table tbody td p,
.records-table tbody td label,
.records-table tbody td strong {
  color: #0f172a !important;
  -webkit-text-fill-color: #0f172a !important;
}

.records-table input,
.records-table textarea,
.records-table select,
.records-table [contenteditable="true"],
.records-table td input,
.records-table td textarea,
.records-table td div[contenteditable="true"] {
  background: #ffffff !important;
  color: #0f172a !important;
  -webkit-text-fill-color: #0f172a !important;
  border: 1px solid rgba(148, 163, 184, 0.48) !important;
}

.records-table input::placeholder,
.records-table textarea::placeholder {
  color: #64748b !important;
  -webkit-text-fill-color: #64748b !important;
}

.records-table tbody tr:hover td {
  background: #eef6ff !important;
}

.records-table tbody tr:nth-child(even) td {
  background: #f1f5f9 !important;
}

.records-table td:focus,
.records-table th:focus,
.records-table input:focus,
.records-table textarea:focus,
.records-table [contenteditable="true"]:focus {
  outline: 1px solid rgba(14, 165, 233, 0.60) !important;
  box-shadow: 0 0 0 2px rgba(14, 165, 233, 0.18) !important;
}

.score-summary {
  display: grid;
  grid-template-columns: 240px minmax(0, 1fr);
  gap: 16px;
  margin-bottom: 16px;
}

.score-total {
  padding: 18px;
  border-color: rgba(34, 211, 238, 0.28);
}

.score-total-value {
  margin-top: 14px;
  font-size: 3rem;
  line-height: 1;
}

.score-total-value span,
.score-chip-value span {
  margin-left: 6px;
  font-size: 0.98rem;
  color: var(--muted) !important;
}

.score-chip-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
}

.score-chip {
  padding: 16px;
}

.score-chip-label {
  min-height: 46px;
  color: var(--muted) !important;
  font-size: 0.88rem;
  line-height: 1.45;
}

.score-chip-value {
  margin-top: 10px;
  font-size: 1.5rem;
  font-weight: 700;
}

.inline-error {
  margin-top: 14px;
  padding: 14px 16px;
  border-radius: 16px;
  border: 1px solid rgba(251, 113, 133, 0.30);
  background: rgba(127, 29, 29, 0.22);
}

.inline-error-title {
  margin-bottom: 6px;
  color: #fecdd3 !important;
  font-weight: 700;
}

.inline-error-text {
  color: #ffe4e6 !important;
}

.primary-btn button,
.secondary-btn button,
.danger-btn button {
  min-height: 48px !important;
  border-radius: 16px !important;
  font-weight: 600 !important;
  border: none !important;
}

.primary-btn button {
  background: linear-gradient(135deg, var(--accent), var(--accent-2)) !important;
  color: #03131c !important;
}

.secondary-btn button {
  background: rgba(15, 23, 42, 0.72) !important;
  color: var(--text) !important;
  border: 1px solid var(--line) !important;
}

.danger-btn button {
  background: rgba(159, 18, 57, 0.82) !important;
  color: #fff1f2 !important;
}

@media (max-width: 1180px) {
  .hero-banner,
  .score-summary {
    grid-template-columns: 1fr;
  }

  .score-chip-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .login-left-shell .hero-banner {
    min-height: auto;
  }
}

@media (max-width: 980px) {
  .meta-grid {
    grid-template-columns: 1fr;
  }

  .patient-frame {
    width: min(100%, 360px);
  }

  .recorder-actions {
    grid-template-columns: 1fr;
  }
}
"""


RECORDS_CSS = """
:root {
  --records-bg: #f3f7fb;
  --records-panel: #ffffff;
  --records-panel-soft: #f8fbff;
  --records-line: #d7e3f1;
  --records-text: #0f172a;
  --records-muted: #475569;
  --records-accent: #0ea5e9;
  --records-accent-2: #0284c7;
  --records-danger: #e11d48;
  --records-header: #0f172a;
}

html,
body {
  margin: 0 !important;
  background: var(--records-bg) !important;
  color: var(--records-text) !important;
}

body,
.gradio-container {
  background:
    radial-gradient(circle at top right, rgba(14, 165, 233, 0.10), transparent 22%),
    linear-gradient(180deg, #f7fbff 0%, #eff5fb 100%) !important;
  color: var(--records-text) !important;
}

.gradio-container {
  width: 100% !important;
  max-width: none !important;
  min-height: 100vh !important;
  padding: 28px !important;
  box-sizing: border-box !important;
  font-family: "MiSans", "PingFang SC", "Microsoft YaHei", sans-serif !important;
}

.gradio-container,
.gradio-container * {
  color: var(--records-text) !important;
}

.gradio-container input,
.gradio-container textarea,
.gradio-container select {
  background: #ffffff !important;
  color: var(--records-text) !important;
  border: 1px solid var(--records-line) !important;
}

.top-shell {
  margin-bottom: 20px;
  padding: 22px 24px;
  border: 1px solid var(--records-line);
  border-radius: 26px;
  background: linear-gradient(135deg, #0f172a, #172554);
  color: #f8fbff !important;
  box-shadow: 0 20px 50px rgba(15, 23, 42, 0.12);
}

.top-shell *,
.top-shell p,
.top-shell h1,
.top-shell .eyebrow {
  color: #f8fbff !important;
}

.eyebrow {
  display: inline-flex;
  align-items: center;
  height: 32px;
  padding: 0 12px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.14);
  font-size: 0.78rem;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

.results-shell {
  margin-top: 16px;
  border: 1px solid var(--records-line);
  border-radius: 26px;
  background: var(--records-panel);
  padding: 20px;
  box-shadow: 0 18px 48px rgba(15, 23, 42, 0.08);
}

.hero-banner {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) 240px;
  gap: 18px;
  padding: 20px;
  border: 1px solid var(--records-line);
  border-radius: 22px;
  background: linear-gradient(180deg, #ffffff, #f7fbff);
}

.hero-banner h2 {
  margin: 10px 0 8px;
  font-size: 1.75rem;
}

.hero-banner p,
.meta-text,
.gradio-container .prose p,
.gradio-container .prose li {
  color: var(--records-muted) !important;
}

.hero-side {
  padding: 18px;
  border: 1px solid #d8e6f5;
  border-radius: 18px;
  background: #f5f9ff;
}

.hero-side-kicker {
  font-size: 0.82rem;
  color: #0369a1 !important;
}

.hero-side-value {
  margin-top: 6px;
  font-size: 2rem;
  font-weight: 800;
}

.hero-side-note {
  margin-top: 6px;
  color: var(--records-muted) !important;
}

.meta-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 14px;
}

.meta-card {
  padding: 16px 18px;
  border: 1px solid var(--records-line);
  border-radius: 18px;
  background: var(--records-panel-soft);
}

.meta-label {
  font-size: 0.82rem;
  color: #0369a1 !important;
}

.meta-value {
  margin-top: 8px;
  font-size: 1.15rem;
  font-weight: 700;
}

.primary-btn button,
.secondary-btn button,
.danger-btn button {
  min-height: 48px !important;
  border-radius: 14px !important;
  font-weight: 700 !important;
  border: none !important;
}

.primary-btn button {
  background: linear-gradient(135deg, var(--records-accent), var(--records-accent-2)) !important;
  color: #ffffff !important;
}

.secondary-btn button {
  background: #eef6ff !important;
  color: #0f172a !important;
  border: 1px solid var(--records-line) !important;
}

.danger-btn button {
  background: #ffe4e6 !important;
  color: #9f1239 !important;
  border: 1px solid #fecdd3 !important;
}

.records-table {
  margin-top: 10px;
}

.records-table .wrap,
.records-table .block,
.records-table .table-wrap {
  background: transparent !important;
}

.editor-card {
  margin-top: 16px;
  padding: 18px;
  border: 1px solid var(--records-line);
  border-radius: 20px;
  background: linear-gradient(180deg, #ffffff, #f8fbff);
}

.editor-card h3 {
  margin: 0 0 8px;
  font-size: 1.1rem;
}

.editor-card p {
  margin: 0;
  color: var(--records-muted) !important;
}

@media (max-width: 1180px) {
  .hero-banner,
  .meta-grid {
    grid-template-columns: 1fr;
  }
}
"""


def build_records_app() -> gr.Blocks:
    ensure_directories()
    init_db()

    with gr.Blocks(title="《实用药物学》课程模拟用药咨询智能体平台 - 后台成绩") as demo:
        selected_session_id = gr.State(None)

        gr.HTML(
            """
<section class="top-shell">
  <div class="eyebrow">Admin Console</div>
  <h1>后台成绩查看与导出</h1>
  <p>这里独立展示所有学生作答后自动保存的成绩记录，可实时刷新并导出为 Excel 文件。</p>
</section>
            """.strip()
        )

        records_header = gr.HTML()
        with gr.Column(elem_classes=["results-shell"]):
            records_summary = gr.HTML()
            records_table = gr.Dataframe(
                label="成绩总表",
                headers=RECORD_TABLE_HEADERS,
                datatype=["number", "str", "str", "str", "str", "number", "str", "str"],
                value=[],
                interactive=False,
                wrap=True,
                type="array",
                show_search="search",
                max_height=520,
                line_breaks=True,
                column_widths=[90, 170, 120, 120, 180, 90, 320, 320],
                elem_classes=["records-table"],
            )
            gr.HTML(
                """
<section class="editor-card">
  <h3>选中记录编辑区</h3>
  <p>先点击上方总表中的任意一行，再在这里修改内容并保存；如需删除，就删除当前选中记录。</p>
</section>
                """.strip()
            )
            with gr.Row():
                edit_completed_at = gr.Textbox(label="完成时间")
                edit_total_score = gr.Number(label="总分", precision=0)
            with gr.Row():
                edit_student_name = gr.Textbox(label="姓名")
                edit_student_no = gr.Textbox(label="学号")
                edit_case_title = gr.Textbox(label="案例")
            edit_summary = gr.Textbox(label="总体评价", lines=6)
            edit_suggestions = gr.Textbox(label="改进建议", lines=6)
            export_status = gr.Markdown("点击上方总表中的一行后，可在下方直接修改并保存。")
            export_file = gr.File(label="Excel 导出文件", interactive=False)
            with gr.Row():
                refresh_records_btn = gr.Button("刷新成绩列表", elem_classes=["primary-btn"])
                save_records_btn = gr.Button("保存当前记录修改", elem_classes=["secondary-btn"])
                delete_record_btn = gr.Button("删除当前选中记录", elem_classes=["danger-btn"])
                export_records_btn = gr.Button("导出 Excel", elem_classes=["secondary-btn"])

        demo.load(
            load_backend_records,
            outputs=[records_header, records_summary, records_table],
        )

        refresh_records_btn.click(
            load_backend_records,
            outputs=[records_header, records_summary, records_table],
        )

        records_table.select(
            select_record_row,
            inputs=[records_table],
            outputs=[
                selected_session_id,
                edit_completed_at,
                edit_student_name,
                edit_student_no,
                edit_case_title,
                edit_total_score,
                edit_summary,
                edit_suggestions,
                export_status,
            ],
        )

        save_records_btn.click(
            save_selected_record,
            inputs=[
                selected_session_id,
                edit_completed_at,
                edit_student_name,
                edit_student_no,
                edit_case_title,
                edit_total_score,
                edit_summary,
                edit_suggestions,
            ],
            outputs=[records_header, records_summary, records_table, edit_total_score, export_status],
        )

        delete_record_btn.click(
            delete_selected_record,
            inputs=[selected_session_id],
            outputs=[
                records_header,
                records_summary,
                records_table,
                selected_session_id,
                edit_completed_at,
                edit_student_name,
                edit_student_no,
                edit_case_title,
                edit_total_score,
                edit_summary,
                edit_suggestions,
                export_status,
            ],
        )

        export_records_btn.click(
            export_backend_records_to_excel,
            outputs=[records_header, records_summary, records_table, export_file, export_status],
        )

    return demo


def build_app() -> gr.Blocks:
    settings, cases = refresh_runtime()
    ensure_directories()
    init_db()

    with gr.Blocks(title=APP_TITLE) as demo:
        app_state = gr.State(create_initial_state())
        captured_audio_path = gr.State("")

        gr.HTML(
            """
<section class="top-shell">
  <div class="eyebrow">Medical Agent Studio</div>
  <h1>《实用药物学》课程模拟用药咨询智能体平台</h1>
  <p>从登录、案例选择、患者视频提问，到学生语音作答、自动转写、智能评分与结果留存，形成教学闭环。</p>
</section>
            """.strip()
        )

        with gr.Tabs(selected="login", elem_classes=["page-tabs"]) as app_pages:
            with gr.Tab("登录", id="login"):
                with gr.Row(elem_classes=["login-layout"], equal_height=True):
                    with gr.Column(scale=7, elem_classes=["panel-shell", "login-left-shell"]):
                        gr.HTML(
                            """
<section class="hero-banner">
  <div class="hero-copy">
    <div class="eyebrow">Student Entry</div>
    <h2>进入医药教学模拟用药咨询空间</h2>
    <p>先录入姓名和学号，再进入案例大厅选择具体场景。系统会保存本次训练的语音转写、评分结果和后台记录。</p>
  </div>
  <div class="hero-side">
    <div class="hero-side-kicker">当前支持</div>
    <div class="hero-side-value">2 个完整案例</div>
    <div class="hero-side-note">高血压 / 卡托普利；冠心病 / 硝酸甘油</div>
  </div>
</section>
                            """.strip()
                        )

                    with gr.Column(scale=5, elem_classes=["panel-shell", "login-right-shell"]):
                        student_name = gr.Textbox(label="姓名", placeholder="请输入学生姓名")
                        student_id = gr.Textbox(label="学（工）号", placeholder="请输入学号或工号")
                        with gr.Accordion("接口与模型设置", open=True):
                            chat_api_key = gr.Textbox(
                                label="文本分析 / 评分 API Key",
                                type="password",
                                value=settings["chat"]["api_key"],
                            )
                            chat_model = gr.Textbox(label="文本分析模型", value=settings["chat"]["model"])
                            speech_api_key = gr.Textbox(
                                label="语音转文字 API Key",
                                type="password",
                                value=settings["speech"]["api_key"],
                            )
                            speech_model = gr.Textbox(label="语音转文字模型", value=settings["speech"]["model"])

                        enter_button = gr.Button("进入案例大厅", elem_classes=["primary-btn", "login-submit-btn"])
                        login_error = gr.HTML("", visible=False)

            with gr.Tab("案例大厅", id="lobby"):
                lobby_header = gr.HTML()
                with gr.Row(elem_classes=["lobby-layout"], equal_height=True):
                    with gr.Column(scale=1, elem_classes=["panel-shell"]):
                        gr.HTML(build_case_card_html(cases["hypertension"], "已就绪", "ready"))
                        open_hypertension = gr.Button("进入案例", elem_classes=["primary-btn"])

                    with gr.Column(scale=1, elem_classes=["panel-shell"]):
                        gr.HTML(build_case_card_html(cases["coronary"], "已就绪", "ready"))
                        open_coronary = gr.Button("进入案例", elem_classes=["primary-btn"])

                    with gr.Column(scale=1, elem_classes=["panel-shell"]):
                        gr.HTML(build_case_card_html(cases["diabetes"], "待补充", "pending"))
                        gr.Button("暂未开放", interactive=False, elem_classes=["secondary-btn"])

                back_login_btn = gr.Button("退出并返回登录", elem_classes=["danger-btn"])

            with gr.Tab("案例会话", id="session"):
                session_header = gr.HTML()
                with gr.Row(elem_classes=["session-layout"], equal_height=True):
                    with gr.Column(scale=4, elem_classes=["panel-shell"]):
                        case_info = gr.HTML()
                        patient_media = gr.HTML(
                            "",
                            js_on_load=PATIENT_MEDIA_JS,
                            apply_default_css=False,
                            elem_classes=["patient-media-shell"],
                        )
                        status_box = gr.Markdown("进入案例后，系统会自动尝试播放；如被浏览器拦截，可点击视频中央的大按钮开始。患者说完后，在右侧点击“开始对话”作答，结束时点击“完成对话”。", elem_classes=["status-box"])
                        back_lobby_btn = gr.Button("返回案例大厅", elem_classes=["secondary-btn"])

                    with gr.Column(scale=6, elem_classes=["panel-shell"]):
                        gr.Markdown("### 学生作答区")
                        conversation_status = gr.HTML(
                            build_conversation_status_html(
                                "等待进入案例",
                                "进入案例后，先听患者提问，再点击“开始对话”进行作答。",
                            ),
                            elem_classes=["conversation-shell"],
                        )
                        with gr.Row(elem_classes=["conversation-action-row"], equal_height=True):
                            start_dialog_btn = gr.Button("开始对话", interactive=False, elem_classes=["primary-btn"])
                            finish_dialog_btn = gr.Button("完成对话", interactive=False, elem_classes=["secondary-btn"])
                        answer_audio = gr.Audio(
                            label="录音波形监视",
                            sources=["microphone"],
                            type="filepath",
                            interactive=True,
                            visible=True,
                            container=True,
                            show_label=True,
                            buttons=[],
                            waveform_options={
                                "show_recording_waveform": True,
                                "waveform_color": "#334155",
                                "waveform_progress_color": "#22d3ee",
                                "trim_region_color": "#0ea5e9",
                            },
                            elem_classes=["answer-audio-shell"],
                        )
                        transcript_box = gr.Textbox(label="本题转写结果", lines=6, interactive=False)
                        history_box = gr.Markdown("暂未提交任何回答。")
                        debug_log_box = gr.Textbox(label="后台调试日志", lines=10, interactive=False, visible=False)
                        with gr.Column(visible=False, elem_classes=["results-shell"]) as results_wrap:
                            gr.Markdown("### 评分结果与改进建议")
                            score_cards = gr.HTML()
                            with gr.Row(equal_height=True):
                                total_plot = gr.Plot()
                                radar_plot = gr.Plot()
                            feedback_box = gr.Markdown("")

            with gr.Tab("评分结果", id="result"):
                result_header = gr.HTML()
                with gr.Column(elem_classes=["results-shell"]):
                    result_score_cards = gr.HTML()
                    with gr.Row(equal_height=True):
                        result_total_plot = gr.Plot()
                        result_radar_plot = gr.Plot()
                    result_feedback_box = gr.Markdown("")
                    result_back_btn = gr.Button("返回案例大厅", elem_classes=["secondary-btn"])

        enter_button.click(
            login_to_lobby,
            inputs=[
                student_name,
                student_id,
                chat_api_key,
                chat_model,
                speech_api_key,
                speech_model,
                app_state,
            ],
            outputs=[app_state, app_pages, lobby_header, login_error],
        )

        back_login_btn.click(
            back_to_login,
            inputs=[app_state],
            outputs=[
                app_state,
                app_pages,
                chat_api_key,
                chat_model,
                speech_api_key,
                speech_model,
                login_error,
            ],
        )

        open_hypertension.click(
            lambda state: enter_case("hypertension", state),
            inputs=[app_state],
            outputs=[
                app_state,
                app_pages,
                session_header,
                case_info,
                patient_media,
                status_box,
                conversation_status,
                start_dialog_btn,
                finish_dialog_btn,
                answer_audio,
                captured_audio_path,
                transcript_box,
                history_box,
                results_wrap,
                score_cards,
                total_plot,
                radar_plot,
                feedback_box,
                debug_log_box,
                result_header,
                result_score_cards,
                result_total_plot,
                result_radar_plot,
                result_feedback_box,
            ],
        )

        open_coronary.click(
            lambda state: enter_case("coronary", state),
            inputs=[app_state],
            outputs=[
                app_state,
                app_pages,
                session_header,
                case_info,
                patient_media,
                status_box,
                conversation_status,
                start_dialog_btn,
                finish_dialog_btn,
                answer_audio,
                captured_audio_path,
                transcript_box,
                history_box,
                results_wrap,
                score_cards,
                total_plot,
                radar_plot,
                feedback_box,
                debug_log_box,
                result_header,
                result_score_cards,
                result_total_plot,
                result_radar_plot,
                result_feedback_box,
            ],
        )

        back_lobby_btn.click(
            back_to_lobby,
            inputs=[app_state],
            outputs=[app_state, app_pages, lobby_header],
        )

        result_back_btn.click(
            back_to_lobby,
            inputs=[app_state],
            outputs=[app_state, app_pages, lobby_header],
        )

        start_dialog_btn.click(
            start_conversation,
            inputs=[app_state],
            outputs=[
                app_state,
                conversation_status,
                start_dialog_btn,
                finish_dialog_btn,
                answer_audio,
                captured_audio_path,
                transcript_box,
                patient_media,
                status_box,
                debug_log_box,
            ],
            js=SWITCH_TO_IDLE_JS,
        )

        answer_audio.change(
            capture_audio_file,
            inputs=[answer_audio, app_state],
            outputs=[app_state, captured_audio_path, debug_log_box, transcript_box],
        )

        finish_dialog_btn.click(
            finish_conversation,
            inputs=[captured_audio_path, app_state],
            outputs=[
                app_state,
                app_pages,
                session_header,
                case_info,
                patient_media,
                status_box,
                conversation_status,
                start_dialog_btn,
                finish_dialog_btn,
                answer_audio,
                transcript_box,
                history_box,
                results_wrap,
                score_cards,
                total_plot,
                radar_plot,
                feedback_box,
                result_header,
                result_score_cards,
                result_total_plot,
                result_radar_plot,
                result_feedback_box,
                debug_log_box,
            ],
            scroll_to_output=True,
        )

    return demo


if __name__ == "__main__":
    configure_windows_asyncio()
    demo = build_app()
    records_demo = build_records_app()
    settings = load_settings()
    selected_port = choose_server_port()
    records_port = choose_server_port(start=selected_port + 1, end=selected_port + 20)
    print(f"Student UI: http://127.0.0.1:{selected_port}")
    print(f"Admin Records UI: http://127.0.0.1:{records_port}")
    records_demo.launch(
        server_name="127.0.0.1",
        server_port=records_port,
        prevent_thread_lock=True,
        theme=APP_THEME,
        css=RECORDS_CSS,
        allowed_paths=[str(EXPORT_DIR)],
    )
    demo.launch(
        server_name="127.0.0.1",
        server_port=selected_port,
        theme=APP_THEME,
        css=CUSTOM_CSS,
        js=FORCE_DARK_JS,
        allowed_paths=[
            settings["assets"]["root_dir"],
            str(AUDIO_ARCHIVE_DIR),
        ],
    )
