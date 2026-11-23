# Adaptive Fighter AI

A consent-first browser fighting game and applied machine-learning prototype for the UPES Applied Machine Learning Lab. The project collects anonymous match events and provides a pipeline for player-style clustering, next-action prediction, and scripted-bot detection.

> **Evaluation status:** the committed sample contains three match logs but only one non-CPU player ID. It is not enough for a player-held-out evaluation, so the saved metrics correctly report the models as **not evaluated**. No real match files are currently included. See the [project report](report/PROJECT_REPORT.md) for limitations and next steps.

## What it does

| Module | Baseline | Follow-up | Current evaluation |
|---|---|---|---|
| Style profiles | K-Means on action-frequency profiles | Random Forest trained on cluster pseudo-labels | Agreement and silhouette; not accuracy against human style labels |
| Next-action predictor | Majority and Markov baselines | XGBoost using the previous 10 ticks | Player-held-out top-1 and top-3 accuracy |
| Bot detector | Reaction-time z-score | Isolation Forest fit on human rows | Player-held-out precision and recall |

Every evaluation split is grouped by player ID, never by row. Feature definitions still need confirmation against the project schema and contract before results should be treated as final.

## Repository structure

```
ML_Project/
├── README.md
├── docs/
│   ├── ROADMAP.md     # 20-day plan with checkboxes
│   ├── SCHEMA.md      # log columns, action codes, features
│   ├── CONTRACT.md    # predict_next_action(history) -> action, file formats
│   ├── CONSENT.md     # consent note and anonymization rules
│   └── LOG.md         # daily sync notes (done / blocked / changing)
├── game/              # browser game and event logging
├── data/
│   ├── sample/        # small fake sample, safe to commit
│   └── raw/           # real player logs, NOT committed
├── ml/                # pipeline, results, prediction API
├── dashboard/         # Streamlit analytics
├── report/            # project report and limitations
├── requirements.txt
└── .gitignore
```

## Quick start

```bash
git clone https://github.com/apoorv-git-code/ML_Project.git
cd ML_Project
```

On Windows PowerShell, create and activate a virtual environment, then install
the project dependencies:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Run the game:

```bash
python -m http.server 8080 --directory game
# then open http://localhost:8080 in Chrome
```

Each match downloads `M000x.csv` (and `matches.csv` on Save). Move them into `data/raw/` and check with `python game/check_log.py data/raw/M0001.csv`.

Run the ML pipeline on the sample data:

```bash
python ml/run_pipeline.py --data data/sample
```

Run the optional local prediction server:

```bash
python -m uvicorn ml.server:app --reload --port 8000
```

The server provides `GET /health` and POST endpoints for next-action, style and bot
predictions. They are baseline implementations, not loaded trained models. The game
continues with rule-based CPU behavior if the server is down.

Run the dashboard:

```bash
python -m streamlit run dashboard/app.py
```

The dashboard reads `data/raw/` when it contains match logs and otherwise falls
back to `data/sample/`. It applies the 20-second minimum to non-bot matches and
keeps scripted-bot sessions exempt. `data/raw/` is ignored by Git and must stay
private.

## Shared contract

Two things must not change without a pull request that the other person reviews:

1. **Log schema**: defined in `docs/SCHEMA.md`.
2. **Prediction interface**: `predict_next_action(history) -> action`, defined in `docs/CONTRACT.md`. Person B writes it, Person A calls it from the game.

## Git workflow

- Work on topic branches and update `main` only through pull requests.
- Use commit prefixes that describe the area: `game:`, `ml:`, `docs:`, or `data:`.
- Add a short entry to `docs/LOG.md` when project work is completed.

## Data and privacy

- Only game events are logged: actions, timing, positions, health and meter. **No faces, images, names or personal identifiers.**
- Players get anonymous IDs (P01, P02, ...) and give consent before playing. See `docs/CONSENT.md`.
- This repository is public, so **real logs are never committed**. `data/raw/` is in `.gitignore` and shared privately between the two of us.

## Timeline

20 days, with a go or no-go checkpoint on day 7 (clean logging working). See `docs/ROADMAP.md` for the full plan.

| Days | Focus |
|---|---|
| 1-2 | Schema, contract, consent note, repo setup |
| 3-6 | Game and logging (A), simulator and pipeline on fake data (B) |
| 7 | Checkpoint |
| 8-11 | Data collection (A), EDA and style classifier (B) |
| 12-16 | Next-move predictor, bot detector |
| 17 | CPU demo, stretch goals |
| 18-19 | Report, dashboard |
| 20 | Viva prep and buffer |

## Current status

- Game, consent notice, event logger, and sample-log validator are implemented.
- Pipeline and dashboard run locally; model evaluation is blocked by insufficient
  distinct participant IDs.
- The prediction API and CPU fallback are demo baselines; no trained model is
  loaded into the live game.
- Real match data is not committed. Collect it only with consent and keep it out
  of this public repository.
- See [report/PROJECT_REPORT.md](report/PROJECT_REPORT.md) for the current results
  and remaining work.

## Course

Applied Machine Learning Lab, University of Petroleum and Energy Studies (UPES).
