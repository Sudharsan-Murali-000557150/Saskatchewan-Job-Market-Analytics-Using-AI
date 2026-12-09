# Power BI dashboard

A Power BI version of the job market dashboard, built from the same published data as the GitHub Pages dashboard (`dashboard/`). It covers the proposal's requirement for a Power BI dashboard.

Power BI Desktop runs on Windows only, so the `.pbix` file is built on your machine, not in this repo. This folder holds the data export and the measures to load into it.

## 1. Export the tables

Get `postings.json` and `skills.json` from the GitHub Pages site (`data/`) or from `dashboard/build_data.py`, then:

```bash
python powerbi/export_powerbi_tables.py --postings data/postings.json --skills data/skills.json --out powerbi/data
```

This writes a star schema: `fact_postings` (one row per posting), dimension tables for employer, family, city, employment type, skill and education, and two bridge tables for skills and certifications.

## 2. Load the tables in Power BI Desktop

1. Home > Get data > Text/CSV, and load each CSV in `powerbi/data/`.
2. In Power Query, set these column types: `first_seen`, `closed_date`, `closing_date` to Date; `hourly_pay` to Decimal number; the `*_key` columns to Whole number.
3. Model view, create these relationships (all one-to-many, filter from the dimension):
   - `dim_employer[employer_key]` to `fact_postings[employer_key]`
   - `dim_family[family_key]` to `fact_postings[family_key]`
   - `dim_city[city_key]` to `fact_postings[city_key]`
   - `dim_type[type_key]` to `fact_postings[type_key]`
   - `dim_education[education_key]` to `fact_postings[education_key]`
   - `fact_postings[posting_id]` to `bridge_posting_skill[posting_id]`, filter from the fact table
   - `dim_skill[skill_key]` to `bridge_posting_skill[skill_key]`
   - `fact_postings[posting_id]` to `bridge_posting_cert[posting_id]`, filter from the fact table
   - `dim_cert[cert_key]` to `bridge_posting_cert[cert_key]`
4. Home > New measure: paste each measure from `measures.dax`.

## 3. Pages (matching the GitHub Pages dashboard)

| Page | Visuals |
|---|---|
| Overview | Cards: Open postings, Median hourly pay, Pay coverage, Avg days listed. Line: Postings by first_seen (weekly). Slicers: employer, family, period |
| Where the openings are | Bars: Open postings by employer; by family; top 10 cities; by employment type |
| Pay | Bars or range: Median hourly pay by family and by employer (with Pay P25 and Pay P75 in a tooltip). Note: "Pay is advertised, and mostly set by grade" |
| How long postings stay up | Bars: Avg days listed by employer. Table: Closing in 14 days, sorted by closing_date |
| Skills employers ask for | Bars: Skill share (dim_skill[skill_name] on the axis, top 12 by Skill postings). Slicers: family, employer. Second bars: certifications. Bars: education (Education stated share) |
| Postings table | Table of open postings: title, employer, city, type, hourly pay, closing_date, job_url |

## 4. Refresh

Power BI Desktop uses the CSV files as they are. To update, re-run the export script on new `data/` files, then Home > Refresh. Power BI Service refresh would need the CSVs on a shared location; that is outside the course scope.

## Limits to show on the report

- Pay appears on about 96% of tracked postings (9,009 of 9,355), but the figures are advertised pay, not realized pay, and mostly set by grade. Pay differences are associations, not skill premiums.
- Skill tags come from a keyword list with no measured precision.
- Tracking started on 10 October 2026 (about nine weeks), so trends are short.
- Postings measure advertised demand, not hires.
