import React, { createContext, useContext, useReducer } from 'react';
import type { Stage, ModeInfo, PersonaInfo, SummaryData, TurnEvent } from '../lib/types';

interface SessionState {
  stage: Stage;
  topic: string;
  modeId: string;
  modeConfig: ModeInfo | null;
  personCount: number;
  rounds: number;
  selectedPersonas: PersonaInfo[];
  sessionId: string | null;
  log: TurnEvent[];
  turnsCompleted: number;
  turnsTotal: number;
  summary: SummaryData | null;
}

type Action =
  | { type: 'SET_CONFIG'; topic: string; modeId: string; modeConfig: ModeInfo; personCount: number; rounds: number }
  | { type: 'SET_PERSONAS'; personas: PersonaInfo[] }
  | { type: 'START_DISCUSSION'; sessionId: string; turnsTotal: number }
  | { type: 'ADD_TURN'; event: TurnEvent }
  | { type: 'SET_SUMMARY'; summary: SummaryData }
  | { type: 'GO_TO'; stage: Stage };

const initialState: SessionState = {
  stage: 'config',
  topic: '',
  modeId: 'debate',
  modeConfig: null,
  personCount: 4,
  rounds: 3,
  selectedPersonas: [],
  sessionId: null,
  log: [],
  turnsCompleted: 0,
  turnsTotal: 0,
  summary: null,
};

function reducer(state: SessionState, action: Action): SessionState {
  switch (action.type) {
    case 'SET_CONFIG':
      return { ...state, topic: action.topic, modeId: action.modeId, modeConfig: action.modeConfig, personCount: action.personCount, rounds: action.rounds };
    case 'SET_PERSONAS':
      return { ...state, selectedPersonas: action.personas, stage: 'persona' };
    case 'START_DISCUSSION':
      return { ...state, stage: 'discussion', sessionId: action.sessionId, turnsTotal: action.turnsTotal, log: [], turnsCompleted: 0 };
    case 'ADD_TURN':
      return { ...state, log: [...state.log, action.event], turnsCompleted: state.turnsCompleted + 1 };
    case 'SET_SUMMARY':
      return { ...state, summary: action.summary, stage: 'summary' };
    case 'GO_TO':
      return { ...state, stage: action.stage };
    default:
      return state;
  }
}

export const SessionContext = createContext<{ state: SessionState; dispatch: React.Dispatch<Action> }>({ state: initialState, dispatch: () => {} });
export const useSession = () => useContext(SessionContext);
export const SessionProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [state, dispatch] = useReducer(reducer, initialState);
  return <SessionContext.Provider value={{ state, dispatch }}>{children}</SessionContext.Provider>;
};
