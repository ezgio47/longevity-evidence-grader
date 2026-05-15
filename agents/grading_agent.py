import math
from typing import Dict, List, Tuple

LEVEL_NAMES = {
    1: "Systematic Reviews & Meta-analyses",
    2: "Randomised Controlled Trials (RCTs)",
    3: "Observational / Epidemiological Studies",
    4: "Animal Model Studies (In Vivo)",
    5: "Cell Culture / In Vitro Studies",
    6: "In Silico / Computational Predictions",
}

# Maximum points each level can contribute (sums to 100)
MAX_CONTRIBUTION = {1: 40.0, 2: 30.0, 3: 15.0, 4: 8.0, 5: 5.0, 6: 2.0}

# Reference count for saturation: k studies ≈ full contribution from that level
SATURATION = {1: 3, 2: 5, 3: 10, 4: 15, 5: 20, 6: 20}


def calculate_partial_scores(level_counts: Dict[int, int]) -> Dict[int, float]:
    """Return per-level score contributions before any multipliers."""
    scores = {}
    for lvl in range(1, 7):
        n = level_counts.get(lvl, 0)
        if n > 0:
            k = SATURATION[lvl]
            scores[lvl] = round(MAX_CONTRIBUTION[lvl] * (1 - math.exp(-n / k)), 1)
        else:
            scores[lvl] = 0.0
    return scores


def calculate_confidence(classified_studies: List[Dict]) -> Tuple[float, Dict[int, int]]:
    level_counts = {i: 0 for i in range(1, 7)}
    for s in classified_studies:
        lvl = s.get("level")
        if lvl and 1 <= lvl <= 6:
            level_counts[lvl] += 1

    partial = calculate_partial_scores(level_counts)
    score = sum(partial.values())

    # Human evidence multiplier: systematic reviews of weak primary data don't
    # constitute strong evidence. Penalise when RCT support is thin.
    l2 = level_counts[2]
    if l2 == 0:
        score *= 0.55
    elif l2 < 3:
        score *= 0.75

    return round(min(score, 100.0), 1), level_counts


def identify_gaps(level_counts: Dict[int, int]) -> List[str]:
    gaps = []
    human_studies = level_counts[1] + level_counts[2] + level_counts[3]
    preclinical = level_counts[4] + level_counts[5] + level_counts[6]

    if sum(level_counts.values()) == 0:
        return ["No studies found for this intervention."]

    if level_counts[1] == 0:
        gaps.append(
            "No systematic reviews or meta-analyses available – the highest tier of evidence is absent."
        )
    if level_counts[2] == 0:
        gaps.append(
            "No randomised controlled trials found – direct causal evidence in humans is missing."
        )
    if human_studies == 0 and preclinical > 0:
        gaps.append(
            "All evidence is preclinical (animal/cell/computational) – human efficacy has not been demonstrated."
        )
    if level_counts[4] > 5 and level_counts[2] == 0:
        gaps.append(
            f"Substantial animal data ({level_counts[4]} studies) has not yet been translated to human clinical trials."
        )
    if level_counts[5] > 10 and level_counts[4] == 0:
        gaps.append(
            "Evidence is predominantly in vitro – in vivo (animal) validation is lacking."
        )
    if level_counts[2] > 0 and level_counts[1] == 0:
        gaps.append(
            "RCTs exist but no meta-analysis has synthesised them yet – pooled effect size is unknown."
        )
    # Warn when many reviews rest on few RCTs — reviews may be synthesising weak primary data
    if level_counts[1] > 5 and level_counts[2] < 5:
        gaps.append(
            f"{level_counts[1]} systematic reviews present but supported by only {level_counts[2]} RCT(s) "
            "— reviews may be synthesising limited primary human trial data; independent RCT replication is warranted."
        )
    # Only call the evidence base "strong" when clinical validation is genuinely robust
    if level_counts[1] >= 3 and level_counts[2] >= 5:
        gaps.append(
            "Strong evidence base – consider long-term safety data and dose-response characterisation as remaining gaps."
        )

    return gaps if gaps else ["No critical evidence gaps identified."]


def grade_confidence_label(score: float) -> str:
    if score >= 75:
        return "HIGH"
    if score >= 45:
        return "MODERATE"
    if score >= 20:
        return "LOW"
    return "VERY LOW"
