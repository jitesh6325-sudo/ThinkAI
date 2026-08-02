import io
import re
import traceback
from io import BytesIO
import streamlit as st

from agents import build_reader_agent, build_search_agent, writer_chain, critic_chain

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

import os

# --------------------------------------------------------------------------
# Hindi / Devanagari font support for the PDF export.
#
# Helvetica (reportlab's built-in font) has no Devanagari glyphs, so Hindi
# text was rendering as boxes. Fix: register a Unicode font that covers
# Devanagari (Noto Sans Devanagari) and use it ONLY when the content
# actually contains Devanagari script — English-only reports keep using
# Helvetica exactly as before, so nothing changes there.
#
# Put these two files in a "fonts" folder next to this script:
#   fonts/NotoSansDevanagari-Regular.ttf
#   fonts/NotoSansDevanagari-Bold.ttf
# --------------------------------------------------------------------------
DEVANAGARI_FONT_NAME = "NotoDevanagari"
DEVANAGARI_BOLD_FONT_NAME = "NotoDevanagari-Bold"
DEVANAGARI_FONTS_REGISTERED = False

if REPORTLAB_AVAILABLE:
    _FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
    _REGULAR_PATH = os.path.join(_FONT_DIR, "NotoSansDevanagari-Regular.ttf")
    _BOLD_PATH = os.path.join(_FONT_DIR, "NotoSansDevanagari-Bold.ttf")

    if os.path.exists(_REGULAR_PATH) and os.path.exists(_BOLD_PATH):
        try:
            pdfmetrics.registerFont(TTFont(DEVANAGARI_FONT_NAME, _REGULAR_PATH))
            pdfmetrics.registerFont(TTFont(DEVANAGARI_BOLD_FONT_NAME, _BOLD_PATH))
            pdfmetrics.registerFontFamily(
                DEVANAGARI_FONT_NAME,
                normal=DEVANAGARI_FONT_NAME,
                bold=DEVANAGARI_BOLD_FONT_NAME,
                italic=DEVANAGARI_FONT_NAME,       # Devanagari has no italic form
                boldItalic=DEVANAGARI_BOLD_FONT_NAME,
            )
            DEVANAGARI_FONTS_REGISTERED = True
        except Exception:
            DEVANAGARI_FONTS_REGISTERED = False

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


def _contains_devanagari(*texts) -> bool:
    """True if any of the given strings contain Devanagari (Hindi) characters."""
    return any(_DEVANAGARI_RE.search(t or "") for t in texts)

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
    use_devanagari = DEVANAGARI_FONTS_REGISTERED and _contains_devanagari(topic, report_md, feedback_md)
    font_normal = DEVANAGARI_FONT_NAME if use_devanagari else "Helvetica"
    font_bold = DEVANAGARI_BOLD_FONT_NAME if use_devanagari else "Helvetica-Bold"
    # Devanagari matras (vowel signs) sit above/below the baseline, so give
    # Hindi text a bit more line height than English needs.
    leading_factor = 1.5 if use_devanagari else 1.3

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
        fontSize=22, spaceAfter=4, fontName=font_bold, leading=22 * leading_factor,
    )
    subtitle_style = ParagraphStyle(
        "TAISubtitle", parent=base["Normal"], textColor=colors.HexColor("#64748b"),
        fontSize=11, spaceAfter=18, fontName=font_normal, leading=11 * leading_factor,
    )
    h1 = ParagraphStyle("TAIH1", parent=base["Heading1"], textColor=colors.HexColor("#0f172a"),
                         fontSize=15, spaceBefore=14, spaceAfter=8, fontName=font_bold, leading=15 * leading_factor)
    h2 = ParagraphStyle("TAIH2", parent=base["Heading2"], textColor=colors.HexColor("#1e293b"),
                         fontSize=13, spaceBefore=12, spaceAfter=6, fontName=font_bold, leading=13 * leading_factor)
    h3 = ParagraphStyle("TAIH3", parent=base["Heading3"], textColor=colors.HexColor("#334155"),
                         fontSize=11.5, spaceBefore=10, spaceAfter=4, fontName=font_bold, leading=11.5 * leading_factor)
    body = ParagraphStyle("TAIBody", parent=base["Normal"], fontSize=10.5, spaceAfter=8,
                           fontName=font_normal, leading=10.5 * leading_factor)
    bullet = ParagraphStyle("TAIBullet", parent=body, leftIndent=14, spaceAfter=4)
    section_label = ParagraphStyle(
        "TAISection", parent=base["Normal"], textColor=colors.HexColor("#2563eb"),
        fontSize=10, spaceBefore=16, spaceAfter=6, fontName=font_bold, leading=10 * leading_factor,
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
if "last_result" not in st.session_state:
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
        st.session_state.last_result = result
        st.session_state.last_topic = topic.strip()

    except Exception as e:
        st.error(f"Something went wrong while running the pipeline: {e}")
        with st.expander("Full traceback"):
            st.code(traceback.format_exc())
    

if "last_result" not in st.session_state:
    st.session_state.last_result = None

if "last_topic" not in st.session_state:
    st.session_state.last_topic = ""

# Always get the result
result = st.session_state.get("last_result")

if result is not None:

    st.divider()

    st.subheader("📄 Final Report")
    st.markdown(result["report"])

    st.subheader("🧐 Critic Feedback")
    st.info(result["feedback"])

    with st.expander("Raw intermediate data"):
        st.write("**Search Results**")
        st.write(result["search_results"])

        st.write("**Scraped Content**")
        st.write(result["scraped_content"])

    # ----------------------------
    # Download Markdown
    # ----------------------------
    st.download_button(
        label="⬇️ Download Markdown",
        data=result["report"],
        file_name=f"{st.session_state.last_topic}.md",
        mime="text/markdown",
        use_container_width=True,
    )

    # ----------------------------
    # Download PDF
    # ----------------------------
    if REPORTLAB_AVAILABLE:

        if not DEVANAGARI_FONTS_REGISTERED and _contains_devanagari(
            st.session_state.last_topic, result["report"], result["feedback"]
        ):
            st.warning(
                "This report contains Hindi (Devanagari) text, but the Devanagari font files "
                "were not found, so the PDF will show boxes instead of Hindi letters. "
                "Add `fonts/NotoSansDevanagari-Regular.ttf` and `fonts/NotoSansDevanagari-Bold.ttf` "
                "next to app.py to fix this."
            )

        pdf_bytes = build_report_pdf(
            topic=st.session_state.last_topic,
            report_md=result["report"],
            feedback_md=result["feedback"],
        )

        st.download_button(
            label="📄 Download PDF",
            data=pdf_bytes,
            file_name=f"{st.session_state.last_topic.replace(' ', '_')}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
    else:
        st.warning("ReportLab is not installed. Run: pip install reportlab")