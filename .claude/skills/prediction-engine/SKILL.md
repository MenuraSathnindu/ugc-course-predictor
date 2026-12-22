---
name: prediction-engine
description: Use when writing, changing or debugging the course prediction engine — cut-off estimates, selection probabilities, Safe/Likely/Borderline/Reach/Unlikely labels, the preference-list walk, or web/public/data/params.json.
---

# Prediction engine

## Shape

- **Pure functions only.** No fetch, no React, no Zustand, no `Date.now()`, no
  randomness. Inputs in, outputs out. That keeps the engine deterministic and easy to
  test. Code: `web/src/engine/` (`index.ts` exports it). The app loads
  `web/public/data/{params,courses,series,districts}.json` and calls `createEngine` once;
  `createEngine` refuses files whose `data_version` differs from params.json's. The data
  is written by `uv run python -m ugc_pipeline.export_web` (after `ugc_pipeline.backtest`).
- In `series.json` a row's z list is aligned to `years`: a number is a published cut-off,
  `null` is NQC (never 0) and `"-"` means the series was not published that year.
- All tunable numbers come from **`web/public/data/params.json`** (produced by the
  pipeline). Pass the parsed params into the functions; never hard-code them in engine
  code.
- Use the domain rules in CLAUDE.md: NQC is null and never 0, `*` courses use the
  per-district value like any other course (it can differ by district; never collapse
  it), and 2019/20 old and new syllabus series stay separate.
- **Course identity:** identify a course by `uni_code` (the UGC Uni-Code; never call it
  `unicode`). It is filled for years with a readable Handbook and null for the others
  (2016/17–2018/19, 2021/22); across all years `(course_id, university_id)` names the
  same course, so join history on those and show the latest `uni_code`. Write the key
  type so this is a one-place change.
- **Stream quotas:** some Uni-Codes split their intake by A/L stream and publish one
  cut-off series per stream (e.g. 021L ARTS (SAB): `ARTS` and `COMMERCE`; 022R/022W
  `COMMERCE` and `ANY`; 027D `BIO` and `OTHER`; 107L `BIO+PHYS` and `COMMERCE`). Those
  rows carry `stream_quota` (null elsewhere). `data/reference/stream_quota_series.csv`
  (built from `stream_quota_members.csv`) lists the streams each series admits, per
  course: `ANY` = all streams, `BIO+PHYS` = BIO and PHYS, and `OTHER` is the rule
  `*REST*` = every stream the course admits in `course_stream.csv` except those of its
  other series (MIT 027: `BIO` → BIO, `OTHER` → PHYS; Handbook §2.2.8.2 "the
  remaining will be selected from other relevant subject combinations"). Read the
  resolved table; never re-derive `*REST*` in the engine. A student is eligible for
  **every** series whose members include their stream. If more than one matches (e.g. a Commerce student
  for Management Studies (TV) A `COMMERCE` and B `ANY`), compute the probability for
  each and use the **higher** one, and say in the result which series it came from.
  Reason: the quota is a reserved minimum, not a cap — Handbook 2025/26 §2.2.2.5 (PDF
  p.53): "at least 60% of the intake to the University of Vavuniya … and at least 40%
  … Trincomalee Campus" come from the Commerce Stream, while the rest is open to any
  subject combination, so a Commerce student competes for both. Never average or merge
  two series; if no series matches, return `null` with a reason.
- History series are per (course key, stream_quota, district, syllabus). Gaps (for
  example 2017/18 before it was added, or a course's first year) are missing years, not
  NQC.
- **Eligibility:** `data/reference/course_stream.csv` lists the eligible streams per
  course code (first 3 digits of the Uni-Code). `has_subject_prerequisite = true` means
  the Handbook names specific A/L subjects: show a "check subject requirements" badge
  (i18n key) rather than deciding eligibility from the stream alone.
- **Students choose one of six streams** (ARTS, COMMERCE, BIO, PHYS, ET, BST); there is no
  "Other" stream in the Handbook. `OTHER` in `course_stream.csv` marks a §2.2.8 course
  ("courses of study for which students from different subject streams are eligible").
  The web export (`export_web.py`) shows every such course to **all six** streams with
  `open_to_all_streams = true`, which always adds the subject-requirements note; in a
  split course `OTHER` is dropped from the series' streams (MIT's `OTHER` series serves
  PHYS). `course_stream.csv` keeps `OTHER`; stream groups and pools are unchanged.
- **Uncertain eligibility:** rows with `eligibility_uncertain = true` (codes listed in
  `mappings/eligibility_uncertain.csv`) have streams the maintainer has not settled. Show these courses to **every** stream with a "check
  eligibility in the UGC Handbook" warning (i18n key); never hide them silently and
  never drop them from the preference walk.

## Probability of clearing one course

All numbers come from `web/public/data/params.json` (written by
`uv run python -m ugc_pipeline.backtest`; see `data/reports/backtest.md`).

1. **History:** the series' published values (status `VALUE`) from years before the
   target year, oldest first; 2019/20 uses the new-syllabus row; NQC is never a value.
2. **Estimate** with `params.estimator` (`naive` = last value; `ewm` = weighted mean of
   the last 3, newest first, weights renormalised when fewer; `median3`; `ewm_trend` =
   ewm + `damping` × least-squares slope of the last 3 against the exam start year).
   Confidence: `high` with ≥ 3 own values, `medium` with 1–2.
3. **No own value** (new offering, or an NQC-only series): fallback, confidence `low`:
   - f1: median over all districts of the same course, university and stream_quota in
     their latest year;
   - f2: median of the other universities' values for the same course, stream_quota and
     district in their latest year, plus the university offset (0 if absent). The
     engine computes the offsets from `series.json` exactly as Python does; they match
     `params.university_offsets` (stored rounded to 6 decimals) to 1e-6;
   - f3: median of the course over all universities and districts in its latest year;
   - none: return `null` with a reason. Never return 0 as a stand-in.
4. **Residual pool:** try `"{stream_group}|{apt|noapt}|{confidence}"`, then
   `"*|{apt|noapt}|{confidence}"`, `"*|*|{confidence}"`, `"*|*|*"`; use the first key
   present in `params.pools` (pools under `min_pool_size` residuals are not stored).
   Stream group = the course's single stream in `course_stream.csv` (for a
   stream_quota series, in `stream_quota_series.csv`), else `MULTI`; `UNKNOWN` when the
   course has no Handbook stream.
