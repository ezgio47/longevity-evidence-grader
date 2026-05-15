import json
import re
from typing import Dict, List

from langchain_core.messages import HumanMessage

BATCH_PROMPT = """You are a medical evidence expert. Classify each study into one EBM evidence level.

Levels:
1 = Systematic reviews & meta-analyses
2 = Randomised controlled trials (RCTs), Phase 2/3 clinical trials
3 = Observational/epidemiological studies (cohort, case-control, cross-sectional)
4 = Animal/model organism studies (in vivo: mouse, rat, primate, yeast, C. elegans, Drosophila, zebrafish) — includes chronological or replicative lifespan experiments in any model organism
5 = Cell culture / in vitro studies
6 = In silico / computational predictions (molecular docking, network pharmacology, virtual screening)

Studies to classify:
{studies_block}

Respond with a JSON array only – one object per study in the same order:
[{{"id": 0, "level": <1-6>, "reasoning": "<one sentence>"}}, ...]"""


def classify_studies_batch(studies: List[Dict], llm) -> List[Dict]:
    if not studies:
        return studies

    # Always apply heuristics first (fast, free, no rate limits)
    for s in studies:
        s["level"] = _heuristic_classify(s)
        # Preserve pre-set reasoning from source-specific tools (e.g. Reddit)
        if not s.get("level_reasoning"):
            s["level_reasoning"] = "Heuristic classification"

    # Then refine ambiguous ones (level 3 default) in small chunks to avoid LLM timeout
    ambiguous_idx = [i for i, s in enumerate(studies) if s["level"] == 3]
    if ambiguous_idx and llm is not None:
        _refine_in_chunks(ambiguous_idx, studies, llm, chunk_size=8)

    return studies


CHUNK_TIMEOUT_S = 60  # seconds per chunk


def _refine_in_chunks(
    ambiguous_idx: List[int], all_studies: List[Dict], llm, chunk_size: int = 8
) -> None:
    for chunk_start in range(0, len(ambiguous_idx), chunk_size):
        chunk_global_idx = ambiguous_idx[chunk_start: chunk_start + chunk_size]
        chunk_studies = [all_studies[i] for i in chunk_global_idx]
        chunk_num = chunk_start // chunk_size + 1
        total_chunks = (len(ambiguous_idx) + chunk_size - 1) // chunk_size
        print(f"      [LLM] chunk {chunk_num}/{total_chunks} ({len(chunk_studies)} studies) ...", flush=True)
        _refine_with_llm(chunk_studies, chunk_global_idx, all_studies, llm)


def _refine_with_llm(ambiguous: List[Dict], indices: List[int], all_studies: List[Dict], llm) -> None:
    lines = []
    for local_i, s in enumerate(ambiguous):
        title = (s.get("title") or "")[:100]
        pub_types = ", ".join(s.get("pub_types") or []) or "unknown"
        abstract = (s.get("abstract") or "")[:200]
        lines.append(f'Study {local_i}: Title="{title}" | PubTypes={pub_types} | Abstract="{abstract}"')

    studies_block = "\n".join(lines)
    prompt = BATCH_PROMPT.format(studies_block=studies_block)

    try:
        response = llm.invoke([HumanMessage(content=prompt)])
        raw = response.content if hasattr(response, "content") else str(response)

        json_match = re.search(r'\[.*\]', raw, re.DOTALL)
        if not json_match:
            return

        results = json.loads(json_match.group())
        for item in results:
            local_i = item.get("id")
            if local_i is None or local_i >= len(indices):
                continue
            global_i = indices[local_i]
            lvl = int(item.get("level", 3))
            if 1 <= lvl <= 6:
                all_studies[global_i]["level"] = lvl
                all_studies[global_i]["level_reasoning"] = item.get("reasoning", "LLM classification")
    except Exception as exc:
        print(f"[classify] chunk failed, keeping heuristics: {exc}")


def _heuristic_classify(study: Dict) -> int:
    # Social media posts are pre-classified as level 6 (lowest – anecdotal)
    if study.get("source") == "reddit":
        return 6

    text = " ".join([
        study.get("title", "") or "",
        study.get("abstract", "") or "",
        " ".join(study.get("pub_types", []) or []),
    ]).lower()

    if any(k in text for k in ["systematic review", "meta-analysis", "cochrane"]):
        return 1
    if any(k in text for k in ["randomized controlled", "randomised controlled",
                                 "phase 2", "phase 3", "phase ii", "phase iii"]):
        return 2
    if any(k in text for k in ["cohort", "epidemiolog", "observational",
                                 "case-control", "cross-sectional"]):
        return 3
    if any(k in text for k in [
        "mouse", "mice", "rat ", "in vivo", "murine", "animal model",
        "yeast", "saccharomyces", "s. cerevisiae", "caenorhabditis", "c. elegans",
        "drosophila", "fruit fly", "nematode", "zebrafish", "primate",
    ]):
        return 4
    if any(k in text for k in ["in vitro", "cell culture", "cell line", "senescent cells"]):
        return 5
    if any(k in text for k in [
        "in silico", "molecular docking", "network pharmacology",
        "computational model", "virtual screening", "computer simulation",
    ]):
        return 6

    pub_types_lower = [pt.lower() for pt in (study.get("pub_types") or [])]
    if "systematic review" in pub_types_lower or "meta-analysis" in pub_types_lower:
        return 1
    if "randomized controlled trial" in pub_types_lower:
        return 2
    if study.get("source") == "clinicaltrials":
        return 2

    # Web results without clear study type: treat as lowest scientific evidence
    if study.get("source") == "web":
        return 6

    return 3
