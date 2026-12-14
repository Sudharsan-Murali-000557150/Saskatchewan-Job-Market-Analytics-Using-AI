# Saskatchewan Job Market Analytics Using AI

PROJ 613 capstone, Saskatchewan Polytechnic. Every morning, a scraper collects job postings from nine Saskatchewan public-sector career sites and stores them in MongoDB Atlas, along with a full history of when each posting opened and closed. Notebooks then profile the data, extract skills and requirements, and explore the job market. A fine-tuned Qwen 2.5 3B model turns a posting into structured requirements, as the first step towards matching resumes to jobs.

```
Career sites ──► Scraper (GitHub Actions, daily) ──► MongoDB Atlas: sk_jobs
                                                        │
              Profiling + NLP notebooks ◄───────────────┘
                        │
                        ▼
              MongoDB Atlas: sk_jobs_nlp ──► EDA notebook
                        │
                        ▼
              Fine-tuning on Colab (QLoRA) ──► GGUF ──► Ollama on a laptop
```

**Live dashboard:** https://sudharsan-murali-000557150.github.io/Saskatchewan-Job-Market-Analytics-Using-AI/

## Sources

| Source | Platform |
|---|---|
| Government of Saskatchewan | Oracle HCM |
| Saskatchewan Health Authority (SHA) | Oracle HCM |
| SaskPower | SAP SuccessFactors |
| SaskTel | SAP SuccessFactors |
| SaskEnergy | Workday |
| SGI / SGI CANADA | Workday |
| SaskWater | WordPress + PDF postings |
| Saskatchewan Liquor and Gaming Authority | ApplyToJob (JazzHR) |
| Lotteries and Gaming Saskatchewan | Careers page + PDF postings |

Only each employer's public careers page is configured. API hosts, job boards and posting links are discovered at run time. SHA accounts for about 90% of all postings, so analyses and the model training data control for that imbalance.

## Repository layout

```
.github/workflows/daily-scrape.yml   daily scrape at 5:47 AM Saskatchewan time
.github/workflows/dashboard.yml      rebuilds and publishes the dashboard after each scrape
analysis/                            research-question analyses run on the published data (see Analyses)
dashboard/                           the GitHub Pages dashboard (static HTML/CSS/JS + build_data.py)
Docs/                                logic flowcharts (scraper, MongoDB, NLP), labeling guide, matcher results, labelled pairs
export_postings.py                   dump every MongoDB collection to local JSON
powerbi/                             Power BI export script, DAX measures and Power Query (see Power BI)
sk-jobs-pipeline/
  sk_jobs_scraper.py                 the scraper (all nine sources)
  sk_analytics.py                    shared rules: job field from title/category, hourly-equivalent pay
  mongo_store.py                     MongoDB writes: upserts, closures, change log, run log
  sk_jobs_profiling.ipynb            data profile, city review, quality flags, job families, reposts
  job_postings_nlp_1_skills.ipynb    text cleaning and skill / education / experience extraction
  eda_analysis_clean.ipynb           exploratory analysis and charts
  app/app.py                         Streamlit resume-matcher page
  matcher/                           resume matcher: baseline, options, pair builder, evaluation
  Models/
    Model_Training_and_Finetuning.ipynb   QLoRA fine-tuning and evaluation (runs on Colab)
    Model_Comparison.ipynb            trains model-v2 on a saved split, then compares it with base Qwen, Gemini and Claude (Colab)
    ModelFile                         Ollama model definition
    test_model.py                     run the local model on a posting
    posting.txt                       sample posting for test_model.py
  .streamlit/config.toml             Streamlit settings
  requirements.txt
```

Local-only files (gitignored): `.env`, `sk-jobs-pipeline/data/` (postings, resumes and pairs created by the commands below), and model weights (`*.gguf`, `*.safetensors`, the LoRA zip), which are attached to GitHub Releases instead.

## How it runs

The GitHub Action runs `sk_jobs_scraper.py` every day. You can also start it from the **Actions** tab with **Run workflow**, and optionally cap the postings per source for a quick test. When the repository secret `MONGODB_URI` is set, each run:

- upserts every listed posting into `sk_jobs.postings`, keyed on `Record_ID`, with `first_seen` and `last_seen` dates;
- marks postings that have disappeared from their site as `closed`, unless the crawl looks partial;
- logs changes to salary, closing date and other tracked fields in `posting_changes`, and a run summary in `runs`;
- uploads that day's CSVs as a run artifact, kept for 14 days. CSVs are no longer committed to the repo.

Test runs (`--max-jobs`) write to `sk_jobs_test`, so they never touch the real data. See [Docs/mongodb_logic.md](Docs/mongodb_logic.md) for the details.

### MongoDB databases

