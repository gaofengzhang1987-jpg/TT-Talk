import React from 'react';
import { useSession } from '../context/SessionContext';

export const SummaryModal: React.FC = () => {
  const { state, dispatch } = useSession();
  const s = state.summary;
  if (!s) return null;

  const modeName = state.modeConfig?.mode_name || '讨论';

  return (
    <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4">
      <div className="bg-white dark:bg-zinc-900 rounded-xl max-w-2xl w-full max-h-[80vh] overflow-y-auto p-6 space-y-4 shadow-2xl">
        <h2 className="text-xl font-bold">✅ {modeName}记录</h2>
        <p className="text-sm text-zinc-500">主题：{state.topic} · {state.turnsCompleted} 次发言</p>
        {s.error ? (
          <div className="p-3 bg-red-50 text-red-700 rounded-lg">总结生成失败：{s.error}</div>
        ) : (
          <div className="space-y-3 text-sm">
            {s.max_consensus && <div><strong>共识：</strong>{s.max_consensus}</div>}
            {s.core_clashes && s.core_clashes.length > 0 && (
              <div><strong>核心分歧：</strong><ul className="list-disc pl-5">{s.core_clashes.map((c, i) => <li key={i}>{c}</li>)}</ul></div>
            )}
            {s.emergent_insights && s.emergent_insights.length > 0 && (
              <div><strong>涌现灵感：</strong><ul className="list-disc pl-5">{s.emergent_insights.map((c, i) => <li key={i}>{c}</li>)}</ul></div>
            )}
            {s.actionable_items && s.actionable_items.length > 0 && (
              <div><strong>可执行方向：</strong><ul className="list-disc pl-5">{s.actionable_items.map((c, i) => <li key={i}>{c}</li>)}</ul></div>
            )}
          </div>
        )}
        <button onClick={() => dispatch({ type: 'GO_TO', stage: 'config' })} className="w-full py-2 bg-zinc-900 text-white rounded-lg font-medium dark:bg-white dark:text-zinc-900">🔄 新讨论</button>
      </div>
    </div>
  );
};
