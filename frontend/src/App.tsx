import { useEffect, useState } from 'react'
import Game from './Game'
import Leaderboard from './Leaderboard'
import Stats from './Stats'

type View = 'play' | 'stats' | 'leaderboard'

export default function App() {
  const [view, setView] = useState<View>('play')
  const [username, setUsername] = useState(() => localStorage.getItem('wc-username') || '')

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
            <p className="muted small">10 rounds against the AI</p>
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
        {/* Hidden rather than removed, so a game carries on while the player looks at another tab. */}
        <div hidden={view !== 'play'}>
          <Game username={username} setUsername={setUsername} onShowStats={() => setView('stats')} />
        </div>
        {view === 'stats' && <Stats username={username} />}
        {view === 'leaderboard' && <Leaderboard me={username} />}
      </main>
    </div>
  )
}
