# Resume Matcher: Results and Limitations

Full write-up: `claude/resume-matcher-writeup.md` in the project. This file has the numbers and limits.

## Definitions and settings

**TF-IDF baseline (`sk-jobs-pipeline/matcher/matcher.py`)**

| Setting | Value | Meaning |
|---|---|---|
| Text per posting | title + description | The posting text the vectorizer reads. |
| Text per resume | resume text | Added to the corpus and scored against every posting. |
| `stop_words` | "english" | Common English words (the, and, of) are ignored. |
| `sublinear_tf` | True | Term counts are replaced by 1 + log(count), so repeated words count less. |
| `ngram_range` | (1, 2) | Single words and two-word phrases both count as terms. |
| `max_df` | 1.0 (off) | Words in more than this share of postings are ignored. The option tested is 0.3 (30%). |
| `min_df` | 1 (sklearn default) | A term must appear in at least one document. |
| Weighting and norm | TF-IDF, L2 norm | sklearn defaults. Vectors are length-normalised, so the score is a cosine similarity between 0 and 1. |
| `fit_on` | the postings being ranked | The word frequencies (IDF) come from the postings. |
| `TOKEN` (title boost only) | `[a-z][a-z+#.]{2,}` | Words of 3 or more letters, allowing +, #, and dots (for example C++ or node.js). |
| `--top N` | 20 by default | Length of the ranked list. The evaluation uses the top 10. |
| `--balance` | off | Within each job family, scores are rescaled to 0–1 before the global ranking. |
| `--cap N` | none by default | At most N results from any one employer in the top list. |
| `title_boost` | 0 (off); option tested 0.1 | Adds 0.1 times the share of title words that also appear in the resume. |

**Evaluation (`matcher/evaluate.py`)**

| Measure | Value | Meaning |
|---|---|---|
| Labels | 0–3 | Fit scale from the labeling guide. 0 is a poor fit and 3 a strong fit. |
| Relevant | score 2 or 3 | Used for MRR and precision. |
| `nDCG@10` | k = 10 | Ranking quality over the top 10, using the 0–3 label as the gain. 1 is a perfect ordering. |
| `MRR` | 0 to 1 | Average of 1 divided by the rank of the first relevant result. |
| `P@5`, `P@10` | 0 to 1 | Share of the top 5 or top 10 results that are relevant. |
| Bootstrap | 2,000 resamples, seed 0 | Resumes are resampled to build the 95% confidence interval (2.5th to 97.5th percentile). |
| Resumes | 30 | 84 synthetic resumes (7 families × 3 levels × 4). 30 were stratified by family for labelling. |
| Pairs | 300 | 30 resumes × top 10 TF-IDF candidates. |
| Excerpt | 420 characters | Keyword-filtered text shown to the labeller. Requirements past the cut may be missed. |
| Raters | 1 | All 300 labels were scored by one rater; agreement was not measured. |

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