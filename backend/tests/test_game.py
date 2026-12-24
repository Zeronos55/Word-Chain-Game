"""End-to-end game scenarios through the API with a scripted AI brain."""
import threading

import pytest
from fastapi.testclient import TestClient

from app import words
from app.main import create_app
from app.session import new_session
from app.storage import Store


class ScriptedBrain:
    """Deterministic brain: picks dictionary words; creative if word is in `creative`."""

    name = "scripted"

    def __init__(self, creative=(), bad_first=None):
        self.creative = set(creative)
        self.bad_first = list(bad_first or [])
        self.proposals = []

    def judge(self, word):
        return word in self.creative, "scripted"

    def propose(self, difficulty, last_letter, used, feedback=None):
        if self.bad_first:
            w = self.bad_first.pop(0)
        else:
            w = words.offline_pick(difficulty, last_letter, used)
        self.proposals.append(w)
        return w


def player_word(letter, used, length=5):
    for w in sorted(words.dictionary()):
        if w.startswith(letter) and len(w) == length and w not in used and w[-1] not in "xqzjv":
            return w
    for w in sorted(words.dictionary()):
        if w.startswith(letter) and w not in used:
            return w


@pytest.fixture
def make_client(tmp_path):
    def _make(brain=None, db="game.db"):
        return TestClient(create_app(str(tmp_path / db), brain=brain or ScriptedBrain()))
    return _make


def start(client, user="alice", difficulty="easy"):
    r = client.post("/game/start", json={"username": user, "difficulty": difficulty})
    assert r.status_code == 201, r.text
    return r.json()["session"]


def play_valid(client, s):
    w = player_word(s["last_letter"], s["used_words"])
    r = client.post(f"/game/{s['game_id']}/turn", json={"word": w})
    assert r.status_code == 200, r.text
    return r.json()


def test_start_returns_chain_session(make_client):
    c = make_client()
    s = start(c)
    for key in ["game_id", "username", "difficulty", "current_round", "total_score", "used_words",
                "last_letter", "cascade_streak", "game_status"]:
        assert key in s
    assert s["current_round"] == 1 and s["game_status"] == "active"
    assert len(s["used_words"]) == 1 and s["last_letter"] == s["used_words"][0][-1]


@pytest.mark.parametrize("difficulty", ["easy", "medium", "hard"])
def test_full_ten_round_game_is_a_win(make_client, difficulty):
    c = make_client()
    s = start(c, difficulty=difficulty)
    for i in range(10):
        data = play_valid(c, s)
        s = data["session"]
        assert data["turn"]["valid"]
    assert s["game_status"] == "completed" and s["outcome"] == "win"
    assert s["total_score"] >= 100
    # AI words respect the difficulty, and Hard never ends in S
    ai_words = [h["word"] for h in s["history"] if h["speaker"] == "ai"]
    assert len(ai_words) == 10  # opening + 9 replies; no reply after round 10
    for w in ai_words:
        lo, hi = words.DIFFICULTY_RULES[difficulty]["min"], words.DIFFICULTY_RULES[difficulty]["max"]
        assert lo <= len(w) <= hi
        if difficulty == "hard":
            assert not w.endswith("s")
    st = c.get("/stats/alice").json()
    assert st["total_wins"] == 1 and st["wins_by_difficulty"][difficulty] == 1


def test_invalid_word_ends_game_as_loss(make_client):
    c = make_client()
    s = start(c)
    r = c.post(f"/game/{s['game_id']}/turn", json={"word": "zzzzqq"})
    data = r.json()
    assert data["turn"]["valid"] is False
    assert data["session"]["game_status"] == "completed" and data["session"]["outcome"] == "loss"
    assert c.post(f"/game/{s['game_id']}/turn", json={"word": "apple"}).status_code == 409


def test_repeated_word_ends_game(make_client):
    # The AI opens with AREA, which also starts with its own last letter, so the player can repeat it.
    c = make_client(ScriptedBrain(bad_first=["area"]))
    s = start(c)
    assert s["used_words"] == ["area"]
    r = c.post(f"/game/{s['game_id']}/turn", json={"word": "AREA"}).json()
    assert r["turn"]["valid"] is False and "already" in r["turn"]["reason"]
    assert r["session"]["outcome"] == "loss"


