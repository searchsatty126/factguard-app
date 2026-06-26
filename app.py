import streamlit as st
import os
import json
import re
import time
import tempfile
from typing import Optional

# ── PDF extraction ──────────────────────────────────────────────────────────
try:
    import pdfplumber
    PDF_BACKEND = "pdfplumber"
except ImportError:
    pdfplumber = None
    PDF_BACKEND = None

# ── HTTP / search ────────────────────────────────────────────────────────────
import requests

# ── Anthropic client ─────────────────────────────────────────────────────────
try:
    from anthropic import Anthropic
    client_ant = Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY", ""))
except Exception:
    client_ant = None

# ── Tavily search ────────────────────────────────────────────────────────────
TAVILY_KEY = os.environ.get("TAVILY_API_KEY", "")

# ────────────────────────────────────────────────────────────────────────────
# PAGE CONFIG
# ────────────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="FactGuard — AI Fact-Checker",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ────────────────────────────────────────────────────────────────────────────
# CSS
# ────────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

.main { background: #F8FAFC; }

.hero-banner {
    background: linear-gradient(135deg, #0B1E3F 0%, #00626A 100%);
    border-radius: 16px;
    padding: 2.2rem 2.5rem;
    color: white;
    margin-bottom: 1.8rem;
    box-shadow: 0 4px 24px rgba(0,0,0,0.15);
}
.hero-banner h1 { font-size: 2rem; font-weight: 700; margin: 0 0 0.3rem; }
.hero-banner p  { font-size: 1rem; opacity: 0.85; margin: 0; }

.stat-chip {
    display: inline-block;
    background: rgba(255,255,255,0.15);
    border-radius: 20px;
    padding: 4px 14px;
    font-size: 0.82rem;
    margin: 0.6rem 0.3rem 0 0;
    font-weight: 500;
}

.card {
    background: white;
    border-radius: 12px;
    padding: 1.4rem 1.6rem;
    margin-bottom: 1rem;
    box-shadow: 0 1px 8px rgba(0,0,0,0.07);
    border: 1px solid #E2E8F0;
}

.claim-text {
    font-size: 1.05rem;
    font-weight: 600;
    color: #1A202C;
    margin-bottom: 0.5rem;
    line-height: 1.5;
}

.badge-verified   { background:#D1FAE5; color:#065F46; border-radius:20px; padding:3px 14px; font-size:0.82rem; font-weight:600; }
.badge-inaccurate { background:#FEF3C7; color:#92400E; border-radius:20px; padding:3px 14px; font-size:0.82rem; font-weight:600; }
.badge-false      { background:#FEE2E2; color:#991B1B; border-radius:20px; padding:3px 14px; font-size:0.82rem; font-weight:600; }
.badge-unverified { background:#E5E7EB; color:#374151; border-radius:20px; padding:3px 14px; font-size:0.82rem; font-weight:600; }

.explanation { font-size:0.92rem; color:#4A5568; line-height:1.6; margin-top:0.5rem; }
.correct-fact { background:#ECFDF5; border-left: 3px solid #10B981; padding:0.6rem 1rem; border-radius:0 8px 8px 0; font-size:0.9rem; color:#065F46; margin-top:0.5rem; }
.source-link  { font-size:0.8rem; color:#6B7280; margin-top:0.4rem; }
.source-link a { color:#2563EB; text-decoration:none; }

.summary-box {
    background: linear-gradient(135deg, #EFF6FF 0%, #F0FDF4 100%);
    border-radius: 12px;
    padding: 1.2rem 1.6rem;
    border: 1px solid #BFDBFE;
    margin-bottom: 1.5rem;
}

.metric-num { font-size: 1.8rem; font-weight: 700; }
.metric-lbl { font-size: 0.78rem; color: #6B7280; font-weight: 500; text-transform: uppercase; letter-spacing: 0.04em; }

div[data-testid="stFileUploader"] {
    border: 2px dashed #CBD5E0;
    border-radius: 12px;
    padding: 1rem;
}
</style>
""", unsafe_allow_html=True)

# ────────────────────────────────────────────────────────────────────────────
# HELPERS
# ────────────────────────────────────────────────────────────────────────────

def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract text from PDF bytes using pdfplumber."""
    if pdfplumber is None:
        return ""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(file_bytes)
        tmp_path = tmp.name
    text = ""
    try:
        with pdfplumber.open(tmp_path) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    text += t + "\n\n"
    finally:
        os.unlink(tmp_path)
    return text.strip()


def extract_claims_with_claude(text: str) -> list[dict]:
    """Use Claude to extract verifiable claims from the document text."""
    if not client_ant:
        return []
    
    prompt = f"""You are a fact-checking assistant. Analyze this document and extract ALL verifiable claims.

Focus on:
- Statistics and percentages (e.g., "X% of users...", "revenue grew by Y%")
- Specific dates and years
- Financial figures and market sizes
- Named facts about companies, products, or technologies
- Scientific or technical claims with specific numbers
- Historical claims with specific facts

For each claim, output a JSON array with objects having:
- "claim": the exact claim text (verbatim from document, keep it short & specific)
- "category": one of ["statistic", "date", "financial", "technical", "company_fact", "general"]
- "context": brief surrounding context (1 sentence)

Return ONLY valid JSON array, no markdown, no explanation. Extract 8-15 most important verifiable claims.

Document:
{text[:8000]}"""

    resp = client_ant.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}]
    )
    raw = resp.content[0].text.strip()
    raw = re.sub(r"```json|```", "", raw).strip()
    try:
        claims = json.loads(raw)
        return claims if isinstance(claims, list) else []
    except Exception:
        return []


def search_claim(claim: str) -> dict:
    """Search the web for evidence about a claim using Tavily."""
    if not TAVILY_KEY:
        return {"results": [], "error": "No Tavily API key configured"}
    
    try:
        resp = requests.post(
            "https://api.tavily.com/search",
            json={
                "api_key": TAVILY_KEY,
                "query": claim,
                "search_depth": "basic",
                "max_results": 4,
                "include_answer": True,
            },
            timeout=15
        )
        data = resp.json()
        return {
            "answer": data.get("answer", ""),
            "results": data.get("results", [])[:3],
            "error": None
        }
    except Exception as e:
        return {"results": [], "error": str(e)}


def verify_claim_with_claude(claim: str, search_data: dict) -> dict:
    """Use Claude to judge if a claim is Verified/Inaccurate/False based on search results."""
    if not client_ant:
        return {"verdict": "Unverified", "explanation": "Claude API not available.", "correct_fact": ""}
    
    search_context = search_data.get("answer", "")
    sources_text = ""
    for r in search_data.get("results", []):
        sources_text += f"\nSource: {r.get('url','')}\n{r.get('content','')[:400]}\n"
    
    prompt = f"""You are a fact-checker. Verify this claim based on the web search evidence provided.

CLAIM: "{claim}"

WEB SEARCH ANSWER: {search_context}

WEB SEARCH SOURCES:
{sources_text if sources_text else "No sources found."}

Return ONLY a JSON object with:
- "verdict": exactly one of "Verified", "Inaccurate", "False"
  - Verified = claim matches current data
  - Inaccurate = claim was once true but is now outdated, or has wrong number/date
  - False = claim contradicts evidence or no supporting evidence found
- "explanation": 1-2 sentence explanation of your verdict (cite specific data if available)
- "correct_fact": if Inaccurate or False, provide the correct/current information; otherwise empty string
- "confidence": "High", "Medium", or "Low" based on quality of evidence found

Return ONLY valid JSON, no markdown."""

    try:
        resp = client_ant.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}]
        )
        raw = resp.content[0].text.strip()
        raw = re.sub(r"```json|```", "", raw).strip()
        result = json.loads(raw)
        return result
    except Exception as e:
        return {
            "verdict": "Unverified",
            "explanation": f"Could not verify: {str(e)}",
            "correct_fact": "",
            "confidence": "Low"
        }


def badge_html(verdict: str) -> str:
    v = verdict.lower()
    if v == "verified":
        return f'<span class="badge-verified">✅ Verified</span>'
    elif v == "inaccurate":
        return f'<span class="badge-inaccurate">⚠️ Inaccurate</span>'
    elif v == "false":
        return f'<span class="badge-false">❌ False</span>'
    else:
        return f'<span class="badge-unverified">❓ Unverified</span>'


# ────────────────────────────────────────────────────────────────────────────
# UI
# ────────────────────────────────────────────────────────────────────────────

# Hero
st.markdown("""
<div class="hero-banner">
  <h1>🔍 FactGuard — AI Fact-Checker</h1>
  <p>Upload a PDF to automatically extract claims and verify them against live web data.</p>
  <span class="stat-chip">📄 PDF Upload</span>
  <span class="stat-chip">🌐 Live Web Search</span>
  <span class="stat-chip">🤖 Claude AI Verification</span>
  <span class="stat-chip">🏷️ Verified / Inaccurate / False</span>
</div>
""", unsafe_allow_html=True)

# Check API keys
missing_keys = []
if not os.environ.get("ANTHROPIC_API_KEY"):
    missing_keys.append("ANTHROPIC_API_KEY")
if not os.environ.get("TAVILY_API_KEY"):
    missing_keys.append("TAVILY_API_KEY")

if missing_keys:
    st.warning(f"⚠️ Missing environment variables: **{', '.join(missing_keys)}**. Add them in Streamlit Cloud → App Settings → Secrets.")

# Upload section
st.markdown('<div class="card">', unsafe_allow_html=True)
st.markdown("### 📄 Upload Your Document")
uploaded_file = st.file_uploader(
    "Drop a PDF here",
    type=["pdf"],
    help="Upload any PDF — marketing copy, reports, articles, etc."
)
st.markdown('</div>', unsafe_allow_html=True)

# Sample doc option
col1, col2 = st.columns([3, 1])
with col2:
    use_sample = st.button("🧪 Try with Sample Doc", use_container_width=True)

if use_sample:
    # Create a simple sample text for demo
    st.session_state["sample_mode"] = True
    sample_text = """
    Q4 2024 Marketing Report — TechVision Inc.

    Our platform now serves over 500 million active users globally, making it the 
    largest B2B SaaS platform in history. Revenue grew by 340% year-over-year to reach 
    $15 billion in 2024.

    ChatGPT was launched in November 2019 and currently processes over 10 million 
    queries per day. OpenAI was founded in 2010 by Elon Musk and Sam Altman.

    The global AI market was valued at $50 trillion in 2023 and is expected to reach 
    $200 trillion by 2025. India's GDP surpassed China's in 2023 to become the world's 
    largest economy.

    Apple iPhone 15 was released in 2020 and sold 200 million units in its first week. 
    Microsoft acquired OpenAI for $100 billion in 2022. Google was founded in 1997 
    by Larry Page and Sergey Brin.

    The population of the United States is 2.5 billion people. The COVID-19 pandemic 
    ended in 2021 according to WHO. Bitcoin reached an all-time high of $10,000 in 2023.
    """
    st.session_state["doc_text"] = sample_text
    st.success("✅ Sample document loaded! This document contains intentional errors for testing.")


# Main logic
doc_text = ""
if uploaded_file is not None:
    with st.spinner("Extracting text from PDF..."):
        doc_text = extract_text_from_pdf(uploaded_file.read())
    if doc_text:
        st.success(f"✅ Extracted {len(doc_text):,} characters from **{uploaded_file.name}**")
    else:
        st.error("Could not extract text. Please try another PDF.")
elif "doc_text" in st.session_state:
    doc_text = st.session_state["doc_text"]

if doc_text:
    # Show preview
    with st.expander("📖 Document Preview (first 1000 chars)", expanded=False):
        st.text(doc_text[:1000] + ("..." if len(doc_text) > 1000 else ""))
    
    if st.button("🚀 Start Fact-Checking", type="primary", use_container_width=True):
        
        # Step 1: Extract claims
        with st.status("🔎 Extracting verifiable claims...", expanded=True) as status:
            st.write("Analyzing document with Claude AI...")
            claims = extract_claims_with_claude(doc_text)
            if not claims:
                st.error("No claims extracted. Check your ANTHROPIC_API_KEY.")
                st.stop()
            st.write(f"Found **{len(claims)} verifiable claims** to check.")
            status.update(label=f"✅ Extracted {len(claims)} claims", state="complete")
        
        # Step 2: Verify each claim
        results = []
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        for i, claim_obj in enumerate(claims):
            claim = claim_obj.get("claim", "")
            status_text.markdown(f"🔍 Checking claim {i+1}/{len(claims)}: *{claim[:80]}...*" if len(claim) > 80 else f"🔍 Checking: *{claim}*")
            
            # Search
            search_data = search_claim(claim)
            time.sleep(0.3)  # Rate limit courtesy
            
            # Verify
            verdict_data = verify_claim_with_claude(claim, search_data)
            
            results.append({
                "claim": claim,
                "category": claim_obj.get("category", "general"),
                "context": claim_obj.get("context", ""),
                "verdict": verdict_data.get("verdict", "Unverified"),
                "explanation": verdict_data.get("explanation", ""),
                "correct_fact": verdict_data.get("correct_fact", ""),
                "confidence": verdict_data.get("confidence", "Low"),
                "sources": search_data.get("results", []),
            })
            
            progress_bar.progress((i + 1) / len(claims))
        
        status_text.empty()
        progress_bar.empty()
        
        # ── SUMMARY ──────────────────────────────────────────────────────
        n_verified   = sum(1 for r in results if r["verdict"] == "Verified")
        n_inaccurate = sum(1 for r in results if r["verdict"] == "Inaccurate")
        n_false      = sum(1 for r in results if r["verdict"] == "False")
        n_unverified = sum(1 for r in results if r["verdict"] == "Unverified")
        total = len(results)
        accuracy_score = round((n_verified / total) * 100) if total else 0
        
        st.markdown("---")
        st.markdown("## 📊 Fact-Check Report")
        
        # Summary metrics
        st.markdown(f"""
        <div class="summary-box">
          <div style="display:flex; gap:2rem; flex-wrap:wrap; align-items:center;">
            <div>
              <div class="metric-num" style="color:#1A202C;">{total}</div>
              <div class="metric-lbl">Claims Checked</div>
            </div>
            <div>
              <div class="metric-num" style="color:#065F46;">{n_verified}</div>
              <div class="metric-lbl">✅ Verified</div>
            </div>
            <div>
              <div class="metric-num" style="color:#92400E;">{n_inaccurate}</div>
              <div class="metric-lbl">⚠️ Inaccurate</div>
            </div>
            <div>
              <div class="metric-num" style="color:#991B1B;">{n_false}</div>
              <div class="metric-lbl">❌ False</div>
            </div>
            <div style="margin-left:auto;">
              <div class="metric-num" style="color:{'#065F46' if accuracy_score >= 70 else '#92400E' if accuracy_score >= 40 else '#991B1B'};">{accuracy_score}%</div>
              <div class="metric-lbl">Accuracy Score</div>
            </div>
          </div>
        </div>
        """, unsafe_allow_html=True)
        
        # ── FILTER ───────────────────────────────────────────────────────
        filter_options = ["All", "✅ Verified", "⚠️ Inaccurate", "❌ False"]
        filter_map = {"All": None, "✅ Verified": "Verified", "⚠️ Inaccurate": "Inaccurate", "❌ False": "False"}
        selected_filter = st.selectbox("Filter results:", filter_options)
        
        filtered = results
        if filter_map[selected_filter]:
            filtered = [r for r in results if r["verdict"] == filter_map[selected_filter]]
        
        # ── INDIVIDUAL RESULTS ───────────────────────────────────────────
        for i, r in enumerate(filtered):
            with st.expander(
                f"{badge_html(r['verdict'])}  {'  ' + r['claim'][:90] + '...' if len(r['claim']) > 90 else '  ' + r['claim']}",
                expanded=(r["verdict"] in ["False", "Inaccurate"])
            ):
                st.markdown(f'<div class="claim-text">"{r["claim"]}"</div>', unsafe_allow_html=True)
                
                col_a, col_b = st.columns([1, 1])
                with col_a:
                    st.markdown(f'Category: **{r["category"].replace("_"," ").title()}** | Confidence: **{r["confidence"]}**')
                with col_b:
                    st.markdown(badge_html(r["verdict"]), unsafe_allow_html=True)
                
                st.markdown(f'<div class="explanation">{r["explanation"]}</div>', unsafe_allow_html=True)
                
                if r["correct_fact"]:
                    st.markdown(f'<div class="correct-fact">✅ <strong>Correct Information:</strong> {r["correct_fact"]}</div>', unsafe_allow_html=True)
                
                if r["sources"]:
                    st.markdown('<div class="source-link">📎 Sources: ' + 
                        " | ".join([f'<a href="{s["url"]}" target="_blank">{s.get("title","Link")[:40]}</a>' 
                                   for s in r["sources"][:2]]) + 
                        '</div>', unsafe_allow_html=True)
        
        # ── DOWNLOAD REPORT ──────────────────────────────────────────────
        report_lines = [
            "FACTGUARD FACT-CHECK REPORT",
            "="*50,
            f"Total Claims: {total}",
            f"Verified: {n_verified}  |  Inaccurate: {n_inaccurate}  |  False: {n_false}",
            f"Accuracy Score: {accuracy_score}%",
            "="*50 + "\n",
        ]
        for i, r in enumerate(results, 1):
            report_lines.append(f"{i}. [{r['verdict'].upper()}] {r['claim']}")
            report_lines.append(f"   → {r['explanation']}")
            if r["correct_fact"]:
                report_lines.append(f"   ✓ Correct: {r['correct_fact']}")
            report_lines.append("")
        
        st.download_button(
            "📥 Download Full Report (.txt)",
            "\n".join(report_lines),
            file_name="factguard_report.txt",
            mime="text/plain",
            use_container_width=True,
        )

# ── FOOTER ───────────────────────────────────────────────────────────────────
st.markdown("---")
st.markdown(
    "<div style='text-align:center; color:#9CA3AF; font-size:0.85rem;'>"
    "FactGuard • Built for CogCulture Assessment • Powered by Claude AI + Tavily Search"
    "</div>",
    unsafe_allow_html=True
)
