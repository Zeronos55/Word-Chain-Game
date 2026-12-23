import { useEffect, useState } from 'react'
import { api } from './api'
import Game from './Game'
import Leaderboard from './Leaderboard'
import Stats from './Stats'

type View = 'play' | 'stats' | 'leaderboard'

export default function App() {
  const [view, setView] = useState<View>('play')
  const [username, setUsername] = useState(() => localStorage.getItem('wc-username') || '')
  const [brain, setBrain] = useState<string | null>(null)

  useEffect(() => {
    api.health().then((h) => setBrain(h.brain)).catch(() => setBrain(null))
  }, [])

  useEffect(() => {
    if (username) localStorage.setItem('wc-username', username)
  }, [username])

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <span className="logo" aria-hidden>
            Aa
          </span>
          <div>
            <h1>AI Word Chain</h1>
            <p className="muted small">
              10 rounds against the AI{brain ? ` · AI: ${brain === 'claude' ? 'Claude' : 'trained judge + dictionary'}` : ''}
            </p>
          </div>
        </div>
        <nav className="tabs" aria-label="Views">
          {(['play', 'stats', 'leaderboard'] as View[]).map((v) => (
            <button key={v} className={view === v ? 'tab active' : 'tab'} onClick={() => setView(v)}>
              {v === 'play' ? 'Play' : v === 'stats' ? 'My stats' : 'Leaderboard'}
            </button>
          ))}
        </nav>
      </header>
      <main>
        {view === 'play' && <Game username={username} setUsername={setUsername} onShowStats={() => setView('stats')} />}
        {view === 'stats' && <Stats username={username} setUsername={setUsername} />}
        {view === 'leaderboard' && <Leaderboard me={username} />}
      </main>
    </div>
  )
}
