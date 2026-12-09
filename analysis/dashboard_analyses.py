"""Capstone analyses built from the dashboard's published data files.

Reads postings.json and skills.json (written by dashboard/build_data.py, or downloaded from the
GitHub Pages site under data/) and writes CSV outputs:

    rq1_skill_share_by_field.csv   share of tagged postings per job family that mention each skill
    rq2_type_by_field.csv          posting counts by job family and employment type
    rq3_skill_pay_associations.csv regression of log hourly pay on each skill, with family,
                                   employer and education controls (associations, not premiums)
    rq4_weekly_flow.csv            postings opened and closed per week
    rq2_location_pay.csv           pay difference by city vs Saskatoon, controlled for family and employer
                                   (cities with at least 30 postings)
    rq2_experience.csv             if --descriptions is given: skill tags by stated years of experience
    rq5_role_profiles.csv          core skills (in at least 40% of a family's tagged postings)
    rq5_resume_gap.csv             if --resume is given: core skills a resume does not show

Usage:
    python analysis/dashboard_analyses.py --postings data/postings.json --skills data/skills.json --out analysis/out
    python analysis/dashboard_analyses.py ... --resume path/to/resume.txt
    python analysis/dashboard_analyses.py ... --descriptions path/to/postings_with_text.jsonl

Skill tags come from the keyword-based NLP step. Pay associations are not controlled for grade,
experience or union scale, which the data does not hold.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd

MIN_GROUP = 20          # minimum postings for a family or skill to be reported
CORE_SHARE = 0.40       # a skill is core to a family if it appears in at least this share
ALIASES = {             # resume wording that counts as a published skill name (RQ5 only)
    "Communication": ["communication", "communicat"],
    "Interpersonal skills": ["interpersonal", "relationship"],
    "Teamwork & collaboration": ["teamwork", "team player", "collaborat"],
    "Independent work": ["independent", "self-directed", "autonomous"],
    "Computer skills": ["computer", "electronic health record", "ehr", "microsoft office", "software"],
    "Organization & time management": ["organi", "time management", "prioriti", "multi-task"],
    "Leadership": ["leadership", "lead a team", "team lead"],
    "Adaptability": ["adapt", "flexib"],
    "Problem solving": ["problem solving", "problem-solving"],
    "Attention to detail": ["attention to detail", "detail-oriented", "accuracy"],
}


def look(values, i):
    if i is None or (isinstance(i, float) and math.isnan(i)):
        return None
    return values[int(i)]


def load(postings_path: Path, skills_path: Path):
    P = json.loads(postings_path.read_text(encoding="utf-8"))
    S = json.loads(skills_path.read_text(encoding="utf-8"))
    df = pd.DataFrame(P["rows"], columns=P["columns"])
    df["source"] = df["source"].map(lambda i: look(P["sources"], i))
    df["field"] = df["field"].map(lambda i: look(P["fields"], i))
    df["type"] = df["type"].map(lambda i: look(P["types"], i))
    df["city"] = df["city"].map(lambda i: look(P["cities"], i))
    df["first"] = pd.to_datetime(df["first_seen"], errors="coerce")
    df["closed"] = pd.to_datetime(df["closed"], errors="coerce")
    sk = pd.DataFrame(S["rows"], columns=["id", "skills", "certs", "education"])
    sk["skills"] = sk["skills"].map(lambda xs: [S["skills"][int(i)] for i in xs])
    sk["education"] = sk["education"].map(lambda i: look(S["education"], i))
    return df, sk, S


def rq1(j, out):
    rows = []
    for fam, g in j.groupby("field"):
        n = len(g)
        if fam is None or n < MIN_GROUP:
            continue
        c = collections.Counter(s for xs in g["skills"] for s in set(xs))
        rows += [{"field": fam, "postings_with_skills": n, "skill": s, "share": round(k / n, 3)}
                 for s, k in c.most_common(8)]
    pd.DataFrame(rows).to_csv(out / "rq1_skill_share_by_field.csv", index=False)


def rq2(df, out):
    df.groupby(["field", "type"], dropna=False).size().rename("postings").reset_index() \
        .to_csv(out / "rq2_type_by_field.csv", index=False)


def rq2_location(df, out):
    d = df.dropna(subset=["city", "pay", "field", "source"]).copy()
    d = d[d["pay"] > 0]
    d["lp"] = np.log(d["pay"].astype(float))
    counts = d["city"].value_counts()
    cities = list(counts[counts >= MIN_GROUP + 10].index)  # 30 or more postings
    d = d[d["city"].isin(cities)]
    base = counts.index[0]  # largest city is the reference
    others = [c for c in cities if c != base]
    C = pd.get_dummies(d["city"], dtype=float)[others].values
    F = pd.get_dummies(d["field"], drop_first=True, dtype=float).values
    E = pd.get_dummies(d["source"], drop_first=True, dtype=float).values
    X = np.column_stack([np.ones(len(d)), C, F, E])
    y = d["lp"].values
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ beta
    XtX = np.linalg.inv(X.T @ X)
    V = XtX @ ((X * r[:, None] ** 2).T @ X) @ XtX * len(y) / (len(y) - X.shape[1])
    se = np.sqrt(np.diag(V))
    rows = []
    for i, c in enumerate(others, start=1):
        b = beta[i]
        rows.append({"city": c, "postings": int((d["city"] == c).sum()),
                     "vs_reference_pct": round((math.exp(b) - 1) * 100, 1),
                     "ci_low_pct": round((math.exp(b - 1.96 * se[i]) - 1) * 100, 1),
                     "ci_high_pct": round((math.exp(b + 1.96 * se[i]) - 1) * 100, 1)})
    pd.DataFrame(rows).sort_values("postings", ascending=False) \
        .to_csv(out / "rq2_location_pay.csv", index=False)
    return base


YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:or more\s*)?(?:years|yrs)\b", re.I)


def rq2_experience(descriptions: Path, sk: pd.DataFrame, out):
    """Stated years of experience from posting text (the published files have no such field).

    Only about 6% of postings state a number of years, so this is descriptive only.
    """
    rows = []
    for line in descriptions.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        ys = [int(m.group(1)) for m in YEARS.finditer(rec.get("description") or "")]
        ys = [y for y in ys if 0 <= y <= 30]
        rows.append({"id": rec["posting_id"], "years": max(ys) if ys else None})
    e = pd.DataFrame(rows)
    e["band"] = pd.cut(e["years"], [-1, 2, 5, 99], labels=["0-2 years", "3-5 years", "6+ years"]) \
        .astype(object).fillna("not stated")
    j = e.merge(sk, on="id", how="inner")
    out_rows = []
    for band, g in j.groupby("band"):
        n = len(g)
        out_rows.append({
            "band": band, "postings_with_skills": n,
            "postings_in_text": int((e["band"] == band).sum()),
            "mean_skill_tags": round(g["skills"].map(len).mean(), 2) if n else None,
            "share_leadership": round(g["skills"].map(lambda s: "Leadership" in s).mean(), 3) if n else None,
            "share_supervision": round(g["skills"].map(lambda s: "Supervision" in s).mean(), 3) if n else None,
        })
    pd.DataFrame(out_rows).to_csv(out / "rq2_experience.csv", index=False)


def rq3(j, out):
    jp = j[j["pay"].notna() & (j["pay"] > 0) & j["education"].notna()].copy()
    jp["lp"] = np.log(jp["pay"].astype(float))
    y = jp["lp"].values
    F = pd.get_dummies(jp["field"], drop_first=True, dtype=float).values
    E = pd.get_dummies(jp["source"], drop_first=True, dtype=float).values
    D = pd.get_dummies(jp["education"], drop_first=True, dtype=float).values
    counts = collections.Counter(s for xs in jp["skills"] for s in set(xs))
    res = []
    for s, n in counts.items():
        if n < MIN_GROUP or len(jp) - n < MIN_GROUP:
            continue
        x = jp["skills"].map(lambda xs: 1.0 if s in xs else 0.0).values
        X = np.column_stack([np.ones(len(jp)), x, F, E, D])
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        r = y - X @ beta
        XtX = np.linalg.inv(X.T @ X)
        V = XtX @ ((X * r[:, None] ** 2).T @ X) @ XtX * len(y) / (len(y) - X.shape[1])
        se, b = math.sqrt(V[1, 1]), beta[1]
        res.append({"skill": s, "postings_with_skill": int(n),
                    "association_pct": round((math.exp(b) - 1) * 100, 1),
                    "ci_low_pct": round((math.exp(b - 1.96 * se) - 1) * 100, 1),
                    "ci_high_pct": round((math.exp(b + 1.96 * se) - 1) * 100, 1),
                    "z": round(b / se, 2)})
    pd.DataFrame(res).sort_values("z", key=abs, ascending=False) \
        .to_csv(out / "rq3_skill_pay_associations.csv", index=False)


def rq4(df, out):
    opened = df.groupby(df["first"].dt.to_period("W")).size().rename("opened")
    closed = df.groupby(df["closed"].dt.to_period("W")).size().rename("closed")
    pd.concat([opened, closed], axis=1).fillna(0).astype(int) \
        .to_csv(out / "rq4_weekly_flow.csv")


def profiles(j):
    by = collections.defaultdict(list)
    for fam, xs in zip(j["field"], j["skills"]):
        if fam is not None:
            by[fam].append(set(xs))
    profile = {}
    rows = []
    for fam, sets in by.items():
        if len(sets) < MIN_GROUP:
            continue
        c = collections.Counter(s for st in sets for s in st)
        core = [(s, k / len(sets)) for s, k in c.most_common() if k / len(sets) >= CORE_SHARE]
        profile[fam] = [s for s, _ in core]
        rows += [{"job_family": fam, "postings_tagged": len(sets), "core_skill": s, "share": round(sh, 3)}
                 for s, sh in core]
    return profile, rows


def resume_gap(text: str, core: list[str], published: list[str]) -> tuple[list[str], list[str]]:
    lower = text.lower()
    have = set()
    for name in published:
        if re.search(r"(?<![A-Za-z])" + re.escape(name) + r"(?![A-Za-z])", text, re.I):
            have.add(name)
    for name, words in ALIASES.items():
        if any(w in lower for w in words):
            have.add(name)
    missing = [s for s in core if s not in have]
    return [s for s in core if s in have], missing


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--postings", type=Path, required=True)
    ap.add_argument("--skills", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("analysis/out"))
    ap.add_argument("--resume", type=Path, help="optional resume text file for the RQ5 gap check")
    ap.add_argument("--descriptions", type=Path, help="JSON lines with posting_id and description (for RQ2 experience)")
    ap.add_argument("--family", help="job family to check the resume against (required with --resume)")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    df, sk, S = load(args.postings, args.skills)
    j = df.merge(sk, on="id", how="inner")
    rq1(j, args.out)
    rq2(df, args.out)
    rq2_location(df, args.out)
    if args.descriptions:
        rq2_experience(args.descriptions, sk, args.out)
    rq3(j, args.out)
    rq4(df, args.out)
    profile, rows = profiles(j)
    pd.DataFrame(rows).to_csv(args.out / "rq5_role_profiles.csv", index=False)

    if args.resume:
        text = args.resume.read_text(encoding="utf-8")
        fam = args.family
        if fam is None or fam not in profile:
            ap.error(f"--family must be one of: {', '.join(sorted(profile))}")
        have, missing = resume_gap(text, profile[fam], S["skills"])
        pd.DataFrame([{"job_family": fam, "core_skills": len(profile[fam]), "covered": len(have),
                       "missing": "; ".join(missing)}]).to_csv(args.out / "rq5_resume_gap.csv", index=False)
        print(f"RQ5 gap vs {fam}: {len(have)}/{len(profile[fam])} core skills shown")
    print(f"wrote outputs to {args.out}")


if __name__ == "__main__":
    main()
