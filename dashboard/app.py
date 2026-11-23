"""Presentation dashboard for match logs and saved model metrics."""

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
MODULE_LABELS = {
    "style_classifier": "Style classifier",
    "next_move_predictor": "Next-move predictor",
    "bot_detector": "Bot detector",
}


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
    }).rename(columns={
        "mean_reaction_ms": "Mean reaction (ms)",
        "hit_rate": "Hit rate",
        "attack_attempts": "Attack attempts",
    })
    summary["Hit rate"] = summary["Hit rate"].map(
        lambda value: "%.1f%%" % (value * 100) if pd.notna(value) else "—"
    )
    summary["Mean reaction (ms)"] = summary["Mean reaction (ms)"].round(1)
    summary["Attack attempts"] = summary["Attack attempts"].fillna(0).astype(int)
    return participants, summary


def load_saved_metrics():
    metrics_path = ROOT / "ml" / "results" / "metrics.json"
    if not metrics_path.is_file():
        return None
    with metrics_path.open(encoding="utf-8") as metrics_file:
        return json.load(metrics_file)


st.set_page_config(
    page_title="Adaptive Fighter AI · Dashboard",
    page_icon="🥊",
    layout="wide",
    initial_sidebar_state="collapsed",
)
st.markdown(
    """
    <style>
    :root { color-scheme: dark; }
    .stApp { background: radial-gradient(ellipse at 82% 0%, #17332f 0, transparent 34%), #10141b; }
    [data-testid="stHeader"] { background: transparent; }
    [data-testid="stSidebar"] { background: #171d26; border-right: 1px solid #293442; }
    .block-container { max-width: 1440px; padding-top: 2rem; }
    .hero {
      padding: 1.6rem 1.8rem; margin-bottom: 1.3rem; border: 1px solid #30443f;
      border-radius: 20px; background: linear-gradient(120deg, #1d302d, #1c232d 72%);
    }
    .hero-kicker { color: #9af0d2; font-size: .75rem; font-weight: 800; letter-spacing: .14em; text-transform: uppercase; }
    .hero h1 { margin: .35rem 0; color: #f3f5fa; font-size: clamp(2rem, 4vw, 3rem); letter-spacing: -.04em; }
    .hero p { margin: 0; color: #b6c1ce; }
    [data-testid="stMetric"] {
      padding: 1rem 1.1rem; border: 1px solid #293442; border-radius: 14px;
      background: #181f29;
    }
    [data-testid="stMetricValue"] { color: #9af0d2; }
    div[data-testid="stTabs"] button { font-weight: 650; }
    .muted-caption { color: #aab3c4; font-size: .9rem; }
    </style>
    <div class="hero">
      <div class="hero-kicker">UPES · Applied Machine Learning Lab</div>
      <h1>Adaptive Fighter AI</h1>
      <p>Explore match behavior, action patterns, and model evaluation without overstating limited data.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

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

session_types = sorted(data["session_type"].dropna().unique().tolist())
selected_sessions = st.sidebar.multiselect(
    "Session modes",
    options=session_types,
    default=session_types,
    help="Filter all charts and match counts to selected session modes.",
)
data = data[data["session_type"].isin(selected_sessions)].copy()

st.sidebar.markdown("---")
st.sidebar.caption("Data privacy")
st.sidebar.caption("Raw match files stay local in data/raw/. The dashboard reads them but does not upload them.")
st.sidebar.caption("20-second minimum applied to non-bot sessions; scripted-bot sessions are exempt.")

if data.empty:
    st.info("Select at least one session mode to view its data.")
    st.stop()

participants, summary = player_summary(data)
match_count = int(data["match_id"].nunique())
player_count = int(participants["player_id"].nunique())
row_count = len(data)

st.caption(
    "Source: `%s` · %d short non-bot match(es) excluded before session filtering."
    % (source.relative_to(ROOT), excluded_short_match_count)
)
metric_cols = st.columns(4)
metric_cols[0].metric("Matches analyzed", match_count, delta="%d available" % total_match_count)
metric_cols[1].metric("Player IDs", player_count, help="Excludes the shared CPU opponent ID.")
metric_cols[2].metric("Logged fighter ticks", format(row_count, ","))
metric_cols[3].metric("Session modes", len(selected_sessions))

overview_tab, players_tab, models_tab = st.tabs(
    ["Overview", "Player patterns", "Model evaluation"]
)

with overview_tab:
    left, right = st.columns([1.3, 1], gap="large")
    with left:
        st.subheader("Action mix")
        st.caption("Share of logged actions for each non-CPU participant.")
        action_distribution = pd.crosstab(
            participants["player_id"], participants["action"], normalize="index"
        )
        if action_distribution.empty:
            st.info("No participant action rows are available for this filter.")
        else:
            st.bar_chart(action_distribution, height=330)
    with right:
        st.subheader("Human vs non-human")
        st.caption("Role comes from the log's `is_human` flag; CPU rows are omitted.")
        role_rows = data[data["player_id"].str.upper() != "CPU"].copy()
        role_rows["Role"] = role_rows["is_human"].map(
            {1: "Human", 0: "Non-human (bot/CPU)"}
        )
        role_attempts = role_rows[role_rows["action"].isin(ATTACKS)]
        role_summary = role_rows.groupby("Role").agg(
            player_ids=("player_id", "nunique"),
            mean_reaction_ms=("reaction_ms", "mean"),
        )
        role_hits = role_attempts.groupby("Role")["hit_landed"].sum()
        role_attempt_counts = role_attempts.groupby("Role")["hit_landed"].count()
        role_summary["hit_rate"] = role_hits.div(role_attempt_counts).where(
            role_attempt_counts > 0
        )
        if role_summary.empty:
            st.info("No human or non-human participant rows are available.")
        else:
            display_roles = role_summary.rename(columns={
                "player_ids": "Player IDs",
                "mean_reaction_ms": "Mean reaction (ms)",
                "hit_rate": "Hit rate",
            }).copy()
            display_roles["Mean reaction (ms)"] = display_roles["Mean reaction (ms)"].round(1)
            display_roles["Hit rate"] = display_roles["Hit rate"].map(
                lambda value: "%.1f%%" % (value * 100) if pd.notna(value) else "—"
            )
            st.dataframe(display_roles, width="stretch")
            if role_summary.index.tolist() == ["Non-human (bot/CPU)"]:
                st.info("No human participant rows are present in this data selection.")

with players_tab:
    st.subheader("Player-level summary")
    st.caption("Reaction time is the mean of non-empty reaction_ms values. Hit rate uses logged attack rows.")
    st.dataframe(summary, width="stretch")
    if participants.empty:
        st.info("No non-CPU participant rows are available.")

with models_tab:
    st.subheader("Saved model evaluation")
    saved_metrics = load_saved_metrics()
    if saved_metrics is None:
        st.info("No saved metrics found. Run `python ml/run_pipeline.py --data data/sample`.")
    else:
        st.caption(
            "Metrics file: `ml/results/metrics.json` · pipeline input: `%s`"
            % saved_metrics.get("data_directory", "unknown")
        )
        metric_modules = saved_metrics.get("modules", {})
        model_cols = st.columns(3)
        for column, (key, label) in zip(model_cols, MODULE_LABELS.items()):
            result = metric_modules.get(key, {})
            status = result.get("status", "missing")
            with column:
                with st.container(border=True):
                    st.markdown("#### %s" % label)
                    if status == "evaluated":
                        st.success("Evaluated")
                        details = {
                            name: value for name, value in result.items()
                            if name not in {"status", "interpretation", "silhouette_note"}
                        }
                        if key == "next_move_predictor":
                            details["xgboost"] = result.get("xgboost", {})
                        st.json(details, expanded=True)
                    else:
                        st.warning("Not evaluated")
                        st.caption(result.get("reason", "No result recorded."))
        st.info(
            "Do not interpret unevaluated modules as model performance. Current sample data may not have enough distinct players for player-held-out evaluation."
        )

st.divider()
st.caption("Adaptive Fighter AI · data is analyzed locally · no raw match rows are sent to a server.")
