"""FastAPI server for the word chain game."""
from __future__ import annotations

import mimetypes
import os
import re
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import words
from .agent import build_graphs
from .brain import make_brain
from .session import ChainSession, Difficulty, Outcome, TurnResult, new_session
from .storage import Store


class StartRequest(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    difficulty: Difficulty

    @field_validator("username")
    @classmethod
    def clean_username(cls, v: str) -> str:
        v = v.strip()
        if not re.fullmatch(r"[A-Za-z0-9_\-]{1,32}", v):
            raise ValueError("username may use letters, digits, _ and - only")
        return v


class TurnRequest(BaseModel):
    word: str = Field(max_length=64)
    round: Optional[int] = Field(None, description="The round this word is for. Send it to make a retry safe: "
                                 "the same word for a round that was already played is not played twice.")


class GameResponse(BaseModel):
    session: ChainSession
    turn: Optional[TurnResult] = None


class UnfinishedGame(BaseModel):
    session: Optional[ChainSession] = Field(description="null if the player has no unfinished game")


class WinsByDifficulty(BaseModel):
    easy: int
    medium: int
    hard: int


class GameRecord(BaseModel):
    game_id: str
    difficulty: Difficulty
    final_score: int
    rounds_completed: int
    outcome: Outcome
    timestamp: str


class PlayerStats(BaseModel):
    username: str
    total_games: int
    best_score: int
    average_score: float
    total_wins: int
    wins_by_difficulty: WinsByDifficulty
    current_streak: int
    recent_games: list[GameRecord]


class LeaderboardEntry(BaseModel):
    rank: int
    username: str
    best_score: int
    total_games: int
    total_wins: int
    average_score: float


class LeaderboardResponse(BaseModel):
    players: list[LeaderboardEntry]


def create_app(db_path: str | None = None, brain=None) -> FastAPI:
    db_path = db_path or os.getenv("WORDCHAIN_DB", str(Path(__file__).resolve().parent.parent / "wordchain.db"))
    store = Store(db_path)
    brain = brain or make_brain()
    start_graph, turn_graph = build_graphs(brain, on_finish=store.record_game)

    app = FastAPI(title="AI Word Chain", version="1.0.0")
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
    app.state.store = store
    app.state.brain = brain

    def public(s: ChainSession) -> dict:
        return {k: v for k, v in s.items() if k not in ("pending_word", "ai_ideas")}

    def get_session(game_id: str) -> ChainSession:
        s = store.load_session(game_id)
        if s is None:
            raise HTTPException(404, f"Game {game_id} not found")
        return s

    def already_played(s: ChainSession, req: TurnRequest) -> bool:
        """True if this is a repeat of a word that already counted, sent again because the reply got lost."""
        if req.round is None:
            return False
        entry = next((h for h in s["history"] if h["speaker"] == "player" and h["round"] == req.round), None)
        if entry and entry["word"] == words.normalise(req.word):
            return True
        if entry or (s["game_status"] == "active" and req.round != s["current_round"]):
            raise HTTPException(409, f"This game is no longer on round {req.round}")
        return False

    playing: set[str] = set()  # games with a turn or quit in progress
    playing_lock = threading.Lock()

    @contextmanager
    def one_at_a_time(game_id: str):
        """Refuse a second move on a game while the first is still being processed, so no round counts twice."""
        with playing_lock:
            if game_id in playing:
                raise HTTPException(409, "The previous move is still being processed")
            playing.add(game_id)
        try:
            yield
        finally:
            with playing_lock:
                playing.discard(game_id)

    api = APIRouter()

    @api.get("/health")
    def health():
        return {"ok": True, "brain": brain.name}

    @api.post("/game/start", response_model=GameResponse, status_code=201)
    def start(req: StartRequest):
        s = new_session(uuid.uuid4().hex[:12], req.username, req.difficulty)
        s = start_graph.invoke(s)
        store.save_session(s)
        return {"session": public(s), "turn": s.get("last_turn")}

    @api.post("/game/{game_id}/turn", response_model=GameResponse)
    def turn(game_id: str, req: TurnRequest):
        with one_at_a_time(game_id):
            s = get_session(game_id)
            if already_played(s, req):
                return {"session": public(s), "turn": s.get("last_turn")}
            if s["game_status"] != "active":
                raise HTTPException(409, "This game is already over")
            s = turn_graph.invoke({**s, "pending_word": req.word, "last_turn": None})
            s["pending_word"] = None
            store.save_session(s)
            return {"session": public(s), "turn": s.get("last_turn")}

    @api.get("/game/{game_id}/state", response_model=GameResponse)
    def state(game_id: str):
        return {"session": public(get_session(game_id))}

    @api.post("/game/{game_id}/quit", response_model=GameResponse)
    def quit_game(game_id: str):
        with one_at_a_time(game_id):
            s = get_session(game_id)
            if s["game_status"] != "active":
                raise HTTPException(409, "This game is already over")
            s = {**s, "game_status": "forfeit", "outcome": "forfeit", "end_reason": "Player quit."}
            store.record_game(s)
            store.save_session(s)
            return {"session": public(s)}

    @api.get("/players/{username}/unfinished-game", response_model=UnfinishedGame)
    def unfinished_game(username: str):
        """Lets the app offer to continue a game the player left."""
        s = store.unfinished_session(username)
        return {"session": public(s) if s else None}

    @api.get("/stats/{username}", response_model=PlayerStats)
    def stats(username: str):
        data = store.stats(username)
        if data is None:
            raise HTTPException(404, f"No games found for {username}")
        return data

    @api.get("/leaderboard", response_model=LeaderboardResponse)
    def leaderboard():
        return {"players": store.leaderboard()}

    # The spec's routes live at the root (/game/start, /leaderboard, ...).
    # The same routes are mirrored under /api for the browser app.
    app.include_router(api)
    app.include_router(api, prefix="/api", include_in_schema=False)

    # Serve the built frontend if present, so one process runs the whole demo.
    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist.exists():
        # Some Windows PCs have .js registered as plain text, and browsers refuse to run that.
        mimetypes.add_type("text/javascript", ".js")
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/", include_in_schema=False)
        def spa():
            return FileResponse(dist / "index.html")

    return app


app = create_app()
