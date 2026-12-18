"""LangGraph agent. The graph state IS the ChainSession."""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from . import brain as brain_mod
from . import words
from .scoring import score_word
from .session import MAX_ROUNDS, ChainSession


def build_graphs(brain: brain_mod.Brain, on_finish):
    """Return (start_graph, turn_graph). on_finish(session) persists a finished game."""

    # ---- nodes: each takes the ChainSession and returns only the fields it changes ----

    def ai_move(s: ChainSession) -> dict:
        word, attempts = brain_mod.choose_ai_word(brain, s["difficulty"], s["last_letter"], s["used_words"])
        history = list(s.get("history") or [])
        last_turn = dict(s.get("last_turn") or {})
        if word is None:
            # The AI is stuck: the player wins.
            last_turn["ai_word"] = None
            return {"game_status": "completed", "outcome": "win",
                    "end_reason": "The AI could not find a valid word.", "last_turn": last_turn}
        history.append({"speaker": "ai", "word": word, "round": s["current_round"], "valid": True})
        last_turn.update({"ai_word": word, "ai_attempts": attempts})
        return {
            "used_words": s["used_words"] + [word],
            "last_letter": word[-1],
            "history": history,
            "last_turn": last_turn,
        }

    def validate_word(s: ChainSession) -> dict:
        word = words.normalise(s.get("pending_word") or "")
        problem = words.check_player_word(word, s["last_letter"], s["used_words"])
        history = list(s.get("history") or [])
        if problem:
            history.append({"speaker": "player", "word": word, "round": s["current_round"],
                            "valid": False, "reason": problem})
            return {"game_status": "completed", "outcome": "loss", "end_reason": problem,
                    "history": history,
                    "last_turn": {"word": word, "valid": False, "reason": problem}}
        return {"pending_word": word, "last_turn": {"word": word, "valid": True}}

    def judge_creativity(s: ChainSession) -> dict:
        creative, reason = brain_mod.judge_word(brain, s["pending_word"])
        return {"last_turn": {**s["last_turn"], "creative": creative, "creative_reason": reason}}

    def score_round(s: ChainSession) -> dict:
        word = s["pending_word"]
        turn = s["last_turn"]
        breakdown = score_word(word, turn["creative"], s["cascade_streak"])
        history = list(s.get("history") or [])
        history.append({"speaker": "player", "word": word, "round": s["current_round"], "valid": True,
                        "creative": turn["creative"], "reason": turn["creative_reason"], "score": breakdown})
        return {
            "total_score": s["total_score"] + breakdown["round_score"],
            "cascade_streak": breakdown["streak"],
            "used_words": s["used_words"] + [word],
            "last_letter": word[-1],
            "history": history,
            "last_turn": {**turn, "score": breakdown},
        }

    def advance(s: ChainSession) -> dict:
        if s["current_round"] >= MAX_ROUNDS:
            return {"game_status": "completed", "outcome": "win",
                    "end_reason": f"All {MAX_ROUNDS} rounds completed."}
        return {"current_round": s["current_round"] + 1}

    def finish(s: ChainSession) -> dict:
        on_finish(s)
        return {}

    # ---- routing ----
    def after_validate(s: ChainSession) -> str:
        return "finish" if s["game_status"] != "active" else "judge_creativity"

    def after_advance(s: ChainSession) -> str:
        return "finish" if s["game_status"] != "active" else "ai_move"

    def after_ai(s: ChainSession) -> str:
        return "finish" if s["game_status"] != "active" else END

    # Start: the AI generates the opening word.
    start = StateGraph(ChainSession)
    start.add_node("ai_move", ai_move)
    start.add_node("finish", finish)
    start.add_edge(START, "ai_move")
    start.add_conditional_edges("ai_move", after_ai, ["finish", END])
    start.add_edge("finish", END)

    # Turn: validate -> judge -> score -> advance -> AI reply (or finish).
    turn = StateGraph(ChainSession)
    for name, fn in [("validate_word", validate_word), ("judge_creativity", judge_creativity),
                     ("score_round", score_round), ("advance", advance), ("ai_move", ai_move),
                     ("finish", finish)]:
        turn.add_node(name, fn)
    turn.add_edge(START, "validate_word")
    turn.add_conditional_edges("validate_word", after_validate, ["finish", "judge_creativity"])
    turn.add_edge("judge_creativity", "score_round")
    turn.add_edge("score_round", "advance")
    turn.add_conditional_edges("advance", after_advance, ["finish", "ai_move"])
    turn.add_conditional_edges("ai_move", after_ai, ["finish", END])
    turn.add_edge("finish", END)

    return start.compile(), turn.compile()
