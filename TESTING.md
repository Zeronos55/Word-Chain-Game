# Testing

Run everything with:

```bash
cd backend && pytest -q        # 120 tests, about 20 seconds, no network or API key needed
```

Game tests use a scripted AI brain so results are deterministic. Claude tests use a fake HTTP transport, so they
check the real SDK request without calling the API.

## Scoring (`tests/test_scoring.py`)

| Case | Expected |
| --- | --- |
| REMARKABLE, creative, 3rd creative in a row | 10 + 5 = 15, ×2 = 30, +5 length = **35** |
| CAT, common | 10, no length bonus |
| Creative, only 2nd in a row | 15 + length, no cascade |
| 6th creative in a row | Cascade still applies |
| 12-letter creative cascade word | (15 × 2) + 7: length bonus is not doubled |
| Common word after a 4-word streak | Streak resets to 0, no cascade |
| 5 vs 6 letters | 0 vs +1 length bonus |

## Word rules (`tests/test_words.py`)

| Case | Expected |
| --- | --- |
| Wrong first letter, repeated, not a word, non-letters, empty | Each rejected with a clear reason |
| AI words on every difficulty, for 19 starting letters | Right length, right letter, in dictionary |
| 200 Hard-mode AI words | None ends in S |
| Hard mode AI word ELEPHANTS | Rejected; ELEPHANT accepted |
| Creativity offline (ZEPHYR, REMARKABLE vs TABLE, ENTERTAINMENT) | Decided by rarity only, never length |
| INTERNET, EMAIL, WIFI, FAVOURITE | Accepted |
| Names such as LONDON | Rejected |
| Offensive or sexual words | Never played by the AI; lookalikes such as ANALYSIS still can be |

## The opponent's reasoning (`tests/test_strategy.py`)

| Case | Expected |
| --- | --- |
| PLANES, PLENTY, PLANET on each difficulty | Easy leaves S (most answers), Medium and Hard leave Y (fewest) |
| Hard has a common and an uncommon word that leave the same letter | Plays the uncommon one; a common word only wins with a harder letter |
| Player was already given Y three times | Switches letter and says so |
| 2 creative words in a row | Medium and Hard try to stop the streak; Easy does not |
| Only one idea, or all ideas end in the same letter | The reason says so |
| Start a game | Ideas and reason are saved with the AI's word |

## Trained opponent (`tests/test_opponent.py`)

| Case | Expected |
| --- | --- |
| 270 words made per difficulty | Over 70% playable first time and different from each other |
| About 100 words in a row per difficulty, every starting letter except X | All follow the difficulty rules, none repeated |
| Misspelling, then a Hard word ending in S | Both rejected and retried |
| Model always misspells, or its file is missing | The dictionary picker steps in |
| No API key | The trained models play |
| Training on two words | It learns to spell both |

## Trained judge (`tests/test_judge.py`)

| Case | Expected |
| --- | --- |
| REMARKABLE, ZEPHYR vs TABLE, SALAD, ENTERTAINMENT | Creative vs everyday |
| Word with no meaning on file | Still gets a verdict |
| Forms of one word (TABLE, TABLES) | Same verdict |
| 497 words kept out of training | Judge agrees with more labels than the frequency rule |
| Labels edited but not retrained | Test fails as a reminder |
| Bad label in the CSV | Clear error |
| Claude fails, then the judge fails | Falls back to the judge, then to word frequency |

## Added endings (`tests/test_endings.py`)

| Case | Expected |
| --- | --- |
| TABLES, STUDIES, STOPPED, WOLVES | Judged as TABLE, STUDY, STOP, WOLF |
| GLASS, SACRED, SPECIES, NEWS | Judged as themselves |
| Claude active | Only ever asked about the root |
| Sample of every -S and -ED word in the dictionary, trained judge and frequency backup | Same verdict as the root |
| TABLES length bonus | Still +1, as in the brief |

## Full games through the API (`tests/test_game.py`)

| Scenario | Expected |
| --- | --- |
| Start a game | `ChainSession` has all 9 required fields, round 1, AI opening word in `used_words` |
| Full 10-round game on Easy, Medium and Hard | Outcome `win`; 10 AI words (opening + 9 replies, none after round 10); AI lengths match the difficulty; Hard words never end in S; stats show the win |
| Invalid word | Game ends as `loss`; a further turn returns 409 |
| Repeated word (AI opens AREA, player plays AREA) | Rejected as already used; `loss` |
| Mixed case and spaces ("  Apple ") | Accepted as `apple` |
| 4 creative words in a row | Streak 1, 2, 3, 4; cascade on the 3rd and 4th only |
| Hard mode AI proposes ELEPHANTS, TELESCOPES | Both rejected; a compliant word is played |
| AI cannot find any word | Player wins, with the reason shown |
| Quit | Status `forfeit`; stats count the game, no win, streak 0 |
| Server restart (new app on the same DB) | Stats and an in-progress game are still there |
| Second move or quit sent while a turn is being processed | Refused with 409; the round counts once |
| Same word sent again after a lost reply, mid-game or on the last word | Same result returned; nothing counts twice |
| Different word for a round already played | Refused with 409; the game is unharmed |
| Unfinished game | Offered to that player until it ends |
| API docs | Every game route returns the same `ChainSession`, with all 9 required fields listed |
| Average score over 120 games | Equals the true average, no rounding drift |
| Leaderboard | Ordered by best score, ranked from 1 |
| Errors | 404 unknown game or player; 422 bad difficulty or empty username |

## Claude brain (`tests/test_claude_brain.py`)

| Case | Expected |
| --- | --- |
| Creativity judgment | Request uses `claude-opus-5-5`, JSON schema output and refusal fallbacks; verdict parsed |
| Frequency evidence | The judge is given the word's frequency and told to ignore length |
| Hard mode retry | First answer ending in S is rejected and the reason is sent back; second answer accepted |

## Manual and UI checks

Checked in a real browser at 1280 × 800:

| Case | Expected |
| --- | --- |
| Quit | Asks first; Escape or "Keep playing" returns to the game |
| Refresh, or start with the same name in another browser | Asks whether to continue the unfinished game |
| Server stopped, word sent, server started again | A notice shows, then the word is played by itself |
| Reply lost after the server scored the word | Counted once, the game goes on |
| Game ended in another window | Shows the result and "Play again" |
| Game continued in another window | Shows where it stands now |
| Look up another player in My stats | You still play under your own name |

`screenshots/` was produced by a headless browser script playing real games against the running app:

| Screenshot | Shows |
| --- | --- |
| `start-screen.png` | Name, difficulty picker, scoring help |
| `easy-mid-game-cascade.png` | Live round counter, score and creative streak about to hit ×2 |
| `game-easy.png`, `game-medium.png`, `game-hard.png` | One full 10-round game per difficulty, cascade bubbles, win summary |
| `game-loss-invalid-word.png` | Invalid word ends the game with the reason |
| `stats.png` | Player stats, wins by difficulty, recent games |
| `leaderboard.png` | Top players by best score |

## Start file (`start-game.bat`, checked by hand)

Checked on Windows with Python 3.10, 3.13 and 3.14:

| Case | Expected |
| --- | --- |
| First start, folder name with spaces, brackets and `&` | Installs, then the game answers and a move works |
| Second start | No setup, game opens |
| Started twice | Second one opens the running game instead of starting another |
| Port 8000 used by another program | Uses 8001 |
| `.venv` made with a Python that was since removed | Rebuilt, game opens |
| Opened inside the ZIP, no Python, or folder nested too deep | Says what is wrong and what to do |
