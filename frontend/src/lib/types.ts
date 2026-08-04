export interface ModeInfo {
  mode_id: string;
  mode_name: string;
  description: string;
  min_participants: number;
  max_participants: number;
  default_rounds: number;
}

export interface PersonaInfo {
  id: string;
  name: string;
  avatar_title: string;
  niche: string;
  domain_expertise: string[];
  age?: number | string;
  score?: number;
}

export type Stage = 'config' | 'persona' | 'discussion' | 'summary';

export interface TurnEvent {
  turn: number;
  speaker: string;
  avatar_title?: string;
  round_current?: number;
  round_total?: number;
  thought?: string;
  text?: string;
  action_tag?: string;
  emotion?: { valence: number; arousal: number; dominance: number };
}

export interface SummaryData {
  max_consensus?: string;
  core_clashes?: string[];
  emergent_insights?: string[];
  golden_quotes?: string[];
  actionable_items?: string[];
  novel_frameworks?: string[];
  error?: string;
}
