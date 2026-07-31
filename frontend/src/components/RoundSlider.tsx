import React from 'react';

interface Props {
  rounds: number;
  onChange: (r: number) => void;
}

export const RoundSlider: React.FC<Props> = ({ rounds, onChange }) => (
  <div className="space-y-1">
    <div className="flex justify-between text-sm text-zinc-500">
      <span>1 轮</span>
      <span>{rounds} 轮</span>
      <span>8 轮</span>
    </div>
    <input
      type="range"
      min={1}
      max={8}
      value={rounds}
      onChange={(e) => onChange(Number(e.target.value))}
      className="w-full h-2 bg-zinc-200 rounded-lg appearance-none cursor-pointer dark:bg-zinc-700"
    />
  </div>
);
