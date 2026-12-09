"""Baseline resume-to-posting matcher with an optional per-family balance step.

Usage (rank postings for one resume):
    python3 -I matcher.py RESUME_TXT POSTINGS_FILE [TOP_N] [--balance] [--cap N]

Scoring: TF-IDF cosine similarity between resume and posting text.
--balance: within each job family, rescale scores to 0-1 so no family's raw
           scores dominate the global ranking, then rank on the rescaled score.
--cap N:   at most N results from any single employer in the top list.

Output: rank, posting_id, score, employer, job_family, title (tab-separated).
This baseline is what evaluate.py grades. Mitigations are compared against it,
not tuned on the hold-out labels.
"""
import csv
import json
import re
import sys
from collections import defaultdict

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def load_postings(path):
    with open(path, encoding="utf-8") as fh:
        rows = [json.loads(l) for l in fh if l.strip()] if path.endswith(".jsonl") else list(csv.DictReader(fh))
    for r in rows:
        r["posting_id"] = str(r["posting_id"])
        r["title"] = r.get("title") or ""
        r["description"] = r.get("description") or ""
        r["employer"] = r.get("employer") or "unknown"
        r["job_family"] = r.get("job_family") or "unknown"
    return rows


TOKEN = re.compile(r"[a-z][a-z+#.]{2,}")


def rank(resume_text, postings, top_n=20, balance=False, cap=None,
         max_df=None, title_boost=0.0, fit_on=None):
    """Return a list of (posting, score) for one resume.

    Defaults reproduce the baseline that evaluate.py grades.
    max_df:      ignore words that appear in more than this share of postings (0-1). Needs fit_on
                 to be the full posting list; otherwise the share is taken over the candidates only.
    title_boost: add this much times the share of posting-title words that also appear in the resume.
    fit_on:      postings used to learn word frequencies (default: the postings being ranked).
    """
    corpus = [f"{p['title']} {p['description']}" for p in postings] + [resume_text]
    fit_corpus = [f"{p['title']} {p['description']}" for p in (fit_on or postings)]
    vec = TfidfVectorizer(stop_words="english", sublinear_tf=True, ngram_range=(1, 2),
                          max_df=max_df if max_df else 1.0)
    vec.fit(fit_corpus + [resume_text])
    mat = vec.transform(corpus)
    sims = cosine_similarity(mat[-1], mat[:-1])[0]
    if title_boost:
        resume_words = set(TOKEN.findall(resume_text.lower()))
        for i, p in enumerate(postings):
            title_words = set(TOKEN.findall(p["title"].lower()))
            if title_words:
                sims[i] += title_boost * len(title_words & resume_words) / len(title_words)
    scored = list(zip(postings, sims.tolist()))

    if balance:
        by_family = defaultdict(list)
        for p, s in scored:
            by_family[p["job_family"]].append(s)
        bounds = {f: (min(v), max(v)) for f, v in by_family.items()}
        rescaled = []
        for p, s in scored:
            lo, hi = bounds[p["job_family"]]
            # A family with one posting (or identical scores) has no spread; give it neutral 0.5.
            rescaled.append((p, (s - lo) / (hi - lo) if hi > lo else 0.5))
        scored = rescaled

    scored.sort(key=lambda x: x[1], reverse=True)

    if cap is not None:
        kept, per_employer = [], defaultdict(int)
        for p, s in scored:
            if per_employer[p["employer"]] < cap:
                kept.append((p, s))
                per_employer[p["employer"]] += 1
            if len(kept) == top_n:
                break
        return kept
    return scored[:top_n]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = sys.argv[1:]
    if len(args) < 2:
        print(__doc__)
        sys.exit(1)
    resume_path, postings_path = args[0], args[1]
    top_n = int(args[2]) if len(args) > 2 else 20
    balance = "--balance" in flags
    cap = int(flags[flags.index("--cap") + 1]) if "--cap" in flags else None

    with open(resume_path, encoding="utf-8") as fh:
        resume_text = fh.read()
    postings = load_postings(postings_path)
    for i, (p, s) in enumerate(rank(resume_text, postings, top_n, balance, cap), start=1):
        print(f"{i}\t{p['posting_id']}\t{s:.4f}\t{p['employer']}\t{p['job_family']}\t{p['title']}")


if __name__ == "__main__":
    main()