def test_case_and_whitespace_are_ignored(make_client):
    c = make_client(ScriptedBrain(bad_first=["area"]))
    s = start(c)
    r = c.post(f"/game/{s['game_id']}/turn", json={"word": "  Apple "}).json()
    assert r["turn"]["valid"] and r["turn"]["word"] == "apple"


def test_ai_stuck_means_player_wins(make_client):
    class StuckBrain(ScriptedBrain):
        def propose(self, *a, **k):
            if self.proposals:
                return None
            self.proposals.append("area")
            return "area"
    c = make_client(StuckBrain())
    s = start(c)
    import app.brain as b
    orig = b.words.offline_pick
    b.words.offline_pick = lambda *a, **k: None
    try:
        r = c.post(f"/game/{s['game_id']}/turn", json={"word": "apple"}).json()
    finally:
        b.words.offline_pick = orig
    assert r["session"]["outcome"] == "win" and "could not find" in r["session"]["end_reason"]


def test_cascade_through_api(make_client):
    c = make_client(ScriptedBrain())
    s = start(c)
    brain = c.app.state.brain
    streaks = []
    for _ in range(4):
        w = player_word(s["last_letter"], s["used_words"])
        brain.creative.add(words.strip_endings(w))  # the judge sees the root
        data = c.post(f"/game/{s['game_id']}/turn", json={"word": w}).json()
        s = data["session"]
        streaks.append((s["cascade_streak"], data["turn"]["score"]["cascade_applied"]))
    assert streaks == [(1, False), (2, False), (3, True), (4, True)]


def test_hard_mode_retries_until_no_s(make_client):
    brain = ScriptedBrain(bad_first=["elephants", "telescopes"])
    c = make_client(brain)
    s = start(c, difficulty="hard")
    assert not s["used_words"][0].endswith("s")
    assert brain.proposals[:2] == ["elephants", "telescopes"]


def test_quit_records_forfeit(make_client):
    c = make_client()
    s = start(c, user="bob")
    play_valid(c, s)
    r = c.post(f"/game/{s['game_id']}/quit").json()
    assert r["session"]["game_status"] == "forfeit"
    st = c.get("/stats/bob").json()
    assert st["total_games"] == 1 and st["total_wins"] == 0 and st["current_streak"] == 0
    assert st["recent_games"][0]["outcome"] == "forfeit"


def test_stats_survive_restart(make_client):
    c1 = make_client(db="persist.db")
    s = start(c1, user="carol")
    c1.post(f"/game/{s['game_id']}/turn", json={"word": "qqqq"})
    s2 = start(c1, user="carol")
    c2 = make_client(db="persist.db")  # a fresh app on the same database = server restart
    st = c2.get("/stats/carol").json()
    assert st["total_games"] == 1
    # a game in progress also survives the restart
    assert c2.get(f"/game/{s2['game_id']}/state").json()["session"]["game_status"] == "active"


def test_leaderboard_orders_by_best_score(make_client):
    c = make_client()
    for user, rounds in [("ann", 3), ("ben", 1), ("cat", 2)]:
        s = start(c, user=user)
        for _ in range(rounds):
            s = play_valid(c, s)["session"]
        c.post(f"/game/{s['game_id']}/quit")
    board = c.get("/leaderboard").json()["players"]
    assert [p["username"] for p in board] == ["ann", "cat", "ben"]
    assert board[0]["rank"] == 1


def test_api_errors(make_client):
    c = make_client()
    assert c.get("/game/nope/state").status_code == 404
    assert c.get("/stats/nobody").status_code == 404
    assert c.post("/game/start", json={"username": "x", "difficulty": "insane"}).status_code == 422
    assert c.post("/game/start", json={"username": "", "difficulty": "easy"}).status_code == 422


def test_api_prefix_mirror(make_client):
    c = make_client()
    r = c.post("/api/game/start", json={"username": "dan", "difficulty": "medium"})
    assert r.status_code == 201


