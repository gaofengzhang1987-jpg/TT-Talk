import React, { useState } from 'react';
import { useSession } from '../context/SessionContext';
import { DiscussionBubble } from './DiscussionBubble';
import { SummaryModal } from './SummaryModal';

export const Stage3Discussion: React.FC = () => {
  const { state, dispatch } = useSession();
  const [ws, setWs] = useState<WebSocket | null>(null);
  const [connected, setConnected] = useState(false);

  React.useEffect(() => {
    if (!state.sessionId) return;
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const socket = new WebSocket(`${protocol}//${window.location.host}/ws/discussion/${state.sessionId}`);
    setWs(socket);

    socket.onopen = () => setConnected(true);
    socket.onmessage = (e) => {
      const data = JSON.parse(e.data);
      switch (data.event) {
        case 'turn_start':
        case 'inner_thought':
        case 'spoken_response':
        case 'turn_end':
          dispatch({ type: 'ADD_TURN', event: { ...data, turn: data.turn, speaker: data.speaker } });
          break;
        case 'discussion_complete':
          dispatch({ type: 'SET_SUMMARY', summary: data.summary });
          break;
        case 'error':
          console.error('WS error:', data.message);
          break;
      }
    };
    socket.onclose = () => setConnected(false);
    return () => socket.close();
  }, [state.sessionId]);

  const sendCommand = (cmd: string) => { ws?.send(JSON.stringify({ command: cmd })); };

  return (
    <div className="max-w-2xl mx-auto p-6 space-y-4">
      <div className="flex items-center gap-2">
        <span className={`w-2 h-2 rounded-full ${connected ? 'bg-green-500' : 'bg-red-500'}`} />
        <span className="text-sm text-zinc-500">{connected ? '讨论中' : '未连接'}</span>
        <span className="ml-auto text-sm text-zinc-400">
          第 {Math.ceil(state.turnsCompleted / (state.personCount || 1)) || 0}/{state.rounds} 轮
        </span>
      </div>

      <div className="h-2 bg-zinc-200 rounded-full dark:bg-zinc-700">
        <div className="h-2 bg-zinc-900 rounded-full transition-all dark:bg-white"
          style={{ width: `${state.turnsTotal ? (state.turnsCompleted / state.turnsTotal) * 100 : 0}%` }} />
      </div>

      <div className="space-y-4 max-h-[60vh] overflow-y-auto">
        {state.log.map((turn, i) => (
          <DiscussionBubble key={i} turn={turn} />
        ))}
        {state.log.length === 0 && <p className="text-zinc-400 text-center py-8">等待第一轮发言...</p>}
      </div>

      <div className="flex gap-3">
        <button onClick={() => sendCommand('pause')} className="px-4 py-2 border rounded-lg text-sm hover:bg-zinc-50 dark:border-zinc-700">⏸ 暂停</button>
        <button onClick={() => sendCommand('resume')} className="px-4 py-2 border rounded-lg text-sm hover:bg-zinc-50 dark:border-zinc-700">▶ 继续</button>
        <button onClick={() => sendCommand('stop')} className="px-4 py-2 bg-red-600 text-white rounded-lg text-sm hover:bg-red-700 ml-auto">⏹ 提前结束</button>
      </div>

      {state.stage === 'summary' && <SummaryModal />}
    </div>
  );
};
