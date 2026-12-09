# Analyses

Scripts for the research questions in the capstone proposal. They run on the public data files the dashboard publishes (`postings.json`, `skills.json`), so they need no database access.

```bash
pip install pandas numpy
python analysis/dashboard_analyses.py --postings data/postings.json --skills data/skills.json --out analysis/out
python analysis/dashboard_analyses.py --postings data/postings.json --skills data/skills.json --out analysis/out \
    --resume my_resume.txt --family Healthcare
```

Get the two files from `dashboard/build_data.py` (needs `MONGODB_URI`) or from the dashboard site under `data/`.

| Output | Research question |
|---|---|
| `rq1_skill_share_by_field.csv` | RQ1: skills requested by job family |
| `rq2_type_by_field.csv` | RQ2: employment-type mix by family |
| `rq2_location_pay.csv` | RQ2: pay by city vs the largest city, controlled for family and employer |
| `rq2_experience.csv` | RQ2: skill tags by stated years of experience (needs `--descriptions`, a JSON lines file with `posting_id` and `description`; about 6% of postings state years) |
| `rq3_skill_pay_associations.csv` | RQ3: skill associations with log hourly pay, controlled for family, employer and education |
| `rq4_weekly_flow.csv` | RQ4: postings opened and closed per week |
| `rq5_role_profiles.csv` | RQ5 (prototype): core skills per family |
| `rq5_resume_gap.csv` | RQ5 (prototype): core skills a resume does not show |

Limits: skill tags come from a keyword list and have no measured precision. Pay results are associations, not skill premiums, because the data has no grade, experience or union-scale variable. RQ5 is a prototype: the core skills are mostly soft skills and the resume check is keyword-based.
