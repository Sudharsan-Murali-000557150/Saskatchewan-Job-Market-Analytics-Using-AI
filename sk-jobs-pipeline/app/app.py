"""Resume matcher web page: upload a resume, see the best-matching open postings.

Run from sk-jobs-pipeline/:
    python -m pip install -r requirements.txt streamlit
    python -m streamlit run app/app.py

Needs data/postings.jsonl (create it with: python3 matcher/export_matcher_postings.py).
Set MATCHER_POSTINGS to use a different file.

Privacy: the uploaded resume is read into memory for this request only.
It is not saved, logged, or sent to any online service.
"""
import csv
import io
import os
import re
import sys
from io import BytesIO
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "matcher"))

from matcher import load_postings, rank  # noqa: E402
from skills import skills_in  # noqa: E402

DEFAULT_POSTINGS = ROOT / "data" / "postings.jsonl"
POSTINGS_PATH = Path(os.environ.get("MATCHER_POSTINGS", DEFAULT_POSTINGS))

# Common words that say nothing about fit. Used only to pick the "shared terms" shown to the applicant.
STOP = set("""
a an and are as at be been but by can for from has have in into is it its of on or our that the their
this to was we were will with you your who what when where which other such more also all any each
must should may new work working experience years year role team skills ability including using use
good strong knowledge understanding plus preferred required applicants apply position employer
saskatchewan university scheduled scheduling union days education reporting documentation transaction
building automating process processes support services service client clients department ministry branch
government public sector province provincial canada candidate candidates duties responsibilities
""".split())


def read_resume(upload) -> str:
    if upload.name.lower().endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(BytesIO(upload.getvalue()))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    return upload.getvalue().decode("utf-8", errors="ignore")


def shared_terms(resume_text: str, posting_text: str, limit: int = 8) -> list[str]:
    words = lambda t: {w for w in re.findall(r"[a-z][a-z+#.]{2,}", t.lower()) if w not in STOP}
    common = words(resume_text) & words(posting_text)
    return sorted(common, key=lambda w: (-len(w), w))[:limit]


def dial_html(ratio: float, number: str) -> str:
    # Car-style semicircle dial. ratio (0-1) sets the needle and the filled arc.
    import math
    ratio = max(0.0, min(1.0, ratio))
    cx, cy, r = 60, 58, 46
    end_x = cx - r * math.cos(math.pi * ratio)
    end_y = cy - r * math.sin(math.pi * ratio)
    needle_x = cx - 36 * math.cos(math.pi * ratio)
    needle_y = cy - 36 * math.sin(math.pi * ratio)
    colour = "#2e9e5b" if ratio >= 0.8 else "#e0a100" if ratio >= 0.5 else "#8a8f98"
    arc_bg = f"M {cx - r} {cy} A {r} {r} 0 0 1 {cx + r} {cy}"
    arc_fg = f"M {cx - r} {cy} A {r} {r} 0 0 1 {end_x:.1f} {end_y:.1f}" if ratio > 0 else ""
    return (
        '<svg width="120" height="78" viewBox="0 0 120 78" xmlns="http://www.w3.org/2000/svg">'
        f'<path d="{arc_bg}" fill="none" stroke="#d9dce1" stroke-width="10" stroke-linecap="round"/>'
        f'<path d="{arc_fg}" fill="none" stroke="{colour}" stroke-width="10" stroke-linecap="round"/>'
        f'<line x1="{cx}" y1="{cy}" x2="{needle_x:.1f}" y2="{needle_y:.1f}" stroke="#333" stroke-width="2.5" stroke-linecap="round"/>'
        f'<circle cx="{cx}" cy="{cy}" r="4" fill="#333"/>'
        f'<text x="{cx}" y="{cy + 16}" text-anchor="middle" font-size="12" font-family="sans-serif" fill="#333">{number}</text>'
        '</svg>'
    )


YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:or more\s*)?(?:years|yrs)\b", re.I)


def years_mentioned(text: str) -> list[int]:
    # Every "N years" / "N+ years" in the text. A heuristic: it also catches years of study or of a
    # single skill, so the page shows the numbers and does not treat them as a verdict.
    return [int(m) for m in YEARS.findall(text) if int(m) <= 40]


@st.cache_data(show_spinner=False)
def load_all(path: str, mtime: float):
    # Many postings are the same ad posted again. Keep one copy and remember how many there were.
    seen, unique = {}, []
    for p in load_postings(path):
        # Same title, employer and wording, ignoring numbers, case and punctuation.
        text = re.sub(r"[^a-z]+", " ", re.sub(r"\d+", " ", p["description"].lower())).strip()
        key = (p["title"].strip().lower(), p["employer"], text)
        if key in seen:
            seen[key]["copies"] += 1
        else:
            p["copies"] = 1
            seen[key] = p
            unique.append(p)
    return unique


st.set_page_config(page_title="Saskatchewan job matcher", layout="wide")
st.title("Saskatchewan public-sector job matcher")
st.caption(
    "Upload your resume to see open postings ranked by how closely their text matches it. "
    "This is a keyword-similarity score, not a hiring decision. Your resume is not stored."
)

if not POSTINGS_PATH.exists():
    st.error(
        f"No postings file found at {POSTINGS_PATH}. "
        "Run `python3 matcher/export_matcher_postings.py` from sk-jobs-pipeline/ first."
    )
    st.stop()

postings = load_all(str(POSTINGS_PATH), POSTINGS_PATH.stat().st_mtime)

