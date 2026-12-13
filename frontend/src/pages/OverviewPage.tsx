import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bus,
  CheckCircle2,
  Download,
  IndianRupee,
  Play,
  Send,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { api } from '../services/api';
import { SnapshotSelector, type SnapshotGroup } from '../components/SnapshotSelector';
import { StatusBadge } from '../components/StatusBadge';
import { formatActionLabel, formatInr, formatIst12h, formatStateLabel } from '../utils/format';
import type { DatasetId, DatasetInfo, QuestionDetail, QuestionSummary, RunSummary } from '../types/api';

interface OverviewPageProps {
  selectedDataset: DatasetId;
  datasets: DatasetInfo[];
  questions: QuestionSummary[];
  latestRun: RunSummary | null;
  onStartRun: () => void;
  onNavigateAgreementsApprovals: () => void;
  onNavigatePriceComparison: (questionId?: string) => void;
  onAskChief: (prompt?: string, questionId?: string) => void;
}

export const OverviewPage: React.FC<OverviewPageProps> = ({
  selectedDataset,
  datasets,
  questions,
  latestRun,
  onStartRun,
  onNavigateAgreementsApprovals,
  onNavigatePriceComparison,
  onAskChief,
}) => {
  const activeDs = datasets.find((d) => d.id === selectedDataset);
  const defaultQid = activeDs?.default_question_id || questions[0]?.id || '';

  const [snapshotGroup, setSnapshotGroup] = useState<SnapshotGroup>('wanted');
  const [selectedQid, setSelectedQid] = useState<string>(defaultQid);
  const [quickPrompt, setQuickPrompt] = useState('');
  const [detail, setDetail] = useState<QuestionDetail | null>(null);

  useEffect(() => {
    setSnapshotGroup('wanted');
    setSelectedQid(activeDs?.default_question_id || questions[0]?.id || '');
  }, [selectedDataset, activeDs?.default_question_id]);

  const selectedQuestion =
    questions.find((q) => q.id === selectedQid) ||
    questions.find((q) => q.id === defaultQid) ||
    questions[0];

  useEffect(() => {
    const qid = selectedQuestion?.id;
    if (!selectedDataset || !qid) {
      setDetail(null);
      return;
    }
    let active = true;
    api
      .getQuestionDetail(selectedDataset, qid)
      .then((d) => {
        if (active) setDetail(d);
      })
      .catch(() => {
        if (active) setDetail(null);
      });
    return () => {
      active = false;
    };
  }, [selectedDataset, selectedQuestion?.id]);

  const booked = Boolean(selectedQuestion?.scored.followup?.receipt);
  const cc = detail?.cost_comparison;
  const resolved = detail?.resolved;
  const ap = detail?.scored.approval;
  const nx = detail?.scored.next;
  const checker = latestRun?.checker;
  const accessDenied = detail ? !detail.access_granted : selectedQuestion ? !selectedQuestion.access_granted : false;

  return (
    <div className="space-y-5">
      {/* Decision Banner + Snapshot Selector */}
      <div className="rounded-2xl bg-white border border-zinc-200 shadow-sm p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex items-center gap-2.5 flex-wrap">
              <h2 className="text-xl font-display font-bold text-zinc-900">
                {resolved?.task_title || activeDs?.default_task_title || 'Renewal Case Summary'}
              </h2>
              {selectedQuestion && (
                <StatusBadge
                  label={
                    accessDenied
                      ? 'Access Denied'
                      : booked
                        ? 'Reserved'
                        : formatStateLabel(selectedQuestion.scored.followup?.state || 'open')
                  }
                  tone={accessDenied ? 'danger' : booked ? 'success' : 'warning'}
                />
              )}
              {checker && (
                <StatusBadge
                  label={checker.passed ? `Checker PASS ${checker.score}/20` : 'Checker FAIL'}
                  tone={checker.passed ? 'success' : 'danger'}
                />
              )}
            </div>
            {selectedQuestion && (
              <p className="text-xs text-zinc-600">
                Asked by <strong className="text-zinc-900">{selectedQuestion.viewer_name}</strong> (
                {selectedQuestion.at_display || selectedQuestion.at_ist}): “{selectedQuestion.text}”
              </p>
            )}
          </div>
          <div className="flex items-center gap-2.5 flex-wrap shrink-0">
            <button
              onClick={onNavigateAgreementsApprovals}
              className="px-3.5 py-2 rounded-lg border border-zinc-300 bg-zinc-50 text-xs font-semibold text-zinc-800 hover:border-indigo-500 hover:text-indigo-700 transition-colors"
            >
              Agreements & Approvals
            </button>
            <button
              onClick={() => onNavigatePriceComparison(selectedQuestion?.id)}
              className="px-3.5 py-2 rounded-lg border border-zinc-300 bg-zinc-50 text-xs font-semibold text-zinc-800 hover:border-indigo-500 hover:text-indigo-700 transition-colors"
            >
              Price Comparison
            </button>
            <button
              onClick={onStartRun}
              disabled={latestRun?.status === 'running'}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700 disabled:opacity-50 shadow-sm transition-colors"
            >
              <Play className="h-3.5 w-3.5" />
              {latestRun?.status === 'running' ? 'Running...' : 'Run & Check'}
            </button>
            {latestRun?.status === 'completed' && (
              <a
                href={api.getDownloadUrl(latestRun.run_id)}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white border border-zinc-300 text-xs font-semibold text-zinc-800 hover:border-indigo-500"
              >
                <Download className="h-3.5 w-3.5 text-indigo-600" />
                Download JSONL
              </a>
            )}
          </div>
        </div>

        <div className="pt-3 border-t border-zinc-200 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-zinc-500">Inspect Snapshot</span>
          <SnapshotSelector
            questions={questions}
            activeDataset={activeDs}
            selectedId={selectedQuestion?.id || ''}
            onSelect={setSelectedQid}
            group={snapshotGroup}
            onChangeGroup={setSnapshotGroup}
            includeRestricted={true}
          />
        </div>
      </div>

      {/* Ask Chief Strip */}
      <div className="rounded-2xl bg-zinc-900 text-white border border-zinc-800 p-4 flex flex-col md:flex-row md:items-center gap-3 shadow-sm">
        <div className="flex items-center gap-2.5 shrink-0">
          <div className="h-8 w-8 rounded-lg bg-indigo-600 flex items-center justify-center text-white">
            <Sparkles className="h-4 w-4" />
          </div>
          <div>
            <p className="text-sm font-display font-bold text-white">Ask Chief</p>
            <p className="text-[11px] text-zinc-300">About the selected snapshot</p>
          </div>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            onAskChief(quickPrompt.trim() || undefined, selectedQuestion?.id);
            setQuickPrompt('');
          }}
          className="flex-1 flex items-center gap-2"
        >
          <input
            value={quickPrompt}
            onChange={(e) => setQuickPrompt(e.target.value)}
            placeholder={selectedQuestion?.text || 'Ask about booking, pricing, approvals, or next steps...'}
            className="flex-1 px-3.5 py-2 rounded-lg bg-zinc-800 border border-zinc-700 text-xs text-white placeholder:text-zinc-400 focus:outline-none focus:border-indigo-400"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-500 transition-colors"
          >
            <Send className="h-3.5 w-3.5" />
            Ask
          </button>
        </form>
      </div>

      {accessDenied ? (
        <div className="rounded-2xl bg-rose-50 border border-rose-200 p-5 text-xs text-rose-900 space-y-1">
          <p className="text-sm font-display font-bold">Access Restricted for {selectedQuestion?.viewer_name}</p>
          <p>{detail?.summary || 'No active room grant exists at this snapshot timestamp, so task details are hidden.'}</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 text-xs">
          <div className="rounded-2xl bg-white border border-zinc-200 border-t-4 border-t-zinc-900 p-5 space-y-2.5 shadow-sm">
            <div className="flex items-center gap-2 text-sm font-display font-bold text-zinc-900">
              <Bus className="h-4 w-4 text-indigo-600" />
              1. Reservation & Owner
            </div>
            <p className={`text-2xl font-display font-bold ${booked ? 'text-emerald-700' : 'text-amber-700'}`}>
              {booked ? 'Booked' : 'Not Booked'}
            </p>
            <div className="space-y-1.5 text-zinc-700">
              <p>
                <span className="text-zinc-500">Responsible Owner:</span>{' '}
                <strong className="text-zinc-900">{resolved?.owner_label || selectedQuestion?.owner_name || '—'}</strong>
              </p>
              <p>
                <span className="text-zinc-500">Agreement:</span>{' '}
                {resolved?.agreement_title || selectedQuestion?.agreement_label || '—'}
              </p>
              <p>
                <span className="text-zinc-500">Booking Desk:</span>{' '}
                <span className="text-zinc-900 font-medium">{detail?.scored.agreement?.desk || '—'}</span>
              </p>
              <p>
                <span className="text-zinc-500">Cut-off:</span>{' '}
                {resolved?.cutoff_display || activeDs?.default_cutoff || '—'}
              </p>
            </div>
          </div>

          <div className="rounded-2xl bg-white border border-zinc-200 border-t-4 border-t-indigo-600 p-5 space-y-2.5 shadow-sm tabular-nums">
            <div className="flex items-center gap-2 text-sm font-display font-bold text-zinc-900">
              <IndianRupee className="h-4 w-4 text-indigo-600" />
              2. Real Price & Approvals
            </div>
            <p className="text-2xl font-display font-bold text-indigo-700">
              {formatInr(cc?.quoted_annual || selectedQuestion?.scored.price?.annual)}
              <span className="text-xs font-sans font-normal text-zinc-500"> / yr</span>
            </p>
            {cc && (
              <div className="space-y-1.5 text-zinc-700">
                <p>
                  <span className="text-zinc-500">Current → Offer:</span>{' '}
                  {formatInr(cc.current_annual)} → <strong className="text-zinc-900">+{cc.increase_pct.toFixed(2)}%</strong> ({formatInr(cc.annual_increase)})
                </p>
                <p>
                  <span className="text-zinc-500">Year-One (incl. Mobilisation):</span>{' '}
                  <strong className="text-zinc-900">{formatInr(cc.year_one_total)}</strong>
                </p>
                <p>
                  <span className="text-zinc-500">Finance ({resolved?.finance_name}):</span>{' '}
                  <strong className="capitalize text-zinc-900">{resolved?.finance_decision || 'Pending'}</strong> ·{' '}
                  <span className="text-zinc-500">VP ({resolved?.vp_name}):</span>{' '}
                  <strong className="capitalize text-zinc-900">{resolved?.vp_decision || 'Pending'}</strong>
                </p>
                <p>
                  <span className="text-zinc-500">Policy Status:</span>{' '}
                  <span className={ap?.cleared ? 'text-emerald-700 font-semibold' : 'text-amber-700 font-semibold'}>
                    {ap?.cleared ? 'Cleared' : ap?.over_limit ? 'Over limit — needs VP exception' : 'Pending sign-off'}
                  </span>
                </p>
              </div>
            )}
          </div>

          <div className="rounded-2xl bg-white border border-zinc-200 border-t-4 border-t-emerald-600 p-5 space-y-2.5 shadow-sm">
            <div className="flex items-center gap-2 text-sm font-display font-bold text-zinc-900">
              <ShieldCheck className="h-4 w-4 text-indigo-600" />
              3. Next Action & Rejected Evidence
            </div>
            <p className="text-2xl font-display font-bold text-zinc-900">
              {nx ? formatActionLabel(nx.action) : '—'}
            </p>
            <div className="space-y-1.5 text-zinc-700">
              <p>
                <span className="text-zinc-500">Reminder Proposal:</span>{' '}
                <strong className="capitalize text-zinc-900">{nx?.reminder || '—'}</strong>
                {nx?.ring ? ` (${resolved?.ring_display || formatIst12h(nx.ring)})` : ''}
              </p>
              {detail?.rejected_evidence?.[0] && (
                <div className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 flex items-start gap-2">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5 text-amber-700" />
                  <div>
                    <span className="font-semibold block text-[11px] text-amber-800">
                      Ignored Invalid Evidence
                    </span>
                    <span>{detail.rejected_evidence[0]}</span>
                  </div>
                </div>
              )}
              {detail?.supplier_draft && (
                <details className="pt-0.5">
                  <summary className="cursor-pointer text-indigo-700 hover:underline font-semibold">
                    View capacity-only draft (for human review)
                  </summary>
                  <div className="mt-1.5 p-2.5 rounded-lg bg-zinc-50 border border-zinc-200 text-zinc-800 whitespace-pre-wrap">
                    To: {detail.supplier_draft.to}
                    {'\n'}
                    {detail.supplier_draft.body}
                  </div>
                </details>
              )}
            </div>
          </div>
        </div>
      )}

      {checker && (
        <div className="rounded-xl bg-white border border-zinc-200 px-5 py-3.5 flex items-center justify-between flex-wrap gap-3 text-xs shadow-sm">
          <div className="flex items-center gap-2">
            <CheckCircle2 className={`h-4 w-4 ${checker.passed ? 'text-emerald-700' : 'text-rose-700'}`} />
            <span className="font-semibold text-zinc-900">Official Checker:</span>
            <span className="text-zinc-700">{checker.summary}</span>
            <span className="text-zinc-500">({checker.groups_breakdown})</span>
          </div>
          <span className={`font-display font-bold ${checker.passed ? 'text-emerald-700' : 'text-rose-700'}`}>
            {checker.score}/20
          </span>
        </div>
      )}
    </div>
  );
};
