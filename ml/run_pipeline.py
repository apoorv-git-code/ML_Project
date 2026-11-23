"""Train and evaluate the project models using player-held-out splits."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, silhouette_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.preprocessing import LabelEncoder
from xgboost import XGBClassifier


MIN_PLAYERS_FOR_SPLIT = 4
MIN_MATCH_DURATION_MS = 20_000
ACTION_CODES = [
    "IDLE", "MOVE_LEFT", "MOVE_RIGHT", "JUMP", "BLOCK", "PUNCH", "KICK", "GRAB"
]
REQUIRED_COLUMNS = {
    "match_id", "session_type", "player_id", "is_human", "tick", "t_ms", "action",
    "distance", "hit_landed", "reaction_ms",
}
WINDOW_SIZE = 10
RESULTS_PATH = Path(__file__).resolve().parent / "results" / "metrics.json"


def load_matches(data_dir):
    if not data_dir.is_dir():
        raise ValueError("data directory does not exist: %s" % data_dir)

    paths = sorted(
        path for path in data_dir.glob("*.csv")
        if path.name.lower() != "matches.csv"
    )
    frames = []
    for path in paths:
        frame = pd.read_csv(path)
        missing = REQUIRED_COLUMNS.difference(frame.columns)
        if missing:
            raise ValueError(
                "%s is not a match log; missing columns: %s"
                % (path.name, ", ".join(sorted(missing)))
            )
        frames.append(frame)

    if not frames:
        return pd.DataFrame()
    data = pd.concat(frames, ignore_index=True)
    data["player_id"] = data["player_id"].astype(str)
    data["is_human"] = pd.to_numeric(data["is_human"], errors="raise").astype(int)
    data["tick"] = pd.to_numeric(data["tick"], errors="raise").astype(int)
    data["t_ms"] = pd.to_numeric(data["t_ms"], errors="raise").astype(int)
    return data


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


def player_data(data):
    # CPU is a shared game opponent, not a held-out participant.
    return data[data["player_id"].str.upper() != "CPU"].copy()


def group_split(groups, labels=None):
    unique_players = pd.Series(groups).nunique()
    if unique_players < MIN_PLAYERS_FOR_SPLIT:
        return None, (
            "need at least %d distinct player IDs for a player-held-out split; found %d"
            % (MIN_PLAYERS_FOR_SPLIT, unique_players)
        )

    splitter = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=42)
    for train_idx, test_idx in splitter.split(np.zeros(len(groups)), groups=groups):
        if labels is None:
            return (train_idx, test_idx), None
        y = np.asarray(labels)
        if len(np.unique(y[train_idx])) == 2 and len(np.unique(y[test_idx])) == 2:
            return (train_idx, test_idx), None

    return None, "player-held-out split could not put both classes in train and test"


def style_profiles(data):
    # TODO: Confirm style feature definitions when docs/SCHEMA.md is available.
    profiles = []
    for (match_id, player_id), rows in player_data(data).groupby(
        ["match_id", "player_id"], sort=True
    ):
        actions = rows["action"].value_counts(normalize=True)
        profile = {action: float(actions.get(action, 0.0)) for action in ACTION_CODES}
        profile["player_id"] = player_id
        profile["match_id"] = match_id
        profiles.append(profile)
    return pd.DataFrame(profiles)


def evaluate_style(data):
    profiles = style_profiles(data)
    if profiles.empty:
        return {"status": "not_evaluated", "reason": "no eligible player profiles"}

    feature_columns = ACTION_CODES
    x = profiles[feature_columns].to_numpy(dtype=float)
    groups = profiles["player_id"].to_numpy()
    split, reason = group_split(groups)
    if split is None:
        return {"status": "not_evaluated", "reason": reason}

    train_idx, test_idx = split
    train_x, test_x = x[train_idx], x[test_idx]
    distinct_train = np.unique(train_x, axis=0).shape[0]
    if distinct_train < 2:
        return {
            "status": "not_evaluated",
            "reason": "training players have fewer than two distinct action profiles",
        }

    cluster_count = min(3, distinct_train)
    kmeans = KMeans(n_clusters=cluster_count, n_init=10, random_state=42)
    train_clusters = kmeans.fit_predict(train_x)
    if len(np.unique(train_clusters)) < 2:
        return {
            "status": "not_evaluated",
            "reason": "K-Means produced fewer than two training clusters",
        }

    classifier = RandomForestClassifier(n_estimators=100, random_state=42)
    classifier.fit(train_x, train_clusters)
    test_clusters = kmeans.predict(test_x)
    predicted_clusters = classifier.predict(test_x)
    metrics = {
        "status": "evaluated",
        "train_players": int(pd.Series(groups[train_idx]).nunique()),
        "test_players": int(pd.Series(groups[test_idx]).nunique()),
        "clusters": int(cluster_count),
        "rf_kmeans_label_agreement": float(
            accuracy_score(test_clusters, predicted_clusters)
        ),
        "interpretation": (
            "RF agreement with K-Means pseudo-labels, not accuracy against human style labels"
        ),
    }
    if len(test_x) > cluster_count and len(np.unique(test_clusters)) > 1:
        metrics["held_out_silhouette"] = float(
            silhouette_score(test_x, test_clusters)
        )
    else:
        metrics["held_out_silhouette"] = None
        metrics["silhouette_note"] = "not defined for the held-out profile count or clusters"
    return metrics


def encode_history(actions):
    features = np.zeros(WINDOW_SIZE * len(ACTION_CODES), dtype=np.float32)
    for lag, action in enumerate(reversed(actions[-WINDOW_SIZE:])):
        if action in ACTION_CODES:
            offset = lag * len(ACTION_CODES) + ACTION_CODES.index(action)
            features[offset] = 1.0
    return features


def move_examples(data):
    x, y, groups, last_actions = [], [], [], []
    for (_, player_id), rows in player_data(data).groupby(
        ["match_id", "player_id"], sort=True
    ):
        rows = rows.sort_values("tick")
        actions = rows["action"].astype(str).tolist()
        for target_index in range(1, len(actions)):
            history = actions[max(0, target_index - WINDOW_SIZE):target_index]
            x.append(encode_history(history))
            y.append(actions[target_index])
            groups.append(player_id)
            last_actions.append(history[-1] if history else "")
    return (
        np.asarray(x, dtype=np.float32),
        np.asarray(y, dtype=str),
        np.asarray(groups, dtype=str),
        np.asarray(last_actions, dtype=str),
    )


def top_k_accuracy(y_true, ranked, k):
    return float(np.mean([actual in choices[:k] for actual, choices in zip(y_true, ranked)]))


def evaluate_moves(data):
    # TODO: Confirm the history feature definition with docs/SCHEMA.md.
    x, y, groups, last_actions = move_examples(data)
    if len(y) == 0:
        return {"status": "not_evaluated", "reason": "no eligible next-move sequences"}

    split, reason = group_split(groups)
    if split is None:
        return {"status": "not_evaluated", "reason": reason}
    train_idx, test_idx = split
    y_train, y_test = y[train_idx], y[test_idx]
    majority_ranking = [action for action, _ in Counter(y_train).most_common()]
    majority_prediction = majority_ranking[0]
    majority_ranked = [majority_ranking] * len(test_idx)

    transitions = defaultdict(Counter)
    for previous, target in zip(last_actions[train_idx], y_train):
        transitions[previous][target] += 1
    global_ranking = [action for action, _ in Counter(y_train).most_common()]
    markov_ranked = [
        [action for action, _ in transitions[previous].most_common()] or global_ranking
        for previous in last_actions[test_idx]
    ]
    markov_predictions = [ranking[0] for ranking in markov_ranked]

    metrics = {
        "status": "evaluated",
        "train_players": int(pd.Series(groups[train_idx]).nunique()),
        "test_players": int(pd.Series(groups[test_idx]).nunique()),
        "majority_top1": float(accuracy_score(y_test, [majority_prediction] * len(y_test))),
        "majority_top3": top_k_accuracy(y_test, majority_ranked, 3),
        "markov_top1": float(accuracy_score(y_test, markov_predictions)),
        "markov_top3": top_k_accuracy(y_test, markov_ranked, 3),
    }

    encoder = LabelEncoder()
    encoded_train = encoder.fit_transform(y_train)
    if len(encoder.classes_) < 2:
        metrics["xgboost"] = {
            "status": "not_evaluated",
            "reason": "training data contains only one target action",
        }
        return metrics

    model = XGBClassifier(
        objective="multi:softprob",
        num_class=len(encoder.classes_),
        n_estimators=100,
        max_depth=3,
        learning_rate=0.1,
        subsample=0.8,
        colsample_bytree=0.8,
        eval_metric="mlogloss",
        random_state=42,
        n_jobs=1,
        verbosity=0,
    )
    model.fit(x[train_idx], encoded_train)
    probabilities = model.predict_proba(x[test_idx])
    ranking_indices = np.argsort(probabilities, axis=1)[:, ::-1]
    model_ranked = [
        encoder.inverse_transform(indices).tolist() for indices in ranking_indices
    ]
    model_predictions = [ranking[0] for ranking in model_ranked]
    metrics["xgboost"] = {
        "status": "evaluated",
        "top1": float(accuracy_score(y_test, model_predictions)),
        "top3": top_k_accuracy(y_test, model_ranked, 3),
        "window_ticks": WINDOW_SIZE,
    }
    return metrics


def bot_examples(data):
    ids = data["player_id"].astype(str)
    is_bot = ids.str.upper().str.match(r"^BOT\d+$")
    is_human = data["is_human"] == 1
    selected = data[is_bot | is_human].copy()
    selected["bot_label"] = (
        selected["is_human"].eq(0)
        & selected["player_id"].str.upper().str.match(r"^BOT\d+$")
    ).astype(int)
    selected["reaction_ms"] = pd.to_numeric(selected["reaction_ms"], errors="coerce")
    return selected.dropna(subset=["reaction_ms"])


def binary_metrics(actual, predicted):
    return {
        "precision": float(precision_score(actual, predicted, zero_division=0)),
        "recall": float(recall_score(actual, predicted, zero_division=0)),
    }


def evaluate_bots(data):
    # TODO: Confirm bot labeling and the reaction-time feature definition against the schema.
    examples = bot_examples(data)
    if examples.empty:
        return {
            "status": "not_evaluated",
            "reason": "no labeled human or scripted-bot rows with reaction_ms",
        }

    groups = examples["player_id"].to_numpy()
    labels = examples["bot_label"].to_numpy()
    split, reason = group_split(groups, labels)
    if split is None:
        return {"status": "not_evaluated", "reason": reason}
    train_idx, test_idx = split
    x_train = examples.iloc[train_idx]["reaction_ms"].to_numpy().reshape(-1, 1)
    x_test = examples.iloc[test_idx]["reaction_ms"].to_numpy().reshape(-1, 1)
    y_train, y_test = labels[train_idx], labels[test_idx]

    human_train = x_train[y_train == 0, 0]
    if len(human_train) < 2 or float(np.std(human_train)) == 0.0:
        return {
            "status": "not_evaluated",
            "reason": "training human reaction times cannot define a z-score baseline",
        }
    z_scores = np.abs((x_test[:, 0] - np.mean(human_train)) / np.std(human_train))
    z_predictions = (z_scores > 2.0).astype(int)

    detector = IsolationForest(contamination="auto", random_state=42)
    detector.fit(x_train[y_train == 0])
    isolation_predictions = (detector.predict(x_test) == -1).astype(int)
    return {
        "status": "evaluated",
        "train_players": int(pd.Series(groups[train_idx]).nunique()),
        "test_players": int(pd.Series(groups[test_idx]).nunique()),
        "reaction_rows_test": int(len(y_test)),
        "z_score_threshold": 2.0,
        "z_score": binary_metrics(y_test, z_predictions),
        "isolation_forest": binary_metrics(y_test, isolation_predictions),
    }


def not_evaluated(reason):
    return {"status": "not_evaluated", "reason": reason}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path, help="directory of match CSV logs")
    args = parser.parse_args()

    data = load_matches(args.data)
    all_match_count = int(data["match_id"].nunique()) if not data.empty else 0
    if data.empty:
        reason = "no per-match CSV logs found"
        modules = {
            "style_classifier": not_evaluated(reason),
            "next_move_predictor": not_evaluated(reason),
            "bot_detector": not_evaluated(reason),
        }
        match_count = 0
        excluded_short_match_count = 0
        player_count = 0
    else:
        data, excluded_short_match_count = filter_analysis_matches(data)
        match_count = int(data["match_id"].nunique())
        player_count = int(player_data(data)["player_id"].nunique())
        if data.empty:
            reason = "all non-scripted-bot matches are shorter than 20 seconds"
            modules = {
                "style_classifier": not_evaluated(reason),
                "next_move_predictor": not_evaluated(reason),
                "bot_detector": not_evaluated(reason),
            }
        else:
            modules = {
                "style_classifier": evaluate_style(data),
                "next_move_predictor": evaluate_moves(data),
                "bot_detector": evaluate_bots(data),
            }

    results = {
        "data_directory": str(args.data),
        "total_match_count": all_match_count,
        "match_count": match_count,
        "excluded_short_match_count": excluded_short_match_count,
        "player_count_excluding_shared_cpu": player_count,
        "modules": modules,
    }
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    if all_match_count:
        print(
            "Matches: %d total, %d analyzed, %d short non-bot excluded | eligible player IDs: %d"
            % (all_match_count, match_count, excluded_short_match_count, player_count)
        )
    else:
        print("Matches: %d analyzed | eligible player IDs: %d" % (match_count, player_count))
    for name, result in modules.items():
        if result["status"] == "evaluated":
            details = ", ".join(
                "%s=%s" % (key, value)
                for key, value in result.items()
                if key not in {"status", "interpretation", "silhouette_note"}
            )
            print("%s: evaluated (%s)" % (name, details))
        else:
            print("%s: not evaluated (%s)" % (name, result["reason"]))
    print("Metrics saved to %s" % RESULTS_PATH)


if __name__ == "__main__":
    main()
