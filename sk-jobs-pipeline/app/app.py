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
import html
import io
import json
import os
import re
import sys
from datetime import date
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
    cx, cy, r = 60, 50, 44
    end_x = cx - r * math.cos(math.pi * ratio)
    end_y = cy - r * math.sin(math.pi * ratio)
    needle_x = cx - 36 * math.cos(math.pi * ratio)
    needle_y = cy - 36 * math.sin(math.pi * ratio)
    colour = "#0071e3" if ratio >= 0.5 else "#8e8e93"
    arc_bg = f"M {cx - r} {cy} A {r} {r} 0 0 1 {cx + r} {cy}"
    arc_fg = f"M {cx - r} {cy} A {r} {r} 0 0 1 {end_x:.1f} {end_y:.1f}" if ratio > 0 else ""
    return (
        '<svg width="120" height="80" viewBox="0 0 120 80" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        f'<path d="{arc_bg}" fill="none" stroke="#d9dce1" stroke-width="10" stroke-linecap="round"/>'
        f'<path d="{arc_fg}" fill="none" stroke="{colour}" stroke-width="10" stroke-linecap="round"/>'
        f'<line x1="{cx}" y1="{cy}" x2="{needle_x:.1f}" y2="{needle_y:.1f}" stroke="#333" stroke-width="2.5" stroke-linecap="round"/>'
        f'<circle cx="{cx}" cy="{cy}" r="4" fill="#333"/>'
        f'<text x="{cx}" y="{cy + 22}" text-anchor="middle" font-size="12" font-family="sans-serif" fill="#1d1d1f">{number}</text>'
        '</svg>'
    )


YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:or more\s*)?(?:years|yrs)\b", re.I)


def years_mentioned(text: str) -> list[int]:
    # Every "N years" / "N+ years" in the text. A heuristic: it also catches years of study or of a
    # single skill, so the page shows the numbers and does not treat them as a verdict.
    return [int(m) for m in YEARS.findall(text) if int(m) <= 40]


@st.cache_resource(show_spinner=False)
def term_index(path: str, mtime: float):
    """Word weights fitted on all postings, used to explain each match. Approximate: the ranking
    itself fits its weights on the postings it is comparing."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    rows = [json.loads(line) for line in open(path, encoding="utf-8")]
    vec = TfidfVectorizer(stop_words="english", sublinear_tf=True, ngram_range=(1, 2))
    mat = vec.fit_transform([f"{r['title']} {r['description']}" for r in rows])
    return vec, mat, {r["posting_id"]: i for i, r in enumerate(rows)}


def top_contributors(resume_text: str, posting_id: str, index, k: int = 5) -> list[str]:
    vec, mat, row_of = index
    if posting_id not in row_of:
        return []
    r = vec.transform([resume_text])
    contrib = r.multiply(mat[row_of[posting_id]]).tocsr()
    names = vec.get_feature_names_out()
    order = contrib.data.argsort()[::-1]
    return [names[contrib.indices[i]] for i in order[:k] if contrib.data[i] > 0]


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
APPLE_CSS = """
<style>
/* Apple-style: system font, light neutral background, white rounded cards, one blue accent,
   pill buttons, large bold headline, soft shadows, little visual clutter. */
