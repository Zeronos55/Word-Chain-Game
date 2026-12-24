"""SQLite persistence: games, player stats, and live sessions. Survives restarts."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone

from .session import ChainSession

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    game_id TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    final_score INTEGER NOT NULL,
    rounds_completed INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('win','loss','forfeit')),
    timestamp TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS player_stats (
    username TEXT PRIMARY KEY,
    total_games INTEGER NOT NULL DEFAULT 0,
    best_score INTEGER NOT NULL DEFAULT 0,
    average_score REAL NOT NULL DEFAULT 0,
    total_wins INTEGER NOT NULL DEFAULT 0,
    wins_by_difficulty TEXT NOT NULL DEFAULT '{"easy":0,"medium":0,"hard":0}',
    current_streak INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions (
    game_id TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def rounds_completed(s: ChainSession) -> int:
    return sum(1 for h in s.get("history") or [] if h["speaker"] == "player" and h["valid"])


class Store:
    def __init__(self, path: str) -> None:
        self.path = path
        self._lock = threading.Lock()  # every query takes it: the connection is shared between request threads
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.commit()

    # ---- sessions ----
    def save_session(self, s: ChainSession) -> None:
        with self._lock, self.db:
            self.db.execute(
                "INSERT INTO sessions(game_id, data, updated_at) VALUES (?,?,?) "
                "ON CONFLICT(game_id) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at",
                (s["game_id"], json.dumps(s), _now()),
            )

    def load_session(self, game_id: str) -> ChainSession | None:
        with self._lock:
            row = self.db.execute("SELECT data FROM sessions WHERE game_id=?", (game_id,)).fetchone()
        return json.loads(row["data"]) if row else None

    def unfinished_session(self, username: str) -> ChainSession | None:
        """The player's most recent game that is still active."""
        with self._lock:
            row = self.db.execute(
                "SELECT data FROM sessions WHERE json_extract(data, '$.username')=? "
                "AND json_extract(data, '$.game_status')='active' ORDER BY updated_at DESC, rowid DESC LIMIT 1",
                (username,)).fetchone()
        return json.loads(row["data"]) if row else None

    # ---- finished games ----
    def record_game(self, s: ChainSession) -> bool:
        """Write the game row and update stats in one transaction. Idempotent per game_id."""
        outcome = s.get("outcome") or "loss"
        with self._lock, self.db:
            if self.db.execute("SELECT 1 FROM games WHERE game_id=?", (s["game_id"],)).fetchone():
                return False
            self.db.execute(
                "INSERT INTO games VALUES (?,?,?,?,?,?,?)",
                (s["game_id"], s["username"], s["difficulty"], s["total_score"],
                 rounds_completed(s), outcome, _now()),
            )
            row = self.db.execute("SELECT * FROM player_stats WHERE username=?", (s["username"],)).fetchone()
            if row is None:
                stats = {"total_games": 0, "best_score": 0, "average_score": 0.0, "total_wins": 0,
                         "wins_by_difficulty": {"easy": 0, "medium": 0, "hard": 0}, "current_streak": 0}
            else:
                stats = dict(row)
                stats["wins_by_difficulty"] = json.loads(row["wins_by_difficulty"])
            n = stats["total_games"] + 1
            # from the games table, not the previous average, so rounding errors never add up
            stats["average_score"] = self.db.execute(
                "SELECT ROUND(AVG(final_score), 2) FROM games WHERE username=?", (s["username"],)).fetchone()[0]
            stats["total_games"] = n
            stats["best_score"] = max(stats["best_score"], s["total_score"])
            if outcome == "win":
                stats["total_wins"] += 1
                stats["wins_by_difficulty"][s["difficulty"]] += 1
                stats["current_streak"] += 1
            else:
                stats["current_streak"] = 0
            self.db.execute(
                "INSERT INTO player_stats VALUES (?,?,?,?,?,?,?) ON CONFLICT(username) DO UPDATE SET "
                "total_games=excluded.total_games, best_score=excluded.best_score, "
                "average_score=excluded.average_score, total_wins=excluded.total_wins, "
                "wins_by_difficulty=excluded.wins_by_difficulty, current_streak=excluded.current_streak",
                (s["username"], stats["total_games"], stats["best_score"], stats["average_score"],
                 stats["total_wins"], json.dumps(stats["wins_by_difficulty"]), stats["current_streak"]),
            )
        return True

    def stats(self, username: str) -> dict | None:
        with self._lock:
            row = self.db.execute("SELECT * FROM player_stats WHERE username=?", (username,)).fetchone()
            if not row:
                return None
            out = dict(row)
            out["wins_by_difficulty"] = json.loads(out["wins_by_difficulty"])
            out["recent_games"] = [dict(r) for r in self.db.execute(
                "SELECT game_id, difficulty, final_score, rounds_completed, outcome, timestamp FROM games "
                "WHERE username=? ORDER BY timestamp DESC LIMIT 10", (username,))]
        return out

    def leaderboard(self, limit: int = 10) -> list[dict]:
        with self._lock:
            rows = self.db.execute(
                "SELECT username, best_score, total_games, total_wins, average_score FROM player_stats "
                "ORDER BY best_score DESC, total_wins DESC, username ASC LIMIT ?", (limit,)).fetchall()
        return [{"rank": i + 1, **dict(r)} for i, r in enumerate(rows)]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
