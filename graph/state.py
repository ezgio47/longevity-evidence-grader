from typing import TypedDict, List, Dict, Optional, Annotated
import operator


class EvidenceState(TypedDict):
    intervention: str
    pubmed_results: List[Dict]
    clinical_trials: List[Dict]
    web_results: List[Dict]
    social_media_results: List[Dict]
    classified_studies: List[Dict]
    level_counts: Dict[int, int]
    confidence_score: float
    gaps: List[str]
    social_media_summary: Dict
    report_content: str
    pdf_path: str
    messages: Annotated[List[str], operator.add]
    error: Optional[str]
