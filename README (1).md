# FactGuard — AI Fact-Checking Web App

> Built for CogCulture Product Management Trainee Assessment — Part 2

---

## 🔍 What It Does

FactGuard is a deployed web app that acts as a **"Truth Layer"** for any PDF document:

1. **Extract** — Uses Claude AI to identify specific verifiable claims (stats, dates, financial figures, technical facts)
2. **Verify** — Searches the live web via Tavily API to find current evidence
3. **Report** — Flags each claim as:
   - ✅ **Verified** — matches current data
   - ⚠️ **Inaccurate** — outdated or partially wrong (provides correct fact)
   - ❌ **False** — contradicts evidence (provides correct fact)
   - ❓ **Unverified** — insufficient evidence found

---

## 🚀 Live Demo

**Deployed App:** `https://YOUR-APP.streamlit.app`

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Streamlit (Python) |
| Claim Extraction | Anthropic Claude (claude-sonnet-4-6) |
| Live Web Search | Tavily Search API |
| PDF Parsing | pdfplumber |
| Deployment | Streamlit Cloud |

---

## ⚙️ Setup & Local Run

### 1. Clone the repo
```bash
git clone https://github.com/YOUR_USERNAME/factguard-app
cd factguard-app
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Set environment variables
Create a `.env` file or set in your shell:
```bash
export ANTHROPIC_API_KEY="your_anthropic_key_here"
export TAVILY_API_KEY="your_tavily_key_here"
```

### 4. Run locally
```bash
streamlit run app.py
```

---

## ☁️ Deploy to Streamlit Cloud

1. Push this repo to GitHub
2. Go to [share.streamlit.io](https://share.streamlit.io)
3. Click **New app** → select your repo → `app.py`
4. Under **Advanced settings → Secrets**, add:
```toml
ANTHROPIC_API_KEY = "your_key_here"
TAVILY_API_KEY = "your_key_here"
```
5. Click **Deploy**

---

## 🔑 API Keys Needed

| API | Purpose | Get Free Key |
|-----|---------|--------------|
| Anthropic Claude | Claim extraction + verification | [console.anthropic.com](https://console.anthropic.com) |
| Tavily | Live web search | [tavily.com](https://tavily.com) — 1000 free searches/month |

---

## 🧪 How It Works (Architecture)

```
PDF Upload
    │
    ▼
pdfplumber → Extract raw text
    │
    ▼
Claude AI → Parse 8-15 verifiable claims (JSON)
    │
    ▼ (for each claim)
Tavily API → Web search (live evidence)
    │
    ▼
Claude AI → Verdict: Verified / Inaccurate / False
    │
    ▼
Streamlit Dashboard → Display results + correct facts
```

---

## 📋 Evaluation — "Trap Document" Test

Upload a PDF with intentional lies. FactGuard will:
- ✅ Flag fake statistics (wrong percentages, market sizes)
- ✅ Flag outdated data (old prices, superseded records)
- ✅ Flag factual errors (wrong dates, wrong founders, wrong figures)
- ✅ Provide the **correct real fact** for each flagged claim

---

## 📁 File Structure

```
factguard-app/
├── app.py              # Main Streamlit application
├── requirements.txt    # Python dependencies
└── README.md           # This file
```

---

## 👤 Author

Built by Satyam Pandey for CogCulture Assessment 2025.
