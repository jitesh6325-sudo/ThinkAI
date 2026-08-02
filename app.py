import io
import json
import os
import re
import traceback
import uuid
from datetime import datetime

import streamlit as st

from agents import build_reader_agent, build_search_agent, writer_chain, critic_chain

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

st.set_page_config(page_title="ThinkAI", page_icon="⚡", layout="wide")

# --------------------------------------------------------------------------
# Theme / CSS  (dark background, blue & cyan accent)
# --------------------------------------------------------------------------
CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

html, body, [class^="css"], [class*=" css"] {
    font-family: 'Space Grotesk', sans-serif;
}

.stApp {
    background: #0a0a0f;
}

#MainMenu, footer, header { visibility: hidden; }

.block-container {
    max-width: 900px;
    padding-top: 2.5rem;
    margin: 0 auto;
}

/* ---------- Hero ---------- */
.hero-container {
    background: #111118;
    border: 1px solid #232330;
    border-radius: 16px;
    padding: 48px 32px;
    text-align: center;
    margin-bottom: 28px;
}

.badge {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 0.08em;
    color: #38bdf8;
    background: rgba(56, 189, 248, 0.08);
    border: 1px solid rgba(56, 189, 248, 0.35);
    padding: 6px 16px;
    border-radius: 999px;
    text-transform: uppercase;
}

.hero-title {
    font-size: 46px;
    font-weight: 700;
    color: #f5f5f7;
    margin: 24px 0 14px 0;
    letter-spacing: -0.02em;
}

