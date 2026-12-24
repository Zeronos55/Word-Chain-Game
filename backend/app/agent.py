"""LangGraph agent. The graph state IS the ChainSession."""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from . import brain as brain_mod
from . import strategy, words
from .scoring import score_word
from .session import MAX_ROUNDS, ChainSession


def build_graphs(brain: brain_mod.Brain, on_finish):
    """Return (start_graph, turn_graph). on_finish(session) persists a finished game."""

    # ---- nodes: each takes the ChainSession and returns only the fields it changes ----

    def brainstorm(s: ChainSession) -> dict:
        """Come up with words that meet every rule."""
        ideas, attempts = brain_mod.find_words(brain, s["difficulty"], s["last_letter"], s["used_words"],
                                               getattr(brain, "ideas", 1))
        return {"ai_ideas": ideas, "last_turn": {**(s.get("last_turn") or {}), "ai_attempts": attempts}}

    def choose_move(s: ChainSession) -> dict:
        """Weigh the ideas, looking one move ahead, and play one."""
        ideas = s["ai_ideas"]
        history = list(s.get("history") or [])
        last_turn = dict(s["last_turn"])
        if not ideas:
            # The AI is stuck: the player wins.
            last_turn["ai_word"] = None
            return {"game_status": "completed", "outcome": "win",
                    "end_reason": "The AI could not find a valid word.", "ai_ideas": None, "last_turn": last_turn}
        entry = {"speaker": "ai", "round": s["current_round"], "valid": True}
        if len(ideas) > 1:
            given = [h["word"][-1] for h in history if h["speaker"] == "ai"]
            word, entry["thinking"] = strategy.choose(ideas, s["difficulty"], s["cascade_streak"], given)
        else:
            word = ideas[0]
        history.append({**entry, "word": word})
        last_turn["ai_word"] = word
        return {
            "ai_ideas": None,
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
        return "finish" if s["game_status"] != "active" else "brainstorm"

    def after_ai(s: ChainSession) -> str:
        return "finish" if s["game_status"] != "active" else END

    # Start: the AI thinks of an opening word.
    start = StateGraph(ChainSession)
    for name, fn in [("brainstorm", brainstorm), ("choose_move", choose_move), ("finish", finish)]:
        start.add_node(name, fn)
    start.add_edge(START, "brainstorm")
    start.add_edge("brainstorm", "choose_move")
    start.add_conditional_edges("choose_move", after_ai, ["finish", END])
    start.add_edge("finish", END)

    # Turn: validate -> judge -> score -> advance -> brainstorm -> choose the reply (or finish).
    turn = StateGraph(ChainSession)
    for name, fn in [("validate_word", validate_word), ("judge_creativity", judge_creativity),
                     ("score_round", score_round), ("advance", advance), ("brainstorm", brainstorm),
                     ("choose_move", choose_move), ("finish", finish)]:
        turn.add_node(name, fn)
    turn.add_edge(START, "validate_word")
    turn.add_conditional_edges("validate_word", after_validate, ["finish", "judge_creativity"])
    turn.add_edge("judge_creativity", "score_round")
    turn.add_edge("score_round", "advance")
    turn.add_conditional_edges("advance", after_advance, ["finish", "brainstorm"])
    turn.add_edge("brainstorm", "choose_move")
    turn.add_conditional_edges("choose_move", after_ai, ["finish", END])
    turn.add_edge("finish", END)

    return start.compile(), turn.compile()
