"""Export open postings from MongoDB into the JSON Lines format the matcher reads.

Reads sk_jobs.postings (the scraper's collection) and writes one JSON object per line:
    posting_id, title, description, employer, job_family, source, status, url, closing_date, posting_date

Usage (from sk-jobs-pipeline/):
    python matcher/export_matcher_postings.py                  # open postings only
    python matcher/export_matcher_postings.py --all            # open and closed
    python matcher/export_matcher_postings.py --out data/postings.jsonl

Needs MONGODB_URI (environment variable or a .env file), the same as the pipeline.
The output goes to sk-jobs-pipeline/data/, which is gitignored, so postings are not committed.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PIPELINE = os.path.dirname(HERE)
sys.path.insert(0, PIPELINE)  # for sk_analytics

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(PIPELINE, ".env"))
except ImportError:
    pass

from pymongo import MongoClient  # noqa: E402
from sk_analytics import assign_field  # noqa: E402

DESC_FIELDS = ["Description", "Responsibilities", "Qualifications"]


def build_description(doc):
    parts = []
    for f in DESC_FIELDS:
        value = doc.get(f)
        if isinstance(value, str) and value.strip():
            parts.append(value.strip())
    return "\n".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(PIPELINE, "data", "postings.jsonl"))
    ap.add_argument("--all", action="store_true", help="include closed postings too")
    args = ap.parse_args()

    uri = os.environ.get("MONGODB_URI")
    if not uri:
        sys.exit("MONGODB_URI is not set (environment variable or .env file)")
    db_name = os.environ.get("MONGODB_DB", "sk_jobs")

    client = MongoClient(uri, serverSelectionTimeoutMS=20000)
    client.admin.command("ping")
    coll = client[db_name]["postings"]

    query = {} if args.all else {"status": "open"}
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    count = 0
    with open(args.out, "w", encoding="utf-8") as out:
        for doc in coll.find(query):
            row = {
                "posting_id": str(doc["_id"]),
                "title": doc.get("Job_Title") or "",
                "description": build_description(doc),
                "employer": doc.get("Organization") or "unknown",
                "job_family": assign_field(
                    job_title=doc.get("Job_Title"),
                    category=doc.get("Category"),
                    job_function=doc.get("Job_Function"),
                ),
                "source": doc.get("Source") or "",
                "status": doc.get("status") or "",
                "url": doc.get("Job_URL") or "",
                "closing_date": doc.get("Closing_Date") or "",
                "posting_date": doc.get("Posting_Date") or "",
            }
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            count += 1
    print(f"wrote {count} postings to {args.out} (query: {query or 'all'})")


if __name__ == "__main__":
    main()