.hero-title .accent {
    background: linear-gradient(90deg, #3b82f6, #22d3ee);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
}

.hero-desc {
    color: #9a9aa8;
    font-size: 16px;
    max-width: 560px;
    margin: 0 auto;
    line-height: 1.65;
}

/* ---------- Stat cards ---------- */
.stats-row {
    display: flex;
    gap: 16px;
    margin: 0 0 28px 0;
}
.stat-card {
    flex: 1;
    background: #111118;
    border: 1px solid #232330;
    border-radius: 12px;
    padding: 24px 12px;
    text-align: center;
}
.stat-number {
    font-size: 26px;
    font-weight: 700;
    color: #f5f5f7;
}
.stat-label {
    font-size: 12px;
    color: #8b8b96;
    margin-top: 6px;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}

hr.divider {
    border: none;
    border-top: 1px solid #232330;
    margin: 8px 0 28px 0;
}

/* ---------- Search bar + button ---------- */
div[data-testid="stTextInput"] input {
    background: #111118 !important;
    border: 1px solid #232330 !important;
    border-radius: 10px !important;
    color: #f5f5f7 !important;
    padding: 12px 16px !important;
    font-size: 15px !important;
}
div[data-testid="stTextInput"] input:focus {
    border-color: #3b82f6 !important;
    box-shadow: 0 0 0 1px #3b82f6 !important;
}
div[data-testid="stTextInput"] input::placeholder {
    color: #5c5c68 !important;
}

div[data-testid="stButton"] button {
    background: linear-gradient(90deg, #3b82f6, #22d3ee) !important;
    color: white !important;
    border: none !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
    padding: 12px 22px !important;
    width: 100%;
    transition: opacity 0.15s ease;
}
div[data-testid="stButton"] button:hover {
    opacity: 0.9;
}
div[data-testid="stButton"] button:disabled {
    background: #232330 !important;
    color: #5c5c68 !important;
}

/* ---------- Welcome box ---------- */
.welcome-box {
    background: linear-gradient(135deg, rgba(59,130,246,0.10), rgba(34,211,238,0.05));
    border: 1px solid rgba(59,130,246,0.28);
    border-radius: 12px;
    padding: 26px 28px;
    color: #bfe3ff;
    margin-top: 8px;
}
.welcome-box h4 {
    color: #d6ecff;
    margin: 0 0 14px 0;
    font-weight: 600;
}
.welcome-box p { margin: 0 0 10px 0; }
.welcome-box ul { margin: 6px 0 14px 22px; padding: 0; }
.welcome-box li { margin-bottom: 6px; color: #a8d8ff; }
.welcome-box .footer-line { color: #7dd3fc; font-size: 14px; }

/* Sidebar dark theme */
section[data-testid="stSidebar"] {
    background: #0d0d13;
    border-right: 1px solid #1e1e28;
}
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# --------------------------------------------------------------------------
# Persistent history — saved as JSON next to this script, so past research
# survives app restarts (not just the current browser session).
# --------------------------------------------------------------------------
HISTORY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "thinkai_history.json")


def load_history() -> list:
    if not os.path.exists(HISTORY_FILE):
        return []
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return []


def save_history(history: list) -> None:
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
    except OSError as e:
        st.sidebar.warning(f"Couldn't save history to disk: {e}")


def extract_text(result) -> str:
    """writer_chain / critic_chain may return a plain string or a message-like
    object with a `.content` attribute — handle both."""
    if isinstance(result, str):
        return result
    if hasattr(result, "content"):
        return result.content
    return str(result)


# --------------------------------------------------------------------------
# PDF export — lightweight markdown -> reportlab renderer (headings, bold,
# italics, bullet/numbered lists, plain paragraphs).
# --------------------------------------------------------------------------
def _escape_xml(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _inline_markdown(text: str) -> str:
    text = _escape_xml(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<i>\1</i>", text)
    return text


def _markdown_to_flowables(md_text: str, h1, h2, h3, body, bullet):
    flowables = []
    for raw_line in (md_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("### "):
            flowables.append(Paragraph(_inline_markdown(line[4:]), h3))
        elif line.startswith("## "):
            flowables.append(Paragraph(_inline_markdown(line[3:]), h2))
        elif line.startswith("# "):
            flowables.append(Paragraph(_inline_markdown(line[2:]), h1))
        elif line.startswith(("- ", "* ")):
            flowables.append(Paragraph("•&nbsp;&nbsp;" + _inline_markdown(line[2:]), bullet))
        elif re.match(r"^\d+\.\s", line):
            content = re.sub(r"^\d+\.\s", "", line)
            flowables.append(Paragraph("•&nbsp;&nbsp;" + _inline_markdown(content), bullet))
        else:
            flowables.append(Paragraph(_inline_markdown(line), body))
    return flowables


def build_report_pdf(topic: str, report_md: str, feedback_md: str) -> bytes:
    """Render the report (+ critic feedback) into a styled PDF, returned as bytes."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        topMargin=0.9 * inch,
        bottomMargin=0.9 * inch,
        leftMargin=0.9 * inch,
        rightMargin=0.9 * inch,
    )

    base = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TAITitle", parent=base["Title"], textColor=colors.HexColor("#1d4ed8"),
        fontSize=22, spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "TAISubtitle", parent=base["Normal"], textColor=colors.HexColor("#64748b"),
        fontSize=11, spaceAfter=18,
    )
    h1 = ParagraphStyle("TAIH1", parent=base["Heading1"], textColor=colors.HexColor("#0f172a"),
                         fontSize=15, spaceBefore=14, spaceAfter=8)
    h2 = ParagraphStyle("TAIH2", parent=base["Heading2"], textColor=colors.HexColor("#1e293b"),
                         fontSize=13, spaceBefore=12, spaceAfter=6)
    h3 = ParagraphStyle("TAIH3", parent=base["Heading3"], textColor=colors.HexColor("#334155"),
                         fontSize=11.5, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("TAIBody", parent=base["Normal"], fontSize=10.5, leading=15, spaceAfter=8)
    bullet = ParagraphStyle("TAIBullet", parent=body, leftIndent=14, spaceAfter=4)
    section_label = ParagraphStyle(
        "TAISection", parent=base["Normal"], textColor=colors.HexColor("#2563eb"),
        fontSize=10, spaceBefore=16, spaceAfter=6, fontName="Helvetica-Bold",
    )

    story = [
        Paragraph("ThinkAI Research Report", title_style),
        Paragraph(_inline_markdown(f"Topic: {topic}"), subtitle_style),
        HRFlowable(width="100%", thickness=1, color=colors.HexColor("#e2e8f0"), spaceAfter=14),
    ]
    story.extend(_markdown_to_flowables(report_md, h1, h2, h3, body, bullet))

    if feedback_md:
        story.append(Spacer(1, 10))
        story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#e2e8f0"), spaceAfter=14))
        story.append(Paragraph("CRITIC FEEDBACK", section_label))
        story.extend(_markdown_to_flowables(feedback_md, h1, h2, h3, body, bullet))

    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()


def run_pipeline_with_ui(topic: str) -> dict:
    """Same 4 steps as pipeline.run_research_pipeline, but with live
    Streamlit status blocks instead of print statements."""
    state = {}

    # Step 1 - Search agent
    with st.status("🔍 Step 1/4 — Search agent is working...", expanded=True) as status:
        search_agent = build_search_agent()
        search_result = search_agent.invoke(
            {"messages": [("user", f"Find recent, reliable and detailed information about: {topic}")]}
        )
        state["search_results"] = search_result["messages"][-1].content
        st.write(state["search_results"])
        status.update(label="✅ Step 1/4 — Search complete", state="complete", expanded=False)

    # Step 2 - Reader agent
    with st.status("📖 Step 2/4 — Reader agent is scraping top resources...", expanded=True) as status:
        reader_agent = build_reader_agent()
        reader_result = reader_agent.invoke(
            {
                "messages": [
                    (
                        "user",
                        f"Based on the following search results about '{topic}', "
                        f"pick the most relevant URL and scrape it for deeper content.\n\n"
                        f"Search Results:\n{state['search_results'][:800]}",
                    )
                ]
            }
        )
        state["scraped_content"] = reader_result["messages"][-1].content
        st.write(state["scraped_content"])
        status.update(label="✅ Step 2/4 — Scraping complete", state="complete", expanded=False)

    # Step 3 - Writer chain
    with st.status("✍️ Step 3/4 — Writer is drafting the report...", expanded=True) as status:
        research_combined = (
            f"SEARCH RESULTS : \n {state['search_results']} \n\n"
            f"DETAILED SCRAPED CONTENT : \n {state['scraped_content']}"
        )
        raw_report = writer_chain.invoke({"topic": topic, "research": research_combined})
        state["report"] = extract_text(raw_report)
        st.markdown(state["report"])
        status.update(label="✅ Step 3/4 — Report drafted", state="complete", expanded=False)

    # Step 4 - Critic chain
    with st.status("🧐 Step 4/4 — Critic is reviewing the report...", expanded=True) as status:
        raw_feedback = critic_chain.invoke({"report": state["report"]})
        state["feedback"] = extract_text(raw_feedback)
        st.write(state["feedback"])
        status.update(label="✅ Step 4/4 — Review complete", state="complete", expanded=False)

    return state


# ----------------------------- UI -----------------------------

if "history" not in st.session_state:
    st.session_state.history = load_history()
if "active_entry" not in st.session_state:
    st.session_state.active_entry = None

# Applied *before* the text_input widget below is instantiated, so it's safe
# to reset the search box's value here (Streamlit forbids doing so after).
if st.session_state.get("_pending_clear"):
    st.session_state["topic_input"] = ""
    st.session_state["_pending_clear"] = False

with st.sidebar:
    st.markdown("#### ⚡ ThinkAI")
    st.caption("Search → Read → Write → Critique")

    if st.button("＋ New Research", use_container_width=True):
        st.session_state.active_entry = None
        st.session_state["_pending_clear"] = True
        st.rerun()

    st.divider()
    st.markdown("#### History")

    if not st.session_state.history:
        st.caption("No research yet — your past topics will show up here.")
    else:
        for entry in reversed(st.session_state.history):
            label = entry["topic"] if len(entry["topic"]) <= 30 else entry["topic"][:27] + "…"
            is_active = (
                st.session_state.active_entry is not None
                and st.session_state.active_entry["id"] == entry["id"]
            )
            row_col, del_col = st.columns([5, 1])
            with row_col:
                if st.button(
                    ("📄 " if is_active else "") + label,
                    key=f"hist_{entry['id']}",
                    use_container_width=True,
                ):
                    st.session_state.active_entry = entry
                    st.rerun()
                st.caption(entry["timestamp"])
            with del_col:
                if st.button("✕", key=f"del_{entry['id']}", help="Delete this entry"):
                    st.session_state.history = [
                        e for e in st.session_state.history if e["id"] != entry["id"]
                    ]
                    save_history(st.session_state.history)
                    if is_active:
                        st.session_state.active_entry = None
                    st.rerun()

        st.divider()
        if st.button("🗑️ Clear all history", use_container_width=True):
            st.session_state.history = []
            save_history(st.session_state.history)
            st.session_state.active_entry = None
            st.rerun()

# --- Hero ---
st.markdown(
    """
    <div class="hero-container">
        <span class="badge">⚡ Multi Agent AI Research Platform</span>
        <h1 class="hero-title">Think<span class="accent">AI</span></h1>
        <p class="hero-desc">
            Search, Read, Write and Critique using autonomous AI agents.
            Generate professional research reports in minutes with reliable
            web sources and intelligent reasoning.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

# --- Stat cards ---
st.markdown(
    """
    <div class="stats-row">
        <div class="stat-card">
            <div class="stat-number">4</div>
            <div class="stat-label">AI Agents</div>
        </div>
        <div class="stat-card">
            <div class="stat-number">∞</div>
            <div class="stat-label">Research Topics</div>
        </div>
        <div class="stat-card">
            <div class="stat-number">24/7</div>
            <div class="stat-label">Availability</div>
        </div>
        <div class="stat-card">
            <div class="stat-number">AI</div>
            <div class="stat-label">Powered</div>
        </div>
    </div>
    <hr class="divider" />
    """,
    unsafe_allow_html=True,
)

# --- Search bar + button ---
search_col, button_col = st.columns([5, 1], vertical_alignment="bottom")
with search_col:
    topic = st.text_input(
        "Research topic",
        placeholder="Ask anything... Example: Future of Artificial Intelligence",
        label_visibility="collapsed",
        key="topic_input",
    )
with button_col:
    run_clicked = st.button("🚀 Research", disabled=not topic.strip())

# --- Welcome box (shown until a report is active) ---
if not st.session_state.active_entry:
    st.markdown(
        """
        <div class="welcome-box">
            <h4>👋 Welcome to ThinkAI</h4>
            <p>Enter any research topic above and click 🚀 <strong>Research</strong>.</p>
            <p>Your AI agents will:</p>
            <ul>
                <li>🔍 Search reliable sources</li>
                <li>📄 Read webpages</li>
                <li>✍️ Generate a professional report</li>
                <li>🧐 Critique and improve the report</li>
            </ul>
            <p class="footer-line">Everything runs automatically.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

if run_clicked and topic.strip():
    try:
        result = run_pipeline_with_ui(topic.strip())
        entry = {
            "id": str(uuid.uuid4()),
            "topic": topic.strip(),
            "timestamp": datetime.now().strftime("%b %d, %I:%M %p"),
            "report": result["report"],
            "feedback": result["feedback"],
            "search_results": result["search_results"],
            "scraped_content": result["scraped_content"],
        }
        st.session_state.history.append(entry)
        save_history(st.session_state.history)
        st.session_state.active_entry = entry
        st.session_state["_pending_clear"] = True
        st.rerun()
    except Exception as e:
        st.error(f"Something went wrong while running the pipeline: {e}")
        with st.expander("Full traceback"):
            st.code(traceback.format_exc())

if st.session_state.active_entry:
    entry = st.session_state.active_entry
    st.divider()
    st.caption(f"🕒 {entry['timestamp']}")

    st.subheader("📄 Final Report")
    st.markdown(entry["report"])

    st.subheader("🧐 Critic Feedback")
    st.info(entry["feedback"])

    with st.expander("Raw intermediate data (search results & scraped content)"):
        st.write("**Search Results**")
        st.write(entry["search_results"])
        st.write("**Scraped Content**")
        st.write(entry["scraped_content"])

    dl_col1, dl_col2 = st.columns(2)
    with dl_col1:
        st.download_button(
            "⬇️ Download report as Markdown",
            data=entry["report"],
            file_name=f"{entry['topic'].replace(' ', '_')}_report.md",
            mime="text/markdown",
        )
    with dl_col2:
        if REPORTLAB_AVAILABLE:
            pdf_bytes = build_report_pdf(
                topic=entry["topic"],
                report_md=entry["report"],
                feedback_md=entry["feedback"],
            )
            st.download_button(
                "⬇️ Download report as PDF",
                data=pdf_bytes,
                file_name=f"{entry['topic'].replace(' ', '_')}_report.pdf",
                mime="application/pdf",
            )
        else:
            st.caption("PDF export needs the `reportlab` package — run `pip install reportlab`.")