html, body, .stApp, .stMarkdown, button, input, textarea {
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Helvetica, Arial, sans-serif !important;
}
.stApp { background: #f5f5f7; color: #1d1d1f; }
.block-container { max-width: 980px; padding-top: 3rem; padding-bottom: 4rem; }
h1 { font-size: 2.4rem !important; font-weight: 700 !important; letter-spacing: -0.035em !important; line-height: 1.05 !important; color: #1d1d1f; }
h2, h3 { font-weight: 600 !important; letter-spacing: -0.02em !important; color: #1d1d1f; }
[data-testid="stSidebar"] { background: #fbfbfd; border-right: 1px solid #e5e5ea; }
[data-testid="stSidebar"] h2 { font-size: 1.05rem !important; }
[data-testid="stVerticalBlockBorderWrapper"] {
    background: #ffffff; border: none !important; border-radius: 18px !important;
    box-shadow: 0 1px 2px rgba(0,0,0,0.04), 0 8px 24px rgba(0,0,0,0.06);
    padding: 1.1rem 1.4rem !important; margin-bottom: 0.9rem;
}
.stButton > button {
    border-radius: 980px; background: #0071e3; color: #ffffff; border: none;
    padding: 0.45rem 1.1rem; font-weight: 500; transition: background 0.2s ease;
}
.stButton > button:hover { background: #0077ed; color: #ffffff; border: none; }
.stButton > button:focus:not(:active) { box-shadow: 0 0 0 4px rgba(0,113,227,0.25); color: #ffffff; }
[data-testid="stFileUploader"] section {
    background: #ffffff; border: 1.5px dashed #c7c7cc; border-radius: 18px;
}
[data-testid="stExpander"] {
    background: #ffffff; border: none !important; border-radius: 14px;
    box-shadow: 0 1px 2px rgba(0,0,0,0.04);
}
[data-testid="stCaptionContainer"], .stCaption, small { color: #6e6e73 !important; }
a { color: #0071e3 !important; text-decoration: none; }
a:hover { text-decoration: underline; }
[data-baseweb="select"] > div, [data-baseweb="input"] > div { border-radius: 10px !important; }
#MainMenu, footer { visibility: hidden; }
header[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { background: #f5f5f7 !important; }
.meta { font-size: 0.88rem; color: #6e6e73; line-height: 1.7; margin: 0.35rem 0 0 0; }
.meta a { font-weight: 500; }
.dial { text-align: center; }
.dial-score { font-size: 0.85rem; color: #6e6e73; margin-top: -0.3rem; }
</style>
"""
st.markdown(APPLE_CSS, unsafe_allow_html=True)
st.title("Find your fit in Saskatchewan public-sector jobs")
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
    hide_expired = st.checkbox("Hide postings past their closing date", value=True)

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

if "reset" not in st.session_state:
    st.session_state.reset = 0
upload = st.file_uploader(
    "Resume (PDF or plain text)", type=["pdf", "txt", "md"], key=f"upload_{st.session_state.reset}"
)
if upload is not None and st.button("Clear resume from the page"):
    st.session_state.reset += 1
    st.rerun()
with st.expander("How to read these results"):
    st.markdown(
        "- **Score** is how many distinctive words the resume and posting share, weighted by how rare each word is. "
        "It is not a percentage and not a hiring decision.\n"
        "- **The dial** shows this match as a share of the best match in the list. 100% means best in this list, not a perfect fit.\n"
        "- **Why it ranked here** lists the words that contributed most to the score.\n"
        "- **Skills** are from a curated keyword list, so a skill can be missing from the list even if you have it.\n"
        "- **Experience check** reads any 'N years' phrase, so it can also catch years of study. Check it yourself.\n"
        "- Your resume is read in memory and not stored."
    )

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
today_iso = date.today().isoformat()
hidden_expired = 0
if hide_expired:
    live = []
    for p in candidates:
        closing = p.get("closing_date") or ""
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", closing) and closing < today_iso:
            hidden_expired += 1
        else:
            live.append(p)
    candidates = live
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
if hidden_expired:
    st.info(f"{hidden_expired} postings hidden because their closing date has passed.")
score_label = "Relative score" if balance else "Score"
resume_skills = skills_in(resume_text)
term_idx = term_index(str(POSTINGS_PATH), POSTINGS_PATH.stat().st_mtime)

st.markdown(f"### Top {len(results)} matches")
for i, (p, score) in enumerate(results, start=1):
    copies = f" · posted {p['copies']} times" if p.get("copies", 1) > 1 else ""
    terms = shared_terms(resume_text, f"{p['title']} {p['description']}")
    posting_skills = skills_in(f"{p['title']} {p['description']}")
    have = sorted(posting_skills & resume_skills)
    missing = sorted(posting_skills - resume_skills)
    why = top_contributors(resume_text, p.get("posting_id", ""), term_idx)
    best = results[0][1] if results else 0
    ratio = min(score / best, 1.0) if best > 0 else 0.0

    lines = []
    url = p.get("url", "")
    if url.startswith("http"):
        lines.append(f'<a href="{html.escape(url)}" target="_blank">View posting</a>')
    if p.get("closing_date"):
        lines.append(f"Closes {html.escape(p['closing_date'])}")
    if why:
        lines.append("Why it ranked here: " + html.escape(", ".join(why)))
    elif terms:
        lines.append("Shared terms: " + html.escape(", ".join(terms)))
    if have:
        lines.append("Your skills this posting asks for: " + html.escape(", ".join(have)))
    if missing:
        lines.append("Also mentioned, not in your resume: " + html.escape(", ".join(missing)))

    with st.container(border=True):
        left, right = st.columns([4, 1])
        left.markdown(f"**{i}. {p['title']}**  \n{p['employer']} · {p['job_family']}{copies}")
        right.markdown(
            f'<div class="dial">{dial_html(ratio, f"{ratio:.0%}")}'
            f'<div class="dial-score">{score_label}: {score:.3f}</div></div>',
            unsafe_allow_html=True,
        )
        if lines:
            st.markdown('<div class="meta">' + "<br>".join(lines) + "</div>", unsafe_allow_html=True)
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
writer.writerow(["rank", "title", "employer", "job_family", "score", "posted_copies", "closing_date", "url"])
for i, (p, score) in enumerate(results, start=1):
    writer.writerow([i, p["title"], p["employer"], p["job_family"], f"{score:.3f}", p.get("copies", 1), p.get("closing_date", ""), p.get("url", "")])
st.download_button("Download these matches (CSV)", buf.getvalue(), file_name="matches.csv", mime="text/csv")
