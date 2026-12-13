import React, { useEffect, useState } from 'react';
import { Clock, RefreshCw, ShieldAlert, Zap } from 'lucide-react';
import { api } from '../services/api';
import { StatusBadge } from '../components/StatusBadge';
import { formatActionLabel, formatInr, formatStateLabel } from '../utils/format';
import type {
  DatasetId,
  DatasetInfo,
  SimulationResponse,
  SimulationScenario,
  TaskItem,
  TimelineResponse,
} from '../types/api';

interface TimelinePageProps {
  selectedDataset: DatasetId;
  activeDataset?: DatasetInfo;
  tasks: TaskItem[];
}

const SCENARIOS: { id: SimulationScenario; label: string; help: string }[] = [
  { id: 'internal_done_chat', label: '1. Internal "Done" Chat', help: 'Colleague writes Done in chat — ignored as delivery or sign-off' },
  { id: 'draft_or_wrong_desk', label: '2. Draft / Wrong-Desk Email', help: 'Draft or personal-email HOLD — rejected by delivery & desk checks' },
  { id: 'future_record_hidden', label: '3. Future Record (Hidden)', help: 'Valid HOLD delivered +10 mins later — zero hindsight leakage' },
  { id: 'proposed_handoff', label: '4a. Proposed Handoff', help: 'Unaccepted handoff — ownership stays unchanged' },
  { id: 'accept_handoff', label: '4b. Accepted Handoff', help: 'Accepted handoff — transfers ownership & replaces reminder' },
  { id: 'duplicate_replay', label: '5. Duplicate Replay', help: 'Replays identical request — zero state drift & idempotent reminder' },
  { id: 'deliver_hold_email', label: 'Deliver Valid HOLD', help: 'Owner delivers HOLD <lot> email to desk before cut-off' },
  { id: 'vp_pause_contact', label: 'VP Pause Contact', help: 'VP posts Pause supplier contact in chat' },
];

