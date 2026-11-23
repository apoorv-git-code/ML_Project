"""Small prediction API for the Adaptive Fighter AI demo."""

from collections import Counter
from typing import Dict, List

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field


ACTIONS = [
    "IDLE", "MOVE_LEFT", "MOVE_RIGHT", "JUMP", "BLOCK", "PUNCH", "KICK", "GRAB"
]


class HistoryRequest(BaseModel):
    history: List[str] = Field(default_factory=list, max_length=100)
    player_id: str = "UNKNOWN"


class StyleRequest(BaseModel):
    action_counts: Dict[str, int] = Field(default_factory=dict)


class BotRequest(BaseModel):
    reaction_ms: float
    human_mean_ms: float = 300.0
    human_std_ms: float = 100.0


app = FastAPI(title="Adaptive Fighter AI")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8080", "http://127.0.0.1:8080"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def valid_history(history):
    return [action for action in history if action in ACTIONS][-10:]


@app.get("/health")
def health():
    return {"status": "ok", "fallback": "cpuAct"}


@app.post("/predict/next-action")
def predict_next_action(request: HistoryRequest):
    history = valid_history(request.history)
    if not history:
        return {"action": "IDLE", "source": "fallback-majority"}

    counts = Counter(history)
    ranked = counts.most_common()
    action = ranked[0][0]

    if len(history) >= 2:
        previous = history[-2]
        following = [
            request.history[index + 1]
            for index, value in enumerate(request.history[:-1])
            if value == previous
            and index + 1 < len(request.history)
            and request.history[index + 1] in ACTIONS
        ]
        if following:
            action = Counter(following).most_common(1)[0][0]
            return {"action": action, "source": "markov-fallback"}

    return {"action": action, "source": "majority-fallback"}


@app.post("/predict/style")
def predict_style(request: StyleRequest):
    counts = {
        action: int(request.action_counts.get(action, 0))
        for action in ACTIONS
    }
    total = sum(counts.values())
    if not total:
        return {"style": "unsure", "source": "insufficient-data"}

    attack = counts["PUNCH"] + counts["KICK"] + counts["GRAB"]
    defensive = counts["BLOCK"] + counts["JUMP"]
    movement = counts["MOVE_LEFT"] + counts["MOVE_RIGHT"]
    if attack / total >= 0.30:
        style = "rusher"
    elif defensive / total >= 0.25:
        style = "defensive"
    elif movement / total >= 0.30:
        style = "mobile"
    else:
        style = "combo"
    return {"style": style, "source": "rule-baseline"}


@app.post("/predict/bot")
def predict_bot(request: BotRequest):
    std = request.human_std_ms
    if std <= 0:
        return {"is_bot": False, "score": 0.0, "source": "invalid-human-std"}

    z_score = abs(request.reaction_ms - request.human_mean_ms) / std
    is_bot = z_score > 2.0
    return {
        "is_bot": is_bot,
        "z_score": round(z_score, 6),
        "source": "z-score-baseline",
    }
