import { useEffect, useState } from 'react'
import { api, ApiError } from './api'
import type { PlayerStats } from './types'

export default function Stats({ username, setUsername }: { username: string; setUsername: (u: string) => void }) {
  const [name, setName] = useState(username)
  const [stats, setStats] = useState<PlayerStats | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function load(n: string) {
    if (!n) return
    setError(null)
    try {
      setStats(await api.stats(n))
    } catch (e) {
      setStats(null)
      setError((e as ApiError).status === 404 ? `No finished games for “${n}” yet.` : (e as ApiError).message)
    }
  }

  useEffect(() => {
    load(username)
  }, [username])

  return (
    <section className="card">
      <form
        className="lookup"
        onSubmit={(e) => {
          e.preventDefault()
          setUsername(name)
          load(name)
        }}
      >
        <h2>Player stats</h2>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Username" />
        <button className="primary">Look up</button>
      </form>
      {error && <p className="muted">{error}</p>}
      {stats && (
        <>
          <div className="tiles">
            <Tile label="Games played" value={stats.total_games} />
            <Tile label="Best score" value={stats.best_score} />
            <Tile label="Average score" value={stats.average_score} />
            <Tile label="Wins" value={stats.total_wins} />
            <Tile label="Win streak" value={stats.current_streak} />
          </div>
          <h3>Wins by difficulty</h3>
          <div className="bars">
            {(['easy', 'medium', 'hard'] as const).map((d) => {
              const max = Math.max(1, ...Object.values(stats.wins_by_difficulty))
              return (
                <div key={d} className="bar-row">
                  <span className={`pill ${d}`}>{d}</span>
                  <div className="bar">
                    <div className={`fill ${d}`} style={{ width: `${(stats.wins_by_difficulty[d] / max) * 100}%` }} />
                  </div>
                  <span className="num">{stats.wins_by_difficulty[d]}</span>
                </div>
              )
            })}
          </div>
          <h3>Recent games</h3>
          <table className="table">
            <thead>
              <tr>
                <th>When</th>
                <th>Difficulty</th>
                <th>Rounds</th>
                <th>Score</th>
                <th>Outcome</th>
              </tr>
            </thead>
            <tbody>
              {stats.recent_games.map((g) => (
                <tr key={g.game_id}>
                  <td>{new Date(g.timestamp).toLocaleString()}</td>
                  <td>
                    <span className={`pill ${g.difficulty}`}>{g.difficulty}</span>
                  </td>
                  <td>{g.rounds_completed}/10</td>
                  <td>{g.final_score}</td>
                  <td>
                    <span className={`outcome ${g.outcome}`}>{g.outcome}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  )
}

function Tile({ label, value }: { label: string; value: number }) {
  return (
    <div className="tile">
      <span className="value">{value}</span>
      <span className="label">{label}</span>
    </div>
  )
}
