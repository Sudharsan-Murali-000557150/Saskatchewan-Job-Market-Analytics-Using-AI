"""Build candidate resume-posting pairs for human labeling.

Usage:
    python3 -I make_pairs.py RESUMES_DIR POSTINGS_FILE OUT_CSV [TOP_K]

POSTINGS_FILE: JSON Lines (one posting per line) or CSV, with at least:
    posting_id, title, description
Optional columns used for reporting only: employer, job_family.

The baseline ranker is TF-IDF cosine similarity between resume text and
posting text. Its top-K postings per resume become the candidates to label.
The ranker only chooses WHAT raters see; it is not the matcher being evaluated,
so it is not tuned here.

Output columns: pair_id, resume_id, posting_id, baseline_rank, baseline_score.
The output is for raters, so it does not include family or level metadata.
A separate summary report shows the field mix of the candidates.
"""
import csv
import glob
import json
import os
import sys
from collections import Counter

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def load_postings(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        if path.endswith(".jsonl"):
            rows = [json.loads(line) for line in fh if line.strip()]
        else:
            rows = list(csv.DictReader(fh))
    for r in rows:
        r["posting_id"] = str(r["posting_id"])
        r["title"] = r.get("title") or ""
        r["description"] = r.get("description") or ""
    return rows


def load_resumes(folder):
    paths = sorted(glob.glob(os.path.join(folder, "*.txt")))
    return [(os.path.splitext(os.path.basename(p))[0],
             open(p, encoding="utf-8").read()) for p in paths]


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(1)
    resumes_dir, postings_path, out_path = sys.argv[1:4]
    top_k = int(sys.argv[4]) if len(sys.argv) > 4 else 20

    postings = load_postings(postings_path)
    resumes = load_resumes(resumes_dir)
    if not postings or not resumes:
        sys.exit("no postings or no resumes found")

    posting_texts = [f"{p['title']} {p['description']}" for p in postings]
    resume_texts = [text for _, text in resumes]

    vec = TfidfVectorizer(stop_words="english", sublinear_tf=True, ngram_range=(1, 2), min_df=1)
    vec.fit(posting_texts + resume_texts)
    sims = cosine_similarity(vec.transform(resume_texts), vec.transform(posting_texts))

    pair_rows = []
    field_mix = Counter()
    for i, (resume_id, _) in enumerate(resumes):
        order = sims[i].argsort()[::-1][:top_k]
        for rank, j in enumerate(order, start=1):
            pair_rows.append({
                "resume_id": resume_id,
                "posting_id": postings[j]["posting_id"],
                "baseline_rank": rank,
                "baseline_score": round(float(sims[i][j]), 4),
            })
            field_mix[postings[j].get("job_family") or "unknown"] += 1

    for n, row in enumerate(pair_rows, start=1):
        row["pair_id"] = f"P{n:05d}"

    fields = ["pair_id", "resume_id", "posting_id", "baseline_rank", "baseline_score"]
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(pair_rows)

    total = sum(field_mix.values())
    print(f"wrote {len(pair_rows)} pairs ({len(resumes)} resumes x top {top_k}) to {out_path}")
    print("candidate field mix (for the bias check, not shown to raters):")
    for fam, cnt in field_mix.most_common():
        print(f"  {fam:<20} {cnt:>5}  {cnt / total:6.1%}")


if __name__ == "__main__":
    main()
