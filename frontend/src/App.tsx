import React, { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import { Sidebar } from './components/Sidebar';
import { Topbar } from './components/Topbar';
import { ToastContainer } from './components/ToastContainer';
import { QuestionDetailModal } from './components/QuestionDetailModal';
import { ChiefAssistant } from './components/ChiefAssistant';
import { OverviewPage } from './pages/OverviewPage';
import { api } from './services/api';

const AgreementsApprovalsPage = lazy(() =>
  import('./pages/AgreementsApprovalsPage').then((m) => ({ default: m.AgreementsApprovalsPage }))
);
const PriceComparisonPage = lazy(() =>
  import('./pages/PriceComparisonPage').then((m) => ({ default: m.PriceComparisonPage }))
);
const WorkspacePage = lazy(() =>
  import('./pages/WorkspacePage').then((m) => ({ default: m.WorkspacePage }))
);
const TimelinePage = lazy(() =>
  import('./pages/TimelinePage').then((m) => ({ default: m.TimelinePage }))
);
import type {
  DatasetId,
  DatasetInfo,
  PageId,
  QuestionDetail,
  QuestionSummary,
  RunSummary,
  TaskItem,
  ToastMessage,
} from './types/api';

const PAGE_TITLES: Record<PageId, string> = {
  overview: 'Summary',
  'agreements-approvals': 'Agreements & Approvals',
  'price-comparison': 'Price Comparison',
  timeline: 'Timeline',
  workspace: 'Questions & Checker',
};

export function App() {
  const [activePage, setActivePage] = useState<PageId>('overview');
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [selectedDataset, setSelectedDataset] = useState<DatasetId>('');

  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [questions, setQuestions] = useState<QuestionSummary[]>([]);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [activeRun, setActiveRun] = useState<RunSummary | null>(null);
  const [inspectedQuestion, setInspectedQuestion] = useState<QuestionDetail | null>(null);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [assistantPrompt, setAssistantPrompt] = useState<string | null>(null);
  const [assistantQuestionId, setAssistantQuestionId] = useState<string | null>(null);
  const [priceQuestionId, setPriceQuestionId] = useState<string | null>(null);
  const [backendReconnecting, setBackendReconnecting] = useState(false);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const notify = useCallback((type: ToastMessage['type'], title: string, message: string) => {
    const id = Math.random().toString(36).slice(2, 9);
    setToasts((prev) => [...prev, { id, type, title, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  const refreshCore = useCallback(async () => {
    try {
      const [ds, runList] = await Promise.all([api.getDatasets(), api.getRuns()]);
      setDatasets(ds.datasets);
      setRuns(runList.runs);
      setSelectedDataset((prev) => prev || ds.datasets[0]?.id || '');
      setBackendReconnecting(false);
    } catch {
      setBackendReconnecting(true);
    }
  }, []);

  const refreshDatasetContent = useCallback(
    async (datasetId: DatasetId) => {
      if (!datasetId) return;
      try {
        const [qRes, tRes] = await Promise.all([
          api.getQuestions(datasetId, '', 'all', 1500),
          api.getTasks(datasetId),
        ]);
        setQuestions(qRes.items);
        setTasks(tRes.tasks);
      } catch (err) {
        notify('error', 'Failed to load dataset', err instanceof Error ? err.message : 'Unable to load');
      }
    },
    [notify]
  );

  useEffect(() => {
    refreshCore();
  }, [refreshCore]);

  useEffect(() => {
    refreshDatasetContent(selectedDataset);
  }, [selectedDataset, refreshDatasetContent]);

  useEffect(() => {
    if (!activeRun || activeRun.status !== 'running') return;
    const timer = setInterval(async () => {
      try {
        const updated = await api.getRunStatus(activeRun.run_id);
        setActiveRun(updated);
        if (updated.status !== 'running') {
          clearInterval(timer);
          refreshCore();
          if (updated.checker?.passed) {
            notify('success', 'Official Checker PASS', `Score: ${updated.checker.score}/20`);
          } else if (updated.status === 'completed') {
            notify('info', 'Run completed', `${updated.processed_questions} questions processed.`);
          } else if (updated.status === 'failed') {
            notify('error', 'Run failed', updated.error || 'Unknown error');
          }
        }
      } catch {
        clearInterval(timer);
      }
    }, 600);
    return () => clearInterval(timer);
  }, [activeRun, notify, refreshCore]);

  const handleStartRun = async () => {
    if (!selectedDataset) return;
    try {
      const started = await api.startRun(selectedDataset, true);
      setActiveRun(started);
      notify('info', 'Evaluation started', started.run_name || 'Processing dataset...');
    } catch (err) {
      notify('error', 'Could not start run', err instanceof Error ? err.message : 'Error');
    }
  };

  const handleCancelRun = async (runId: string) => {
    try {
      const cancelled = await api.cancelRun(runId);
      setActiveRun(cancelled);
      notify('info', 'Run cancelled', cancelled.run_name || 'Evaluation cancelled');
    } catch (err) {
      notify('error', 'Cancel failed', err instanceof Error ? err.message : 'Error');
    }
  };

  const activeDataset = datasets.find((d) => d.id === selectedDataset);
  const latestRunForDataset =
    (activeRun && activeRun.dataset_id === selectedDataset ? activeRun : null) ||
    runs.find((r) => r.dataset_id === selectedDataset) ||
    null;

  return (
    <div className="min-h-screen flex flex-col text-zinc-900">
      <Sidebar
        activePage={activePage}
        onNavigate={setActivePage}
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((c) => !c)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
        activeDataset={activeDataset}
      />

      <Topbar
        activePage={activePage}
        onNavigate={setActivePage}
        pageTitle={PAGE_TITLES[activePage]}
        datasets={datasets}
        selectedDataset={selectedDataset}
        onSelectDataset={setSelectedDataset}
        onOpenMobileNav={() => setMobileOpen(true)}
        onOpenAssistant={() => {
          setAssistantPrompt(null);
          setAssistantOpen(true);
        }}
        onRefresh={() => {
          refreshCore();
          refreshDatasetContent(selectedDataset);
        }}
      />

      <main className="flex-1 w-full max-w-7xl mx-auto px-4 lg:px-8 py-6">
        {backendReconnecting && (
          <div className="mb-4 rounded-xl bg-amber-50 border border-amber-300 px-4 py-2.5 flex items-center justify-between text-xs text-amber-900">
            <span>Backend connection temporarily interrupted (retrying automatically or click Refresh).</span>
            <button
              onClick={() => {
                refreshCore();
                refreshDatasetContent(selectedDataset);
              }}
              className="px-2.5 py-1 rounded bg-white border border-amber-300 hover:bg-amber-100 text-amber-900 font-semibold"
            >
              Reconnect Now
            </button>
          </div>
        )}
        <Suspense fallback={<div className="py-12 text-center text-xs text-zinc-500">Loading view...</div>}>
          {activePage === 'overview' && (
            <OverviewPage
              selectedDataset={selectedDataset}
              datasets={datasets}
              questions={questions}
              latestRun={latestRunForDataset}
              onStartRun={handleStartRun}
              onNavigateAgreementsApprovals={() => setActivePage('agreements-approvals')}
              onNavigatePriceComparison={(qid) => {
                setPriceQuestionId(qid || null);
                setActivePage('price-comparison');
              }}
              onAskChief={(prompt, qid) => {
                setAssistantQuestionId(qid || null);
                setAssistantPrompt(prompt || null);
                setAssistantOpen(true);
              }}
            />
          )}
          {activePage === 'agreements-approvals' && (
            <AgreementsApprovalsPage
              selectedDataset={selectedDataset}
              activeDataset={activeDataset}
              questions={questions}
            />
          )}
          {activePage === 'price-comparison' && (
            <PriceComparisonPage
              selectedDataset={selectedDataset}
              activeDataset={activeDataset}
              questions={questions}
              initialQuestionId={priceQuestionId}
            />
          )}
          {activePage === 'timeline' && (
            <TimelinePage selectedDataset={selectedDataset} activeDataset={activeDataset} tasks={tasks} />
          )}
          {activePage === 'workspace' && (
            <WorkspacePage
              selectedDataset={selectedDataset}
              onSelectDataset={setSelectedDataset}
              datasets={datasets}
              questions={questions}
              activeRun={latestRunForDataset}
              onStartRun={handleStartRun}
              onCancelRun={handleCancelRun}
              onInspectQuestion={setInspectedQuestion}
              onNotify={notify}
            />
          )}
        </Suspense>
      </main>

      <QuestionDetailModal detail={inspectedQuestion} onClose={() => setInspectedQuestion(null)} />

      <ChiefAssistant
        open={assistantOpen}
        onClose={() => {
          setAssistantOpen(false);
          setAssistantPrompt(null);
        }}
        selectedDataset={selectedDataset}
        activeDataset={activeDataset}
        questions={questions}
        initialQuestionId={assistantQuestionId}
        initialPrompt={assistantPrompt}
      />

      <ToastContainer
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </div>
  );
}

export default App;