export const TimelinePage: React.FC<TimelinePageProps> = ({ selectedDataset, activeDataset, tasks }) => {
  const defaultTaskId = activeDataset?.default_task_id || tasks[0]?.id || '';
  const [taskId, setTaskId] = useState(defaultTaskId);
  const [selectedSnapshotAt, setSelectedSnapshotAt] = useState('');
  const [timeline, setTimeline] = useState<TimelineResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [simResult, setSimResult] = useState<SimulationResponse | null>(null);
  const [simError, setSimError] = useState<string | null>(null);
  const [simLoading, setSimLoading] = useState<SimulationScenario | null>(null);

  useEffect(() => {
    setTaskId(activeDataset?.default_task_id || tasks[0]?.id || '');
    setSelectedSnapshotAt('');
    setSimResult(null);
    setSimError(null);
  }, [selectedDataset, activeDataset?.default_task_id, tasks]);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      try {
        const res = await api.getTimeline(selectedDataset, taskId, selectedSnapshotAt);
        if (active) setTimeline(res);
      } finally {
        if (active) setLoading(false);
      }
    };
    load();
    return () => {
      active = false;
    };
  }, [selectedDataset, taskId, selectedSnapshotAt]);

  const activeSnapshot = timeline?.snapshots.find((s) => s.raw_at === selectedSnapshotAt) || timeline?.snapshots[0];
  const currentTask = tasks.find((t) => t.id === (timeline?.task_id || taskId));

  const runSimulation = async (scenario: SimulationScenario) => {
    if (!activeSnapshot) return;
    setSimLoading(scenario);
    setSimError(null);
    try {
      const res = await api.simulateChange(selectedDataset, activeSnapshot.id, scenario);
      setSimResult(res);
    } catch (err) {
      setSimResult(null);
      setSimError(err instanceof Error ? err.message : 'Simulation failed');
    } finally {
      setSimLoading(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="rounded-2xl bg-white border border-zinc-200 shadow-sm p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <Clock className="h-4 w-4 text-indigo-600" />
          <div>
            <h2 className="text-lg font-display font-bold text-zinc-900">Point-in-Time Snapshot Timeline</h2>
            <p className="text-xs text-zinc-600">
              Select a checkpoint to inspect only what was visible at that exact time — future events stay hidden.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <select
            value={taskId}
            onChange={(e) => {
              setTaskId(e.target.value);
              setSelectedSnapshotAt('');
            }}
            className="px-3 py-1.5 rounded-lg bg-zinc-50 border border-zinc-300 text-xs text-zinc-900 max-w-xs focus:outline-none focus:border-indigo-600"
          >
            {tasks.map((t) => (
              <option key={t.id} value={t.id}>
                {t.title} — {t.owner_name || 'Owner'} ({t.question_count} checkpoints)
              </option>
            ))}
          </select>
          {selectedSnapshotAt && (
            <button
              onClick={() => setSelectedSnapshotAt('')}
              className="px-2.5 py-1.5 rounded-lg bg-white border border-zinc-300 text-xs font-medium text-zinc-800 hover:border-indigo-500 hover:text-indigo-700"
            >
              Show Full History
            </button>
          )}
        </div>
      </div>

      {loading || !timeline ? (
        <div className="py-10 text-center text-xs text-zinc-500">Loading chronological timeline...</div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="rounded-2xl bg-white border border-zinc-200 shadow-sm p-4 space-y-3">
            <h3 className="text-sm font-display font-bold text-zinc-900">
              Snapshot Checkpoints ({timeline.snapshots.length})
            </h3>
            <p className="text-xs text-zinc-500">
              {currentTask ? `${currentTask.title} · ${currentTask.agreement_title}` : timeline.task_id}
            </p>
            <div className="space-y-2">
              {timeline.snapshots.map((snap) => {
                const isSelected = selectedSnapshotAt === snap.raw_at;
                return (
                  <button
                    key={snap.id}
                    onClick={() => setSelectedSnapshotAt(snap.raw_at)}
                    className={`w-full text-left p-3 rounded-xl border transition-colors ${
                      isSelected
                        ? 'bg-indigo-50 border-indigo-500'
                        : 'bg-zinc-50 border-zinc-200 hover:border-zinc-400'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-zinc-900">
                        {snap.viewer_name || 'Viewer'}
                      </span>
                      <StatusBadge
                        label={formatActionLabel(snap.scored.next?.action || 'access_denied')}
                        tone={snap.scored.next?.action === 'closed' ? 'success' : 'info'}
                      />
                    </div>
                    <p className="text-xs font-semibold text-indigo-700 mt-1">{snap.at}</p>
                    <p className="text-[11px] text-zinc-600 mt-1">
                      Owner: {snap.owner_name || 'Restricted'} · Status:{' '}
                      {formatStateLabel(snap.scored.followup?.state || 'denied')}
                    </p>
                  </button>
                );
              })}
            </div>
            {activeSnapshot && (
              <div className="p-3.5 rounded-xl bg-zinc-50 border border-zinc-200 text-xs space-y-2 tabular-nums">
                <p className="font-display font-bold text-zinc-900">Decision at {activeSnapshot.at}</p>
                {activeSnapshot.scored.agreement ? (
                  <div className="space-y-1.5 text-zinc-700">
                    <p>
                      <span className="text-zinc-500">Owner:</span>{' '}
                      <strong className="text-zinc-900">{activeSnapshot.owner_name}</strong>
                    </p>
                    <p>
                      <span className="text-zinc-500">Reservation State:</span>{' '}
                      <strong className="text-zinc-900">
                        {formatStateLabel(activeSnapshot.scored.followup?.state || '')}
                      </strong>
                    </p>
                    <p>
                      <span className="text-zinc-500">Annual Price:</span>{' '}
                      <strong className="text-zinc-900">{formatInr(activeSnapshot.scored.price?.annual)}</strong> (+
                      {((activeSnapshot.scored.price?.bps || 0) / 100).toFixed(2)}%)
                    </p>
                    <p>
                      <span className="text-zinc-500">Approvals:</span>{' '}
                      {activeSnapshot.scored.approval?.cleared ? 'Cleared' : 'Pending / Hold'}
                    </p>
                    <p>
                      <span className="text-zinc-500">Next Action:</span>{' '}
                      <strong className="text-indigo-700">
                        {formatActionLabel(activeSnapshot.scored.next?.action || '')}
                      </strong>{' '}
                      (reminder: {activeSnapshot.scored.next?.reminder})
                    </p>
                  </div>
                ) : (
                  <p className="text-rose-700">Access denied for this viewer at this timestamp.</p>
                )}
              </div>
            )}
          </div>

          <div className="lg:col-span-2 rounded-2xl bg-white border border-zinc-200 shadow-sm p-4">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-sm font-display font-bold text-zinc-900">
                Chronological Events ({timeline.events.length})
              </h3>
              {timeline.snapshot_at ? (
                <StatusBadge label={`Visible <= ${timeline.snapshot_at}`} tone="warning" />
              ) : (
                <StatusBadge label="Full room history" tone="neutral" />
              )}
            </div>
            {timeline.snapshot_at && (
              <div className="mb-3 p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900 flex items-center gap-2">
                <ShieldAlert className="h-4 w-4 shrink-0 text-amber-700" />
                Future events after {timeline.snapshot_at} are hidden so no later information leaks into earlier decisions.
              </div>
            )}
            <div className="space-y-3 max-h-[65vh] overflow-y-auto pr-1">
              {timeline.events.map((ev) => (
                <div key={`${ev.table}-${ev.id}`} className="p-3 rounded-xl bg-zinc-50 border border-zinc-200">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex items-center gap-2 flex-wrap">
                      <StatusBadge label={ev.table} tone="info" />
                      {ev.actor && <span className="text-xs font-semibold text-indigo-700">{ev.actor}</span>}
                      <span className="text-xs font-semibold text-zinc-900">{ev.title}</span>
                    </div>
                    <span className="text-xs text-zinc-500">{ev.at}</span>
                  </div>
                  {ev.detail && <p className="text-xs text-zinc-700 mt-1.5 whitespace-pre-wrap">{ev.detail}</p>}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Live Record Change & Duplicate Replay Sandbox */}
      {timeline && activeSnapshot && activeSnapshot.scored.agreement && (
        <div className="rounded-2xl bg-white border border-zinc-200 shadow-sm p-5 space-y-4">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <Zap className="h-4 w-4 text-indigo-600" />
                <h3 className="text-sm font-display font-bold text-zinc-900">
                  Live Record Change & Duplicate Replay Simulation
                </h3>
              </div>
              <p className="text-xs text-zinc-600 mt-1">
                Test how a new record or duplicate event at <strong>{activeSnapshot.at}</strong> updates ownership,
                action, and reminders without altering official input files.
              </p>
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              {SCENARIOS.map((sc) => (
                <button
                  key={sc.id}
                  onClick={() => runSimulation(sc.id)}
                  disabled={simLoading !== null}
                  title={sc.help}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-zinc-50 border border-zinc-300 text-xs font-semibold text-zinc-800 hover:border-indigo-500 hover:text-indigo-700 disabled:opacity-50"
                >
                  <RefreshCw className={`h-3 w-3 ${simLoading === sc.id ? 'animate-spin text-indigo-600' : 'text-indigo-600'}`} />
                  {sc.label}
                </button>
              ))}
            </div>
          </div>

          {simError && (
            <div className="rounded-lg bg-rose-50 border border-rose-200 p-3 text-xs text-rose-900">
              {simError}
            </div>
          )}

          {simResult && (
            <div className="rounded-xl bg-zinc-50 border border-zinc-200 p-4 space-y-3 text-xs">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <p className="text-zinc-900 font-semibold">{simResult.injected_summary}</p>
                <div className="flex items-center gap-2">
                  <StatusBadge
                    label={simResult.idempotent_replay_verified ? 'Idempotent Replay Verified' : 'Replay Mismatch'}
                    tone={simResult.idempotent_replay_verified ? 'success' : 'danger'}
                  />
                  <StatusBadge label={`Recomputed in ${simResult.recompute_ms} ms`} tone="info" />
                </div>
              </div>

              {simResult.changes.length === 0 ? (
                <p className="text-emerald-800 font-medium">
                  No state drift: decision remained protected — owner <strong>{simResult.after.owner_name}</strong>, action{' '}
                  <strong>{formatActionLabel(simResult.after.action)}</strong>, reminder{' '}
                  <strong>{simResult.after.reminder}</strong>, booked{' '}
                  <strong>{simResult.after.booked ? 'Yes' : 'No'}</strong>.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="text-zinc-500 border-b border-zinc-200 uppercase text-[11px] tracking-wider">
                      <tr>
                        <th className="py-1.5 pr-4">Field</th>
                        <th className="py-1.5 pr-4">Before</th>
                        <th className="py-1.5">After Simulated Change</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-zinc-200">
                      {simResult.changes.map((c) => (
                        <tr key={c.field}>
                          <td className="py-2 pr-4 font-semibold text-zinc-900">{c.field}</td>
                          <td className="py-2 pr-4 text-zinc-500">{c.before}</td>
                          <td className="py-2 text-indigo-700 font-semibold">{c.after}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {simResult.rejected_notes && simResult.rejected_notes.length > 0 && (
                <div className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 space-y-1">
                  <p className="font-semibold text-[11px] text-amber-800">Rejected / Ignored Signals at Snapshot:</p>
                  <ul className="space-y-0.5 text-[11px]">
                    {simResult.rejected_notes.map((n, idx) => (
                      <li key={idx}>• {n}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
