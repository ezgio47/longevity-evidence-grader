"""
Agent memory: SQLite-based cache for evidence pipeline results.
Stores results per intervention so repeated queries are instant.
"""

import sqlite3
import json
import os
from datetime import datetime, timedelta
from typing import Optional, Dict

DB_PATH = os.path.join(os.path.dirname(__file__), "evidence_cache.db")
CACHE_TTL_DAYS = 7  # results older than this are considered stale


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _current_max_results() -> tuple[int, int]:
    from config import PUBMED_MAX_RESULTS, CLINICALTRIALS_MAX_RESULTS
    return PUBMED_MAX_RESULTS, CLINICALTRIALS_MAX_RESULTS


def init_db():
    with _get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS evidence_cache (
                intervention        TEXT PRIMARY KEY,
                created_at          TEXT NOT NULL,
                level_counts        TEXT NOT NULL,
                confidence_score    REAL NOT NULL,
                gaps                TEXT NOT NULL,
                report_content      TEXT NOT NULL,
                pdf_path            TEXT NOT NULL,
                study_count         INTEGER NOT NULL,
                pubmed_max          INTEGER NOT NULL DEFAULT 0,
                clinicaltrials_max  INTEGER NOT NULL DEFAULT 0
            )
        """)
        # Migrate existing DBs that lack the new columns
        for col, default in [("pubmed_max", 0), ("clinicaltrials_max", 0)]:
            try:
                conn.execute(f"ALTER TABLE evidence_cache ADD COLUMN {col} INTEGER NOT NULL DEFAULT {default}")
            except sqlite3.OperationalError:
                pass  # column already exists
        conn.commit()


def load(intervention: str) -> Optional[Dict]:
    """Return cached result if it exists, is not stale, and was fetched with >= current max_results."""
    init_db()
    key = intervention.strip().lower()
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM evidence_cache WHERE intervention = ?", (key,)
        ).fetchone()

    if row is None:
        return None

    created = datetime.fromisoformat(row["created_at"])
    if datetime.now() - created > timedelta(days=CACHE_TTL_DAYS):
        print(f"[Memory] Cache expired for '{intervention}' (>{CACHE_TTL_DAYS} days old)", flush=True)
        return None

    cur_pubmed, cur_ct = _current_max_results()
    cached_pubmed = row["pubmed_max"]
    cached_ct = row["clinicaltrials_max"]

    if cur_pubmed > cached_pubmed or cur_ct > cached_ct:
        print(
            f"[Memory] Cache stale for '{intervention}': "
            f"config requests more results (PubMed {cached_pubmed}→{cur_pubmed}, "
            f"ClinicalTrials {cached_ct}→{cur_ct}) — re-fetching",
            flush=True,
        )
        return None

    age_hours = (datetime.now() - created).seconds // 3600
    print(f"[Memory] Cache hit for '{intervention}' (cached {age_hours}h ago)", flush=True)

    return {
        "intervention": intervention,
        "level_counts": json.loads(row["level_counts"]),
        "confidence_score": row["confidence_score"],
        "gaps": json.loads(row["gaps"]),
        "report_content": row["report_content"],
        "pdf_path": row["pdf_path"],
        "study_count": row["study_count"],
        "from_cache": True,
    }


def save(intervention: str, state: Dict):
    """Persist a completed pipeline result to the cache."""
    init_db()
    key = intervention.strip().lower()

    level_counts = state.get("level_counts", {})
    level_counts_serialisable = {str(k): v for k, v in level_counts.items()}
    cur_pubmed, cur_ct = _current_max_results()

    with _get_conn() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO evidence_cache
                (intervention, created_at, level_counts, confidence_score,
                 gaps, report_content, pdf_path, study_count,
                 pubmed_max, clinicaltrials_max)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            key,
            datetime.now().isoformat(),
            json.dumps(level_counts_serialisable),
            state.get("confidence_score", 0.0),
            json.dumps(state.get("gaps", [])),
            state.get("report_content", ""),
            state.get("pdf_path", ""),
            len(state.get("classified_studies", [])),
            cur_pubmed,
            cur_ct,
        ))
        conn.commit()
    print(f"[Memory] Result saved to cache for '{intervention}'", flush=True)


def list_cached() -> list:
    """Return a summary of all cached interventions."""
    init_db()
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT intervention, created_at, confidence_score, study_count "
            "FROM evidence_cache ORDER BY created_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def clear(intervention: Optional[str] = None):
    """Delete one or all cached entries."""
    init_db()
    with _get_conn() as conn:
        if intervention:
            conn.execute(
                "DELETE FROM evidence_cache WHERE intervention = ?",
                (intervention.strip().lower(),)
            )
            print(f"[Memory] Cleared cache for '{intervention}'", flush=True)
        else:
            conn.execute("DELETE FROM evidence_cache")
            print("[Memory] Full cache cleared", flush=True)
        conn.commit()
