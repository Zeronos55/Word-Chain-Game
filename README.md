# AI Word Chain

A full-stack word chain game: you play 10 rounds against an AI agent. The AI opens with a word, you reply
with a word that starts with its last letter, and the AI answers back. An invalid or repeated word ends the
game. Creative (uncommon) words earn bonuses, and three in a row trigger a ×2 cascade.

- **Backend:** Python 3.10+, FastAPI, LangGraph agent, SQLite
- **Frontend:** React + Vite + TypeScript, chat-style UI
- **AI:** a creativity judge trained for this game, plus a dictionary word picker; or Claude when a key is set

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

**Frontend hot reload while developing:** run the backend as above, then `cd frontend && npm run dev` and open
http://localhost:5173 (Vite proxies `/api` to port 8000).

### Using Claude as the AI

Without credentials the game runs fully offline: the AI picks words from a 172k-word dictionary and the trained
judge (below) decides creativity. To let Claude generate words and judge creativity:

```bash
ant auth login            # or: export ANTHROPIC_API_KEY=sk-ant-...
uvicorn app.main:app --port 8000
```

To check which one is active, open http://localhost:8000/health: `claude`, or `offline` for the trained judge plus the dictionary.

### Retrain the creativity judge

The judge learned from 2,419 labelled words (1,922 to learn from, 497 kept for testing) in `backend/app/data/creativity_labels.csv`. To teach it your taste,
change `yes`/`no` in the `creative` column on `train` rows or add rows (`labelled_by` can be your name, `set` should be `train`), then:

```bash
cd backend && python train_judge.py    # takes a few seconds, then restart the game
```

It prints how many unseen test words it gets right. One changed label nudges the judge rather than forcing that
word's verdict, so correct several similar words to shift it.

### Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | unset | Turns on the Claude brain |
| `ANTHROPIC_MODEL` | `claude-opus-5-5` | Claude model for word generation and judging |
| `ANTHROPIC_EFFORT` | `low` | Effort level; word games need little thinking |
| `WORDCHAIN_OFFLINE` | `0` | `1` forces the offline brain even with a key |
| `WORDCHAIN_DB` | `backend/wordchain.db` | SQLite file; stats survive restarts |

## API

All routes return JSON. Game routes always return the full `ChainSession` under `session`.
The same routes are also served under `/api/...` for the browser app. Interactive docs: http://localhost:8000/docs

| Method | Route | What it does |
| --- | --- | --- |
| POST | `/game/start` | Body `{"username", "difficulty"}`. Creates a `ChainSession`; the AI plays the opening word |
| POST | `/game/{game_id}/turn` | Body `{"word"}`. Returns validation, score breakdown, cascade state and the AI's reply |
| GET | `/game/{game_id}/state` | Current `ChainSession` |
| POST | `/game/{game_id}/quit` | Ends the game as a forfeit and saves the result |
| GET | `/stats/{username}` | Player stats plus the last 10 games |
| GET | `/leaderboard` | Top 10 players by best score |

## Tests

```bash
cd backend && pytest -q
```

88 tests cover the trained judge, scoring, word rules, all three difficulties, Hard mode's no-S rule, win/loss/forfeit, stats
persistence across a restart and the API. See [TESTING.md](TESTING.md).

## Project layout

```
backend/
  app/session.py    ChainSession TypedDict (the agent state)
  app/agent.py      LangGraph graphs: start and turn
  app/scoring.py    4-step scoring with the cascade factor
  app/words.py      dictionary, word rules, offline word picker
  app/brain.py      Claude brain + offline brain, retry-until-compliant loop
  app/judge.py      trained creativity judge
  train_judge.py    trains the judge from app/data/creativity_labels.csv
  build_vectors.py  rebuilds the word-meaning file (only if the dictionary changes)
  app/storage.py    SQLite: games, player_stats, sessions
  app/main.py       FastAPI routes
  app/data/words.txt  ENABLE word list (public domain)
frontend/           React + Vite app
screenshots/        one full game per difficulty, a loss, stats, leaderboard
DESIGN_DECISIONS.md, TESTING.md
```
