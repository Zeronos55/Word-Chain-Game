import type { ChainSession, LeaderRow, PlayerStats, Difficulty } from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

const UNREACHABLE = 'Cannot reach the game server. Is the backend running?'

export const wait = (ms: number) => new Promise((done) => setTimeout(done, ms))

/** Repeats a request until the server answers. Only for requests that are safe to send twice. */
export async function untilAnswered<T>(send: () => Promise<T>, onLost: (lost: boolean) => void): Promise<T> {
  for (;;) {
    try {
      const result = await send()
      onLost(false)
      return result
    } catch (e) {
      const lost = (e as ApiError).status === 0
      onLost(lost)
      if (!lost) throw e
      await wait(2000)
    }
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...init,
    })
  } catch {
    throw new ApiError(0, UNREACHABLE)
  }
  const text = await res.text().catch(() => '')
  // 502 to 504, or an empty 500 from the Vite dev proxy, mean that nothing is running behind the address.
  if ([502, 503, 504].includes(res.status) || (res.status === 500 && !text)) throw new ApiError(0, UNREACHABLE)
  let body
  try {
    body = JSON.parse(text)
  } catch {
    body = {}
  }
  if (!res.ok) {
    const detail = typeof body.detail === 'string' ? body.detail : body.detail?.[0]?.msg
    throw new ApiError(res.status, detail || `Request failed (${res.status})`)
  }
  return body as T
}

interface GameResponse {
  session: ChainSession
  turn?: Record<string, unknown> | null
}

export const api = {
  start: (username: string, difficulty: Difficulty) =>
    call<GameResponse>('/game/start', { method: 'POST', body: JSON.stringify({ username, difficulty }) }),
  /** Safe to send twice: the server knows from the round that a word was already played. */
  turn: (gameId: string, word: string, round: number) =>
    call<GameResponse>(`/game/${gameId}/turn`, { method: 'POST', body: JSON.stringify({ word, round }) }),
  state: (gameId: string) => call<GameResponse>(`/game/${gameId}/state`),
  quit: (gameId: string) => call<GameResponse>(`/game/${gameId}/quit`, { method: 'POST' }),
  unfinished: (username: string) =>
    call<{ session: ChainSession | null }>(`/players/${encodeURIComponent(username)}/unfinished-game`),
  stats: (username: string) => call<PlayerStats>(`/stats/${encodeURIComponent(username)}`),
  leaderboard: () => call<{ players: LeaderRow[] }>('/leaderboard'),
}
