import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CheckCircle2, IndianRupee, ShieldAlert, XCircle } from 'lucide-react';
import { api } from '../services/api';
import { SnapshotSelector, type SnapshotGroup } from '../components/SnapshotSelector';
import { StatCard } from '../components/StatCard';
import { StatusBadge } from '../components/StatusBadge';
import { formatInr } from '../utils/format';
import type { DatasetId, DatasetInfo, QuestionDetail, QuestionSummary } from '../types/api';

interface PriceComparisonPageProps {
  selectedDataset: DatasetId;
  activeDataset?: DatasetInfo;
  questions: QuestionSummary[];
  initialQuestionId?: string | null;
}

export const PriceComparisonPage: React.FC<PriceComparisonPageProps> = ({
  selectedDataset,
  activeDataset,
  questions,
  initialQuestionId,
}) => {
  const grantedQuestions = questions.filter((q) => q.access_granted);
  const defaultQid =
    initialQuestionId || activeDataset?.default_question_id || grantedQuestions[0]?.id || questions[0]?.id || '';
  const [snapshotGroup, setSnapshotGroup] = useState<SnapshotGroup>('wanted');
  const [questionId, setQuestionId] = useState(defaultQid);
  const [detail, setDetail] = useState<QuestionDetail | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const targetQid =
      initialQuestionId || activeDataset?.default_question_id || grantedQuestions[0]?.id || questions[0]?.id || '';
    setQuestionId(targetQid);
    const targetQ = questions.find((q) => q.id === targetQid);
    if (targetQ && activeDataset?.default_task_id && targetQ.task !== activeDataset.default_task_id) {
      setSnapshotGroup('other');
    } else {
      setSnapshotGroup('wanted');
    }
  }, [selectedDataset, activeDataset?.default_question_id, activeDataset?.default_task_id, initialQuestionId, grantedQuestions.length, questions.length]);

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

  const cc = detail?.cost_comparison;
  const quotes = detail?.quote_comparison || [];

  const chartData = cc
    ? [
        { stage: 'Original Signed', amount: cc.original_annual, color: '#64748b' },
        { stage: 'Current (w/ Riders)', amount: cc.current_annual, color: '#18181b' },
        { stage: 'Quoted Recurring', amount: cc.quoted_annual, color: '#4f46e5' },
        { stage: 'Year-One Total', amount: cc.year_one_total, color: cc.over_limit ? '#e11d48' : '#059669' },
        { stage: 'Policy Y1 Limit', amount: cc.policy_year_one_limit, color: '#d97706' },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div className="rounded-2xl bg-white border border-zinc-200 shadow-sm p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <IndianRupee className="h-4 w-4 text-indigo-600" />
            <h2 className="text-lg font-display font-bold text-zinc-900">
              Renewal Price Comparison — Original vs. Current vs. Quoted
            </h2>
          </div>
          <p className="text-xs text-zinc-600 mt-1">
            Separates recurring annual charges from one-time fees and evaluates every quote revision against policy limits.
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
        <div className="py-12 text-center text-xs text-zinc-500">Loading price comparison...</div>
      ) : !detail.access_granted || !cc ? (
        <div className="rounded-2xl bg-rose-50 border border-rose-200 p-5 text-xs text-rose-900">
          Access is restricted for this viewer at the selected snapshot time. Select an authorised checkpoint above.
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
            <StatCard
              label="Original Signed Contract"
              value={formatInr(cc.original_annual)}
              sublabel="Base Fleet annual charge alone"
            />
            <StatCard
              label="Current Annual (with Riders)"
              value={formatInr(cc.current_annual)}
              sublabel={`Net signed riders: ${cc.standby_net_annual >= 0 ? '+' : ''}${formatInr(cc.standby_net_annual)}/yr`}
            />
            <StatCard
              label="Valid Offer (Recurring / yr)"
              value={formatInr(cc.quoted_annual)}
              sublabel={`Increase: +${formatInr(cc.annual_increase)} (+${cc.increase_pct.toFixed(2)}% / ${cc.increase_bps} bps)`}
              accent={cc.over_limit ? 'amber' : 'teal'}
            />
            <StatCard
              label="Year-One Total (Incl. One-Time)"
              value={formatInr(cc.year_one_total)}
              sublabel={`Includes one-time Mobilisation: ${formatInr(cc.mobilisation_once)}`}
              accent={cc.over_limit ? 'rose' : 'emerald'}
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <div className="lg:col-span-2 rounded-2xl bg-white border border-zinc-200 shadow-sm p-5">
              <div className="flex items-center justify-between flex-wrap gap-2 mb-3">
                <div>
                  <h3 className="text-sm font-display font-bold text-zinc-900">Annual & Year-One Cost Comparison</h3>
                  <p className="text-xs text-zinc-600 tabular-nums">
                    Policy ceiling: max {cc.policy_max_pct.toFixed(2)}% ({cc.policy_max_bps} bps) · Year-One{' '}
                    {formatInr(cc.policy_year_one_limit)}
                  </p>
                </div>
                <StatusBadge
                  label={cc.over_limit ? 'Exceeds Policy Limit — VP Exception Required' : 'Within Policy Limits'}
                  tone={cc.over_limit ? 'danger' : 'success'}
                />
              </div>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e4e4e7" />
                    <XAxis dataKey="stage" stroke="#52525b" fontSize={11} />
                    <YAxis
                      stroke="#52525b"
                      fontSize={11}
                      tickFormatter={(v) => `${(Number(v) / 100000).toFixed(0)}L`}
                    />
                    <Tooltip
                      formatter={(v: number) => formatInr(v)}
                      contentStyle={{
                        backgroundColor: '#18181b',
                        borderColor: '#3f3f46',
                        borderRadius: '10px',
                        color: '#ffffff',
                        fontSize: '12px',
                      }}
                    />
                    <Bar dataKey="amount" name="Amount (INR)" radius={[6, 6, 0, 0]}>
                      {chartData.map((entry, idx) => (
                        <Cell key={idx} fill={entry.color} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-2xl bg-white border border-zinc-200 shadow-sm p-5 space-y-3 text-xs tabular-nums">
              <h3 className="text-sm font-display font-bold text-zinc-900">Recurring vs. One-Time Breakdown</h3>
              <div className="space-y-2">
                <div className="flex justify-between p-2.5 rounded-lg bg-zinc-50 border border-zinc-200">
                  <span className="text-zinc-700">Fleet (Recurring Annual)</span>
                  <strong className="text-zinc-900">{formatInr(cc.quoted_fleet_annual)}</strong>
                </div>
                <div className="flex justify-between p-2.5 rounded-lg bg-zinc-50 border border-zinc-200">
                  <span className="text-zinc-700">Mandatory Dispatch (Recurring Annual)</span>
                  <strong className="text-zinc-900">{formatInr(cc.quoted_dispatch_annual)}</strong>
                </div>
                <div className="flex justify-between p-2.5 rounded-lg bg-indigo-50 border border-indigo-200">
                  <span className="text-indigo-800 font-semibold">Total Annual Recurring</span>
                  <strong className="text-indigo-800">{formatInr(cc.quoted_annual)}</strong>
                </div>
                <div className="flex justify-between p-2.5 rounded-lg bg-amber-50 border border-amber-200">
                  <span className="text-amber-800 font-medium">Mobilisation (Paid Once)</span>
                  <strong className="text-amber-900">{formatInr(cc.mobilisation_once)}</strong>
                </div>
                <div className="flex justify-between p-2.5 rounded-lg bg-zinc-50 border border-zinc-200">
                  <span className="text-zinc-500">Optional GPS (Excluded)</span>
                  <span className="text-zinc-500">{formatInr(cc.excluded_optional_gps_annual)}/yr</span>
                </div>
                <div className="flex justify-between p-2.5 rounded-lg bg-zinc-50 border border-zinc-200">
                  <span className="text-zinc-500">Refundable Deposit (Excluded)</span>
                  <span className="text-zinc-500">{formatInr(cc.excluded_deposit_once)}</span>
                </div>
              </div>
            </div>
          </div>

          <div className="rounded-2xl bg-white border border-zinc-200 shadow-sm p-5 space-y-3">
            <div>
              <h3 className="text-sm font-display font-bold text-zinc-900">
                All Quotations Evaluated at {detail.at_display || detail.at}
              </h3>
              <p className="text-xs text-zinc-600">
                Shows why each quotation revision was selected, superseded, or rejected (wrong supplier, wrong lot, draft, or unattached).
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-zinc-500 border-b border-zinc-200 uppercase text-[11px] tracking-wider">
                  <tr>
                    <th className="py-2 pr-4">Quote</th>
                    <th className="py-2 pr-4">Rev</th>
                    <th className="py-2 pr-4">Recurring / yr</th>
                    <th className="py-2 pr-4">Mobilisation (Once)</th>
                    <th className="py-2 pr-4">Year-One Total</th>
                    <th className="py-2">Verification Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-200 tabular-nums">
                  {quotes.map((q) => (
                    <tr key={q.id} className={q.selected ? 'bg-indigo-50/70' : 'hover:bg-zinc-50'}>
                      <td className="py-2.5 pr-4 font-semibold text-zinc-900">{q.title}</td>
                      <td className="py-2.5 pr-4 text-zinc-700">r{q.revision}</td>
                      <td className="py-2.5 pr-4 text-zinc-900 whitespace-nowrap">{formatInr(q.annual_recurring)}</td>
                      <td className="py-2.5 pr-4 text-zinc-700 whitespace-nowrap">{formatInr(q.mobilisation_once)}</td>
                      <td className="py-2.5 pr-4 text-zinc-900 whitespace-nowrap">{formatInr(q.year_one)}</td>
                      <td className="py-2.5">
                        <span className="inline-flex items-center gap-1.5">
                          {q.selected ? (
                            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-700 shrink-0" />
                          ) : q.eligible ? (
                            <ShieldAlert className="h-3.5 w-3.5 text-zinc-500 shrink-0" />
                          ) : (
                            <XCircle className="h-3.5 w-3.5 text-rose-700 shrink-0" />
                          )}
                          <span className={q.selected ? 'text-emerald-800 font-semibold' : 'text-zinc-700'}>
                            {q.reason}
                          </span>
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