| Database | Collections | Written by |
|---|---|---|
| `sk_jobs` | `postings`, `raw_postings`, `posting_changes`, `runs` | scraper (daily) |
| `sk_jobs_nlp` | `posting_features`, `skill_taxonomy`, `skill_counts`, `nlp_runs` | NLP notebook |
| `sk_jobs_nlp` | `profile_*` (job families, quality flags, reposts, ...) | profiling notebook |

## Run locally

```bash
cd sk-jobs-pipeline
pip install -r requirements.txt
```

Set your Atlas connection string as an environment variable in the terminal you run things from (or before starting Jupyter or VS Code):

```bash
export MONGODB_URI="mongodb+srv://..."        # macOS / Linux
$env:MONGODB_URI="mongodb+srv://..."          # Windows PowerShell
```

`export_postings.py` and the EDA notebook can also read it from a gitignored `.env` file (`MONGODB_URI=mongodb+srv://...`). The profiling and NLP notebooks ask for it in a hidden prompt if it isn't set.

Then:

```bash
python sk_jobs_scraper.py --max-jobs 20            # quick test, writes to sk_jobs_test
python sk_jobs_scraper.py --sources sgi slga       # selected sources only
python sk_jobs_scraper.py                          # full crawl
```

Each run also writes that day's raw, clean and master CSVs to `data/` (gitignored). Without `MONGODB_URI`, the open/closed history is kept in CSVs there too.

### Notebooks

Run them in this order. Each one reads from MongoDB when `MONGODB_URI` is set.

1. `sk_jobs_profiling.ipynb`: writes the `profile_*` tables to `sk_jobs_nlp`
2. `job_postings_nlp_1_skills.ipynb`: writes `posting_features` and the skill tables to `sk_jobs_nlp`
3. `eda_analysis_clean.ipynb`: reads `sk_jobs.postings` (falls back to CSVs in `data/` if `MONGODB_URI` is not set)

## Dashboard

