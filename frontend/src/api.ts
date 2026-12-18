import type { ChainSession, LeaderRow, PlayerStats, Difficulty } from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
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
    throw new ApiError(0, 'Cannot reach the game server. Is the backend running?')
  }
  const body = await res.json().catch(() => ({}))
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
  turn: (gameId: string, word: string) =>
    call<GameResponse>(`/game/${gameId}/turn`, { method: 'POST', body: JSON.stringify({ word }) }),
  state: (gameId: string) => call<GameResponse>(`/game/${gameId}/state`),
  quit: (gameId: string) => call<GameResponse>(`/game/${gameId}/quit`, { method: 'POST' }),
  stats: (username: string) => call<PlayerStats>(`/stats/${encodeURIComponent(username)}`),
  leaderboard: () => call<{ players: LeaderRow[] }>('/leaderboard'),
  health: () => call<{ ok: boolean; brain: string }>('/health'),
}
