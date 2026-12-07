"""Pick a labeling subset from pairs.csv: stratified resumes, top-N baseline matches each.

Usage (from sk-jobs-pipeline/):
    python matcher/make_labeling_subset.py data/pairs.csv data/resumes/metadata.csv data/labeling_subset.csv [--resumes 30] [--top 10] [--seed 613]

- Samples resumes evenly across job families (round-robin over levels too), so the
  subset is not dominated by any one family.
- Keeps only pairs with baseline_rank <= --top.
- Writes resume_id, posting_id, pair_id, baseline_rank. The labels file the rater
  fills in is labels.csv: resume_id, posting_id, score (0-3).
- Family and level are used for sampling only and are NOT written to the output.
"""
import argparse
import csv
import random
from collections import defaultdict


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pairs")
    ap.add_argument("metadata")
    ap.add_argument("out")
    ap.add_argument("--resumes", type=int, default=30)
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--seed", type=int, default=613)
    args = ap.parse_args()

    with open(args.metadata, encoding="utf-8") as fh:
        meta = {r["resume_id"]: r for r in csv.DictReader(fh)}

    by_family = defaultdict(list)
    for rid, m in meta.items():
        by_family[m["family"]].append(rid)

    rng = random.Random(args.seed)
    families = sorted(by_family)
    per_family = max(1, args.resumes // len(families))
    chosen = []
    for fam in families:
        pool = sorted(by_family[fam])
        chosen += rng.sample(pool, min(per_family, len(pool)))
    # Top up to the requested count with any remaining resumes, if rounding left a gap
    leftovers = [r for r in sorted(meta) if r not in chosen]
    rng.shuffle(leftovers)
    chosen += leftovers[: max(0, args.resumes - len(chosen))]
    chosen = set(chosen)

    rows = []
    with open(args.pairs, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["resume_id"] in chosen and int(r["baseline_rank"]) <= args.top:
                rows.append({
                    "resume_id": r["resume_id"],
                    "posting_id": r["posting_id"],
                    "pair_id": r["pair_id"],
                    "baseline_rank": r["baseline_rank"],
                })

    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["resume_id", "posting_id", "pair_id", "baseline_rank"])
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} pairs for {len(chosen)} resumes to {args.out}")


if __name__ == "__main__":
    main()
