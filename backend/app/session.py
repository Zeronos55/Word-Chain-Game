"""ChainSession: the single state object that flows through every node of the agent."""
from __future__ import annotations

from typing import Literal, Optional

# typing_extensions, not typing: the API docs are built from these classes, which needs it before Python 3.12
from typing_extensions import NotRequired, TypedDict

from .scoring import ScoreBreakdown

Difficulty = Literal["easy", "medium", "hard"]
GameStatus = Literal["active", "completed", "forfeit"]
Outcome = Literal["win", "loss", "forfeit"]

MAX_ROUNDS = 10


class Idea(TypedDict):
    word: str
    answers: int  # how many familiar words the player could answer it with


class Thinking(TypedDict):
    considered: list[Idea]
    reason: str


class TurnEntry(TypedDict):
    """One word in the chain."""

    speaker: Literal["ai", "player"]
    word: str
    round: int
    valid: bool
    creative: NotRequired[bool]
    reason: NotRequired[str]
    score: NotRequired[ScoreBreakdown]
    thinking: NotRequired[Thinking]  # AI words only: the ideas it considered and why it chose this one


class TurnResult(TypedDict):
    """What happened in the latest turn: validation, score, cascade state and the AI's reply."""

    word: NotRequired[str]
    valid: NotRequired[bool]
    reason: NotRequired[str]  # why the word was invalid
    creative: NotRequired[bool]
    creative_reason: NotRequired[str]
    score: NotRequired[ScoreBreakdown]
    ai_word: NotRequired[Optional[str]]
    ai_attempts: NotRequired[int]


class ChainSession(TypedDict):
    """The whole state of one game."""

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
    last_turn: NotRequired[Optional[TurnResult]]
    # Working fields used inside a turn. The API leaves them out.
    pending_word: NotRequired[Optional[str]]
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
