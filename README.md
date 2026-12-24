# AI Word Chain

A full-stack word chain game: you play 10 rounds against an AI agent. The AI opens with a word, you reply
with a word that starts with its last letter, and the AI answers back. An invalid or repeated word ends the
game. Creative (uncommon) words earn bonuses, and three in a row trigger a ×2 cascade.

- **Backend:** Python 3.10+, FastAPI, LangGraph agent, SQLite
- **Frontend:** React + Vite + TypeScript, chat-style UI
- **AI:** two small models trained for this game, an opponent that makes its own words and a creativity judge. They
  come with the repo, so there is no API key, internet or extra download; Claude is optional

![Hard mode game](screenshots/game-hard.png)

## Run it locally

You need Python 3.10+ and Node 18+.

```bash
# 1. Backend
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Frontend (build once; the backend serves it)
cd ../frontend
npm install
npm run build

# 3. Start everything on http://localhost:8000
cd ../backend
uvicorn app.main:app --port 8000
```

Open http://localhost:8000, enter a name, pick a difficulty and play.

The game server is the `uvicorn` command, so the game works while that window is open. If it stops or the computer goes to
sleep mid-game, nothing is lost: start it again and the page carries on. If you close the page, it offers to continue your
game when you come back.

**Frontend hot reload while developing:** run the backend as above, then `cd frontend && npm run dev` and open
http://localhost:5173 (Vite proxies `/api` to port 8000).

### Using Claude as the AI

You don't need this to play. Without a key the game runs fully offline on its own trained models: the opponent spells
its own words and the judge decides creativity (both below). To let Claude do both instead:

```bash
ant auth login            # or: export ANTHROPIC_API_KEY=sk-ant-...
uvicorn app.main:app --port 8000
```

To check which one is active, open http://localhost:8000/health: `claude`, or `offline` for the game's own trained models.

### How the opponent thinks

Before each move it comes up with six words, counts how many familiar words the player could answer each one with, and
picks one: generous on Easy, a little pushy on Medium, and the hardest letter it can find on Hard. When the game is over,
**Why this word?** under each AI word shows its reason.

### Retrain the opponent

The opponent learned to spell from about 11,000 example words, one letter at a time. To train it again:

```bash
cd backend && python train_opponent.py    # a minute or two, then restart the game
```

It prints how many of the words it makes are playable, with examples. Difficulty bands are in `DIFFICULTY_RULES` and
words the AI must never play are in `BLOCKED_PREFIXES` and `BLOCKED_WORDS`, all in `app/words.py`.

### Retrain the creativity judge

The judge learned from 2,419 labelled words (1,922 to learn from, 497 kept for testing) in `backend/app/data/creativity_labels.csv`. To teach it your taste,
change `yes`/`no` in the `creative` column on `train` rows or add rows (`labelled_by` can be your name, `set` should be `train`), then:

```bash
cd backend && python train_judge.py    # takes a few seconds, then restart the game
```

It prints how many unseen test words it gets right. One changed label nudges the judge rather than forcing that
word's verdict, so correct several similar words to shift it.

### Environment variables

All optional. Set them in the terminal before starting the backend.

| Variable | Default | Purpose |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | unset | Turns on the Claude brain |
| `ANTHROPIC_MODEL` | `claude-opus-5-5` | Claude model for word generation and judging |
| `ANTHROPIC_EFFORT` | `low` | Effort level; word games need little thinking |
| `WORDCHAIN_OFFLINE` | `0` | `1` uses the game's own models even with a key |
| `WORDCHAIN_DB` | `backend/wordchain.db` | SQLite file; stats survive restarts |

## API

All routes return JSON. Game routes always return the full `ChainSession` under `session`.
The same routes are also served under `/api/...` for the browser app. Interactive docs: http://localhost:8000/docs

| Method | Route | What it does |
| --- | --- | --- |
| POST | `/game/start` | Body `{"username", "difficulty"}`. Creates a `ChainSession`; the AI plays the opening word |
| POST | `/game/{game_id}/turn` | Body `{"word"}`, plus an optional `"round"` that makes a resend safe. Returns validation, score breakdown, cascade state and the AI's reply |
| GET | `/game/{game_id}/state` | Current `ChainSession` |
| POST | `/game/{game_id}/quit` | Ends the game as a forfeit and saves the result |
| GET | `/stats/{username}` | Player stats plus the last 10 games |
| GET | `/leaderboard` | Top 10 players by best score |
| GET | `/players/{username}/unfinished-game` | Extra: the game to offer when a player comes back, or null |

## Tests

```bash
cd backend && pytest -q
```

120 tests cover the trained opponent, its reasoning, the judge, scoring, word rules, all three difficulties, Hard mode's no-S rule, win/loss/forfeit, stats
persistence across a restart and the API. See [TESTING.md](TESTING.md).

## Project layout

```
backend/
  app/session.py    ChainSession TypedDict (the agent state)
  app/agent.py      LangGraph graphs: start and turn
  app/scoring.py    4-step scoring with the cascade factor
  app/words.py      dictionary, word rules, backup word picker
  app/brain.py      trained models or Claude, retry-until-compliant loop
  app/speller.py    trained opponent: spells the AI's words letter by letter
  app/strategy.py   the opponent's reasoning: compares its ideas and picks one
  train_opponent.py trains the opponent
  app/judge.py      trained creativity judge
  train_judge.py    trains the judge from app/data/creativity_labels.csv
  build_vectors.py  rebuilds the word-meaning file (only if the dictionary changes)
  app/storage.py    SQLite: games, player_stats, sessions
  app/main.py       FastAPI routes
  app/data/words.txt  ENABLE word list (public domain)
  app/data/extra_words.txt  modern and British words ENABLE lacks, from SCOWL (licence inside)
frontend/           React + Vite app
screenshots/        one full game per difficulty, a loss, stats, leaderboard
DESIGN_DECISIONS.md, TESTING.md
```
