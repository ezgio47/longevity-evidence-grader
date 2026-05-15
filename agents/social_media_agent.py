import math
from typing import Dict, List


def analyse_social_media(social_results: List[Dict]) -> Dict:
    if not social_results:
        return {
            "hype_score": 0.0,
            "hype_label": "NONE",
            "post_count": 0,
            "total_upvotes": 0,
            "subreddit_counts": {},
            "top_posts": [],
        }

    post_count = len(social_results)
    total_upvotes = sum(r.get("upvotes", 0) for r in social_results)

    # Log-dampened score: captures engagement volume without outlier dominance
    hype_score = round(
        min(100.0, math.log1p(total_upvotes) * math.log1p(post_count) * 3), 1
    )

    sub_counts: Dict[str, int] = {}
    for r in social_results:
        sub = r.get("subreddit", r.get("journal", "unknown").replace("Reddit r/", ""))
        sub_counts[sub] = sub_counts.get(sub, 0) + 1

    top = sorted(social_results, key=lambda x: x.get("upvotes", 0), reverse=True)[:5]

    return {
        "hype_score": hype_score,
        "hype_label": _hype_label(hype_score),
        "post_count": post_count,
        "total_upvotes": total_upvotes,
        "subreddit_counts": sub_counts,
        "top_posts": [
            {
                "title": p.get("title", ""),
                "subreddit": p.get("subreddit", ""),
                "upvotes": p.get("upvotes", 0),
                "year": p.get("year", ""),
                "url": p.get("url", ""),
            }
            for p in top
        ],
    }


def _hype_label(score: float) -> str:
    if score >= 75:
        return "HIGH"
    if score >= 50:
        return "MODERATE"
    if score >= 25:
        return "LOW"
    return "NONE"
