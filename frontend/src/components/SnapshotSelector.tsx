import React, { useMemo } from 'react';
import type { DatasetInfo, QuestionSummary } from '../types/api';

export type SnapshotGroup = 'wanted' | 'other' | 'restricted';

interface SnapshotSelectorProps {
  questions: QuestionSummary[];
  activeDataset?: DatasetInfo;
  selectedId: string;
  onSelect: (questionId: string) => void;
  group: SnapshotGroup;
  onChangeGroup: (group: SnapshotGroup) => void;
  includeRestricted?: boolean;
}

export const SnapshotSelector: React.FC<SnapshotSelectorProps> = ({
  questions,
  activeDataset,
  selectedId,
  onSelect,
  group,
  onChangeGroup,
  includeRestricted = true,
}) => {
  const defaultTaskId = activeDataset?.default_task_id || questions[0]?.task || '';

  const { wanted, other, restricted } = useMemo(() => {
    const w: QuestionSummary[] = [];
    const o: QuestionSummary[] = [];
    const r: QuestionSummary[] = [];
    for (const q of questions) {
      if (!q.access_granted) {
        r.push(q);
      } else if (q.task === defaultTaskId) {
        w.push(q);
      } else {
        o.push(q);
      }
    }
    return { wanted: w, other: o, restricted: r };
  }, [questions, defaultTaskId]);

  const activeList = group === 'wanted' ? wanted : group === 'other' ? other : restricted;

  const handleGroupClick = (nextGroup: SnapshotGroup) => {
    onChangeGroup(nextGroup);
    const list = nextGroup === 'wanted' ? wanted : nextGroup === 'other' ? other : restricted;
    if (list.length > 0 && !list.some((q) => q.id === selectedId)) {
      onSelect(list[0].id);
    }
  };

  const tabs: { id: SnapshotGroup; label: string; count: number }[] = [
    { id: 'wanted', label: 'Primary Case', count: wanted.length },
    { id: 'other', label: 'Other Renewals', count: other.length },
  ];
  if (includeRestricted) {
    tabs.push({ id: 'restricted', label: 'Restricted', count: restricted.length });
  }

  return (
    <div className="flex flex-col sm:flex-row sm:items-center gap-2 flex-wrap">
      <div className="inline-flex rounded-lg bg-zinc-100 p-0.5 border border-zinc-300">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => handleGroupClick(t.id)}
            className={`px-2.5 py-1 text-xs font-semibold rounded-md transition-colors ${
              group === t.id
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'text-zinc-700 hover:text-zinc-950'
            }`}
          >
            {t.label} ({t.count})
          </button>
        ))}
      </div>

      <select
        value={activeList.some((q) => q.id === selectedId) ? selectedId : activeList[0]?.id || ''}
        onChange={(e) => onSelect(e.target.value)}
        className="px-3 py-1.5 rounded-lg bg-white border border-zinc-300 text-xs text-zinc-900 max-w-md truncate focus:outline-none focus:border-indigo-600"
      >
        {activeList.length === 0 ? (
          <option value="">No snapshots in this group</option>
        ) : (
          activeList.slice(0, 120).map((q) => (
            <option key={q.id} value={q.id}>
              {q.viewer_name} · {q.at_display || q.at_ist} · {q.agreement_label || 'Restricted'}
            </option>
          ))
        )}
      </select>
    </div>
  );
};