with st.sidebar:
    st.header("Options")
    top_n = st.slider("Number of matches", 5, 30, 10)
    balance = st.checkbox(
        "Balance across job families",
        value=False,
        help="Rescales scores within each job family so one large family does not fill the list.",
    )
    use_cap = st.checkbox("Limit results per employer", value=True)
    cap = st.slider("Max results per employer", 1, 10, 3) if use_cap else None

    st.subheader("Filters")
    families = sorted({p["job_family"] for p in postings})
    chosen_families = st.multiselect("Job family", families, default=families)
    title_query = st.text_input("Title contains", "").strip().lower()
    my_years = st.number_input("My years of experience (0 = use the resume)", 0, 40, 0)
    hide_too_senior = st.checkbox("Hide postings asking for more experience than I have", value=False)

    st.subheader("Experimental (off by default)")
    ignore_common = st.checkbox(
        "Ignore words common to most postings",
        value=False,
        help="Drops words that appear in more than 30% of postings, such as boilerplate.",
    )
    title_boost = st.checkbox(
        "Boost postings whose title matches my resume",
        value=False,
        help="Adds a small score when the posting's title words appear in the resume.",
    )
    st.caption(f"{len(postings):,} open postings loaded")

upload = st.file_uploader("Resume (PDF or plain text)", type=["pdf", "txt", "md"])

if upload is None:
    st.info("Upload a resume to see matches.")
    st.stop()

try:
    resume_text = read_resume(upload)
except Exception as exc:  # unreadable or encrypted file
    st.error(f"Could not read that file ({type(exc).__name__}). Try a text-based PDF or a .txt file.")
    st.stop()

if len(resume_text.strip()) < 100:
    st.warning(
        "Very little text was found in this file. Scanned PDFs have no text layer. "
        "Paste or upload the resume as a text file instead."
    )
    st.stop()

resume_years = years_mentioned(resume_text)
years_for_filter = my_years if my_years > 0 else (max(resume_years) if resume_years else None)

candidates = [p for p in postings if p["job_family"] in chosen_families]
if title_query:
    candidates = [p for p in candidates if title_query in p["title"].lower()]
hidden_senior = 0
if hide_too_senior and years_for_filter is not None:
    kept = []
    for p in candidates:
        asks = years_mentioned(p["description"])
        if asks and min(asks) > years_for_filter:
            hidden_senior += 1
        else:
            kept.append(p)
    candidates = kept

if not candidates:
    st.warning("No postings match these filters. Widen the job family or title filter.")
    st.stop()

with st.spinner("Matching..."):
    results = rank(
        resume_text, candidates, top_n=top_n, balance=balance, cap=cap,
        max_df=0.3 if ignore_common else None,
        title_boost=0.1 if title_boost else 0.0,
        fit_on=postings if ignore_common else None,   # word frequencies come from all postings
    )

if hidden_senior:
    st.info(f"{hidden_senior} postings hidden because they ask for more experience than you have.")
score_label = "Relative score" if balance else "Score"
resume_skills = skills_in(resume_text)

st.subheader(f"Top {len(results)} matches")
for i, (p, score) in enumerate(results, start=1):
    terms = shared_terms(resume_text, f"{p['title']} {p['description']}")
    copies = f" · posted {p['copies']} times" if p.get("copies", 1) > 1 else ""
    with st.container(border=True):
        left, right = st.columns([4, 1])
        left.markdown(f"**{i}. {p['title']}**  \n{p['employer']} · {p['job_family']}{copies}")
        right.caption(score_label)
        # Gauge: this result as a share of the best result in the list. The raw scores are small
        # keyword-overlap values, so a fixed 0-1 scale would look nearly empty.
        best = results[0][1] if results else 0
        ratio = min(score / best, 1.0) if best > 0 else 0.0
        right.markdown(dial_html(ratio, f"{ratio:.0%}"), unsafe_allow_html=True)
        right.caption(f"{score_label} {score:.3f}")
        url = p.get("url", "")
        if url.startswith("http"):
            left.markdown(f"[View posting]({url})")
        if terms:
            st.caption("Shared terms: " + ", ".join(terms))
        else:
            st.caption("No shared terms found in the posting text.")
        posting_skills = skills_in(f"{p['title']} {p['description']}")
        have = sorted(posting_skills & resume_skills)
        missing = sorted(posting_skills - resume_skills)
        if have:
            st.caption("Skills in your resume that this posting asks for: " + ", ".join(have))
        if missing:
            st.caption("Posting also mentions (not in your resume): " + ", ".join(missing))
        posting_years = years_mentioned(p["description"])
        if posting_years and (not resume_years or max(resume_years) < min(posting_years)):
            shown = f"{max(resume_years)} years" if resume_years else "no years mentioned"
            st.warning(
                f"Experience check: the posting mentions {min(posting_years)}+ years; "
                f"the resume mentions {shown}. Check this before applying."
            )
        with st.expander("Posting excerpt"):
            st.write(p["description"][:1500] + ("..." if len(p["description"]) > 1500 else ""))

buf = io.StringIO()
writer = csv.writer(buf)
writer.writerow(["rank", "title", "employer", "job_family", "score", "posted_copies", "url"])
for i, (p, score) in enumerate(results, start=1):
    writer.writerow([i, p["title"], p["employer"], p["job_family"], f"{score:.3f}", p.get("copies", 1), p.get("url", "")])
st.download_button("Download these matches (CSV)", buf.getvalue(), file_name="matches.csv", mime="text/csv")
