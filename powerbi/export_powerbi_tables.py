"""Export the published dashboard data as a star schema for Power BI.

Reads postings.json and skills.json (from dashboard/build_data.py, or downloaded from the
GitHub Pages site under data/) and writes CSV tables for Power BI Desktop:

    fact_postings.csv         one row per posting (open and closed)
    dim_employer.csv          employer (source) key and name
    dim_family.csv            job family key and name
    dim_city.csv              city key and name
    dim_type.csv              employment type key and name
    dim_skill.csv             skill key and name (from the NLP step)
    bridge_posting_skill.csv  posting to skill, many-to-many
    dim_cert.csv              certification key and name
    bridge_posting_cert.csv   posting to certification, many-to-many
    dim_education.csv         education level key, name and order

Usage:
    python powerbi/export_powerbi_tables.py --postings data/postings.json --skills data/skills.json --out powerbi/data

Keys are integers. Dates are ISO strings (yyyy-mm-dd) so Power BI can parse them. Pay is the
hourly equivalent of the advertised salary; blank when the posting has no usable salary.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import pandas as pd


def look(values, i):
    if i is None or (isinstance(i, float) and math.isnan(i)):
        return None
    return values[int(i)]


def dim(names: list[str], key: str, label: str) -> pd.DataFrame:
    return pd.DataFrame({key: range(1, len(names) + 1), label: names})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--postings", type=Path, required=True)
    ap.add_argument("--skills", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("powerbi/data"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    P = json.loads(args.postings.read_text(encoding="utf-8"))
    S = json.loads(args.skills.read_text(encoding="utf-8"))
    cols = P["columns"]  # id, title, source, field, city, type, pay, first_seen, closed, closing, url
    raw = pd.DataFrame(P["rows"], columns=cols)

    def keyed(values, label):
        return dim(values, f"{label}_key", label)

    employers = list(P["sources"])
    families = list(P["fields"])
    cities = list(P["cities"])
    types = list(P["types"])
    skills = list(S["skills"])
    certs = list(S["certs"])
    educations = list(S["education"])

    fact = pd.DataFrame({
        "posting_id": raw["id"],
        "title": raw["title"],
        "employer_key": raw["source"].map(lambda i: None if look(employers, i) is None else int(i) + 1),
        "family_key": raw["field"].map(lambda i: None if look(families, i) is None else int(i) + 1),
        "city_key": raw["city"].map(lambda i: None if look(cities, i) is None else int(i) + 1),
        "type_key": raw["type"].map(lambda i: None if look(types, i) is None else int(i) + 1),
        "hourly_pay": raw["pay"].round(2),
        "status": raw["closed"].map(lambda v: "closed" if isinstance(v, str) else "open"),
        "first_seen": raw["first_seen"].map(lambda v: v[:10] if isinstance(v, str) else None),
        "closed_date": raw["closed"].map(lambda v: v[:10] if isinstance(v, str) else None),
        "closing_date": raw["closing"].map(lambda v: v[:10] if isinstance(v, str) else None),
        "job_url": raw["url"].where(raw["closed"].isna(), None),
    })
    keyed(employers, "employer").rename(columns={"employer": "employer_name"}).to_csv(args.out / "dim_employer.csv", index=False)
    keyed(families, "family").rename(columns={"family": "family_name"}).to_csv(args.out / "dim_family.csv", index=False)
    keyed(cities, "city").rename(columns={"city": "city_name"}).to_csv(args.out / "dim_city.csv", index=False)
    keyed(types, "type").rename(columns={"type": "type_name"}).to_csv(args.out / "dim_type.csv", index=False)
    dim(skills, "skill_key", "skill_name").to_csv(args.out / "dim_skill.csv", index=False)
    pd.DataFrame({"education_key": range(1, len(educations) + 1), "education_name": educations,
                  "education_order": range(1, len(educations) + 1)}).to_csv(args.out / "dim_education.csv", index=False)

    pairs_s, pairs_c, pairs_e = [], [], []
    for rid, skill_ids, cert_ids, edu in S["rows"]:
        pairs_s += [(rid, int(i) + 1) for i in skill_ids]
        pairs_c += [(rid, int(i) + 1) for i in cert_ids]
    dim(certs, "cert_key", "cert_name").to_csv(args.out / "dim_cert.csv", index=False)
    pd.DataFrame(pairs_s, columns=["posting_id", "skill_key"]).to_csv(args.out / "bridge_posting_skill.csv", index=False)
    pd.DataFrame(pairs_c, columns=["posting_id", "cert_key"]).to_csv(args.out / "bridge_posting_cert.csv", index=False)

    # education per posting goes into the fact table so a single key is used
    edu_by_id = {rid: (None if edu is None or (isinstance(edu, float) and math.isnan(edu)) else int(edu) + 1)
                 for rid, _s, _c, edu in S["rows"]}
    fact["education_key"] = fact["posting_id"].map(edu_by_id)
    for key in ["employer_key", "family_key", "city_key", "type_key", "education_key"]:
        fact[key] = fact[key].astype("Int64")  # whole numbers, blanks kept
    fact.to_csv(args.out / "fact_postings.csv", index=False)

    print(f"postings {len(fact)}, skill links {len(pairs_s)}, cert links {len(pairs_c)}, written to {args.out}")


if __name__ == "__main__":
    main()
