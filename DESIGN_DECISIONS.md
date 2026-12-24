# Design decisions

## Framework: LangGraph

The brief requires one `ChainSession` object that "travels through every stage of the agent". LangGraph's
`StateGraph` is built for exactly that: the graph's state schema **is** `ChainSession`, and each node receives
it and returns only the fields it changes. There is no second copy of game state anywhere in the agent.

Two compiled graphs share the same nodes (`app/agent.py`):

- **start:** `brainstorm` → `choose_move` → end. The AI plays the opening word.
- **turn:** `validate_word` → `judge_creativity` → `score_round` → `advance` → `brainstorm` → `choose_move` → end, with a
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
| `last_turn` | The latest turn's validation, score breakdown, cascade state and AI word, which the turn route also returns as `turn` |
| `pending_word`, `ai_ideas` | Working fields used inside a turn: the word being judged and the words the AI is choosing between. The API leaves them out |

The same class describes the API's replies, so http://localhost:8000/docs lists every field and its type.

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

No model is trusted with a rule that code can check.

- **Validity** (letters only, in the dictionary, right first letter, not used) is checked in code against the
  game's dictionary. Same answer every time, no API call. The dictionary is the ENABLE word list plus about 900 modern
  and British words it lacks, such as INTERNET, EMAIL and FAVOURITE, because losing a game to an everyday word is unfair.
  Names, abbreviations and most slang are still rejected. To add a word, put it in `app/data/extra_words.txt`.
- **Creativity** is the one judgment the brief gives the AI. It depends only on how
  uncommon the word is; length has its own bonus in step 4. Claude is given the word's `wordfreq` frequency as
  evidence, then returns a JSON verdict and a short reason. Players see only the points, not the
  reason, which stays in the API response for debugging. Offline, or if a Claude call fails,
  the trained judge (next section) decides. If its files are missing too, a word is creative when its Zipf frequency is below 4.3 (used less than about 20 times per million words). The
  cutoff is one setting, `CREATIVE_ZIPF` in `app/words.py`, shared by the Claude prompt and this last-resort rule. It is set so that the brief's
  example word REMARKABLE (4.29) counts as creative. The trade-off is that familiar words such as SALAD and
  PASSPORT count too; at 3.0 only rare words like ZEPHYR would.
- **AI words** are proposed by the brain and then checked in code for dictionary, length, first letter,
  uniqueness and, on Hard, that it does not end in S. A rejected word is retried with the reason fed back, up
  to 5 times, then the dictionary picker supplies a compliant word. The AI also never plays slurs,
  profanity or sexual words.

### The trained opponent

`app/speller.py` is a small neural network that makes the AI's words. It is a language model over letters instead of
whole words: given the difficulty and the letters so far, it gives a probability for each next letter, draws one, and
repeats until it decides the word is finished. `train_opponent.py` trains it in plain NumPy, in a minute or two.

- **Why not an API or a downloaded model:** the game has to run on any PC. The model is about 420 KB, ships with the
  repo and needs nothing beyond `requirements.txt`. The brief names the agent framework but does not require an LLM.
- **What it learned from:** 11,100 dictionary words (2,679 easy, 4,045 medium, 4,376 hard) in each difficulty's length
  and commonness band. Hard examples never end in S, but that rule is still enforced in code.
- **How it plays:** it has no word list at play time, so it can misspell, e.g. NASTER. The agent's check rejects those
  and it tries again, up to 5 times. In 180 simulated games, 92% of its 1,800 words were accepted first time, 8% after
  a retry, and 2 came from the backup dictionary picker (once for X, which few words start with).
- **Known limits:** it mostly spells words it was trained on; about 2% of its playable words were not in its examples.
  It does not know what words mean.

### How the opponent reasons

`brainstorm` collects up to six words that pass every rule. `choose_move` (`app/strategy.py`) then looks one move ahead:
for each word it counts the familiar words the player could answer with (used at least once per million words, added -S
and -ED forms not counted). Y has about 56, S about 1,889.

- **Easy** leaves the most answers, **Medium** leans towards fewer, **Hard** goes for the fewest.
- **Creative streak:** once the player has 2 or more creative words in a row, Medium and Hard also favour letters with few
  creative answers, to stop the ×2.
- **Common words on Hard:** Hard may play a common word only when it leaves the player a harder letter than its uncommon
  ideas do. If an uncommon word leaves the same letter, it plays that one. In 200 simulated Hard games (2,000 AI words),
  8 were more common than Hard's usual range, and each left the hardest letter it had not already given.
- **Variety:** a letter it has already given becomes less attractive each time, so Hard is not all Y.

The ideas and the reason are stored with the AI's word in `history`, and the app shows them once the game is over so they
do not give away tactics during play. The reasoning is written rules on top of the trained model, not something the model
learned. Claude proposes one word at a time, because each is a paid call, so it skips this step.

In 250 simulated games per difficulty, against a player who picks familiar words at random:

| | Typical number of answers left (median) | Player's average score |
| --- | --- | --- |
| Easy | 810 → 951 | 166 → 174 |
| Medium | 950 → 523 | 167 → 155 |
| Hard | 671 → 363 | 168 → 149 |

Each cell is without reasoning → with it.

### Added endings: -S and -ED

A player cannot earn the +5 by adding -S or -ED to an everyday word. `judge_word` in `app/brain.py` finds the root
(`strip_endings` in `app/words.py`) and passes only the root to the judge, so the rule holds for the trained judge,
Claude and the frequency backup alike. TABLES is judged as TABLE; APHORISMS still earns the bonus because APHORISM does.
Words that naturally end that way, such as GLASS, SACRED and SPECIES, are judged as themselves. The root is found by
spelling rules plus a short exception list, so an unusual word can occasionally be matched to the wrong root. The brief's
length bonus is unchanged and still counts every letter.

### The trained creativity judge

`app/judge.py` is a logistic regression trained by `train_judge.py`, in plain NumPy. It uses 28 clues per word: how
often the word is used, how often its closest common relative is used, whether its meaning is on file, and 25 numbers
describing its meaning, reduced from public GloVe word vectors. Length is not a clue, because the brief scores it
separately.

- **Word families:** the clues describe the base form, so TABLE and TABLES, or ABANDON and ABANDONED, get the same
  verdict. Of 6,259 common words, 259 (4%) still have an -S, -ED or -ING form judged differently. In the first
  version it was about half.
- **Labels:** 2,419 words, 1,922 for training and 497 only for testing. Most were sampled across all frequency levels;
  about 325 training words were hand-picked everyday objects and short uncommon words, where the judge was weakest.
  All were labelled by Claude with one rule: everyday if most people would say it in ordinary daily talk, creative if it
  is formal, technical, literary or more precise. No person has reviewed them.
- **REMARKABLE** counts as 10 words in training, because the brief makes it a rule.
- **Result:** on the 497 test words, which neither version was trained on, the judge agrees with the labels on 428
  (86%). The first version agrees on 410 (82%) and the 4.3 frequency rule on 361 (73%). The first 298 test words had
  been scored before the hand-picked words were chosen; on the 199 added afterwards the count is 175 (88%) against 162
  (81%) for the first version. This measures agreement with Claude's labels, not an objective truth.
- **Why not frequency alone:** SALAD and REMARKABLE are almost equally frequent, so no cutoff separates them well.
- **Known limits:** it is stricter than the 4.3 rule and unsure about borderline words. Longer words are still called
  creative more often than short ones of similar frequency. The labels lean the same way, since formal and technical
  English words tend to be longer.

### Difficulty

| Level | AI word length | Frequency band the opponent learned (Zipf) | Extra rule |
| --- | --- | --- | --- |
| Easy | 4-6 | ≥ 4.0 (everyday) | |
| Medium | 6-8 | 3.0-4.6 (well-known) | |
| Hard | 8-12 | 1.5-3.4 (uncommon) | Never ends in S, enforced in code with retries |

Its examples leave out words ending in X, Q, Z or J, and the backup picker avoids them when it can, so the player is not handed a dead end.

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
- `sessions` (game_id, ChainSession JSON) for every game, so one in progress can be continued

The brief saves a game record when a game is complete, so an unfinished game is not in `games` or the stats. When the
player comes back, the app asks whether to continue it. Choosing not to counts as quitting, which records a forfeit.
Usernames are case-sensitive: "Ming" and "ming" are two players.

The game row and the stats update are written in one transaction, and recording is idempotent per `game_id`,
so stats cannot drift from the games table or double-count a game. The average is recalculated from the games table.

## API

The brief's routes are served exactly as listed and mirrored under `/api` for the browser app, which lets one
process serve both the API and the built frontend. Every game route returns `{"session": ChainSession,
"turn": ...}`. An invalid word is a normal game event (HTTP 200, `valid: false`); HTTP errors are reserved for
real errors: 404 unknown game or player, 409 a turn on a finished game or while
the previous move is still being processed, 422 a malformed body.

Two things go beyond the brief's list, both so that nobody loses a game by accident:

- **`round` in the turn body (optional).** If a reply gets lost, the app sends the same word again. The server sees that
  the round was already played with that word and returns the result instead of treating it as a new, wrong word. While
  the server cannot be reached, the app keeps the game on screen and retries every 2 seconds.
- **`GET /players/{username}/unfinished-game`** returns the game to offer when a player comes back, or null.

## Choices the brief leaves open

- **No sign-in.** A username identifies the player, so anyone who types it plays as them.
- **No turn timer.** The brief does not mention one.
- **Player words must be in the dictionary.** The brief says an invalid word ends the game but not what makes one invalid.
- **Claude is optional.** If a key is set, the game uses `claude-opus-5-5` at low effort (`ANTHROPIC_MODEL` changes it).
  Its requests are tested against a fake server, not the real API.
- **Made for a computer screen.** The brief does not ask for a phone layout.
