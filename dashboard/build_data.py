"""Builds the dashboard's data files from MongoDB.

GitHub Pages only serves static files, so the page can't query MongoDB itself (that would
put the connection string in public JavaScript). This script runs in GitHub Actions with the
MONGODB_URI secret and writes small JSON files that are published next to the page:

    postings.json   every posting the scraper has seen (open and closed), public fields only
    skills.json     skills / certifications / education per posting from the NLP step
    model.json      the latest model comparison results
    meta.json       when the data was built and how the last scrape went

Usage:  MONGODB_URI=... python dashboard/build_data.py --out site/data
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from pymongo import MongoClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sk-jobs-pipeline"))
from sk_analytics import add_hourly_pay, assign_field  # noqa: E402

POSTING_FIELDS = ["Source", "Job_Title", "Category", "Job_Function", "City", "Employment_Type_Standardized",
                  "Salary_Min", "Salary_Max", "Salary_Unit", "Closing_Date", "Job_URL",
                  "status", "first_seen", "closed_date"]
EDUCATION_ORDER = ["High school", "Certificate / Trade", "Diploma", "Bachelor's", "Master's", "Doctorate"]


def _day(value) -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value)[:10]
    return text if len(text) == 10 and text[4] == "-" else None


def _clean(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if hasattr(value, "item"):
        value = value.item()
    return value


def _index(values) -> tuple[list[str], dict[str, int]]:
    names = sorted({str(v) for v in map(_clean, values) if v not in (None, "")})
    return names, {name: i for i, name in enumerate(names)}


def build_postings(db) -> tuple[dict, pd.DataFrame]:
    docs = list(db["postings"].find({}, {f: 1 for f in POSTING_FIELDS}))
    df = pd.DataFrame(docs).rename(columns={"_id": "Record_ID"})
    for col in POSTING_FIELDS:
        if col not in df:
            df[col] = None
    df = add_hourly_pay(df)
    df["Field"] = [assign_field(t, c, f) for t, c, f in zip(df["Job_Title"], df["Category"], df["Job_Function"])]
    df["Type"] = df["Employment_Type_Standardized"].map(lambda t: str(t).strip() if _clean(t) else None)
    df["City"] = df["City"].map(lambda c: str(c).strip().title() if _clean(c) else None)
    df["Source"] = df["Source"].map(lambda v: str(v) if _clean(v) else None)
    df = df.sort_values("Record_ID").reset_index(drop=True)

    sources, s_ix = _index(df["Source"])
    fields, f_ix = _index(df["Field"])
    types, t_ix = _index(df["Type"])
    cities, c_ix = _index(df["City"])
    rows = []
    for r in df.itertuples(index=False):
        is_open = r.status == "open"
        pay = _clean(r.Hourly_Equiv)
        rows.append([
            r.Record_ID, _clean(r.Job_Title), s_ix.get(r.Source), f_ix.get(r.Field),
            c_ix.get(r.City), t_ix.get(r.Type), round(pay, 2) if pay is not None else None,
            _day(r.first_seen), None if is_open else (_day(r.closed_date) or _day(r.first_seen)),
            _day(r.Closing_Date), _clean(r.Job_URL) if is_open else None,
        ])
    return {
        "columns": ["id", "title", "source", "field", "city", "type", "pay", "first_seen", "closed", "closing", "url"],
        "sources": sources, "fields": fields, "types": types, "cities": cities, "rows": rows,
    }, df


def build_skills(nlp_db) -> dict:
    cols = {"_id": 0, "Record_ID": 1, "Skills": 1, "Certifications": 1, "Education_Required": 1, "last_seen": 1}
    feats = list(nlp_db["posting_features"].find({}, cols))
    if not feats:
        return {"snapshot": None, "postings": 0, "skills": [], "certs": [], "education": EDUCATION_ORDER, "rows": []}
    as_list = lambda v: [str(x) for x in v] if isinstance(v, (list, tuple)) else []
    skills, sk_ix = _index(s for f in feats for s in as_list(f.get("Skills")))
    certs, ce_ix = _index(c for f in feats for c in as_list(f.get("Certifications")))
    ed_ix = {e: i for i, e in enumerate(EDUCATION_ORDER)}
    rows = [[f["Record_ID"], [sk_ix[s] for s in as_list(f.get("Skills"))],
             [ce_ix[c] for c in as_list(f.get("Certifications"))], ed_ix.get(f.get("Education_Required"))]
            for f in feats if f.get("Record_ID")]
    snapshot = max((d for d in (_day(f.get("last_seen")) for f in feats) if d), default=None)
    return {"snapshot": snapshot, "postings": len(rows), "skills": skills, "certs": certs,
            "education": EDUCATION_ORDER, "rows": rows}


def build_model(nlp_db) -> dict:
    """For each model version, each model's results from the newest run where it answered every posting."""
    runs = list(nlp_db["model_eval_runs"].find({}, {"_id": 0}).sort("created_at", -1))
    versions = {v["model_version"]: v for v in nlp_db["model_versions"].find({}, {"_id": 0})}
    out = []
    for version in sorted({r.get("model_version", "model-v1") for r in runs}, reverse=True):
        chosen, by_field, fields, latest = {}, {}, {}, None
        for run in (r for r in runs if r.get("model_version", "model-v1") == version):
            latest = latest or run
            complete = [row for row in run.get("overall", []) if row.get("n") == run.get("eval_postings")]
            for row in complete:
                name = row["model"]
                if name in chosen:
                    continue
                chosen[name] = {k: _clean(v) for k, v in row.items()}
                for frow in run.get("skills_f1_by_field", []):
                    group = frow.get("field_group")
                    fields.setdefault(group, frow.get("n"))
                    by_field.setdefault(group, {})[name] = _clean(frow.get(name))
        if not chosen:
            continue
        train = versions.get(version, {})
        out.append({
            "model_version": version,
            "eval_postings": latest.get("eval_postings"),
            "train_examples": latest.get("train_examples") or train.get("train_examples"),
            "train_minutes": train.get("train_minutes"),
            "updated": _day(latest.get("created_at")),
            "models": list(chosen.values()),
            "by_field": [{"field": f, "n": fields[f], "scores": by_field[f]} for f in fields],
        })
    return {"versions": out}


