# Design decisions

## Framework: LangGraph

The brief requires one `ChainSession` object that "travels through every stage of the agent". LangGraph's
`StateGraph` is built for exactly that: the graph's state schema **is** `ChainSession`, and each node receives
it and returns only the fields it changes. There is no second copy of game state anywhere in the agent.

Two compiled graphs share the same nodes (`app/agent.py`):

- **start:** `ai_move` → end. The AI plays the opening word.
- **turn:** `validate_word` → `judge_creativity` → `score_round` → `advance` → `ai_move` → end, with a
  branch to `finish` when the word is invalid, round 10 is complete, or the AI cannot find a word.

`finish` writes the game row and player stats. Between requests the session is saved as JSON in SQLite, so an
unfinished game survives a server restart too.

LangChain's model wrappers are not used: Claude is called through the official `anthropic` SDK inside the
nodes, which keeps the request (structured JSON output, effort, refusal fallbacks) explicit.

## ChainSession

The nine fields from the brief are kept exactly (`game_id`, `username`, `difficulty`, `current_round`,
`total_score`, `used_words`, `last_letter`, `cascade_streak`, `game_status`). Additions, all optional:

| Field | Why |
| --- | --- |
| `history` | Every word with speaker, round, creativity verdict and score breakdown, so the chat can be redrawn after a refresh |
| `outcome` | `win` / `loss` / `forfeit`, separate from `game_status` because `completed` covers both wins and losses |
| `end_reason` | Human-readable reason the game ended |
| `pending_word`, `last_turn` | Per-turn working fields: the word being judged and the result returned to the client |

`current_round` is the round the player is on, starting at 1. `used_words` includes the AI's words, so neither
side can repeat a word.

## Scoring and the cascade factor

`app/scoring.py` is a pure function applied in the brief's exact order:

1. +10 base for any valid word
2. +5 if the AI judges the word creative
3. ×2 on the sum of steps 1 and 2 when this is the 3rd or later creative word in a row
4. +1 per letter beyond 5, added after step 3 (so it is never doubled)

`cascade_streak` counts consecutive creative player words including the current one. A valid but non-creative
word resets it to 0. The cascade therefore applies to the 3rd, 4th, 5th… creative word in a row, and stops the
moment a common word is played. REMARKABLE as the 3rd creative word scores (10 + 5) × 2 + 5 = 35, as in the
brief; there is a test for it.

Only the player is scored. The AI's words are not.

## Who judges what

The LLM is never trusted with a rule that code can check.

- **Validity** (letters only, in the dictionary, right first letter, not used) is checked in code against the
  ENABLE word list. Same answer every time, no API call.
- **Creativity** is the one judgment the brief gives the AI. It depends only on how
  uncommon the word is; length has its own bonus in step 4. Claude is given the word's `wordfreq` frequency as
  evidence, then returns a JSON verdict and a short reason shown in the chat. Offline, or if a Claude call fails,
  the trained judge (next section) decides. If its files are missing too, a word is creative when its Zipf frequency is below 4.3 (used less than about 20 times per million words). The
  cutoff is one setting, `CREATIVE_ZIPF` in `app/words.py`, shared by the Claude prompt and this last-resort rule. It is set so that the brief's
  example word REMARKABLE (4.29) counts as creative. The trade-off is that familiar words such as SALAD and
  PASSPORT count too; at 3.0 only rare words like ZEPHYR would.
- **AI words** are proposed by the brain and then checked in code for dictionary, length, first letter,
  uniqueness and, on Hard, that it does not end in S. A rejected word is retried with the reason fed back, up
  to 5 times, then the dictionary picker supplies a compliant word. The AI also never plays slurs or profanity.

### The trained creativity judge

`app/judge.py` is a logistic regression trained by `train_judge.py`, in plain NumPy. It uses 28 clues per word: how
often the word is used, how often its root is used (so TABLES is treated like TABLE), whether its meaning is on
file, and 25 numbers describing its meaning, reduced from public GloVe word vectors. Length is not a clue, because the
brief scores it separately.

- **Labels:** 600 dictionary words were sampled across all frequency levels, two unsuitable ones were dropped, and
  REMARKABLE was added from the brief. Claude labelled the 598 sampled words "creative" or "everyday" without seeing
  their frequencies, in two passes: the second loosened the bar to match REMARKABLE. No person has reviewed them.
- **REMARKABLE** counts as 10 words in training, because the brief makes it a rule. With normal weight the judge
  narrowly called it everyday.
- **Result:** on 150 words kept out of training, the judge agrees with the labels on 129 (86%). The 4.3 frequency rule
  agrees on 115 (77%), and the cutoff that best fits the training labels (3.9) agrees on 118 (79%). This measures agreement with Claude's labels, not an objective truth.
- **Why not frequency alone:** SALAD and REMARKABLE are almost equally frequent, so no cutoff separates them well. The
  meaning clues let the judge call SALAD everyday and REMARKABLE creative.
- **Known limits:** it is stricter than the 4.3 rule, it is unsure about borderline words, and longer words are still
  called creative more often than short ones of similar frequency, even though it never sees length. The labels lean the same way.
- **Shipped model:** retrained on all 599 words after the test.

### Difficulty

| Level | AI word length | Offline frequency band (Zipf) | Extra rule |
| --- | --- | --- | --- |
| Easy | 4-6 | ≥ 4.0 (everyday) | |
| Medium | 6-8 | 3.0-4.6 (well-known) | |
| Hard | 8-12 | 1.5-3.4 (uncommon) | Never ends in S, enforced in code with retries |

The offline picker also avoids words ending in X, Q, Z or J when it can, so the player is not handed a dead end.

## Win / loss definition

| Outcome | When | Stats effect |
| --- | --- | --- |
| **Win** | The player completes all 10 rounds, or the AI cannot find any valid word | +1 win, +1 win for that difficulty, win streak +1 |
| **Loss** | The player submits an invalid or repeated word | Win streak reset to 0 |
| **Forfeit** | The player quits (`POST /quit`) | Counted as a game, not a win; win streak reset |

`current_streak` in player stats is the number of consecutive wins.

## Storage

SQLite via the standard library, in one file (`WORDCHAIN_DB`). Three tables:

- `games` (game_id, username, difficulty, final_score, rounds_completed, outcome, timestamp)
- `player_stats` (username, total_games, best_score, average_score, total_wins, wins_by_difficulty as JSON,
  current_streak)
- `sessions` (game_id, ChainSession JSON) for games in progress

The game row and the stats update are written in one transaction, and recording is idempotent per `game_id`,
so stats cannot drift from the games table or double-count a game.

## API

The brief's routes are served exactly as listed and mirrored under `/api` for the browser app, which lets one
process serve both the API and the built frontend. Every game route returns `{"session": ChainSession,
"turn": ...}`. An invalid word is a normal game event (HTTP 200, `valid: false`); HTTP errors are reserved for
real errors: 404 unknown game or player, 409 a turn on a finished game, 422 a malformed body.

## Assumptions to confirm

These were chosen as sensible defaults while the open questions in the planning doc are pending:

- Claude model `claude-opus-5-5` at low effort, switchable with `ANTHROPIC_MODEL`
- No sign-in: a username identifies the player
- No turn timer
- Player words must be in the dictionary; slang and proper nouns are rejected
