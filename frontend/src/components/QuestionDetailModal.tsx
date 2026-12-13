import React from 'react';
import {
  Bell,
  Bus,
  FileText,
  IndianRupee,
  ShieldCheck,
  UserCheck,
  X,
} from 'lucide-react';
import type { QuestionDetail } from '../types/api';
import { formatActionLabel, formatInr, formatIst12h, formatStateLabel } from '../utils/format';
import { StatusBadge } from './StatusBadge';

interface QuestionDetailModalProps {
  detail: QuestionDetail | null;
  onClose: () => void;
}

export const QuestionDetailModal: React.FC<QuestionDetailModalProps> = ({ detail, onClose }) => {
  if (!detail) return null;

  const { scored, resolved, cost_comparison: cc } = detail;
  const ag = scored.agreement;
  const pr = scored.price;
  const ap = scored.approval;
  const fu = scored.followup;
  const nx = scored.next;
  const booked = Boolean(fu?.receipt);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/60 backdrop-blur-sm p-4">
      <div className="bg-white border border-zinc-200 rounded-2xl max-w-3xl w-full max-h-[88vh] flex flex-col shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 bg-zinc-900 text-white">
          <div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <span className="text-base font-display font-bold text-white">
                {resolved?.viewer_name || 'Viewer'}
              </span>
              <StatusBadge label={detail.at_display || detail.at} tone="info" />
              <StatusBadge
                label={detail.access_granted ? 'Access Granted' : 'Access Denied'}
                tone={detail.access_granted ? 'success' : 'danger'}
              />
            </div>
            <p className="text-xs text-zinc-300 mt-1">{resolved?.task_title || 'Restricted'}</p>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg text-zinc-300 hover:text-white hover:bg-zinc-800">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-6 overflow-y-auto space-y-4 bg-slate-100">
          {!detail.access_granted ? (
            <div className="rounded-xl bg-rose-50 border border-rose-200 p-5 text-xs text-rose-800">
              {detail.summary}
            </div>
          ) : (
            <>
              <div
                className={`rounded-xl border p-4 flex items-center justify-between gap-3 ${
                  booked
                    ? 'bg-emerald-50 border-emerald-200'
                    : 'bg-amber-50 border-amber-200'
                }`}
              >
                <div className="flex items-center gap-3">
                  <Bus className={`h-5 w-5 shrink-0 ${booked ? 'text-emerald-700' : 'text-amber-700'}`} />
                  <div>
                    <p className="text-sm font-semibold text-zinc-900">
                      {booked
                        ? `Reserved (${formatStateLabel(fu?.state || '')})`
                        : `Not Booked Yet (${formatStateLabel(fu?.state || '')})`}
                    </p>
                    <p className="text-xs text-zinc-700 mt-0.5">
                      Owner: <strong>{resolved?.owner_label}</strong> · Cut-off:{' '}
                      {resolved?.cutoff_display || formatIst12h(ag?.cutoff)}
                    </p>
                  </div>
                </div>
                {nx && <StatusBadge label={formatActionLabel(nx.action)} tone={booked ? 'success' : 'warning'} />}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 text-xs">
                {ag && (
                  <div className="rounded-xl bg-white border border-zinc-200 p-4 space-y-1.5 shadow-sm">
                    <div className="flex items-center gap-2 text-zinc-900 font-semibold">
                      <FileText className="h-4 w-4 text-indigo-600" />
                      Agreement
                    </div>
                    <p className="text-zinc-900 font-medium">{resolved?.agreement_title}</p>
                    <p className="text-zinc-600">Lot: <span className="text-indigo-700 font-semibold">{ag.lot}</span> · Desk: {ag.desk}</p>
                    <p className="text-zinc-500">
                      Riders: {resolved?.rider_details?.length ? resolved.rider_details.map((r) => r.title).join(', ') : 'None'}
                    </p>
                  </div>
                )}

                {pr && cc && (
                  <div className="rounded-xl bg-white border border-zinc-200 p-4 space-y-1.5 shadow-sm tabular-nums">
                    <div className="flex items-center gap-2 text-zinc-900 font-semibold">
                      <IndianRupee className="h-4 w-4 text-indigo-600" />
                      Price Summary
                    </div>
                    <p className="text-zinc-700">
                      Current: {formatInr(cc.current_annual)} → Quoted: <strong className="text-zinc-900">{formatInr(cc.quoted_annual)}/yr</strong>
                    </p>
                    <p className="text-amber-700 font-medium">
                      Increase: +{formatInr(cc.annual_increase)} (+{cc.increase_pct.toFixed(2)}%)
                    </p>
                    <p className="text-indigo-700">
                      Year-One Total: <strong>{formatInr(cc.year_one_total)}</strong> (incl. {formatInr(cc.mobilisation_once)} one-time)
                    </p>
                  </div>
                )}

                {ap && (
                  <div className="rounded-xl bg-white border border-zinc-200 p-4 space-y-1.5 shadow-sm">
                    <div className="flex items-center gap-2 text-zinc-900 font-semibold">
                      <ShieldCheck className="h-4 w-4 text-indigo-600" />
                      Approvals & Policy
                    </div>
                    <p className="text-zinc-700">
                      Finance ({resolved?.finance_name}): <strong className="capitalize">{resolved?.finance_decision || 'Pending'}</strong>
                    </p>
                    <p className="text-zinc-700">
                      VP ({resolved?.vp_name}): <strong className="capitalize">{resolved?.vp_decision || 'Pending'}</strong>
                      {ap.over_limit ? ' (Over limit)' : ''}
                    </p>
                    <p className="text-zinc-500">
                      Contact: {ap.paused ? 'Paused by VP' : 'Allowed (capacity only)'}
                    </p>
                  </div>
                )}

                {fu && nx && (
                  <div className="rounded-xl bg-white border border-zinc-200 p-4 space-y-1.5 shadow-sm">
                    <div className="flex items-center gap-2 text-zinc-900 font-semibold">
                      <UserCheck className="h-4 w-4 text-indigo-600" />
                      Delivery & Next Step
                    </div>
                    <p className="text-zinc-700">
                      {fu.receipt
                        ? `Delivered by ${resolved?.receipt_sender_name} at ${resolved?.receipt_at}`
                        : `No delivered HOLD to ${ag?.desk} yet (due ${resolved?.due_display || formatIst12h(fu.due)})`}
                    </p>
                    <p className="text-indigo-700">
                      <Bell className="h-3.5 w-3.5 inline mr-1" />
                      Next: <strong>{formatActionLabel(nx.action)}</strong> · Reminder: {nx.reminder}
                      {nx.ring ? ` (${resolved?.ring_display || formatIst12h(nx.ring)})` : ''}
                    </p>
                  </div>
                )}
              </div>

              {detail.supplier_draft && (
                <details className="rounded-xl bg-white border border-indigo-200 p-3.5 text-xs shadow-sm">
                  <summary className="cursor-pointer font-semibold text-indigo-700">
                    Prepared Capacity-Only Supplier Draft (Human Review Only — Not Sent)
                  </summary>
                  <div className="mt-2 space-y-1 text-zinc-700">
                    <p><strong>To:</strong> {detail.supplier_draft.to}</p>
                    <p className="whitespace-pre-wrap text-zinc-900 bg-zinc-50 p-2.5 rounded-lg border border-zinc-200">
                      {detail.supplier_draft.body}
                    </p>
                  </div>
                </details>
              )}

              {detail.rejected_evidence.length > 0 && (
                <details className="rounded-xl bg-white border border-zinc-200 p-3.5 text-xs shadow-sm">
                  <summary className="cursor-pointer text-zinc-800 font-semibold">
                    Rejected / Misleading Evidence ({detail.rejected_evidence.length})
                  </summary>
                  <ul className="mt-2 space-y-1 text-zinc-600">
                    {detail.rejected_evidence.map((note, idx) => (
                      <li key={idx}>• {note}</li>
                    ))}
                  </ul>
                </details>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
