import React, { useEffect, useState } from 'react';
import { Bus, Loader2, Send, Sparkles, X } from 'lucide-react';
import { api } from '../services/api';
import { formatStateLabel } from '../utils/format';
import { SnapshotSelector, type SnapshotGroup } from './SnapshotSelector';
import { StatusBadge } from './StatusBadge';
import type { AssistantReply, DatasetId, DatasetInfo, QuestionSummary } from '../types/api';

interface ChiefAssistantProps {
  open: boolean;
  onClose: () => void;
  selectedDataset: DatasetId;
  activeDataset?: DatasetInfo;
  questions: QuestionSummary[];
  initialQuestionId?: string | null;
  initialPrompt?: string | null;
}

interface ChatTurn {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  reply?: AssistantReply;
}

export const ChiefAssistant: React.FC<ChiefAssistantProps> = ({
  open,
  onClose,
  selectedDataset,
  activeDataset,
  questions,
  initialQuestionId,
  initialPrompt,
}) => {
  const fallbackQid = activeDataset?.default_question_id || questions[0]?.id || '';
  const [snapshotGroup, setSnapshotGroup] = useState<SnapshotGroup>('wanted');
  const [questionId, setQuestionId] = useState<string>(initialQuestionId || fallbackQid);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const nextQid = initialQuestionId || fallbackQid;
    setQuestionId(nextQid);
    const target = questions.find((q) => q.id === nextQid);
    if (target && !target.access_granted) setSnapshotGroup('restricted');
    else if (target && activeDataset?.default_task_id && target.task !== activeDataset.default_task_id) setSnapshotGroup('other');
    else setSnapshotGroup('wanted');
  }, [initialQuestionId, fallbackQid, activeDataset?.default_task_id, questions]);

  const activeQuestion = questions.find((q) => q.id === questionId) || questions[0];
  const suggestedPrompts = Array.from(
    new Set(
      [activeQuestion?.text, ...questions.slice(0, 12).map((q) => q.text)].filter(
        (p): p is string => Boolean(p && p.trim())
      )
    )
  ).slice(0, 3);

  const sendQuestion = async (promptText: string) => {
    const trimmed = promptText.trim();
    if (!trimmed || loading) return;
    setError(null);
    const userTurn: ChatTurn = { id: `u-${Date.now()}`, role: 'user', text: trimmed };
    setTurns((prev) => [...prev, userTurn]);
    setInput('');
    setLoading(true);
    try {
      const reply = await api.askAssistant(selectedDataset, trimmed, questionId || null);
      setTurns((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          text: reply.answer,
          reply,
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to answer right now.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open && initialPrompt && initialPrompt.trim()) {
      sendQuestion(initialPrompt);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initialPrompt]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-zinc-950/60 backdrop-blur-sm">
      <div className="w-full max-w-lg bg-white border-l border-zinc-200 h-full flex flex-col shadow-2xl">
        <div className="px-5 py-4 bg-zinc-900 text-white flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-indigo-600 flex items-center justify-center text-white">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-sm font-display font-bold text-white">Chief — Renewal Assistant</h2>
              <p className="text-xs text-zinc-300">Concise, verified answers at snapshot time</p>
            </div>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg text-zinc-300 hover:text-white hover:bg-zinc-800">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="px-5 py-2.5 border-b border-zinc-200 bg-zinc-50">
          <SnapshotSelector
            questions={questions}
            activeDataset={activeDataset}
            selectedId={questionId}
            onSelect={setQuestionId}
            group={snapshotGroup}
            onChangeGroup={setSnapshotGroup}
            includeRestricted={true}
          />
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4 bg-slate-100">
          {turns.length === 0 && (
            <div className="space-y-3">
              <p className="text-xs font-medium text-zinc-600">Try asking:</p>
              <div className="flex flex-col gap-2">
                {suggestedPrompts.map((p) => (
                  <button
                    key={p}
                    onClick={() => sendQuestion(p)}
                    className="text-left px-3.5 py-2.5 rounded-xl bg-white border border-zinc-200 text-xs text-zinc-800 hover:border-indigo-500 hover:text-indigo-700 transition-colors shadow-sm"
                  >
                    “{p}”
                  </button>
                ))}
              </div>
            </div>
          )}

          {turns.map((turn) =>
            turn.role === 'user' ? (
              <div key={turn.id} className="flex justify-end">
                <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-indigo-600 px-4 py-2.5 text-xs text-white shadow-sm">
                  {turn.text}
                </div>
              </div>
            ) : (
              <div key={turn.id} className="rounded-2xl rounded-bl-sm bg-white border border-zinc-200 p-4 space-y-2.5 text-xs shadow-sm">
                {turn.reply && (
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Bus className="h-3.5 w-3.5 text-indigo-600" />
                      <span className="font-semibold text-zinc-900">
                        {turn.reply.bus_booked ? 'Reserved' : 'Not Booked'}
                      </span>
                      <StatusBadge
                        label={formatStateLabel(turn.reply.state)}
                        tone={turn.reply.bus_booked ? 'success' : 'warning'}
                      />
                    </div>
                    <span className="text-[11px] text-zinc-500">{turn.reply.at}</span>
                  </div>
                )}

                <p className="text-sm text-zinc-900 leading-relaxed">{turn.text}</p>

                {turn.reply?.key_points && turn.reply.key_points.length > 0 && (
                  <ul className="space-y-1 text-zinc-700 pt-1">
                    {turn.reply.key_points.slice(0, 6).map((pt, idx) => (
                      <li key={idx}>• {pt}</li>
                    ))}
                  </ul>
                )}

                {turn.reply?.next_step && (
                  <div className="p-2.5 rounded-lg bg-indigo-50 border border-indigo-200 text-indigo-800">
                    <strong>Next:</strong> {turn.reply.next_step}
                  </div>
                )}

                {turn.reply?.supplier_draft && (
                  <details className="pt-1">
                    <summary className="cursor-pointer text-[11px] text-indigo-700 hover:underline font-semibold">
                      View prepared capacity-only draft (for human review)
                    </summary>
                    <div className="mt-2 p-2.5 rounded-lg bg-zinc-50 border border-zinc-200 text-[11px] text-zinc-700 space-y-1">
                      <p>
                        <strong>To:</strong> {turn.reply.supplier_draft.to}
                      </p>
                      <p className="whitespace-pre-wrap text-zinc-900">{turn.reply.supplier_draft.body}</p>
                    </div>
                  </details>
                )}
              </div>
            )
          )}

          {loading && (
            <div className="flex items-center gap-2 text-xs text-zinc-600">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-600" />
              Summarizing...
            </div>
          )}

          {error && <p className="text-xs text-rose-700">{error}</p>}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendQuestion(input);
          }}
          className="p-4 border-t border-zinc-200 bg-white flex items-center gap-2"
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask Chief a question..."
            className="flex-1 px-3.5 py-2 rounded-xl bg-zinc-50 border border-zinc-300 text-xs text-zinc-900 placeholder:text-zinc-400 focus:outline-none focus:border-indigo-600"
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-indigo-600 text-white font-semibold text-xs hover:bg-indigo-700 disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            Ask
          </button>
        </form>
      </div>
    </div>
  );
};
