"""ClaudeBrain request shape and parsing, using a fake HTTP transport (no network, no key)."""
import json

import anthropic
import httpx2 as httpx

from app.brain import ClaudeBrain, choose_ai_word


def fake_client(replies, seen):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append((dict(request.headers), body))
        text = replies.pop(0)
        return httpx.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": body["model"],
            "content": [{"type": "text", "text": text}],
            "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        })
    return anthropic.Anthropic(api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_judge_sends_structured_request():
    seen = []
    brain = ClaudeBrain(fake_client(['{"creative": true, "reason": "rare word"}'], seen))
    assert brain.judge("quixotic") == (True, "rare word")
    headers, body = seen[0]
    assert body["model"] == "claude-opus-5-5"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in headers["anthropic-beta"]


def test_judge_gets_word_frequency_as_evidence():
    seen = []
    brain = ClaudeBrain(fake_client(['{"creative": false, "reason": "common"}'] * 2, seen))
    brain.judge("remarkable")
    brain.judge("zyzzyvas")
    common, unknown = (body["messages"][0]["content"] for _, body in seen)
    assert "about 19.5 times per million" in common and "less than 1 times per million" in common
    assert "Ignore its length" in common
    assert "too rarely to measure" in unknown


def test_hard_mode_rejects_s_then_accepts():
    seen = []
    brain = ClaudeBrain(fake_client(['{"word": "Elephants"}', '{"word": "elephant"}'], seen))
    word, attempts = choose_ai_word(brain, "hard", "e", [])
    assert word == "elephant" and attempts == 2
    retry_prompt = seen[1][1]["messages"][0]["content"]
    assert "ends in S" in retry_prompt