def build_meta(db, postings: pd.DataFrame) -> dict:
    run = db["runs"].find_one({"test_run": {"$ne": True}}, {"_id": 0}, sort=[("started_at", -1)])
    last = None
    if run:
        last = {"run_date": _day(run.get("run_date")), "open_postings": _clean(run.get("open_postings")),
                "sources_ok": run.get("sources_ok", []), "sources_failed": run.get("sources_failed", []),
                "duration_min": round((run.get("duration_s") or 0) / 60, 1)}
    seen = [d for d in postings["first_seen"].map(_day) if d]
    return {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tracking_start": min(seen) if seen else None, "last_run": last,
            "open_postings": int((postings["status"] == "open").sum()), "total_postings": int(len(postings))}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("site/data"))
    args = parser.parse_args()

    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        sys.exit("MONGODB_URI is not set")
    client = MongoClient(uri, serverSelectionTimeoutMS=30000)
    db = client[os.environ.get("MONGODB_DB", "sk_jobs")]
    nlp_db = client[os.environ.get("MONGODB_NLP_DB", "sk_jobs_nlp")]

    postings, df = build_postings(db)
    outputs = {"postings.json": postings, "skills.json": build_skills(nlp_db),
               "model.json": build_model(nlp_db), "meta.json": build_meta(db, df)}
    client.close()

    args.out.mkdir(parents=True, exist_ok=True)
    for name, data in outputs.items():
        path = args.out / name
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"{path}: {path.stat().st_size / 1024:,.0f} KB")
    print(f"{outputs['meta.json']['open_postings']:,} open of {len(df):,} postings; "
          f"skills snapshot {outputs['skills.json']['snapshot']}; "
          f"{len(outputs['model.json']['versions'])} model version(s)")


if __name__ == "__main__":
    main()
