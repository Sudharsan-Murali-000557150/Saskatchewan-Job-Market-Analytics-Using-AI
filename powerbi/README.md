# Power BI dashboard

A Power BI version of the job market dashboard, built from the same published data as the GitHub Pages dashboard (`dashboard/`). It covers the proposal's requirement for a Power BI dashboard.

Power BI Desktop runs on Windows only, so the `.pbix` file is built on your machine, not in this repo. This folder holds the data export and the measures to load into it.

## 1. Create the three queries

The model reads the published JSON directly, so there is no export step.

1. Power BI Desktop: Home > Get data > Blank query, then Home > Advanced Editor.
2. Paste the first block of `powerbi/queries.m`, click Done, and rename the query `fact_postings`.
3. Repeat for `bridge_posting_skill` and `bridge_posting_cert`.
4. If Power BI asks for credentials on the web source, choose Anonymous and Connect.
5. Close & Apply.

Power BI detects the relationships on `posting_id`: each bridge is many-to-one into `fact_postings`.

## 2. Measures

Home > New measure (on `fact_postings`), one at a time, from `powerbi/measures.dax`. Set `pay` to Decimal number first (Column tools > Data type) so the median and percentile measures work.

## 3. Pages (as built)

| Page | Visuals |
|---|---|
| Page 1 | KPI cards: Postings, Open postings, Median hourly pay, Avg days listed, Closing in 14 days. Postings by field (column). Median hourly pay by field |
| Page 2 | Open postings by field and by city. Slicers for field and source |
| Page 3 | Pay by field: Median, Pay P25 and Pay P75 |
| Page 4 | Avg days listed by field. Closing in 14 days. Line of new postings by first_seen_new (month). first_seen_new leaves out the backfill week (postings open on or before 16 October 2026) |
| Page 5 | Skill share by skill_name, top 12 (visual filter), percentage format |
| Page 6 | Table of postings: title, source, city, pay, closing_date, job_url |

Finished layout is in the saved .pbix. Every chart has a takeaway title. Page 3 pay is horizontal bars sorted by median. Still open: spacing between the slicers and charts on Page 2.

## 4. Refresh

Power BI Desktop reads the published JSON when it refreshes. To update, Home > Refresh. Scheduled refresh in Power BI Service needs a gateway or a licence check; that is outside the course scope.

The saved file is `Job_Market_Dashboard.pbix` (kept out of the repo, since it is a binary file).

## Limits to show on the report

- Pay appears on about 96% of tracked postings (9,009 of 9,355), but the figures are advertised pay, not realized pay, and mostly set by grade. Pay differences are associations, not skill premiums.
- Skill tags come from a keyword list with no measured precision.
- Tracking started on 10 October 2026 (about nine weeks), so trends are short.
- Postings measure advertised demand, not hires.