[https://sudharsan-murali-000557150.github.io/Saskatchewan-Job-Market-Analytics-Using-AI/](https://sudharsan-murali-000557150.github.io/Saskatchewan-Job-Market-Analytics-Using-AI/) shows open postings over time, new vs closed per week, openings by employer, field, city and employment type, pay by field and employer, how long postings stay listed, the skills and certifications employers ask for, the model results, and a searchable table of open postings. Filters for employer, job field and period apply to every chart.

GitHub Pages only serves static files, so the page never talks to MongoDB. After each successful daily scrape, `.github/workflows/dashboard.yml` runs `dashboard/build_data.py` with the `MONGODB_URI` secret, writes small JSON files (public posting fields and summaries only) and publishes them with the page.

To preview locally:

```bash
python dashboard/build_data.py --out dashboard/data      # needs MONGODB_URI
python -m http.server -d dashboard 8000                  # then open http://localhost:8000
```

Skills come from `sk_jobs_nlp.posting_features`, so they reflect the last time the NLP notebook ran; the page shows that snapshot date.

## The model

`Models/Model_Training_and_Finetuning.ipynb` fine-tunes `Qwen2.5-3B-Instruct` with QLoRA (Unsloth) on a free Colab T4 GPU. The Atlas connection string goes in Colab Secrets as `MONGO_URI`. Given a posting, the model returns JSON: skills, certifications, education and experience. To keep it from favouring healthcare, training is capped at 250 examples per job field, and results are reported per field.

First version (`model-v1`), measured on held-out postings:

| Measure | Base Qwen 2.5 3B | Fine-tuned |
|---|---|---|
| Valid JSON | 0.93 | 1.00 |
| Skills F1 | 0.26 | 0.85 |
| Experience level | 0.60 | 0.93 |
| Education | 0.03 | 0.90 |

These scores measure agreement with the NLP notebook's rule-based labels, not a human-checked answer key.

`Models/Model_Comparison.ipynb` trains **model-v2** with the same recipe, on a split that can always be rebuilt: postings are sorted by `Record_ID`, near-identical postings are kept on the same side, and every posting's train/test label is saved to `sk_jobs_nlp.model_splits`. (model-v1's test set can't be recovered, because its split depended on the order MongoDB returned postings in.) It then scores model-v2, the base model, Gemini 4 Hydrogen and Claude Sonnet 5.5 on the same held-out postings and saves the results to `sk_jobs_nlp.model_evals` and `model_eval_runs`.

### Run the model locally

The model files are too large for Git, so they are attached to a GitHub Release:

1. Download `Qwen2.5-3B-Instruct.Q4_K_M.gguf` (about 1.8 GB) from [Releases → model-v1](https://github.com/Sudharsan-Murali-000557150/Saskatchewan-Job-Market-Analytics-Using-AI/releases/tag/model-v1) into `sk-jobs-pipeline/Models/`. Despite the name, this is the fine-tuned model: Unsloth names the export after the base model.
2. Install [Ollama](https://ollama.com), then:

```bash
cd sk-jobs-pipeline/Models
ollama create sk-jobs-qwen -f ModelFile
python test_model.py posting.txt
```

`lora_sk_jobs.zip` in the same release holds just the LoRA adapter, for further training or re-exporting.

## Resume matcher

`sk-jobs-pipeline/matcher/` holds the resume-to-posting matcher and its evaluation. Plan and labeling guide: [Docs/labeling_guide.md](Docs/labeling_guide.md).

The matcher ranks postings by TF-IDF cosine similarity to the resume text (the baseline). Options: rebalance scores within each job family, cap results per employer (to counter the Health Authority share), ignore words common to most postings, and boost postings whose titles match the resume. The baseline is what `evaluate.py` grades; the options are compared against it, not tuned on the labels.

Results and limitations: [Docs/resume_matcher_results.md](Docs/resume_matcher_results.md). Fine-tuned model comparison: `sk-jobs-pipeline/Models/Model_Comparison.ipynb` (run on Colab).

Run from `sk-jobs-pipeline/`. On Windows, use `python` instead of `python3`, and `\` in paths.

```bash
pip install -r requirements.txt
python matcher/generate_resumes.py                          # 84 synthetic resumes -> data/resumes/ (fictional, seeded)
python matcher/export_matcher_postings.py                   # open postings from sk_jobs.postings -> data/postings.jsonl (needs MONGODB_URI)
python matcher/make_pairs.py data/resumes data/postings.jsonl data/pairs.csv 20   # candidate pairs for labeling
python matcher/matcher.py data/resumes/R001.txt data/postings.jsonl 10 --balance  # rank postings for one resume
python matcher/evaluate.py ../Docs/labels_llm.csv data/resumes data/postings.jsonl --balance  # score against the labels
python matcher/evaluate.py ../Docs/labels_llm.csv data/resumes data/postings.jsonl --max-df 0.3  # option: drop common words
python matcher/evaluate.py ../Docs/labels_llm.csv data/resumes data/postings.jsonl --title-boost 0.1  # option: title match
```

The labels are `Docs/labels_llm.csv` (300 pairs, columns `resume_id, posting_id, score` on a 0–3 scale, all scored by the assistant as the single rater). The commands above run from `sk-jobs-pipeline/`, so the labels path starts with `../`. Keep `data/resumes/metadata.csv` away from raters.

### Web page

`sk-jobs-pipeline/app/app.py` is a Streamlit page where an applicant uploads a resume (PDF or text) and sees the best-matching open postings. The uploaded resume is read in memory only: it is not saved, logged, or sent to an online service.

```bash
cd sk-jobs-pipeline
python matcher/export_matcher_postings.py       # writes data/postings.jsonl (needs MONGODB_URI)
python -m streamlit run app/app.py
```

Set `MATCHER_POSTINGS=/path/to/postings.jsonl` to use another file.

What the page shows for each match:
- the posting title, employer, job family and a link to the posting (the export includes the link);
- a dial showing the score as a share of the best match in the list, with the score beside it;
- shared terms, and the skills from `matcher/skills.py` that the resume and posting have in common, and skills the posting mentions that the resume does not;
- a warning when the posting asks for more years of experience than the resume mentions (a rough pattern match, so check it before applying).

Sidebar filters: job family, title text, your years of experience, an option to hide postings that ask for more, and an option to hide postings past their closing date (on by default). Experimental options are off by default: ignore common words, and boost title matches. Results can be downloaded as CSV, and a button clears the uploaded resume from the page.

Each result also shows the closing date and the words that contributed most to its score ("Why it ranked here"). Those word weights are fitted on all postings and approximate the ranking's own weights.

Limits: the page ranks by vocabulary overlap, not by whether the applicant qualifies. The skill list is a curated keyword list, not the fine-tuned model. Uploaded resumes are read in memory and not stored.

## Analyses

`analysis/dashboard_analyses.py` reproduces the research questions in the capstone proposal (RQ1–RQ5). It reads the public JSON files, so it needs no database access. Output tables and limits are in [analysis/README.md](analysis/README.md).

## Power BI

`powerbi/` holds the export script and the measures for a Power BI version of the dashboard. It reads the published JSON directly. The `.pbix` file is built in Power BI Desktop, which runs on Windows only, so it is not in the repo. Setup steps are in [powerbi/README.md](powerbi/README.md).

## Roadmap

- [x] Daily scrape of nine sources into MongoDB Atlas
- [x] Profiling, skill extraction and EDA
- [x] Fine-tuned local LLM with a per-field bias check
- [x] Compare the fine-tuned model with an online LLM on the same held-out postings (`Models/Model_Comparison.ipynb`)
- [x] Resume-to-job matcher: TF-IDF baseline, options, evaluation and Streamlit page (fine-tuned model not yet used on resumes)
- [x] Power BI dashboard export (`powerbi/`)
- [x] Dashboard (GitHub Pages)
- [ ] Run profiling and NLP automatically after each scrape
