import type {
  AssistantReply,
  DatasetId,
  DatasetInfo,
  QuestionDetail,
  QuestionSummary,
  RunSummary,
  SimulationResponse,
  SimulationScenario,
  TaskItem,
  TimelineResponse,
} from '../types/api';

const API_BASE = import.meta.env?.VITE_API_BASE_URL || '';
const TRANSIENT_STATUSES = new Set([502, 503, 504]);

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function request<T>(path: string, init?: RequestInit, retries = 2): Promise<T> {
  const method = (init?.method || 'GET').toUpperCase();
  const maxAttempts = method === 'GET' ? retries + 1 : 1;
  let lastError: Error | null = null;

  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    try {
      const res = await fetch(`${API_BASE}${path}`, {
        headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
        ...init,
      });
      if (!res.ok) {
        if (attempt + 1 < maxAttempts && TRANSIENT_STATUSES.has(res.status)) {
          await wait(350 * (attempt + 1));
          continue;
        }
        let detail = `HTTP ${res.status}`;
        try {
          const body = await res.json();
          detail = body.detail || detail;
        } catch {
          // ignore non-json error
        }
        throw new Error(detail);
      }
      return (await res.json()) as Promise<T>;
    } catch (err) {
      lastError = err instanceof Error ? err : new Error('Network error');
      if (attempt + 1 < maxAttempts && err instanceof TypeError) {
        await wait(350 * (attempt + 1));
        continue;
      }
      throw lastError;
    }
  }
  throw lastError || new Error('Request failed');
}

export const api = {
  getDatasets: () => request<{ datasets: DatasetInfo[] }>('/api/datasets'),
  getTasks: (datasetId: DatasetId) => request<{ tasks: TaskItem[] }>(`/api/datasets/${datasetId}/tasks`),
  getQuestions: (
    datasetId: DatasetId,
    search = '',
    category = 'all',
    limit = 250,
    access = 'all',
    offset = 0
  ) => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (search.trim()) params.set('search', search.trim());
    if (category !== 'all') params.set('category', category);
    if (access !== 'all') params.set('access', access);
    return request<{ total: number; items: QuestionSummary[] }>(
      `/api/datasets/${datasetId}/questions?${params.toString()}`
    );
  },
  getQuestionDetail: (datasetId: DatasetId, questionId: string) =>
    request<QuestionDetail>(`/api/datasets/${datasetId}/questions/${questionId}`),

  startRun: (datasetId: DatasetId, runChecker = true) =>
    request<RunSummary>('/api/challenge/run', {
      method: 'POST',
      body: JSON.stringify({ dataset_id: datasetId, run_checker: runChecker }),
    }),
  cancelRun: (runId: string) =>
    request<RunSummary>(`/api/challenge/cancel/${runId}`, { method: 'POST' }),
  getRunStatus: (runId: string) => request<RunSummary>(`/api/challenge/status/${runId}`),
  getRuns: () => request<{ runs: RunSummary[] }>('/api/challenge/runs'),
  getDownloadUrl: (runId: string) => `${API_BASE}/api/challenge/results/${runId}/download`,

  getTimeline: (datasetId: DatasetId, taskId = '', snapshotAt = '') => {
    const params = new URLSearchParams({ dataset_id: datasetId });
    if (taskId) params.set('task_id', taskId);
    if (snapshotAt) params.set('snapshot_at', snapshotAt);
    return request<TimelineResponse>(`/api/timeline?${params.toString()}`);
  },
  simulateChange: (datasetId: DatasetId, questionId: string, scenario: SimulationScenario) =>
    request<SimulationResponse>('/api/challenge/simulate', {
      method: 'POST',
      body: JSON.stringify({ dataset_id: datasetId, question_id: questionId, scenario }),
    }),
  askAssistant: (datasetId: DatasetId, prompt: string, questionId?: string | null) =>
    request<AssistantReply>('/api/assistant/ask', {
      method: 'POST',
      body: JSON.stringify({
        dataset_id: datasetId,
        question_id: questionId || null,
        prompt,
      }),
    }),
};
