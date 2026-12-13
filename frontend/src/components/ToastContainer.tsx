import React from 'react';
import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react';
import type { ToastMessage } from '../types/api';

interface ToastContainerProps {
  toasts: ToastMessage[];
  onDismiss: (id: string) => void;
}

export const ToastContainer: React.FC<ToastContainerProps> = ({ toasts, onDismiss }) => {
  if (!toasts.length) return null;

  return (
    <div className="fixed top-28 right-4 z-50 flex flex-col gap-2 max-w-sm w-full px-4 sm:px-0 pointer-events-none">
      {toasts.map((t) => {
        const colors =
          t.type === 'success'
            ? 'border-emerald-300 bg-emerald-50 text-emerald-900'
            : t.type === 'error'
              ? 'border-rose-300 bg-rose-50 text-rose-900'
              : 'border-indigo-200 bg-white text-zinc-900';
        const Icon = t.type === 'success' ? CheckCircle2 : t.type === 'error' ? AlertCircle : Info;
        return (
          <div
            key={t.id}
            className={`pointer-events-auto rounded-xl border p-3.5 shadow-lg flex items-start gap-3 ${colors}`}
          >
            <Icon className="h-4 w-4 shrink-0 mt-0.5" />
            <div className="flex-1 min-w-0">
              <p className="text-sm font-semibold">{t.title}</p>
              <p className="text-xs opacity-90 mt-0.5 break-words">{t.message}</p>
            </div>
            <button onClick={() => onDismiss(t.id)} className="text-zinc-500 hover:text-zinc-800">
              <X className="h-4 w-4" />
            </button>
          </div>
        );
      })}
    </div>
  );
};
