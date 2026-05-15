import os
os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
os.environ.setdefault("LANGSMITH_TRACING", "false")

import config


def _build_classify_llm():
    """MedGemma for medical study classification (as required by project spec)."""
    from langchain_ollama import ChatOllama
    model = config.OLLAMA_MODEL if config.USE_OLLAMA else "medgemma:latest"
    print(f"[LLM] Classification model: {model}", flush=True)
    return ChatOllama(model=model, base_url=config.OLLAMA_BASE_URL, temperature=0)


def _build_report_llm():
    """General model for orchestration and report writing."""
    if config.USE_OLLAMA or not config.GEMINI_API_KEY:
        from langchain_ollama import ChatOllama
        model = config.OLLAMA_REPORT_MODEL
        print(f"[LLM] Report model: {model}", flush=True)
        return ChatOllama(model=model, base_url=config.OLLAMA_BASE_URL, temperature=0)
    else:
        from langchain_google_genai import ChatGoogleGenerativeAI
        print(f"[LLM] Report model: Gemini {config.GEMINI_MODEL}", flush=True)
        return ChatGoogleGenerativeAI(
            model=config.GEMINI_MODEL,
            google_api_key=config.GEMINI_API_KEY,
            temperature=0,
            timeout=60,
            max_retries=1,
        )


# ── Nodes ─────────────────────────────────────────────────────────────────────

def retrieve_node(state):
    from tools.pubmed_tool import search_pubmed
    from tools.clinicaltrials_tool import search_clinical_trials
    from tools.web_search_tool import search_web
    from tools.social_media_tool import search_reddit

    intervention = state["intervention"]
    print(f"\n[1/6] Retrieving literature for: '{intervention}' ...", flush=True)

    pubmed = search_pubmed(intervention, config.PUBMED_MAX_RESULTS, config.NCBI_API_KEY)
    trials = search_clinical_trials(intervention, config.CLINICALTRIALS_MAX_RESULTS)
    web = search_web(intervention, config.WEB_SEARCH_MAX_RESULTS)
    social = search_reddit(intervention, config.SOCIAL_MEDIA_MAX_PER_SUB)

    print(
        f"      → PubMed: {len(pubmed)} | ClinicalTrials.gov: {len(trials)} "
        f"| Web: {len(web)} | Reddit: {len(social)}",
        flush=True,
    )

    return {
        **state,
        "pubmed_results": pubmed,
        "clinical_trials": trials,
        "web_results": web,
        "social_media_results": social,
        "messages": [
            f"Retrieved {len(pubmed)} PubMed + {len(trials)} ClinicalTrials "
            f"+ {len(web)} Web + {len(social)} Reddit posts."
        ],
    }


def social_media_node(state):
    from agents.social_media_agent import analyse_social_media

    summary = analyse_social_media(state.get("social_media_results", []))
    print(f"\n[2/6] Analysing community signal ...", flush=True)
    print(
        f"      → Hype score: {summary['hype_score']}/100 [{summary['hype_label']}] "
        f"({summary['post_count']} posts, {summary['total_upvotes']} upvotes)",
        flush=True,
    )
    return {**state, "social_media_summary": summary,
            "messages": [f"Social media: hype {summary['hype_score']}/100."]}


def classify_node(state):
    from agents.classification_agent import classify_studies_batch

    # Reddit posts are community discussion, not scientific studies — analysed separately
    all_studies = (
        state["pubmed_results"]
        + state["clinical_trials"]
        + state.get("web_results", [])
    )
    print(f"\n[3/6] Classifying {len(all_studies)} studies with MedGemma ...", flush=True)

    llm = _build_classify_llm()
    classified = classify_studies_batch(all_studies, llm)

    counts = {i: sum(1 for s in classified if s.get("level") == i) for i in range(1, 7)}
    summary = " | ".join(f"L{lvl}:{cnt}" for lvl, cnt in counts.items() if cnt)
    print(f"      → {summary}", flush=True)

    return {**state, "classified_studies": classified, "messages": [f"Classified {len(classified)} studies."]}


def grade_node(state):
    from agents.grading_agent import calculate_confidence, identify_gaps

    print("\n[4/6] Calculating confidence score ...", flush=True)
    score, level_counts = calculate_confidence(state["classified_studies"])
    gaps = identify_gaps(level_counts)

    print(f"      → Score: {score}/100", flush=True)
    for gap in gaps:
        print(f"      ⚠ {gap}", flush=True)

    return {**state, "confidence_score": score, "level_counts": level_counts, "gaps": gaps,
            "messages": [f"Score: {score}/100."]}


def report_node(state):
    from agents.report_agent import generate_report

    print("\n[5/6] Generating evidence report ...", flush=True)
    llm = _build_report_llm()
    content = generate_report(state, llm)
    print(f"      → {len(content.split())} words generated", flush=True)

    return {**state, "report_content": content, "messages": ["Report generated."]}


def pdf_node(state):
    from report.pdf_generator import generate_pdf

    print("\n[6/6] Creating PDF report ...", flush=True)
    pdf_path = generate_pdf(state, config.OUTPUT_DIR)
    print(f"      → PDF saved: {pdf_path}", flush=True)

    return {**state, "pdf_path": pdf_path, "messages": [f"PDF: {pdf_path}"]}


# ── Graph (LangGraph imported lazily — only when pipeline actually runs) ───────

def build_graph():
    from langgraph.graph import StateGraph, START, END
    from graph.state import EvidenceState

    graph = StateGraph(EvidenceState)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("social_media", social_media_node)
    graph.add_node("classify", classify_node)
    graph.add_node("grade", grade_node)
    graph.add_node("report", report_node)
    graph.add_node("pdf", pdf_node)

    graph.add_edge(START, "retrieve")
    graph.add_edge("retrieve", "social_media")
    graph.add_edge("social_media", "classify")
    graph.add_edge("classify", "grade")
    graph.add_edge("grade", "report")
    graph.add_edge("report", "pdf")
    graph.add_edge("pdf", END)

    return graph.compile()


def run_pipeline(intervention: str, use_cache: bool = True):
    from memory.cache import load as cache_load, save as cache_save

    if use_cache:
        cached = cache_load(intervention)
        if cached:
            cached["level_counts"] = {int(k): v for k, v in cached["level_counts"].items()}
            cached.update({
                "pubmed_results": [], "clinical_trials": [],
                "web_results": [], "social_media_results": [],
                "classified_studies": [], "messages": ["Loaded from memory cache."], "error": None,
                "social_media_summary": cached.get("social_media_summary", {}),
            })
            return cached

    # Cache miss – run the full LangGraph pipeline
    app = build_graph()
    initial_state = {
        "intervention": intervention,
        "pubmed_results": [], "clinical_trials": [],
        "web_results": [], "social_media_results": [],
        "classified_studies": [], "level_counts": {},
        "confidence_score": 0.0, "gaps": [],
        "social_media_summary": {},
        "report_content": "", "pdf_path": "",
        "messages": [], "error": None,
    }
    result = app.invoke(initial_state)

    if use_cache:
        cache_save(intervention, result)

    return result
