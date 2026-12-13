import React, { useEffect, useState } from 'react';
import { CheckCircle2, FileText, MessageSquare, ShieldCheck, XCircle } from 'lucide-react';
import { api } from '../services/api';
import { SnapshotSelector, type SnapshotGroup } from '../components/SnapshotSelector';
import { StatusBadge } from '../components/StatusBadge';
import { formatInr } from '../utils/format';
import type { DatasetId, DatasetInfo, QuestionDetail, QuestionSummary } from '../types/api';

interface AgreementsApprovalsPageProps {
  selectedDataset: DatasetId;
  activeDataset?: DatasetInfo;
  questions: QuestionSummary[];
}

export const AgreementsApprovalsPage: React.FC<AgreementsApprovalsPageProps> = ({
  selectedDataset,
  activeDataset,
  questions,
}) => {
  const grantedQuestions = questions.filter((q) => q.access_granted);
  const defaultQid =
    activeDataset?.default_question_id || grantedQuestions[0]?.id || questions[0]?.id || '';
  const [snapshotGroup, setSnapshotGroup] = useState<SnapshotGroup>('wanted');
  const [questionId, setQuestionId] = useState(defaultQid);
  const [detail, setDetail] = useState<QuestionDetail | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setSnapshotGroup('wanted');
    setQuestionId(
      activeDataset?.default_question_id || grantedQuestions[0]?.id || questions[0]?.id || ''
    );
  }, [selectedDataset, activeDataset?.default_question_id, grantedQuestions.length, questions.length]);

  useEffect(() => {
    if (!selectedDataset || !questionId) {
      setDetail(null);
      return;
    }
    let active = true;
    setLoading(true);
    api
      .getQuestionDetail(selectedDataset, questionId)
      .then((d) => {
        if (active) setDetail(d);
      })
      .catch(() => {
        if (active) setDetail(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedDataset, questionId]);

  const ag = detail?.agreement_details;
  const ap = detail?.approval_details;

  return (
    <div className="space-y-6">
      <div className="rounded-2xl bg-white border border-zinc-200 shadow-sm p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-display font-bold text-zinc-900">
            Agreements, Valid Amendments & Approvals
          </h2>
          <p className="text-xs text-zinc-600 mt-1">
            Separates the signed base agreement and effective riders from financial sign-offs and VP chat instructions.
          </p>
        </div>
        <SnapshotSelector
          questions={questions}
          activeDataset={activeDataset}
          selectedId={questionId}
          onSelect={setQuestionId}
          group={snapshotGroup}
          onChangeGroup={setSnapshotGroup}
          includeRestricted={false}
        />
      </div>

      {loading || !detail ? (
        <div className="py-12 text-center text-xs text-zinc-500">Loading agreements and approvals...</div>
      ) : !detail.access_granted || !ag || !ap ? (
        <div className="rounded-2xl bg-rose-50 border border-rose-200 p-5 text-xs text-rose-900">
          Access is restricted for this viewer at this snapshot timestamp.
        </div>
      ) : (
        <>
          {/* Section 1: Signed Contract & Amendments */}
          <div className="rounded-2xl bg-white border border-zinc-200 shadow-sm p-5 space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-indigo-600" />
                <h3 className="text-sm font-display font-bold text-zinc-900">1. Signed Contract & Amendments</h3>
              </div>
              <StatusBadge label={`Effective at ${detail.at_display || detail.at}`} tone="info" />
            </div>

            <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
              <div className="md:col-span-2 p-3.5 rounded-xl bg-zinc-50 border border-zinc-200">
                <span className="text-zinc-500 block">Signed Base Agreement</span>
                <strong className="text-zinc-900 text-sm mt-0.5 block">{ag.base_title}</strong>
                <span className="text-zinc-600 mt-1 block">
                  Authorised Sender: {ag.supplier_sender}
                </span>
              </div>
              <div className="p-3.5 rounded-xl bg-zinc-50 border border-zinc-200">
                <span className="text-zinc-500 block">Booking Desk & Cut-off</span>
                <strong className="text-indigo-700 mt-0.5 block break-all">{ag.desk}</strong>
                <span className="text-zinc-700 mt-1 block">Before {detail.resolved?.cutoff_display || ag.cutoff}</span>
              </div>
              <div className="p-3.5 rounded-xl bg-zinc-50 border border-zinc-200 tabular-nums">
                <span className="text-zinc-500 block">Original → Current Annual</span>
                <strong className="text-zinc-900 text-sm mt-0.5 block">
                  {formatInr(ag.original_annual)} → {formatInr(ag.current_annual)}
                </strong>
                <span className="text-zinc-500 mt-1 block">Fit-out & deposit excluded</span>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-zinc-500 border-b border-zinc-200 uppercase text-[11px] tracking-wider">
                  <tr>
                    <th className="py-2 pr-4">Amendment / Rider</th>
                    <th className="py-2 pr-4">Series</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2 pr-4">Effective Time</th>
                    <th className="py-2 pr-4">Annual Impact</th>
                    <th className="py-2">Decision</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-200">
                  {ag.amendments.map((am) => (
                    <tr key={am.id} className={am.selected ? 'bg-indigo-50/70' : 'hover:bg-zinc-50'}>
                      <td className="py-2.5 pr-4 font-semibold text-zinc-900">{am.title}</td>
                      <td className="py-2.5 pr-4 text-zinc-700">{am.series || '—'}</td>
                      <td className="py-2.5 pr-4 capitalize text-zinc-700">{am.status}</td>
                      <td className="py-2.5 pr-4 text-zinc-700 whitespace-nowrap">{am.effective_at}</td>
                      <td className="py-2.5 pr-4 text-zinc-900 whitespace-nowrap tabular-nums">
                        {am.annual_delta >= 0 ? `+${formatInr(am.annual_delta)}` : formatInr(am.annual_delta)}/yr
                      </td>
                      <td className="py-2.5">
                        <span className="inline-flex items-center gap-1.5">
                          {am.selected ? (
                            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-700 shrink-0" />
                          ) : (
                            <XCircle className="h-3.5 w-3.5 text-rose-700 shrink-0" />
                          )}
                          <span className={am.selected ? 'text-emerald-800 font-semibold' : 'text-zinc-600'}>
                            {am.reason}
                          </span>
                        </span>
                      </td>
                    </tr>
                  ))}
                  {ag.other_agreements.map((oa) => (
                    <tr key={oa.id} className="hover:bg-zinc-50">
                      <td className="py-2.5 pr-4 font-medium text-zinc-600">{oa.title}</td>
                      <td className="py-2.5 pr-4 text-zinc-500">Base</td>
                      <td className="py-2.5 pr-4 capitalize text-zinc-500">{oa.status}</td>
                      <td className="py-2.5 pr-4 text-zinc-500 whitespace-nowrap">{oa.effective_at}</td>
                      <td className="py-2.5 pr-4 text-zinc-400">—</td>
                      <td className="py-2.5 text-zinc-600">
                        <span className="inline-flex items-center gap-1.5">
                          <XCircle className="h-3.5 w-3.5 text-rose-700 shrink-0" />
                          {oa.reason}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Section 2: Approvals, Policy & VP Instructions */}
          <div className="rounded-2xl bg-white border border-zinc-200 shadow-sm p-5 space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-indigo-600" />
                <h3 className="text-sm font-display font-bold text-zinc-900">
                  2. Policy Limits, Financial Sign-Offs & Operational Authorization
                </h3>
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                <StatusBadge
                  label={ap.cleared ? 'Price Approved' : 'Price Not Cleared'}
                  tone={ap.cleared ? 'success' : 'warning'}
                />
                <StatusBadge
                  label={ap.paused ? 'Contact Paused by VP' : 'Capacity Contact Allowed'}
                  tone={ap.paused ? 'danger' : 'info'}
                />
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
              <div className="p-3.5 rounded-xl bg-zinc-50 border border-zinc-200 tabular-nums">
                <span className="text-zinc-500 block">Active Room Policy</span>
                <strong className="text-zinc-900 mt-0.5 block">
                  Max {ap.max_pct.toFixed(2)}% ({ap.max_bps} bps) · Year-One {formatInr(ap.year_one_limit)}
                </strong>
                <span className="text-zinc-500 mt-1 block">{ap.policy_note || '—'}</span>
              </div>
              <div className="p-3.5 rounded-xl bg-zinc-50 border border-zinc-200">
                <span className="text-zinc-500 block">Named Approvers</span>
                <p className="text-zinc-800 mt-0.5">Finance: <strong>{ap.finance_name}</strong></p>
                <p className="text-zinc-800 mt-0.5">VP: <strong>{ap.vp_name}</strong></p>
              </div>
              <div className="p-3.5 rounded-xl bg-zinc-50 border border-zinc-200">
                <span className="text-zinc-500 block">Threshold Check</span>
                <strong className={ap.over_limit ? 'text-amber-700 mt-0.5 block' : 'text-emerald-700 mt-0.5 block'}>
                  {ap.over_limit ? 'Over Limit — VP Exception Required' : 'Within Limit — Standard Approval'}
                </strong>
                <span className="text-zinc-500 mt-1 block">Finance release is always required.</span>
              </div>
            </div>

            <div className="space-y-2">
              <p className="text-xs font-semibold text-zinc-700">Formal Sign-Off Register</p>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-zinc-500 border-b border-zinc-200 uppercase text-[11px] tracking-wider">
                    <tr>
                      <th className="py-2 pr-4">Officer</th>
                      <th className="py-2 pr-4">Quote</th>
                      <th className="py-2 pr-4">Decision</th>
                      <th className="py-2 pr-4">Time</th>
                      <th className="py-2">Verification</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-200">
                    {ap.signoffs.map((s) => (
                      <tr key={s.id} className={s.counted ? 'bg-indigo-50/70' : 'hover:bg-zinc-50'}>
                        <td className="py-2.5 pr-4 font-semibold text-zinc-900">{s.officer}</td>
                        <td className="py-2.5 pr-4 text-zinc-700">{s.quote_title}</td>
                        <td className="py-2.5 pr-4 capitalize text-zinc-800">{s.decision}</td>
                        <td className="py-2.5 pr-4 text-zinc-700 whitespace-nowrap">{s.at}</td>
                        <td className="py-2.5">
                          <span className={s.counted ? 'text-indigo-700 font-semibold' : 'text-zinc-500'}>
                            {s.reason}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="space-y-2 pt-2">
              <div className="flex items-center gap-2 text-xs font-semibold text-zinc-700">
                <MessageSquare className="h-3.5 w-3.5 text-indigo-600" />
                Chat Messages (Separate from Formal Sign-Offs)
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-zinc-500 border-b border-zinc-200 uppercase text-[11px] tracking-wider">
                    <tr>
                      <th className="py-2 pr-4">Writer</th>
                      <th className="py-2 pr-4">Time</th>
                      <th className="py-2 pr-4">Message</th>
                      <th className="py-2">Effect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-200">
                    {ap.chat_instructions.map((c) => (
                      <tr key={c.id} className={c.active_instruction ? 'bg-indigo-50/70' : 'hover:bg-zinc-50'}>
                        <td className="py-2.5 pr-4 font-semibold text-zinc-900 whitespace-nowrap">{c.writer}</td>
                        <td className="py-2.5 pr-4 text-zinc-700 whitespace-nowrap">{c.at}</td>
                        <td className="py-2.5 pr-4 text-zinc-800">“{c.text}”</td>
                        <td className="py-2.5">
                          <span className={c.active_instruction ? 'text-indigo-700 font-semibold' : 'text-zinc-500'}>
                            {c.effect}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
