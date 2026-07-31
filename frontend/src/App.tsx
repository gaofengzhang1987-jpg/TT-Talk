import React from 'react';
import { useSession, SessionProvider } from './context/SessionContext';
import { Stage1Config } from './components/Stage1Config';
import { Stage2Persona } from './components/Stage2Persona';
import { Stage3Discussion } from './components/Stage3Discussion';
import type { Stage } from './lib/types';

const StageRouter: React.FC = () => {
  const { state } = useSession();
  const map: Record<Stage, React.ReactNode> = {
    config: <Stage1Config />,
    persona: <Stage2Persona />,
    discussion: <Stage3Discussion />,
    summary: <Stage3Discussion />,
  };
  return <>{map[state.stage]}</>;
};

const App: React.FC = () => (
  <SessionProvider>
    <div className="min-h-screen bg-white dark:bg-zinc-950 text-zinc-900 dark:text-zinc-100">
      <StageRouter />
    </div>
  </SessionProvider>
);

export default App;
