"""Evaluate a matcher against human labels.

Usage:
    python3 -I evaluate.py LABELS_CSV RESUMES_DIR POSTINGS_FILE [--balance] [--cap N] [--k 10]
                           [--max-df 0.3] [--title-boost 0.1]

    --max-df: ignore words in more than this share of ALL postings (word frequencies come from them)
    --title-boost: add this much times the share of title words found in the resume

LABELS_CSV columns: resume_id, posting_id, score (0-3, already adjudicated).
For each resume, the matcher ranks ONLY the postings that were labeled for it,
so the comparison is fair: every method ranks the same candidate set.

Reports:
- nDCG@10 (main metric; gain = score)
- MRR (first relevant = score >= 2)
- Precision@5 and @10 (relevant = score >= 2)
- Share of each job family in the top 10, and nDCG@10 by resume family,
  for the bias check. Family and level come from metadata.csv in RESUMES_DIR.
- Bootstrap 95% CI for mean nDCG@10 over resumes.
"""
import csv
import math
import os
import random
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # needed under python -I
from matcher import load_postings, rank  # noqa: E402


def dcg(gains):
    return sum(g / math.log2(i + 2) for i, g in enumerate(gains))


def ndcg_at(ranked_scores, all_scores, k):
    ideal = sorted(all_scores, reverse=True)[:k]
    denom = dcg(ideal)
    return dcg(ranked_scores[:k]) / denom if denom > 0 else 0.0


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = sys.argv[1:]
    if len(args) < 3:
        print(__doc__)
        sys.exit(1)
    labels_path, resumes_dir, postings_path = args[:3]
    balance = "--balance" in flags
    cap = int(flags[flags.index("--cap") + 1]) if "--cap" in flags else None
    k = int(flags[flags.index("--k") + 1]) if "--k" in flags else 10
    max_df = float(flags[flags.index("--max-df") + 1]) if "--max-df" in flags else None
    title_boost = float(flags[flags.index("--title-boost") + 1]) if "--title-boost" in flags else 0.0

    postings = {p["posting_id"]: p for p in load_postings(postings_path)}
    meta = {}
    with open(os.path.join(resumes_dir, "metadata.csv"), encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            meta[r["resume_id"]] = r

    labels = defaultdict(dict)  # resume_id -> {posting_id: score}
    with open(labels_path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            labels[r["resume_id"]][r["posting_id"]] = int(r["score"])

    per_resume_ndcg = {}
    per_resume_family = {}
    mrr_vals, p5_vals, p10_vals = [], [], []
    top_family_counts = Counter()
    ndcg_by_family = defaultdict(list)

    for rid, judged in labels.items():
        resume_path = os.path.join(resumes_dir, f"{rid}.txt")
        if not os.path.exists(resume_path) or rid not in meta:
            continue
        text = open(resume_path, encoding="utf-8").read()
        candidates = [postings[pid] for pid in judged if pid in postings]
        ranked = rank(text, candidates, top_n=len(candidates), balance=balance, cap=cap,
                      max_df=max_df, title_boost=title_boost,
                      fit_on=list(postings.values()) if max_df else None)
        ranked_gains = [judged[p["posting_id"]] for p, _ in ranked]
        all_gains = list(judged.values())

        n = ndcg_at(ranked_gains, all_gains, k)
        per_resume_ndcg[rid] = n
        fam = meta[rid]["family"]
        ndcg_by_family[fam].append(n)

        first_rel = next((i + 1 for i, g in enumerate(ranked_gains) if g >= 2), None)
        mrr_vals.append(1 / first_rel if first_rel else 0.0)
        p5_vals.append(sum(g >= 2 for g in ranked_gains[:5]) / 5)
        p10_vals.append(sum(g >= 2 for g in ranked_gains[:10]) / 10)

        for p, _ in ranked[:k]:
            top_family_counts[p["job_family"]] += 1

    n_res = len(per_resume_ndcg)
    if n_res == 0:
        sys.exit("no resumes matched between labels and resumes folder")

    mean_ndcg = sum(per_resume_ndcg.values()) / n_res
    rng = random.Random(0)
    vals = list(per_resume_ndcg.values())
    boots = sorted(sum(rng.choice(vals) for _ in vals) / n_res for _ in range(2000))
    lo, hi = boots[int(0.025 * len(boots))], boots[int(0.975 * len(boots))]

    tag = ("balance" if balance else "baseline") + (f", cap={cap}" if cap else "")
    tag += (f", max_df={max_df}" if max_df else "") + (f", title_boost={title_boost}" if title_boost else "")
    print(f"matcher: {tag}   resumes: {n_res}")
    print(f"nDCG@{k}: {mean_ndcg:.3f}  (95% CI {lo:.3f}-{hi:.3f})")
    print(f"MRR: {sum(mrr_vals)/n_res:.3f}   P@5: {sum(p5_vals)/n_res:.3f}   P@10: {sum(p10_vals)/n_res:.3f}")
    print("\nnDCG@k by resume family:")
    for fam in sorted(ndcg_by_family):
        v = ndcg_by_family[fam]
        print(f"  {fam:<12} {sum(v)/len(v):.3f}  (n={len(v)})")
    total = sum(top_family_counts.values())
    print(f"\ntop-{k} share by posting job family (bias check):")
    for fam, c in top_family_counts.most_common():
        print(f"  {fam:<12} {c / total:6.1%}")


if __name__ == "__main__":
    main()
