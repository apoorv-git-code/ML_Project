# LOG: daily sync

One entry per person per day, 3 lines. Newest at the top.

Format:

```
## Day N (YYYY-MM-DD) - Name
- Done:
- Blocked:
- Changing tomorrow:
```

---

## Day 14 (2026-11-24) - Project update
- Done: added the supplied landscape image to the fight arena background
- Blocked: original image source/licence confirmation remains TODO
- Changing tomorrow: TODO (deadline is today)

## Day 13 (2026-11-24) - Project update
- Done: redesigned the game setup/results UI and ML dashboard; added a factual project report and corrected project-status documentation
- Blocked: real data and approved schema/contract definitions remain unavailable
- Changing tomorrow: TODO (deadline is today)

## Day 12 (2026-11-24) - Apoorv
- Done: added a local FastAPI prediction server and browser CPU fallback hook
- Blocked: trained model files and real player logs are not yet available
- Changing tomorrow: TODO (deadline is today)

## Day TODO (2026-11-24) - Apoorv
- Done: completed ML pipeline, dashboard, background fallback, and validated sample/headless logs
- Blocked: no real logs; SCHEMA/CONTRACT contents are unavailable; model feature details remain TODO
- Changing tomorrow: TODO (deadline is today)

## Day 8 (2026-11-17) - Apoorv
- Done: sample logs in `data/sample/` (CPU vs CPU, same format as real logs), `docs/SESSION_PLAN.md`, bot mode (headless tested only); SCHEMA section 8 bot exemption proposed (PR, needs Kanav approval); first raw data to Kanav by the night of Nov 20
- Blocked: Kanav has not yet confirmed his fork and `b/ml`; collaborator invite did not work, so he forks and opens PRs to `main`
- Changing tomorrow: run `check_log.py` on a real match, fill the contact line in `docs/CONSENT.md` section 4, book the first player sessions

## Day 3 (2026-11-12) - Apoorv
- Done: browser game with 8 actions, rule-based CPU and consent screen; logger writes `M<id>.csv` and `matches.csv`; playtested
- Blocked: none
- Changing tomorrow: run `check_log.py` on real matches, start booking players

## Day 1 (2026-11-10) - Apoorv
- Done: repo created, README and docs files written (SCHEMA, CONTRACT, CONSENT, ROADMAP, LOG)
- Blocked: waiting for Kanav to review SCHEMA.md and CONTRACT.md
- Changing tomorrow: start the game skeleton on branch `a/game`
