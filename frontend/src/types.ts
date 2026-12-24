export type Difficulty = 'easy' | 'medium' | 'hard'

export interface ScoreBreakdown {
  base: number
  creativity: number
  subtotal: number
  cascade_applied: boolean
  multiplier: number
  after_cascade: number
  length_bonus: number
  round_score: number
  streak: number
}

export interface TurnEntry {
  speaker: 'ai' | 'player'
  word: string
  round: number
  valid: boolean
  creative?: boolean
  reason?: string
  score?: ScoreBreakdown
  thinking?: { considered: { word: string; answers: number }[]; reason: string }
}

export interface ChainSession {
  game_id: string
  username: string
  difficulty: Difficulty
  current_round: number
  total_score: number
  used_words: string[]
  last_letter: string
  cascade_streak: number
  game_status: 'active' | 'completed' | 'forfeit'
  history: TurnEntry[]
  outcome: 'win' | 'loss' | 'forfeit' | null
  end_reason: string | null
}

export interface PlayerStats {
  username: string
  total_games: number
  best_score: number
  average_score: number
  total_wins: number
  wins_by_difficulty: Record<Difficulty, number>
  current_streak: number
  recent_games: {
    game_id: string
    difficulty: Difficulty
    final_score: number
    rounds_completed: number
    outcome: string
    timestamp: string
  }[]
}

export interface LeaderRow {
  rank: number
  username: string
  best_score: number
  total_games: number
  total_wins: number
  average_score: number
}
