# Resume Matcher: Results and Limitations

Full write-up: `claude/resume-matcher-writeup.md` in the project. This file has the numbers and limits.

## Setup
- Postings: 2,322 open postings exported from MongoDB Atlas (`sk_jobs.postings`); the page removes repeats, leaving 2,235.
- Resumes: 84 synthetic resumes (7 families × 3 levels × 4), generated from a seeded script. Templated and cleaner than real resumes.
- Candidate pairs: the TF-IDF baseline ranked all postings for each resume. 30 resumes (stratified by family) with their top 10 gave 300 pairs.
- Labels: 0–3 fit scale per the labeling guide. All 300 pairs were scored by one rater (the assistant), with a reason per pair. The project owner reviewed all labels and made no changes.

## Matcher results (top 10, 30 resumes)

| Method | nDCG@10 | 95% CI | MRR | P@5 | P@10 |
|---|---|---|---|---|---|
| TF-IDF baseline | 0.834 | 0.743–0.905 | 0.665 | 0.567 | 0.570 |
| Baseline + per-family balance | 0.817 | 0.727–0.889 | 0.676 | 0.527 | 0.570 |
| Baseline + ignore common words (`--max-df 0.3`) | 0.861 | 0.769–0.929 | 0.733 | 0.607 | 0.570 |
| Baseline + title boost (`--title-boost 0.1`) | 0.830 | 0.739–0.903 | 0.686 | 0.567 | 0.570 |

The baseline and the balanced variant are not significantly different. The common-words option is a lead: its interval overlaps the baseline's. The 0.3 threshold was chosen before the run and not tuned. The labels come from TF-IDF candidates, so they favour the baseline; re-run the options on a new candidate set before drawing conclusions.

## Model-v2 results (75 held-out postings)
Reference answers are the pipeline's stored extraction, not human labels.

| Model | Valid JSON | Skills F1 | Experience level | Education |
|---|---|---|---|---|
| Fine-tuned Qwen 2.5 3B (model-v2) | 1.00 | 0.82 | 0.96 | 0.92 |
| Base Qwen 2.5 3B | 0.89 | 0.22 | 0.39 | 0.45 |
| Claude Sonnet 5.5 | 1.00 | 0.79 | 0.87 | 0.79 |

Model-v2 is close to Sonnet on skills and ahead on experience and education. It was evaluated on postings only, not resumes. Notebook: `sk-jobs-pipeline/Models/Model_Comparison.ipynb`.

## Bias check
- Healthcare is 36% of the top 10 across the matcher subset and is the largest posting family. Social-services resumes score lowest (nDCG@10 0.60 baseline, 0.64 balanced), mostly because their candidates were health postings. The balance step did not change the Healthcare share.
- Model-v2: Healthcare skills F1 (0.84) is 0.04 above the average of the other fields.

## Limitations
1. Single rater; inter-rater agreement not measured.
2. Circular candidate set: candidates come from the TF-IDF ranker being evaluated.
3. Synthetic resumes only in the evaluation. Results on real resumes may differ.
4. Small samples (30 resumes; 75 postings for the model). Small differences cannot be detected.
5. Matcher labels used keyword-filtered excerpts (420 characters); truncated requirements may have been missed.
6. Model-v2 reference answers are the pipeline's extraction, not human labels; model-v2 has not been tested on resumes.
7. The web page ranks vocabulary overlap, not fit. Skill list and experience check are heuristics.
8. Real-resume testing so far was informal (the author's own resume and a few teammates' resumes, with permission). Not an approved study; no resume content is stored or in this repo. Ethics approval is not confirmed.

## Next steps
- A second rater on 50 pairs, with agreement reported.
- A new candidate set not built by the evaluated ranker; re-run the options on it.
- Test model-v2 extraction on resumes and check it by hand.
- Real-resume testing only after ethics approval and documented consent.
