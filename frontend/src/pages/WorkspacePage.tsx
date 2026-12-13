import React, { useEffect, useState } from 'react';
import { CheckCircle2, ChevronLeft, ChevronRight, Download, Eye, Play, Search, Square } from 'lucide-react';
import { api } from '../services/api';
import { StatusBadge } from '../components/StatusBadge';
import { formatActionLabel, formatInr, formatStateLabel } from '../utils/format';
import type { DatasetId, DatasetInfo, QuestionDetail, QuestionSummary, RunSummary } from '../types/api';

interface WorkspacePageProps {
  selectedDataset: DatasetId;
  onSelectDataset: (id: DatasetId) => void;
  datasets: DatasetInfo[];
  questions: QuestionSummary[];
  activeRun: RunSummary | null;
  onStartRun: () => void;
  onCancelRun: (runId: string) => void;
  onInspectQuestion: (detail: QuestionDetail) => void;
  onNotify: (type: 'success' | 'error' | 'info', title: string, message: string) => void;
}

const PAGE_SIZE = 50;

export const WorkspacePage: React.FC<WorkspacePageProps> = ({
  selectedDataset,
  datasets,
  questions,
  activeRun,
  onStartRun,
  onCancelRun,
  onInspectQuestion,
  onNotify,
}) => {
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState<'all' | 'granted' | 'denied'>('all');
  const [page, setPage] = useState(0);
  const [pageItems, setPageItems] = useState<QuestionSummary[]>([]);
  const [totalFiltered, setTotalFiltered] = useState(questions.length);
  const [loadingPage, setLoadingPage] = useState(false);
  const [loadingDetailId, setLoadingDetailId] = useState<string | null>(null);

  const activeDs = datasets.find((d) => d.id === selectedDataset);
  const availableCategories = Array.from(new Set(questions.map((q) => q.category))).sort();
  const checker = activeRun?.checker;

  useEffect(() => {
    setPage(0);
  }, [selectedDataset, search, categoryFilter, statusFilter]);

  useEffect(() => {
    if (!selectedDataset) return;
    let active = true;
    setLoadingPage(true);
    api
      .getQuestions(selectedDataset, search, categoryFilter, PAGE_SIZE, statusFilter, page * PAGE_SIZE)
      .then((res) => {
        if (active) {
          setPageItems(res.items);
          setTotalFiltered(res.total);
        }
      })
      .catch(() => {
        if (active) {
          setPageItems([]);
          setTotalFiltered(0);
        }
      })
      .finally(() => {
        if (active) setLoadingPage(false);
      });
    return () => {
      active = false;
    };
  }, [selectedDataset, search, categoryFilter, statusFilter, page]);

  const totalPages = Math.max(1, Math.ceil(totalFiltered / PAGE_SIZE));

  const handleOpenDetail = async (qid: string) => {
    setLoadingDetailId(qid);
    try {
      const detail = await api.getQuestionDetail(selectedDataset, qid);
      onInspectQuestion(detail);
    } catch (err) {
      onNotify('error', 'Load failed', err instanceof Error ? err.message : 'Unable to load question');
    } finally {
      setLoadingDetailId(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="rounded-2xl bg-white border border-zinc-200 shadow-sm p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-display font-bold text-zinc-900">
              Questions & Official Checker ({activeDs?.label || 'Dataset'})
            </h2>
            <p className="text-xs text-zinc-600">
              Evaluate all {activeDs?.question_count ?? questions.length} snapshots, run the official grader, and inspect any decision.
            </p>
          </div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <button
              onClick={onStartRun}
              disabled={activeRun?.status === 'running'}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 text-white font-semibold text-xs hover:bg-indigo-700 disabled:opacity-50 shadow-sm"
            >
              <Play className="h-3.5 w-3.5" />
              Run & Check
            </button>
            {activeRun?.status === 'running' && (
              <button
                onClick={() => onCancelRun(activeRun.run_id)}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs font-semibold"
              >
                <Square className="h-3.5 w-3.5" />
                Cancel
              </button>
            )}
            {activeRun?.status === 'completed' && (
              <a
                href={api.getDownloadUrl(activeRun.run_id)}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-zinc-50 border border-zinc-300 text-zinc-800 text-xs font-semibold hover:border-indigo-500"
              >
                <Download className="h-3.5 w-3.5 text-indigo-600" />
                Download JSONL
              </a>
            )}
          </div>
        </div>

        {activeRun && (
          <div className="space-y-2 text-xs">
            <div className="flex justify-between text-zinc-700 font-medium">
              <span>{activeRun.run_name || activeDs?.label}</span>
              <span className="tabular-nums">
                {activeRun.processed_questions}/{activeRun.total_questions} ({activeRun.progress_pct}%)
              </span>
            </div>
            <div className="h-2 rounded-full bg-zinc-100 overflow-hidden border border-zinc-200">
              <div
                className="h-full bg-indigo-600 transition-all duration-300"
                style={{ width: `${activeRun.progress_pct}%` }}
              />
            </div>
            {checker && (
              <div className="flex items-center justify-between flex-wrap gap-2 pt-1 text-zinc-800">
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className={`h-4 w-4 ${checker.passed ? 'text-emerald-700' : 'text-rose-700'}`} />
                  {checker.summary} · {checker.groups_breakdown}
                </span>
                <StatusBadge
                  label={checker.passed ? `PASS ${checker.score}/20` : `FAIL ${checker.score ?? 0}/20`}
                  tone={checker.passed ? 'success' : 'danger'}
                />
              </div>
            )}
          </div>
        )}
      </div>

      <div className="rounded-2xl bg-white border border-zinc-200 shadow-sm p-5 space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <p className="text-xs font-medium text-zinc-600">
            {loadingPage
              ? 'Loading snapshots...'
              : `Showing ${pageItems.length} of ${totalFiltered} matching snapshots (${activeDs?.question_count ?? questions.length} total)`}
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="h-3.5 w-3.5 text-zinc-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search person, agreement, or question..."
                className="pl-8 pr-3 py-1.5 rounded-lg bg-zinc-50 border border-zinc-300 text-xs text-zinc-900 placeholder:text-zinc-400 w-60 focus:outline-none focus:border-indigo-600"
              />
            </div>
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="px-2.5 py-1.5 rounded-lg bg-zinc-50 border border-zinc-300 text-xs text-zinc-800"
            >
              <option value="all">All actions</option>
              {availableCategories.map((cat) => (
                <option key={cat} value={cat}>
                  {formatActionLabel(cat)}
                </option>
              ))}
            </select>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as typeof statusFilter)}
              className="px-2.5 py-1.5 rounded-lg bg-zinc-50 border border-zinc-300 text-xs text-zinc-800"
            >
              <option value="all">All access states</option>
              <option value="granted">Access granted</option>
              <option value="denied">Access denied</option>
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-zinc-500 border-b border-zinc-200 uppercase text-[11px] tracking-wider">
              <tr>
                <th className="py-2 pr-4">Asked By</th>
                <th className="py-2 pr-4">Time</th>
                <th className="py-2 pr-4">Owner</th>
                <th className="py-2 pr-4">Agreement</th>
                <th className="py-2 pr-4">Status</th>
                <th className="py-2 pr-4">Next Action</th>
                <th className="py-2 pr-4">Annual Price</th>
                <th className="py-2 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-200 tabular-nums">
              {pageItems.map((q) => (
                <tr key={q.id} className="hover:bg-zinc-50">
                  <td className="py-2.5 pr-4 font-semibold text-zinc-900">{q.viewer_name}</td>
                  <td className="py-2.5 pr-4 text-zinc-600 whitespace-nowrap">{q.at_display || q.at_ist}</td>
                  <td className="py-2.5 pr-4 text-zinc-800">{q.owner_name || 'Restricted'}</td>
                  <td className="py-2.5 pr-4 text-indigo-700 font-medium">{q.agreement_label || '—'}</td>
                  <td className="py-2.5 pr-4">
                    <StatusBadge
                      label={formatStateLabel(q.scored.followup?.state || 'denied')}
                      tone={
                        q.scored.followup?.state === 'kept' || q.scored.followup?.state === 'late'
                          ? 'success'
                          : q.scored.followup?.state === 'expired' || !q.access_granted
                            ? 'danger'
                            : 'warning'
                      }
                    />
                  </td>
                  <td className="py-2.5 pr-4">
                    <StatusBadge
                      label={formatActionLabel(q.category)}
                      tone={
                        q.category === 'closed'
                          ? 'success'
                          : q.category === 'escalate' || q.category === 'access_denied'
                            ? 'danger'
                            : q.category === 'pause_contact'
                              ? 'warning'
                              : 'info'
                      }
                    />
                  </td>
                  <td className="py-2.5 pr-4 text-zinc-900 whitespace-nowrap">
                    {formatInr(q.scored.price?.annual)}
                  </td>
                  <td className="py-2.5 text-right">
                    <button
                      onClick={() => handleOpenDetail(q.id)}
                      disabled={loadingDetailId === q.id}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-zinc-50 border border-zinc-300 text-zinc-800 font-medium hover:border-indigo-500 hover:text-indigo-700"
                    >
                      <Eye className="h-3 w-3 text-indigo-600" />
                      {loadingDetailId === q.id ? 'Loading...' : 'Inspect'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between pt-2 border-t border-zinc-200 text-xs text-zinc-600">
          <span>
            Page {page + 1} of {totalPages}
          </span>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setPage((p) => Math.max(0, p - 1))}
              disabled={page === 0 || loadingPage}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-zinc-50 border border-zinc-300 text-zinc-800 disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Prev
            </button>
            <button
              onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
              disabled={page + 1 >= totalPages || loadingPage}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-zinc-50 border border-zinc-300 text-zinc-800 disabled:opacity-40"
            >
              Next
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
