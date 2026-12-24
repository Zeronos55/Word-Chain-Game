import { useEffect, useRef, useState } from 'react'
import { api, ApiError, untilAnswered, wait } from './api'
import Dialog from './Dialog'
import type { ChainSession, Difficulty, TurnEntry } from './types'

const LEVELS: { id: Difficulty; label: string; hint: string }[] = [
  { id: 'easy', label: 'Easy', hint: 'AI plays 4-6 letter everyday words' },
  { id: 'medium', label: 'Medium', hint: 'AI plays 6-8 letter interesting words' },
  { id: 'hard', label: 'Hard', hint: 'AI plays 8-12 letter rare words, never ending in S' },
]

interface Props {
  username: string
  setUsername: (u: string) => void
  onShowStats: () => void
}

export default function Game({ username, setUsername, onShowStats }: Props) {
  const [session, setSession] = useState<ChainSession | null>(null)
  const [difficulty, setDifficulty] = useState<Difficulty>('easy')
  const [word, setWord] = useState('')
  const [pending, setPending] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [lost, setLost] = useState(false)
  const [quitting, setQuitting] = useState(false)
  // A game this player left, and whether to start the new one they asked for if they drop it.
  const [unfinished, setUnfinished] = useState<{ session: ChainSession; startNext: boolean } | null>(null)
  const chatEnd = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)

  // Offer to continue a game that was left unfinished.
  useEffect(() => {
    if (!username) return
    untilAnswered(() => api.unfinished(username), setLost)
      .then((r) => r.session && setUnfinished({ session: r.session, startNext: false }))
      .catch(() => {}) // Start game checks again
    // Only when the page opens: typing a name must not look up every letter.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [])

  useEffect(() => {
    chatEnd.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [session?.history.length, pending])

  useEffect(() => {
    if (session?.game_status === 'active' && !busy) input.current?.focus()
  }, [session, busy])

  async function start() {
    setError(null)
    setBusy(true)
    try {
      const name = username.trim()
      const left = (await api.unfinished(name)).session
      if (left) setUnfinished({ session: left, startNext: true })
      else setSession((await api.start(name, difficulty)).session)
    } catch (e) {
      setError((e as ApiError).message)
    } finally {
      setBusy(false)
    }
  }

  async function dropUnfinished() {
    const { session: left, startNext } = unfinished!
    setUnfinished(null)
    setError(null)
    setBusy(true)
    try {
      await api.quit(left.game_id)
    } catch (e) {
      // 409: it has already ended, which is what we wanted.
      if ((e as ApiError).status !== 409) {
        setError((e as ApiError).message)
        return
      }
    } finally {
      setBusy(false)
    }
    if (startNext) await start()
  }

  /** Shows the game as the server has it, for when it changed somewhere else. Returns it. */
  async function sync(gameId: string) {
    const latest = (await untilAnswered(() => api.state(gameId), setLost)).session
    setSession(latest)
    return latest
  }

  function showProblem(e: unknown) {
    const problem = e as ApiError
    if (problem.status === 404) setSession(null) // the server no longer has this game
    setError(problem.message)
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!session || !word.trim() || busy) return
    const { game_id: id, current_round: round } = session
    const w = word.trim()
    setPending(w)
    setWord('')
    setBusy(true)
    setError(null)
    try {
      for (;;) {
        try {
          setSession((await untilAnswered(() => api.turn(id, w, round), setLost)).session)
          return
        } catch (err) {
          if ((err as ApiError).status !== 409) throw err
        }
        // The game ended or moved on in another tab, or the server is still working on this word.
        const latest = await sync(id)
        if (latest.game_status !== 'active') return
        if (latest.current_round !== round) {
          setError('This game was continued in another window. This is where it stands now.')
          return
        }
        await wait(1000)
      }
    } catch (err) {
      setWord(w)
      showProblem(err)
    } finally {
      setPending(null)
      setBusy(false)
    }
  }

  async function quit() {
    if (!session) return
    const id = session.game_id
    setQuitting(false)
    setError(null)
    setBusy(true)
    try {
      setSession((await untilAnswered(() => api.quit(id), setLost)).session)
    } catch (e) {
      try {
        if ((e as ApiError).status !== 409) throw e
        const latest = await sync(id) // it had already ended
        if (latest.game_status === 'active') setError((e as ApiError).message)
      } catch (err) {
        showProblem(err)
      }
    } finally {
      setBusy(false)
    }
  }

  function reset() {
    setSession(null)
    setError(null)
  }

  const connection = lost && (
    <p className="notice" role="status">
      Can't reach the game server. Your game is saved, and it will carry on by itself once the server is back.
    </p>
  )

  if (!session) {
    return (
      <section className="card setup">
        <h2>New game</h2>
        <p className="muted">
          The AI opens with a word. Reply with a word that starts with its last letter. An invalid or repeated
          word ends the game; survive 10 rounds to win.
        </p>
        <label className="field">
          <span>Your name</span>
          <input
            value={username}
            maxLength={32}
            placeholder="e.g. ming"
            onChange={(e) => setUsername(e.target.value.replace(/[^A-Za-z0-9_-]/g, ''))}
          />
        </label>
        <div className="field">
          <span>Difficulty</span>
          <div className="levels" role="radiogroup">
            {LEVELS.map((l) => (
              <button
                key={l.id}
                role="radio"
                aria-checked={difficulty === l.id}
                className={`level ${l.id} ${difficulty === l.id ? 'selected' : ''}`}
                onClick={() => setDifficulty(l.id)}
              >
                <strong>{l.label}</strong>
                <span>{l.hint}</span>
              </button>
            ))}
          </div>
        </div>
        <ScoringHelp />
        {connection}
        {error && <p className="error">{error}</p>}
        <button className="primary big" disabled={!username.trim() || busy} onClick={start}>
          {busy ? 'Starting…' : 'Start game'}
        </button>
        {unfinished && (
          <Dialog
            title="Continue your last game?"
            confirm="Continue"
            cancel="Quit that game"
            focus="confirm"
            onConfirm={() => {
              setUnfinished(null)
              setSession(unfinished.session)
            }}
            onCancel={dropUnfinished}
            onDismiss={() => setUnfinished(null)}
          >
            {unfinished.session.username}, you left your {unfinished.session.difficulty} game on round{' '}
            {unfinished.session.current_round} of 10 with {unfinished.session.total_score} points. Quitting it counts as
            a forfeit.
          </Dialog>
        )}
      </section>
    )
  }

  const over = session.game_status !== 'active'
  const playerTurns = session.history.filter((h) => h.speaker === 'player' && h.valid)
  const cascadeLive = session.cascade_streak >= 2

  return (
    <section className="game">
      <div className="scoreboard card">
        <div className="stat">
          <span className="label">Round</span>
          <span className="value">
            {Math.min(session.current_round, 10)}
            <small>/10</small>
          </span>
        </div>
        <div className="stat">
          <span className="label">Score</span>
          <span className="value">{session.total_score}</span>
        </div>
        <div className={`stat streak ${session.cascade_streak >= 3 ? 'on' : cascadeLive ? 'warm' : ''}`}>
          <span className="label">Creative streak</span>
          <span className="value">{session.cascade_streak}</span>
          <span className="tag">
            {session.cascade_streak >= 3
              ? '×2 cascade active'
              : session.cascade_streak === 2
                ? 'next creative word ×2'
                : 'x2 from 3 in a row'}
          </span>
        </div>
        <div className="rounds" aria-label="Rounds">
          {Array.from({ length: 10 }, (_, i) => {
            const t = playerTurns[i]
            return (
              <span
                key={i}
                className={`dot ${t ? (t.score?.cascade_applied ? 'cascade' : t.creative ? 'creative' : 'done') : ''}`}
                title={t ? `${t.word}: +${t.score?.round_score}` : `Round ${i + 1}`}
              />
            )
          })}
        </div>
        <span className={`pill ${session.difficulty}`}>{session.difficulty}</span>
      </div>

      <div className="chat card" aria-live="polite">
        {session.history.map((h, i) => (
          <Bubble key={i} entry={h} showThinking={over} />
        ))}
        {pending && (
          <>
            <div className="bubble player pending">
              <div className="word">{pending.toUpperCase()}</div>
            </div>
            <div className="bubble ai typing">
              <span />
              <span />
              <span />
            </div>
          </>
        )}
        {over && <GameOver session={session} onAgain={reset} onStats={onShowStats} />}
        <div ref={chatEnd} />
      </div>

      {!over && (
        <form className="composer card" onSubmit={submit}>
          <span className="letter" title="Your word must start with this letter">
            {session.last_letter.toUpperCase()}
          </span>
          <input
            ref={input}
            value={word}
            disabled={busy}
            maxLength={40}
            autoComplete="off"
            spellCheck={false}
            placeholder={`A word starting with ${session.last_letter.toUpperCase()}…`}
            onChange={(e) => setWord(e.target.value.replace(/[^A-Za-z]/g, ''))}
          />
          <button className="primary" disabled={busy || !word}>
            Play
          </button>
          <button type="button" className="ghost" onClick={() => setQuitting(true)} disabled={busy}>
            Quit
          </button>
        </form>
      )}
      {connection}
      {error && <p className="error">{error}</p>}
      {quitting && (
        <Dialog
          title="Quit this game?"
          confirm="Quit game"
          cancel="Keep playing"
          focus="cancel"
          onConfirm={quit}
          onCancel={() => setQuitting(false)}
        >
          It counts as a forfeit and ends your win streak. Your score so far is saved.
        </Dialog>
      )}
    </section>
  )
}

function Bubble({ entry, showThinking }: { entry: TurnEntry; showThinking: boolean }) {
  if (entry.speaker === 'ai') {
    return (
      <div className="bubble ai">
        <div className="who">AI · round {entry.round}</div>
        <div className="word">{entry.word.toUpperCase()}</div>
        {showThinking && entry.thinking && (
          <details className="thinking">
            <summary>Why this word?</summary>
            <p>{entry.thinking.reason}</p>
            <p>I considered {entry.thinking.considered.map((c) => c.word.toUpperCase()).join(', ')}.</p>
          </details>
        )}
      </div>
    )
  }
  if (!entry.valid) {
    return (
      <div className="bubble player invalid">
        <div className="word">{entry.word.toUpperCase() || '—'}</div>
        <div className="reason">{entry.reason}</div>
      </div>
    )
  }
  const s = entry.score!
  return (
    <div className={`bubble player ${s.cascade_applied ? 'cascade' : entry.creative ? 'creative' : ''}`}>
      <div className="who">
        You · round {entry.round}
        <span className="points">+{s.round_score}</span>
      </div>
      <div className="word">{entry.word.toUpperCase()}</div>
      <div className="breakdown">
        <span>10 base</span>
        {s.creativity > 0 && <span className="chip creative">+5 creative</span>}
        {s.cascade_applied && <span className="chip cascade">×2 cascade</span>}
        {s.length_bonus > 0 && <span>+{s.length_bonus} length</span>}
        <span className="eq">= {s.round_score}</span>
      </div>
    </div>
  )
}

function GameOver({ session, onAgain, onStats }: { session: ChainSession; onAgain: () => void; onStats: () => void }) {
  const rounds = session.history.filter((h) => h.speaker === 'player' && h.valid).length
  const title = session.outcome === 'win' ? 'You win!' : session.outcome === 'forfeit' ? 'Game forfeited' : 'Game over'
  return (
    <div className={`gameover ${session.outcome}`}>
      <h3>{title}</h3>
      <p className="muted">{session.end_reason}</p>
      <div className="summary">
        <div>
          <strong>{session.total_score}</strong>
          <span>final score</span>
        </div>
        <div>
          <strong>{rounds}/10</strong>
          <span>rounds</span>
        </div>
        <div>
          <strong>{session.used_words.length}</strong>
          <span>words in chain</span>
        </div>
      </div>
      <div className="actions">
        <button className="primary" onClick={onAgain}>
          Play again
        </button>
        <button className="ghost" onClick={onStats}>
          View my stats
        </button>
      </div>
    </div>
  )
}

function ScoringHelp() {
  return (
    <details className="help">
      <summary>How scoring works</summary>
      <ol>
        <li>+10 for any valid word</li>
        <li>+5 for a creative (uncommon) word</li>
        <li>×2 on steps 1 and 2 once you play 3+ creative words in a row</li>
        <li>+1 for each letter beyond 5, added after the ×2</li>
      </ol>
      <p className="muted small">Example: REMARKABLE as your 3rd creative word in a row = (10 + 5) × 2 + 5 = 35.</p>
    </details>
  )
}
