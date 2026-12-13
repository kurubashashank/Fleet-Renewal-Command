import React from 'react';

interface StatusBadgeProps {
  label: string;
  tone?: 'neutral' | 'success' | 'warning' | 'danger' | 'info';
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({ label, tone = 'neutral' }) => {
  const styles =
    tone === 'success'
      ? 'bg-emerald-50 text-emerald-800 border-emerald-300'
      : tone === 'warning'
        ? 'bg-amber-50 text-amber-800 border-amber-300'
        : tone === 'danger'
          ? 'bg-rose-50 text-rose-800 border-rose-300'
          : tone === 'info'
            ? 'bg-indigo-50 text-indigo-700 border-indigo-200'
            : 'bg-zinc-100 text-zinc-700 border-zinc-300';

  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full border text-[11px] font-semibold ${styles}`}>
      {label}
    </span>
  );
};
