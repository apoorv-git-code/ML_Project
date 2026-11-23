# Adaptive Fighter AI

**Applied Machine Learning Lab · UPES · 24 November 2026**

## Abstract

Adaptive Fighter AI is a browser-based fighting game and machine-learning prototype. It logs anonymous, per-tick match events and provides code paths for action-pattern clustering, next-action prediction, and scripted-bot detection. The game, logger, validation script, pipeline, local prediction API, and analytics dashboard are implemented. The checked-in sample data is not large or diverse enough to evaluate the models on unseen players; this report therefore records evaluation status rather than claiming model performance.

## Project overview

The project has four connected parts:

1. **Browser game:** human-vs-CPU, human-vs-human, and scripted-bot modes.
2. **Event logs:** one row per fighter per simulation tick, with action, position, health, meter, hit, and reaction-time fields.
3. **ML pipeline:** style profiles, next-action prediction, and bot detection, using player-grouped evaluation splits.
4. **Local presentation tools:** a Streamlit dashboard and a FastAPI baseline prediction service. The browser CPU falls back to its built-in rule-based behavior when the service is unavailable.

See the [repository README](../README.md) for setup and run commands.

## Methods

### Style profiles

Action-frequency profiles are clustered with K-Means. A Random Forest is trained against the K-Means cluster assignments and evaluated for agreement with those pseudo-labels. That agreement is **not** accuracy against human-provided style labels. Silhouette is reported only when it is defined for the held-out profiles.

### Next-action prediction

The majority-action and one-step Markov baselines are compared with an XGBoost classifier. The model input encodes the previous 10 ticks. Top-1 and top-3 accuracy are calculated on held-out player IDs.

### Bot detection

A reaction-time z-score baseline is compared with an Isolation Forest fitted on human rows. Precision and recall are reported only when both classes are present in an appropriate player-held-out split.

### Evaluation safeguards

- Split by player ID, not by row, to avoid placing the same player's events in both train and test.
- Exclude matches shorter than 20 seconds from analysis; scripted-bot sessions are exempt.
- Do not include the shared `CPU` opponent as an independent participant.
- Do not report metrics when there are too few distinct player IDs or required classes.
- Raw player logs are private and are not committed to this public repository.

## Data and results

The current repository contains three sample match logs and no real match files in `data/raw/`. The sample logs have one non-CPU ID (`P00`); the rows are not labeled as human. This does not support a meaningful player-held-out human evaluation.

| Module | Current result |
|---|---|
| Style classifier | Not evaluated: fewer than four distinct eligible player IDs |
| Next-action predictor | Not evaluated: fewer than four distinct eligible player IDs |
| Bot detector | Not evaluated: no labeled human or scripted-bot reaction-time rows |

These are statements about the current checked-in sample, not performance estimates. The pipeline writes its current run output to [`ml/results/metrics.json`](../ml/results/metrics.json).

## Limitations

- The sample is too small and lacks distinct human participants for held-out evaluation.
- The schema and prediction contract files in the current worktree do not contain their feature/interface definitions. **TODO:** restore or confirm those definitions with the project owner before finalizing features or making claims.
- The style model learns clusters and predicts cluster pseudo-labels; it does not establish that the clusters correspond to valid human fighting styles.
- The local API currently uses baseline/rule-based responses; it does not load a trained artifact.
- The browser visualization uses simple fighter shapes. Background art is optional and requires a documented source and licence.
- Reaction-time and bot labels must be checked against approved schema definitions before interpreting the detector results.

## Next steps

1. **TODO:** confirm the approved schema and prediction interface without changing them unilaterally.
2. Collect consented matches from enough distinct participants and validate each CSV with `python game/check_log.py`.
3. Keep raw logs private; run the pipeline against `data/raw/` locally.
4. Re-run the dashboard and replace the “not evaluated” status only with metrics generated from that real run.
5. Add screenshots of the final game and dashboard after collecting approved, non-identifying assets.
6. Document actual participant counts, collection procedure, model settings, and measured results before submission.

## Reproducibility

```powershell
python -m pip install -r requirements.txt
python game/check_log.py data/sample/M0001.csv data/sample/M0002.csv data/sample/M0003.csv
python ml/run_pipeline.py --data data/sample
python -m streamlit run dashboard/app.py
python -m uvicorn ml.server:app --port 8000
python -m http.server 8080 --directory game
```

The pipeline should currently report the models as not evaluated on the sample. No result from synthetic development data is presented as a project finding.
