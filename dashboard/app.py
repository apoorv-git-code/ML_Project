"""Streamlit dashboard for match logs and saved model metrics."""

import json
from pathlib import Path

import pandas as pd
import streamlit as st


ROOT = Path(__file__).resolve().parents[1]
DATA_COLUMNS = {
    "match_id", "session_type", "player_id", "is_human", "t_ms",
    "action", "hit_landed", "reaction_ms",
}
ATTACKS = {"PUNCH", "KICK", "GRAB"}
MIN_MATCH_DURATION_MS = 20_000


def match_files(directory):
    return sorted(
        path for path in directory.glob("*.csv")
        if path.name.lower() != "matches.csv"
    )


def load_logs():
    for folder in (ROOT / "data" / "raw", ROOT / "data" / "sample"):
        files = match_files(folder)
        if not files:
            continue
        frames = []
        for path in files:
            frame = pd.read_csv(path)
            missing = DATA_COLUMNS.difference(frame.columns)
            if missing:
                raise ValueError(
                    "%s is not a match log; missing columns: %s"
                    % (path.name, ", ".join(sorted(missing)))
                )
            frames.append(frame)
        data = pd.concat(frames, ignore_index=True)
        data["player_id"] = data["player_id"].astype(str)
        data["is_human"] = pd.to_numeric(data["is_human"], errors="raise").astype(int)
        data["t_ms"] = pd.to_numeric(data["t_ms"], errors="raise").astype(int)
        data["hit_landed"] = pd.to_numeric(data["hit_landed"], errors="raise").fillna(0)
        data["reaction_ms"] = pd.to_numeric(data["reaction_ms"], errors="coerce")
        return data, folder
    return pd.DataFrame(), None


def filter_analysis_matches(data):
    match_info = data.groupby("match_id").agg(
        last_t_ms=("t_ms", "max"),
        session_type=("session_type", "first"),
    )
    match_info["duration_ms"] = match_info["last_t_ms"] + 100
    scripted_bot = match_info["session_type"].eq("scripted_bot")
    eligible = (match_info["duration_ms"] >= MIN_MATCH_DURATION_MS) | scripted_bot
    eligible_ids = set(match_info.index[eligible])
    return data[data["match_id"].isin(eligible_ids)].copy(), int((~eligible).sum())


def player_summary(data):
    participants = data[data["player_id"].str.upper() != "CPU"].copy()
    attempts = participants[participants["action"].isin(ATTACKS)]
    hit_counts = attempts.groupby("player_id")["hit_landed"].agg(["sum", "count"])
    hit_counts["hit_rate"] = hit_counts["sum"].div(hit_counts["count"]).where(
        hit_counts["count"] > 0
    )
    reaction = participants.groupby("player_id")["reaction_ms"].mean()
    summary = pd.DataFrame({
        "mean_reaction_ms": reaction,
        "hit_rate": hit_counts["hit_rate"],
        "attack_attempts": hit_counts["count"],
    })
    return participants, summary


st.set_page_config(page_title="Adaptive Fighter AI", layout="wide")
st.title("Adaptive Fighter AI")

try:
    data, source = load_logs()
except (OSError, ValueError, pd.errors.ParserError) as error:
    st.error("Could not load match logs: %s" % error)
    st.stop()

if data.empty:
    st.warning("No per-match CSV logs found in data/raw/ or data/sample/.")
    st.stop()

total_match_count = int(data["match_id"].nunique())
data, excluded_short_match_count = filter_analysis_matches(data)
if data.empty:
    st.warning("No eligible matches remain after excluding non-bot matches under 20 seconds.")
    st.stop()

st.caption("Data source: %s" % source.relative_to(ROOT))
st.caption(
    "Analysis excludes non-bot matches under 20 seconds; scripted-bot sessions are exempt. "
    "%d short match(es) excluded." % excluded_short_match_count
)
participants, summary = player_summary(data)
match_count = int(data["match_id"].nunique())
player_count = int(participants["player_id"].nunique())
first, second = st.columns(2)
first.metric("Matches analyzed", match_count, delta="%d total" % total_match_count)
second.metric("Player IDs (excluding shared CPU)", player_count)

st.subheader("Action distribution per player")
action_distribution = pd.crosstab(
    participants["player_id"], participants["action"], normalize="index"
)
if action_distribution.empty:
    st.info("No participant action rows are available.")
else:
    st.bar_chart(action_distribution)

st.subheader("Player metrics")
st.caption("Hit rate = landed hits divided by PUNCH/KICK/GRAB attempts.")
st.dataframe(summary.reset_index(), width="stretch")

st.subheader("Human vs bot comparison")
role_rows = data.copy()
role_rows["role"] = role_rows["is_human"].map({1: "Human", 0: "Bot/CPU"})
role_rows = role_rows[role_rows["player_id"].str.upper() != "CPU"]
role_attempts = role_rows[role_rows["action"].isin(ATTACKS)]
role_hits = role_attempts.groupby("role")["hit_landed"].sum()
role_attempt_counts = role_attempts.groupby("role")["hit_landed"].count()
role_summary = role_rows.groupby("role").agg(
    player_ids=("player_id", "nunique"),
    mean_reaction_ms=("reaction_ms", "mean"),
)
role_summary["hit_rate"] = role_hits.div(role_attempt_counts).where(
    role_attempt_counts > 0
)
st.dataframe(role_summary.reset_index(), width="stretch")

st.subheader("Saved ML metrics")
metrics_path = ROOT / "ml" / "results" / "metrics.json"
if metrics_path.is_file():
    with metrics_path.open(encoding="utf-8") as metrics_file:
        metrics = json.load(metrics_file)
    st.caption("Pipeline data directory: %s" % metrics.get("data_directory", "unknown"))
    module_rows = []
    for module, result in metrics.get("modules", {}).items():
        module_rows.append({
            "module": module,
            "status": result.get("status", "unknown"),
            "details": json.dumps(result, sort_keys=True),
        })
    st.dataframe(pd.DataFrame(module_rows), width="stretch")
else:
    st.info("No saved metrics found. Run `python ml/run_pipeline.py --data data/sample`.")
