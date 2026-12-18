import { useEffect, useState } from 'react'
import { api, ApiError } from './api'
import type { LeaderRow } from './types'

export default function Leaderboard({ me }: { me: string }) {
  const [rows, setRows] = useState<LeaderRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .leaderboard()
      .then((r) => setRows(r.players))
      .catch((e: ApiError) => setError(e.message))
  }, [])

  return (
    <section className="card">
      <h2>Leaderboard</h2>
      <p className="muted">Top 10 players by best single-game score.</p>
      {error && <p className="error">{error}</p>}
      {rows && rows.length === 0 && <p className="muted">No games played yet. Be the first!</p>}
      {rows && rows.length > 0 && (
        <table className="table">
          <thead>
            <tr>
              <th>#</th>
              <th>Player</th>
              <th>Best</th>
              <th>Average</th>
              <th>Wins</th>
              <th>Games</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.username} className={r.username === me ? 'me' : ''}>
                <td>
                  <span className={`rank r${r.rank}`}>{r.rank}</span>
                </td>
                <td>{r.username}</td>
                <td>
                  <strong>{r.best_score}</strong>
                </td>
                <td>{r.average_score}</td>
                <td>{r.total_wins}</td>
                <td>{r.total_games}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}
