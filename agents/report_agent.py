from typing import Dict, List
from langchain_core.messages import HumanMessage

from agents.grading_agent import LEVEL_NAMES, MAX_CONTRIBUTION, grade_confidence_label, calculate_partial_scores

REPORT_PROMPT = """You are a scientific writer specialising in evidence-based medicine and longevity research.
Write a comprehensive, structured evidence report for the longevity intervention: "{intervention}".

Evidence data:
- Total studies retrieved: {total}
- Level 1 (Systematic reviews / Meta-analyses): {l1} studies
- Level 2 (Randomised Controlled Trials): {l2} studies
- Level 3 (Observational / Epidemiological): {l3} studies
- Level 4 (Animal model / In Vivo): {l4} studies
- Level 5 (Cell culture / In Vitro): {l5} studies
- Level 6 (In silico / Computational): {l6} studies

Confidence Score: {score}/100 ({label})

Score breakdown (these are the EXACT values — use them verbatim in CONFIDENCE ASSESSMENT):
{partial_scores_text}
Total (after human-evidence multiplier): {score}/100

Top studies (by evidence level):
{key_studies}

Evidence Gaps Identified:
{gaps}

Community & Social Media Signal:
- Hype Score: {hype_score}/100 [{hype_label}]
- Reddit posts analysed: {post_count} (total upvotes: {total_upvotes})
- Active subreddits: {subreddits}

Write a structured report with these exact sections (use these exact headings):
## EXECUTIVE SUMMARY
## INTERVENTION OVERVIEW
## EVIDENCE ANALYSIS BY LEVEL
## CLINICAL GAP ANALYSIS
## CONFIDENCE ASSESSMENT
## COMMUNITY INTEREST & HYPE ANALYSIS
## CRITICAL LIMITATIONS
## CONCLUSION

Guidelines:
- Use scientific language, precise and evidence-based
- Reference the EBM hierarchy explicitly when discussing evidence levels
- Be critical – do not overstate the evidence
- For each evidence level present, briefly characterise the quality of those studies
- CONFIDENCE ASSESSMENT must use the exact partial scores listed above — do not invent or round differently
- The EXECUTIVE SUMMARY must be consistent with the Evidence Gaps listed above — do not contradict them
- Length: ~600-800 words total"""


def generate_report(state: Dict, llm) -> str:
    classified = state.get("classified_studies", [])
    level_counts = state.get("level_counts", {i: 0 for i in range(1, 7)})
    score = state.get("confidence_score", 0.0)
    label = grade_confidence_label(score)
    gaps = state.get("gaps", [])

    key_studies_text = _format_key_studies(classified)
    gaps_text = "\n".join(f"• {g}" for g in gaps)

    partial = calculate_partial_scores(level_counts)
    partial_scores_text = "\n".join(
        f"  L{lvl} ({LEVEL_NAMES[lvl].split('(')[0].strip()}): "
        f"{partial[lvl]:.1f} / {MAX_CONTRIBUTION[lvl]:.0f} pts"
        for lvl in range(1, 7)
        if level_counts.get(lvl, 0) > 0
    )

    sm = state.get("social_media_summary") or {}
    subreddits_text = ", ".join(
        f"r/{sub} ({n})" for sub, n in sm.get("subreddit_counts", {}).items()
    ) or "none"

    prompt = REPORT_PROMPT.format(
        intervention=state["intervention"],
        total=len(classified),
        l1=level_counts.get(1, 0),
        l2=level_counts.get(2, 0),
        l3=level_counts.get(3, 0),
        l4=level_counts.get(4, 0),
        l5=level_counts.get(5, 0),
        l6=level_counts.get(6, 0),
        score=score,
        label=label,
        partial_scores_text=partial_scores_text,
        key_studies=key_studies_text,
        gaps=gaps_text,
        hype_score=sm.get("hype_score", 0.0),
        hype_label=sm.get("hype_label", "NONE"),
        post_count=sm.get("post_count", 0),
        total_upvotes=sm.get("total_upvotes", 0),
        subreddits=subreddits_text,
    )

    try:
        response = llm.invoke([HumanMessage(content=prompt)])
        return response.content if hasattr(response, "content") else str(response)
    except Exception as exc:
        return _fallback_report(state, exc)


def _format_key_studies(studies: List[Dict]) -> str:
    sorted_studies = sorted(studies, key=lambda x: (x.get("level") or 6, -(int(x.get("year") or 0))))
    lines = []
    for s in sorted_studies[:12]:
        lvl = s.get("level", "?")
        title = (s.get("title") or "Untitled")[:90]
        year = s.get("year", "n/a")
        src = (s.get("source") or "").upper()
        reasoning = s.get("level_reasoning", "")
        lines.append(f"[L{lvl}] {title} ({year}) [{src}] – {reasoning}")
    return "\n".join(lines) if lines else "No studies retrieved."


def _fallback_report(state: Dict, error: Exception) -> str:
    level_counts = state.get("level_counts", {})
    score = state.get("confidence_score", 0.0)
    label = grade_confidence_label(score)
    intervention = state.get("intervention", "Unknown")

    lines = [
        f"## EXECUTIVE SUMMARY",
        f"Evidence report for {intervention}. Confidence score: {score}/100 ({label}).",
        f"",
        f"## EVIDENCE ANALYSIS BY LEVEL",
    ]
    for lvl in range(1, 7):
        count = level_counts.get(lvl, 0)
        if count:
            lines.append(f"- {LEVEL_NAMES[lvl]}: {count} studies")

    lines += [
        f"",
        f"## CLINICAL GAP ANALYSIS",
    ]
    for gap in state.get("gaps", []):
        lines.append(f"• {gap}")

    lines.append(f"\n[Note: LLM report generation failed ({error}). Showing structured summary.]")
    return "\n".join(lines)
