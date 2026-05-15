import time
from typing import List, Dict


def search_web(query: str, max_results: int = 10) -> List[Dict]:
    try:
        from ddgs import DDGS
    except ImportError:
        try:
            from duckduckgo_search import DDGS
        except ImportError:
            print("[WebSearch] ddgs package not installed, skipping.")
            return []

    search_query = f"{query} longevity aging lifespan"
    results = []

    try:
        with DDGS() as ddgs:
            for r in ddgs.text(search_query, max_results=max_results):
                parsed = _parse_result(r)
                if parsed:
                    results.append(parsed)
                time.sleep(0.1)
    except Exception as exc:
        print(f"[WebSearch] Search error: {exc}")

    return results


def _parse_result(r: Dict) -> Dict:
    try:
        title = (r.get("title") or "").strip()
        body = (r.get("body") or "").strip()
        url = r.get("href") or r.get("url") or ""

        if not title:
            return {}

        # Extract year from snippet if present (e.g. "2023" anywhere in body)
        import re
        year_match = re.search(r'\b(20\d{2}|19\d{2})\b', body)
        year = year_match.group(1) if year_match else ""

        # Guess source domain as journal-equivalent
        domain = ""
        if url:
            import urllib.parse
            domain = urllib.parse.urlparse(url).netloc.replace("www.", "")

        return {
            "pmid": url,
            "title": title,
            "abstract": body,
            "pub_types": ["Web Article"],
            "year": year,
            "journal": domain,
            "source": "web",
            "url": url,
            "level": None,
            "level_reasoning": "",
        }
    except Exception:
        return {}
