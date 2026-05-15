# Longevity Evidence Grader

An agentic AI pipeline that retrieves, classifies, and grades scientific evidence for longevity interventions — producing a structured PDF evidence report with a transparent confidence score.

Built with **LangGraph** + **LangChain** | FU Berlin Softwarepraktikum 2026

---

## Overview

Given an intervention name (e.g. *"rapamycin"*, *"NAD+ precursors"*, *"metformin"*), the pipeline:

1. **Retrieves** literature from PubMed and ClinicalTrials.gov
2. **Classifies** each study into one of 6 EBM evidence levels
3. **Grades** the evidence with a calibrated confidence score (0–100)
4. **Identifies** gaps in the evidence hierarchy
5. **Generates** a human-readable report (via LLM)
6. **Exports** a structured PDF with confidence score, evidence chart, gap analysis, and key studies

## Agent Architecture

```
START
  │
  ▼
[retrieve_node]  ── PubMed E-utilities API + ClinicalTrials.gov v2 API
  │
  ▼
[classify_node]  ── LLM (Gemini / Ollama) classifies each study → EBM Level 1–6
  │
  ▼
[grade_node]     ── Weighted scoring formula + gap identification (pure Python)
  │
  ▼
[report_node]    ── LLM generates structured scientific report text
  │
  ▼
[pdf_node]       ── ReportLab creates formatted PDF with charts and tables
  │
  ▼
END
```

### Evidence Hierarchy (EBM Levels)

| Level | Study Type | Weight |
|-------|-----------|--------|
| 1 | Systematic reviews & meta-analyses | Highest |
| 2 | Randomised controlled trials (RCTs) | High |
| 3 | Observational / epidemiological studies | Moderate |
| 4 | Animal model studies (in vivo) | Lower |
| 5 | Cell culture / in vitro studies | Low |
| 6 | In silico / computational predictions | Lowest |

### Confidence Score Formula

The score (0–100) uses a diminishing-returns model per level:

```
score = Σ MAX_CONTRIBUTION[level] × (1 − e^(−count/SATURATION[level]))
```

Maximum contributions: L1=40pt, L2=30pt, L3=15pt, L4=8pt, L5=5pt, L6=2pt

---

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/longevity-evidence-grader.git
cd longevity-evidence-grader
```

### 2. Create virtual environment

```bash
python -m venv venv
source venv/bin/activate       # macOS/Linux
# or: venv\Scripts\activate    # Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure API keys

```bash
cp .env.example .env
```

Edit `.env` and add your **Google Gemini API key** (free at https://aistudio.google.com/):

```
GEMINI_API_KEY=your_key_here
```

**Alternatively**, use a local Ollama model (no API key needed):

```
USE_OLLAMA=true
OLLAMA_MODEL=llama3.2
```

> Note: Install Ollama from https://ollama.com and pull a model: `ollama pull llama3.2`

---

## Usage

### Interactive mode

```bash
python main.py
```

### Command-line mode

```bash
python main.py rapamycin
python main.py "NAD+ precursors"
python main.py "metformin aging"
```

### Demo mode (runs rapamycin, metformin, NMN)

```bash
python main.py --demo
```

### Memory / Cache flags

Results are cached after the first run so repeated queries are instant. Use these flags to control the cache:

```bash
# Skip the cache and re-run the full pipeline from scratch
python main.py rapamycin --no-cache

# List all cached interventions with their scores and timestamps
python main.py --list-cache

# Delete the cache entry for one specific intervention
python main.py --clear-cache rapamycin

# Delete the entire cache
python main.py --clear-cache
```

The PDF report is saved to the `output/` directory.

---

## Project Structure

```
longevity-evidence-grader/
├── main.py                    # Entry point
├── config.py                  # Configuration (reads .env)
├── requirements.txt
├── .env.example
│
├── graph/
│   ├── state.py               # LangGraph shared state (TypedDict)
│   └── workflow.py            # LangGraph graph definition & node functions
│
├── agents/
│   ├── classification_agent.py  # LLM-based EBM level classification
│   ├── grading_agent.py         # Confidence score calculation & gap analysis
│   └── report_agent.py          # LLM report generation
│
├── tools/
│   ├── pubmed_tool.py           # PubMed E-utilities API wrapper
│   └── clinicaltrials_tool.py   # ClinicalTrials.gov v2 API wrapper
│
└── report/
    └── pdf_generator.py         # ReportLab PDF generation
```

---

## Data Sources

- **PubMed** – NCBI E-utilities API (free, no key required; optional key for higher rate limits)
- **ClinicalTrials.gov** – v2 REST API (free, no key required)

---

## Example Interventions

| Intervention | Expected Evidence Profile |
|---|---|
| Rapamycin | Strong animal data (ITP), emerging human trials |
| Metformin | Epidemiological + ongoing RCT (TAME) |
| NMN / NAD+ precursors | Animal data + mixed human results |
| Senolytics (dasatinib + quercetin) | Strong preclinical, early human |
| Hyperbaric oxygen therapy | Small trials, media hype |
| Epigenetic reprogramming | Mostly in vitro / animal |

---

## Dependencies

- `langgraph` – multi-agent stateful workflow
- `langchain` + `langchain-google-genai` – LLM integration
- `langchain-ollama` – local model support
- `requests` – API calls to PubMed and ClinicalTrials.gov
- `reportlab` – PDF generation
- `python-dotenv` – environment configuration
