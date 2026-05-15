import requests
from typing import List, Dict

CTGOV_API = "https://clinicaltrials.gov/api/v2/studies"


def search_clinical_trials(intervention: str, max_results: int = 15) -> List[Dict]:
    params = {
        "query.intr": intervention,
        "query.cond": "aging OR longevity OR lifespan OR age-related",
        "pageSize": max_results,
        "format": "json",
        "fields": (
            "NCTId,BriefTitle,StudyType,OverallStatus,Phase,"
            "BriefSummary,StartDate,PrimaryCompletionDate,EnrollmentCount"
        ),
    }

    try:
        resp = requests.get(CTGOV_API, params=params, timeout=30)
        resp.raise_for_status()
        studies = resp.json().get("studies", [])
        return [r for r in (_parse_study(s) for s in studies) if r]
    except Exception as exc:
        print(f"[ClinicalTrials] Search error: {exc}")
        return []


def _parse_study(study: Dict) -> Dict:
    try:
        proto = study.get("protocolSection", {})
        id_mod = proto.get("identificationModule", {})
        design_mod = proto.get("designModule", {})
        desc_mod = proto.get("descriptionModule", {})
        status_mod = proto.get("statusModule", {})

        nct_id = id_mod.get("nctId", "")
        title = id_mod.get("briefTitle", "")
        study_type = design_mod.get("studyType", "")
        phases = design_mod.get("phases", [])
        phase = ", ".join(phases) if phases else "N/A"
        status = status_mod.get("overallStatus", "")
        summary = desc_mod.get("briefSummary", "")
        start_date = status_mod.get("startDateStruct", {}).get("date", "")
        enrollment = design_mod.get("enrollmentInfo", {}).get("count", "")

        abstract = f"Phase: {phase}. Status: {status}. Enrollment: {enrollment}. {summary}"

        return {
            "pmid": nct_id,
            "title": title,
            "abstract": abstract.strip(),
            "pub_types": [study_type] if study_type else ["Clinical Trial"],
            "year": start_date[:4] if start_date else "",
            "journal": "ClinicalTrials.gov",
            "source": "clinicaltrials",
            "url": f"https://clinicaltrials.gov/study/{nct_id}",
            "level": None,
            "level_reasoning": "",
            "phase": phase,
            "status": status,
        }
    except Exception:
        return {}