def test_second_move_during_a_turn_is_refused(make_client):
    class SlowBrain(ScriptedBrain):
        judging, release = threading.Event(), threading.Event()

        def judge(self, word):
            self.judging.set()
            assert self.release.wait(10)
            return super().judge(word)

    brain = SlowBrain(bad_first=["area"])
    c = make_client(brain)
    s = start(c)
    url = f"/game/{s['game_id']}"
    first = []
    t = threading.Thread(target=lambda: first.append(c.post(f"{url}/turn", json={"word": "apple"})))
    t.start()
    try:
        assert brain.judging.wait(10)
        assert c.post(f"{url}/turn", json={"word": "arrow"}).status_code == 409
        assert c.post(f"{url}/quit").status_code == 409
    finally:
        brain.release.set()
        t.join()
    assert first[0].json()["turn"]["valid"]
    s = c.get(f"{url}/state").json()["session"]
    assert s["game_status"] == "active" and s["current_round"] == 2
    assert c.post(f"{url}/quit").status_code == 200  # the game is free again


def test_average_score_does_not_drift(tmp_path):
    store = Store(str(tmp_path / "avg.db"))
    scores = [101, 100, 100] * 40
    for i, score in enumerate(scores):
        store.record_game({**new_session(f"g{i}", "dee", "easy"), "total_score": score, "outcome": "win"})
    assert store.stats("dee")["average_score"] == round(sum(scores) / len(scores), 2)


def test_resending_a_word_after_a_lost_reply_is_safe(make_client):
    c = make_client(ScriptedBrain(bad_first=["area"]))
    s = start(c)
    url = f"/game/{s['game_id']}/turn"
    first = c.post(url, json={"word": "apple", "round": 1}).json()
    again = c.post(url, json={"word": " Apple", "round": 1})
    assert again.status_code == 200 and again.json() == first  # nothing played or scored twice
    assert c.post(url, json={"word": "arrow", "round": 1}).status_code == 409  # a different word for a played round
    assert c.post(url, json={"word": "arrow", "round": 5}).status_code == 409
    s = c.get(f"/game/{s['game_id']}/state").json()["session"]
    assert s["game_status"] == "active" and s["current_round"] == 2


@pytest.mark.parametrize("ending", ["win", "loss"])
def test_resending_the_last_word_shows_the_result(make_client, ending):
    c = make_client()
    s = start(c)
    for _ in range(9 if ending == "win" else 0):
        s = play_valid(c, s)["session"]
    word = player_word(s["last_letter"], s["used_words"]) if ending == "win" else "zzzzqq"
    body = {"word": word, "round": s["current_round"]}
    replies = [c.post(f"/game/{s['game_id']}/turn", json=body).json() for _ in range(2)]
    assert replies[0] == replies[1] and replies[1]["session"]["outcome"] == ending
    assert c.get("/stats/alice").json()["total_games"] == 1


def test_unfinished_game_is_offered_until_it_ends(make_client):
    c = make_client()
    url = "/players/alice/unfinished-game"
    assert c.get(url).json() == {"session": None}
    s = play_valid(c, start(c))["session"]
    start(c, user="Alice")  # usernames are case-sensitive, so this is another player
    assert c.get(url).json()["session"] == s
    c.post(f"/game/{s['game_id']}/quit")
    assert c.get(url).json() == {"session": None}


def test_api_docs_describe_the_chain_session(make_client):
    c = make_client()
    doc = c.get("/openapi.json").json()
    schemas = doc["components"]["schemas"]
    assert set(schemas["ChainSession"]["required"]) == {
        "game_id", "username", "difficulty", "current_round", "total_score", "used_words", "last_letter",
        "cascade_streak", "game_status"}
    assert schemas["ChainSession"]["properties"]["game_status"]["enum"] == ["active", "completed", "forfeit"]
    assert schemas["GameResponse"]["properties"]["session"] == {"$ref": "#/components/schemas/ChainSession"}
    for path, method in [("/game/start", "post"), ("/game/{game_id}/turn", "post"), ("/game/{game_id}/state", "get"),
                         ("/game/{game_id}/quit", "post")]:
        replies = doc["paths"][path][method]["responses"]
        ok = replies.get("200") or replies["201"]
        assert ok["content"]["application/json"]["schema"] == {"$ref": "#/components/schemas/GameResponse"}


def test_every_game_route_returns_the_same_chain_session(make_client):
    c = make_client()
    s = start(c)
    fields = set(s)
    s = play_valid(c, s)["session"]
    assert set(s) == fields
    assert c.get(f"/game/{s['game_id']}/state").json()["session"] == s
    assert set(c.post(f"/game/{s['game_id']}/quit").json()["session"]) == fields
