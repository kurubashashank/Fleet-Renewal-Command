import React from 'react';

interface StatCardProps {
  label: string;
  value: string | number;
  sublabel?: string;
  icon?: React.ReactNode;
  accent?: 'default' | 'teal' | 'emerald' | 'amber' | 'rose';
}

export const StatCard: React.FC<StatCardProps> = ({ label, value, sublabel, icon, accent = 'default' }) => {
  const accentText =
    accent === 'teal'
      ? 'text-indigo-700'
      : accent === 'emerald'
        ? 'text-emerald-700'
        : accent === 'amber'
          ? 'text-amber-700'
          : accent === 'rose'
            ? 'text-rose-700'
            : 'text-zinc-900';

  const topRule =
    accent === 'teal'
      ? 'border-t-indigo-600'
      : accent === 'emerald'
        ? 'border-t-emerald-600'
        : accent === 'amber'
          ? 'border-t-amber-500'
          : accent === 'rose'
            ? 'border-t-rose-600'
            : 'border-t-zinc-900';

  return (
    <div
      className={`rounded-xl bg-white border border-zinc-200 border-t-4 ${topRule} p-4 shadow-sm flex flex-col justify-between gap-2`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">{label}</span>
        {icon && <div className="text-zinc-400">{icon}</div>}
      </div>
      <div className={`text-2xl font-display font-bold tracking-tight tabular-nums ${accentText}`}>{value}</div>
      {sublabel && <p className="text-xs text-zinc-600 truncate">{sublabel}</p>}
    </div>
  );
};
