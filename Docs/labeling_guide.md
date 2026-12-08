# Labeling Guide: Resume-Posting Fit

**Purpose.** Rate how well a resume fits a job posting, so we can measure whether the matcher ranks good fits above poor ones. This is a fit judgment, not a prediction of whether the candidate will get an interview.

**Who labels.** Two independent raters per pair, plus a third to resolve disagreements. Raters must not see the resume's metadata (family, level) or the matcher's score. Label from the resume and posting text only.

## The scale

Score each pair 0 to 3.

| Score | Meaning | Test: would a hiring manager shortlist this candidate for this posting? |
|---|---|---|
| **3** | Qualifies now | Yes. The required skills and experience are present, and the level fits. |
| **2** | Close | Probably. One required skill or credential is missing, or the level is one step off, and the gap is easy to close. |
| **1** | Related | Unlikely. Same broad field, but a large gap in skills, credentials or level. |
| **0** | Not a fit | No. Different field, or the candidate lacks most core requirements. |

Relevant for evaluation: scores of 2 and 3 count as relevant. Scores of 0 and 1 count as not relevant.

## Procedure

1. Read the posting's **required** qualifications first. Ignore "nice to have" items for the 3-vs-2 decision.
2. Read the resume. Note which required items are met, missing, or only partly met.
3. Check level: years of experience and seniority compared with the posting.
4. Assign the score using the table. If you are between two scores, pick the lower one and note it.
5. Record a one-line reason, the matched skills and the missing required skills. The reason is required for every 2 or 3, and for any disagreement.

## Rules

- **Judge on evidence in the text.** Do not assume skills the resume does not state. Exception: obvious equivalents (for example "MS Excel" for "Excel").
- **Do not penalise** a resume for formatting, grammar, or typos.
- **Do not reward length.** A longer resume is not a better fit.
- **Do not use the candidate's name, location, age, gender, background, or any other personal detail** to decide. If a posting requires a specific language or a residency or citizenship condition that the resume clearly does not meet, treat it as a missing required item.
- **Do not use the posting's employer or sector as a signal of quality.** A health posting and a finance posting are judged on the same scale.
- **Treat a field change as a real gap.** A nurse applying for a finance role is a 0 unless the resume shows the relevant skills.
- **Level mismatch.** Senior posting, entry-level resume: at most 1. Entry posting, senior resume: score on skills, but note over-qualification.

## Worked examples

**Example A: score 3.** Posting requires a Health Care Aide certificate and two years of patient care. Resume shows the certificate, three years of resident care, and BLS. → 3. Matched: certificate, patient care, BLS. Missing: none.

**Example B: score 2.** Posting requires a Certified Payroll Administrator and five years in payroll. Resume shows five years in payroll, no certification, and a related bookkeeping credential. → 2. Missing: the named certification (one gap, easy to close).

**Example C: score 1.** Posting is a Senior IT Systems Architect requiring ten years of cloud design. Resume shows a help-desk technician role with some Windows administration. → 1. Same broad field (IT), large gap in level and skill.

**Example D: score 0.** Posting is a Heavy Equipment Mechanic. Resume is for a Registered Nurse. → 0.

## Edge cases

- **Equivalent credentials.** If the posting asks for a specific designation and the resume shows an equivalent, score 2 unless the posting explicitly rules out the equivalent.
- **Required versus preferred.** Missing a preferred item does not lower the score.
- **Unclear dates or gaps.** Do not infer experience from unclear dates. Score on what is stated.
- **Multiple fields on one resume.** Score against the posting's field only.

## Agreement and disputes

- Compute agreement on a shared calibration batch of about 20 pairs before labeling the full set. Use weighted Cohen's kappa.
- Target kappa of 0.6 or higher. If it is lower, the raters meet, review the disagreements, clarify the guide, and label the calibration batch again.
- For a disagreement of 1 point or less, use the lower score. For a disagreement of 2 or more points, the third rater decides and writes a reason.

## Recording

One row per pair, in `labels.csv`:

`pair_id, resume_id, posting_id, rater_id, score, matched_skills, missing_required, reason`

Do not record the rater's personal details. Use initials or a rater code.
