"""Curated skill keywords for the resume matcher's "matched / missing skills" display.

This is a keyword list, not the fine-tuned model: a skill counts when its name or one of its
aliases appears as a whole phrase. Add terms here to extend it. Matching is case-insensitive.
"""
import re

# canonical name -> aliases (the canonical name is always matched too)
SKILLS = {
    # software and data
    "python": [], "sql": [], "sas": [], "java": [], "javascript": [],
    "excel": ["microsoft excel"], "power bi": ["powerbi"], "tableau": [],
    "power query": [], "pandas": [], "scikit-learn": ["sklearn"], "jupyter": [],
    "git": [], "github": [], "linux": [], "aws": [], "azure": [],
    "microsoft office": ["ms office", "office 365", "microsoft 365"],
    "sharepoint": [], "access database": ["ms access", "microsoft access"],
    "data cleaning": [], "data analysis": ["data analytics"], "data visualization": [],
    "machine learning": [], "databases": ["database"], "cybersecurity": ["cyber security"],
    "networking": [], "gis": ["geographic information systems", "arcgis"],
    # business and administration
    "project management": [], "budgeting": ["budget"], "financial reporting": [],
    "reconciliation": ["bank reconciliation"], "accounts payable": [], "accounts receivable": [],
    "payroll": [], "procurement": [], "contract management": [], "policy development": [],
    "records management": [], "stakeholder engagement": ["stakeholder management"],
    "customer service": [], "scheduling": [], "data entry": [], "report writing": ["reporting"],
    "minute taking": ["minutes"], "bilingual": ["french"], "grant administration": [],
    "human resources": [], "recruitment": [], "labour relations": [],
    # health and care
    "patient care": [], "medication administration": ["medications"],
    "electronic health record": ["ehr", "emr"], "cpr": [], "first aid": [],
    "wound care": [], "triage": [], "mental health": [], "palliative care": [],
    "infection control": [], "dietary": [], "geriatric": ["geriatrics"],
    # trades and operations
    "welding": [], "electrical": [], "plumbing": [], "hvac": [], "forklift": [],
    "heavy equipment": [], "red seal": [], "journeyperson": [], "carpentry": [],
    "preventive maintenance": [], "safety inspections": ["workplace safety"],
    # people and communication
    "communication": [], "teamwork": [], "leadership": [], "problem solving": [],
    "time management": [], "attention to detail": [], "supervision": ["supervising"],
    "coaching": [], "training": [], "conflict resolution": [], "public speaking": [],
}


def _pattern(term: str) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", re.I)


_PATTERNS = {name: [_pattern(t) for t in [name, *aliases]] for name, aliases in SKILLS.items()}


def skills_in(text: str) -> set[str]:
    """Canonical skill names that appear in the text."""
    return {name for name, pats in _PATTERNS.items() if any(p.search(text) for p in pats)}
