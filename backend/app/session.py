"""ChainSession: the single state object that flows through every node of the agent."""
from __future__ import annotations

from typing import Literal, Optional, TypedDict

from typing_extensions import NotRequired

Difficulty = Literal["easy", "medium", "hard"]
GameStatus = Literal["active", "completed", "forfeit"]
Outcome = Literal["win", "loss", "forfeit"]

MAX_ROUNDS = 10


class TurnEntry(TypedDict):
    speaker: Literal["ai", "player"]
    word: str
    round: int
    valid: bool
    creative: NotRequired[bool]
    reason: NotRequired[str]
    score: NotRequired[dict]
    thinking: NotRequired[dict]  # AI words only: the ideas it considered and why it chose this one


class ChainSession(TypedDict):
    # Fields required by the brief (section 3.1)
    game_id: str
    username: str
    difficulty: Difficulty
    current_round: int
    total_score: int
    used_words: list[str]
    last_letter: str
    cascade_streak: int
    game_status: GameStatus
    # Additions (documented in DESIGN_DECISIONS.md)
    history: NotRequired[list[TurnEntry]]
    outcome: NotRequired[Optional[Outcome]]
    end_reason: NotRequired[Optional[str]]
    # Per-turn working fields, cleared at the start of each turn
    pending_word: NotRequired[Optional[str]]
    last_turn: NotRequired[Optional[dict]]
    ai_ideas: NotRequired[Optional[list[str]]]


def new_session(game_id: str, username: str, difficulty: Difficulty) -> ChainSession:
    return ChainSession(
        game_id=game_id,
        username=username,
        difficulty=difficulty,
        current_round=1,
        total_score=0,
        used_words=[],
        last_letter="",
        cascade_streak=0,
        game_status="active",
        history=[],
        outcome=None,
        end_reason=None,
        pending_word=None,
        last_turn=None,
        ai_ideas=None,
    )
