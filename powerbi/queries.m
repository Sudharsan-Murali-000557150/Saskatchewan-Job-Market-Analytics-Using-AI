// Power Query (M) for the Saskatchewan job market report, as built in Power BI Desktop.
// Each block is one blank query: Home > Get data > Blank query > Advanced Editor > paste > Done.
// Name the queries exactly: fact_postings, bridge_posting_skill, bridge_posting_cert.
// They read the published JSON, so no CSV export is needed.

// ---- fact_postings ----
let
Base = "https://sudharsan-murali-000557150.github.io/Saskatchewan-Job-Market-Analytics-Using-AI/data/",
P = Json.Document(Web.Contents(Base & "postings.json")),
T0 = Table.FromRows(P[rows], P[columns]),
Lk = (lst, i) => if i = null then null else lst{i},
T1 = Table.TransformColumns(T0, {
{"source", each Lk(P[sources], _), type text},
{"field", each Lk(P[fields], _), type text},
{"city", each Lk(P[cities], _), type text},
{"type", each Lk(P[types], _), type text},
{"first_seen", each if _ = null then null else Date.FromText(_), type date},
{"closed", each if _ = null then null else Date.FromText(_), type date},
{"closing", each if _ = null then null else Date.FromText(_), type date}
}),
T2 = Table.AddColumn(T1, "status", each if [closed] = null then "open" else "closed", type text),
T3 = Table.RenameColumns(T2, {{"id", "posting_id"}, {"closed", "closed_date"}, {"closing", "closing_date"}, {"url", "job_url"}}),
// first_seen_new: blank for postings already open when tracking began (the backfill week),
// so the weekly line starts from genuinely new postings.
T4 = Table.AddColumn(T3, "first_seen_new", each if [first_seen] = null or [first_seen] <= #date(2026, 10, 16) then null else [first_seen], type date),
T5 = Table.SelectColumns(T4, {"posting_id", "title", "source", "field", "city", "type", "pay", "first_seen", "first_seen_new", "closed_date", "closing_date", "job_url", "status"}),
T6 = Table.TransformColumnTypes(T5, {{"pay", type number}})
in
T6

// ---- bridge_posting_skill ----
let
Base = "https://sudharsan-murali-000557150.github.io/Saskatchewan-Job-Market-Analytics-Using-AI/data/",
S = Json.Document(Web.Contents(Base & "skills.json")),
T0 = Table.FromRows(S[rows], {"posting_id", "skill_ids", "cert_ids", "education_id"}),
T1 = Table.SelectColumns(T0, {"posting_id", "skill_ids"}),
T2 = Table.ExpandListColumn(T1, "skill_ids"),
T3 = Table.SelectRows(T2, each [skill_ids] <> null),
T4 = Table.AddColumn(T3, "skill_name", each S[skills]{[skill_ids]}, type text),
T5 = Table.SelectColumns(T4, {"posting_id", "skill_name"})
in
T5

// ---- bridge_posting_cert ----
let
Base = "https://sudharsan-murali-000557150.github.io/Saskatchewan-Job-Market-Analytics-Using-AI/data/",
S = Json.Document(Web.Contents(Base & "skills.json")),
T0 = Table.FromRows(S[rows], {"posting_id", "skill_ids", "cert_ids", "education_id"}),
T1 = Table.SelectColumns(T0, {"posting_id", "cert_ids"}),
T2 = Table.ExpandListColumn(T1, "cert_ids"),
T3 = Table.SelectRows(T2, each [cert_ids] <> null),
T4 = Table.AddColumn(T3, "cert_name", each S[certs]{[cert_ids]}, type text),
T5 = Table.SelectColumns(T4, {"posting_id", "cert_name"})
in
T5