5. **P(admit)**, with x = z − estimate and q1..q99 from the pool. First the residual CDF
   F_e(x):
   - x < q1 → 0; x > q99 → 1;
   - otherwise i = number of quantiles ≤ x; F_e = i/100 + (x − q_i)/(q_{i+1} − q_i)/100
     (F_e = 0.99 at x = q99). The TS engine computes it as (i + frac)/100: equal to
     ~1e-17, and monotonic in floating point too.

   **Stream-wide year shift** (when `params.stream_shift.enabled`): cut-offs in a stream
   group move together in a year, so the pools hold course-specific residuals e and the
   shift S ~ Normal(0, sigma_g²) is mixed in, with sigma_g =
   `params.stream_shift.sigma[stream_group]` (else `sigma_all`):

   ```
   p = Σ_k weights[k] · F_e(x − sigma_g · nodes[k])      // 9 nodes, from params.stream_shift.quadrature
   ```

   With sigma_g = 0 (or the shift disabled), p = F_e(x). Then clamp p to
   `params.p_clamp` = [0.005, 0.995]. Intervals (e.g. 80%) are the 10% and 90% points of
   the same mixture, found by bisection (100 steps); with sigma_g = 0 they are q10 and q90.
   - p is never exactly 0 or 1. **The UI shows "<1%" and ">99%" at the clamps, never
     "0%" or "100%"**: past cut-offs have moved by more than 1.0 in a year.

6. Fixtures the TS engine must reproduce to 1e-6 (written by the pipeline, checked by
   `golden.test.ts` and `preferenceWalk.test.ts`):
   - `golden.json`: 20 cases (normal, `*`, `#`, stream_quota, fallback, NQC-only, EDD)
     with inputs, estimate, quantiles, sigma, p at several z and the 80%/50% intervals;
   - `estimates.json`: every fallback series (f1, f2, f3, none) plus 300 own-history ones;
   - `walks.json`: 3 full preference walks (split courses, an ineligible course).
7. **Split course:** the course card and the walk both use the series with the higher
   p (the first on a tie) and record it in `seriesUsed`, with every candidate's p.
8. **Notes** (i18n keys `notes.*`): aptitude test, subject prerequisite, all-island
   merit, low confidence, eligibility uncertain, the ET trend caution (stream group in
   `TREND_CAUTION_GROUPS`) and the medium: "Taught in <medium>; check the UGC Handbook"
   when the course's medium is known and differs from the student's. The medium never
   hides a course.

## Labels

| p         | label        |
| --------- | ------------ |
| ≥ 0.9     | `Safe`       |
| ≥ 0.7     | `Likely`     |
| ≥ 0.3     | `Borderline` |
| ≥ 0.1     | `Reach`      |
| otherwise | `Unlikely`   |

The thresholds are inclusive at each lower bound. Show labels through i18n keys.

## Preference walk

The student gives an ordered list of courses 1..n. Selection goes to the highest
preference whose cut-off they clear. Cut-offs in a stream group move together, so the
walk conditions on the shared shock: at each quadrature node k, every course's shift is
S_g = sigma_g × nodes[k] (one node for all groups), each p_j is the **unclamped**
F_e(x_j − S_g), and the walk runs as if the courses were independent given the shock:

```
P_k(j)    = p_jk · Π_{i<j} (1 − p_ik)
P(j)      = Σ_k weights[k] · P_k(j)
P(none)   = Σ_k weights[k] · Π_j (1 − p_jk)
```

Σ P(j) + P(none) = 1 (tests: 1e-9). A one-course list gives that course its unclamped
mixture p. A course with no estimate or not eligible is skipped and flagged (slot p =
null). The output carries `approximate: true`.

**The clamp is a display rule for walk outputs**: slot probabilities and P(none) can be
0 or 1, and `formatP` shows them as "<1%" / ">99%", never "0%" or "100%".

## In the app

- `pastCutoffs(engine, key, n)` gives the last n published years before the target year
  for one series as `value` / `nqc` (null, never 0) / `not_offered`, and `cutoffDistance`
  the signed gap to a published cut-off; the UI shows "0.12 above the 2025/26 cut-off".
- The engine runs in a Web Worker (`web/src/data/engine.worker.ts`; building it takes
  ~120 ms unthrottled). The UI asks a `Predictor` for results and walks; the request
  handler `respond()` in `web/src/data/protocol.ts` is pure and tested. The UI never
  computes probabilities itself.

## Testing

- **Every bug fix starts with a failing test** that reproduces it.
- Table-driven tests: label boundaries (0.1, 0.3, 0.7, 0.9 exactly), ECDF ties,
  empty residuals, NQC histories, `*` courses whose cut-off differs by district,
  stream-quota Uni-Codes (each stream picks its own series), and
  preference walks where p = 1 early (later P(k) must be 0).
- Every results view renders `<EstimateNotice/>`. Add a component test whenever you
  add a view.
