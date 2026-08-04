import React, { useState, useEffect } from 'react';
import { useSession } from '../context/SessionContext';
import { useApi } from '../hooks/useApi';
import { ModeSelector } from './ModeSelector';
import { RoundSlider } from './RoundSlider';
import type { ModeInfo } from '../lib/types';

export const Stage1Config: React.FC = () => {
  const { state, dispatch } = useSession();
  const { fetchModes, previewSession } = useApi();
  const [modes, setModes] = useState<ModeInfo[]>([]);
  const [topic, setTopic] = useState('');
  const [modeId, setModeId] = useState('debate');
  const [modeCfg, setModeCfg] = useState<ModeInfo | null>(null);
  const [personCount, setPersonCount] = useState(4);
  const [rounds, setRounds] = useState(3);
  const [loading, setLoading] = useState(false);

  useEffect(() => { fetchModes().then(setModes).catch(console.error); }, []);

  const handleModeSelect = (id: string, cfg: ModeInfo) => {
    setModeId(id);
    setModeCfg(cfg);
    setRounds(cfg.default_rounds);
    setPersonCount(Math.max(cfg.min_participants, Math.min(personCount, cfg.max_participants)));
  };

  const handlePreview = async () => {
    if (!topic.trim()) return;
    const currentCfg = modeCfg || modes.find(m => m.mode_id === modeId);
    if (!currentCfg) return;
    setLoading(true);
    try {
      dispatch({ type: 'SET_CONFIG', topic: topic.trim(), modeId, modeConfig: currentCfg, personCount, rounds });
      const personas = await previewSession(topic.trim(), modeId, personCount);
      dispatch({ type: 'SET_PERSONAS', personas });
    } catch (e: any) {
      alert('匹配失败: ' + e.message);
    } finally {
      setLoading(false);
    }
  };

  const cfg = modeCfg || modes.find(m => m.mode_id === modeId);
  const minP = cfg?.min_participants ?? 3;
  const maxP = cfg?.max_participants ?? 6;

  return (
    <div className="max-w-2xl mx-auto space-y-6 p-6">
      <div className="space-y-2">
        <label className="text-sm font-medium text-zinc-600 dark:text-zinc-400">议题</label>
        <input
          type="text"
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          placeholder="输入讨论议题..."
          className="w-full px-4 py-3 text-lg border border-zinc-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-zinc-900 dark:bg-zinc-800 dark:border-zinc-700 dark:text-white"
          onKeyDown={(e) => e.key === 'Enter' && handlePreview()}
        />
      </div>

      <div className="space-y-2">
        <label className="text-sm font-medium text-zinc-600 dark:text-zinc-400">模式</label>
        <ModeSelector modes={modes} selected={modeId} onSelect={handleModeSelect} />
      </div>

      <div className="space-y-2">
        <label className="text-sm font-medium text-zinc-600 dark:text-zinc-400">人数</label>
        <div className="flex gap-2">
          {Array.from({ length: maxP - minP + 1 }, (_, i) => minP + i).map((n) => (
            <button
              key={n}
              onClick={() => setPersonCount(n)}
              className={`w-10 h-10 rounded-full text-sm font-medium transition-colors ${
                personCount === n
                  ? 'bg-zinc-900 text-white dark:bg-white dark:text-zinc-900'
                  : 'bg-zinc-100 text-zinc-600 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-400'
              }`}
            >
              {n}
            </button>
          ))}
        </div>
      </div>

      <div className="space-y-2">
        <label className="text-sm font-medium text-zinc-600 dark:text-zinc-400">轮数</label>
        <RoundSlider rounds={rounds} onChange={setRounds} />
        <p className="text-xs text-zinc-400">{personCount} 人 × {rounds} 轮 = {personCount * rounds} 次发言</p>
      </div>

      <button
        onClick={handlePreview}
        disabled={!topic.trim() || loading}
        className="w-full py-3 bg-zinc-900 text-white rounded-lg font-medium hover:bg-zinc-800 disabled:opacity-50 disabled:cursor-not-allowed transition-colors dark:bg-white dark:text-zinc-900"
      >
        {loading ? '匹配中...' : '⚡ 开始自动匹配角色'}
      </button>
    </div>
  );
};
