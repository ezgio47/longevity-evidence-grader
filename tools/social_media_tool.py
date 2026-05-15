import time
import requests
from typing import List, Dict

SUBREDDITS = ["longevity", "Nootropics", "antiaging", "longevity_protocol"]
REDDIT_SEARCH = "https://www.reddit.com/r/{sub}/search.json"
HEADERS = {"User-Agent": "longevity-evidence-grader/1.0 (academic research)"}


def search_reddit(query: str, max_per_sub: int = 5) -> List[Dict]:
    results = []
    for sub in SUBREDDITS:
        results.extend(_search_subreddit(sub, query, max_per_sub))
        time.sleep(0.5)
    return results


def _search_subreddit(sub: str, query: str, limit: int) -> List[Dict]:
    params = {
        "q": query,
        "restrict_sr": 1,
        "sort": "relevance",
        "limit": limit,
        "t": "all",
    }
    try:
        resp = requests.get(
            REDDIT_SEARCH.format(sub=sub),
            params=params,
            headers=HEADERS,
            timeout=20,
        )
        resp.raise_for_status()
        children = resp.json().get("data", {}).get("children", [])
        return [r for r in (_parse_post(c["data"], sub) for c in children) if r]
    except Exception as exc:
        print(f"[Reddit] r/{sub} error: {exc}")
        return []


def _parse_post(post: Dict, sub: str) -> Dict:
    try:
        title = (post.get("title") or "").strip()
        body = (post.get("selftext") or "").strip()
        permalink = post.get("permalink", "")
        url = f"https://www.reddit.com{permalink}" if permalink else ""
        score = post.get("score", 0)

        import datetime
        created = post.get("created_utc")
        year = str(datetime.datetime.fromtimestamp(created, tz=datetime.timezone.utc).year) if created else ""

        text = f"{title}. {body}".strip(". ")
        if not title:
            return {}

        abstract = f"[r/{sub} | upvotes: {score}] {text}"[:800]

        return {
            "pmid": post.get("id", url),
            "title": title,
            "abstract": abstract,
            "pub_types": ["Social Media Post"],
            "year": year,
            "journal": f"Reddit r/{sub}",
            "subreddit": sub,
            "source": "reddit",
            "url": url,
            "upvotes": score,
            "level": 6,
            "level_reasoning": "Anecdotal/community evidence (Reddit)",
        }
    except Exception:
        return {}
