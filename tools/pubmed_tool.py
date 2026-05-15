import requests
import xml.etree.ElementTree as ET
import time
from typing import List, Dict

ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"


def search_pubmed(query: str, max_results: int = 30, api_key: str = "") -> List[Dict]:
    # Primary search: broad longevity context
    results = _run_search(
        f'("{query}"[Title/Abstract]) AND '
        f'("aging"[MeSH Terms] OR "longevity"[MeSH Terms] OR '
        f'"lifespan"[Title/Abstract] OR "anti-aging"[Title/Abstract] OR '
        f'"life extension"[Title/Abstract] OR "healthspan"[Title/Abstract])',
        max_results=max_results,
        api_key=api_key,
    )
    seen_pmids = {s["pmid"] for s in results}

    # Supplementary: always fetch systematic reviews even if they miss the relevance top-N
    sr_results = _run_search(
        f'("{query}"[Title/Abstract]) AND "Systematic Review"[pt]',
        max_results=10,
        api_key=api_key,
    )
    for s in sr_results:
        if s["pmid"] not in seen_pmids:
            results.append(s)
            seen_pmids.add(s["pmid"])

    return results[:max_results]


def _run_search(search_term: str, max_results: int, api_key: str) -> List[Dict]:
    params: Dict = {
        "db": "pubmed",
        "term": search_term,
        "retmax": max_results,
        "retmode": "json",
        "sort": "relevance",
    }
    if api_key:
        params["api_key"] = api_key

    try:
        resp = requests.get(ESEARCH_URL, params=params, timeout=30)
        resp.raise_for_status()
        pmids = resp.json().get("esearchresult", {}).get("idlist", [])
        if not pmids:
            return []

        time.sleep(0.35)
        return _fetch_details(pmids, api_key)
    except Exception as exc:
        print(f"[PubMed] Search error: {exc}")
        return []


def _fetch_details(pmids: List[str], api_key: str = "") -> List[Dict]:
    params: Dict = {
        "db": "pubmed",
        "id": ",".join(pmids),
        "rettype": "abstract",
        "retmode": "xml",
    }
    if api_key:
        params["api_key"] = api_key

    try:
        resp = requests.get(EFETCH_URL, params=params, timeout=60)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        return [r for r in (_parse_article(a) for a in root.findall(".//PubmedArticle")) if r]
    except Exception as exc:
        print(f"[PubMed] Fetch error: {exc}")
        return []


def _parse_article(elem) -> Dict:
    try:
        medline = elem.find("MedlineCitation")
        if medline is None:
            return {}
        article = medline.find("Article")
        if article is None:
            return {}

        pmid = medline.findtext("PMID", "")
        title = (article.findtext("ArticleTitle") or "").strip()

        abstract_parts = []
        abstract_elem = article.find("Abstract")
        if abstract_elem:
            for t in abstract_elem.findall("AbstractText"):
                label = t.get("Label", "")
                content = t.text or ""
                abstract_parts.append(f"{label}: {content}" if label else content)
        abstract = " ".join(abstract_parts).strip()

        pub_types = [
            pt.text for pt in (article.find("PublicationTypeList") or [])
            if pt.text
        ]

        year = ""
        pub_date = article.find(".//PubDate")
        if pub_date is not None:
            year = pub_date.findtext("Year", "")

        journal = article.findtext(".//Journal/Title", "")

        return {
            "pmid": pmid,
            "title": title,
            "abstract": abstract,
            "pub_types": pub_types,
            "year": year,
            "journal": journal,
            "source": "pubmed",
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            "level": None,
            "level_reasoning": "",
        }
    except Exception:
        return {}
