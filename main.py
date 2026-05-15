#!/usr/bin/env python3
"""
Longevity Evidence Grader
Multi-agent AI pipeline for evidence-based assessment of longevity interventions.
"""

import sys
import os
os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
os.environ.setdefault("LANGSMITH_TRACING", "false")

import argparse
from graph.workflow import run_pipeline
from agents.grading_agent import grade_confidence_label


def main():
    parser = argparse.ArgumentParser(
        description="Grade scientific evidence for a longevity intervention."
    )
    parser.add_argument(
        "intervention",
        nargs="?",
        default=None,
        help="Intervention name (e.g. 'rapamycin', 'NAD+ precursors')",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run demo with rapamycin, metformin, NMN",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Skip memory cache and re-run the full pipeline",
    )
    parser.add_argument(
        "--list-cache",
        action="store_true",
        help="Show all cached interventions",
    )
    parser.add_argument(
        "--clear-cache",
        metavar="INTERVENTION",
        nargs="?",
        const="__all__",
        help="Clear cache for one intervention (or all if no name given)",
    )
    args = parser.parse_args()

    use_cache = not args.no_cache

    if args.list_cache:
        _show_cache()
        return

    if args.clear_cache is not None:
        from memory.cache import clear
        if args.clear_cache == "__all__":
            clear()
        else:
            clear(args.clear_cache)
        return

    if args.demo:
        for name in ["rapamycin", "metformin", "NMN"]:
            print(f"\n{'='*60}\n  Processing: {name}\n{'='*60}")
            _run_and_print(name, use_cache)
    elif args.intervention:
        _run_and_print(args.intervention, use_cache)
    else:
        print("\n=== Longevity Evidence Grader ===")
        print("Multi-agent AI pipeline · Memory-enhanced\n")
        intervention = input("Enter intervention name: ").strip()
        if not intervention:
            print("No intervention provided. Exiting.")
            sys.exit(1)
        _run_and_print(intervention, use_cache)


def _run_and_print(intervention: str, use_cache: bool = True):
    result = run_pipeline(intervention, use_cache=use_cache)

    score = result.get("confidence_score", 0.0)
    label = grade_confidence_label(score)
    pdf = result.get("pdf_path", "")
    level_counts = result.get("level_counts", {})
    gaps = result.get("gaps", [])
    from_cache = result.get("from_cache", False)

    print(f"\n{'─'*60}")
    print(f"  RESULTS: {intervention.upper()}{' [from memory]' if from_cache else ''}")
    print(f"{'─'*60}")
    print(f"  Confidence Score : {score}/100  [{label}]")
    print(f"  Studies analysed : {sum(level_counts.values())}")
    for lvl, cnt in sorted(level_counts.items()):
        if cnt:
            print(f"    Level {lvl}: {cnt} studies")
    print(f"\n  Evidence Gaps:")
    for gap in gaps:
        print(f"    ⚠  {gap}")
    print(f"\n  PDF Report: {pdf}")
    print(f"{'─'*60}\n")


def _show_cache():
    from memory.cache import list_cached
    rows = list_cached()
    if not rows:
        print("Memory cache is empty.")
        return
    print(f"\n{'─'*60}")
    print(f"  MEMORY CACHE  ({len(rows)} entries)")
    print(f"{'─'*60}")
    for r in rows:
        print(f"  {r['intervention']:<30} score={r['confidence_score']:5.1f}  "
              f"studies={r['study_count']:3d}  cached={r['created_at'][:16]}")
    print(f"{'─'*60}\n")


if __name__ == "__main__":
    main()
