import assert from 'node:assert/strict';
import test from 'node:test';
import { formatActionLabel, formatInr, formatIst12h, formatStateLabel } from '../src/utils/format';
import { api } from '../src/services/api';

test('formatIst12h converts 24-hour ISO timestamps to unambiguous 12-hour IST strings', () => {
  assert.equal(formatIst12h('2026-12-14T16:12+05:30'), '14 Dec 2026, 4:12 PM IST');
  assert.equal(formatIst12h('2026-12-14T00:05+05:30'), '14 Dec 2026, 12:05 AM IST');
  assert.equal(formatIst12h('2026-12-14T12:00+05:30'), '14 Dec 2026, 12:00 PM IST');
  assert.equal(formatIst12h('2026-12-14T15:15:00+05:30'), '14 Dec 2026, 3:15 PM IST');
  assert.equal(formatIst12h('14 Dec 2026, 4:12 PM IST'), '14 Dec 2026, 4:12 PM IST');
  assert.equal(formatIst12h(null), '—');
});

test('currency and status label formatters match enterprise Indian Rupee formatting', () => {
  assert.equal(formatInr(5808000), 'INR 58,08,000');
  assert.equal(formatInr(null), '—');
  assert.equal(formatActionLabel('request_hold'), 'Request Hold');
  assert.equal(formatStateLabel('overdue'), 'Overdue');
});

test('api GET client retries transient 503 responses and succeeds on recovery', async () => {
  const originalFetch = globalThis.fetch;
  let calls = 0;
  globalThis.fetch = (async () => {
    calls += 1;
    if (calls === 1) {
      return new Response(JSON.stringify({ detail: 'Restarting' }), { status: 503 });
    }
    return new Response(JSON.stringify({ datasets: [] }), { status: 200 });
  }) as typeof fetch;

  try {
    const res = await api.getDatasets();
    assert.deepEqual(res, { datasets: [] });
    assert.equal(calls, 2);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('api GET client does not retry non-transient 404 responses', async () => {
  const originalFetch = globalThis.fetch;
  let calls = 0;
  globalThis.fetch = (async () => {
    calls += 1;
    return new Response(JSON.stringify({ detail: 'Question not found' }), { status: 404 });
  }) as typeof fetch;

  try {
    await assert.rejects(() => api.getQuestionDetail('1000', 'missing'), /Question not found/);
    assert.equal(calls, 1);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('api simulateChange sends validated scenario payload', async () => {
  const originalFetch = globalThis.fetch;
  let capturedBody = '';
  globalThis.fetch = (async (_url: string | URL | Request, init?: RequestInit) => {
    capturedBody = String(init?.body || '');
    return new Response(
      JSON.stringify({
        dataset_id: '1000',
        question_id: 'x29e267e6f08b',
        scenario: 'duplicate_replay',
        snapshot_at: '14 Dec 2026, 4:12 PM IST',
        injected_summary: 'Replayed twice',
        recompute_ms: 0.9,
        idempotent_replay_verified: true,
        before: {
          owner_name: 'Arjun Mehta (buyer)',
          reservation_state: 'overdue',
          booked: false,
          receipt_id: null,
          paused: false,
          cleared: false,
          action: 'request_hold',
          reminder: 'keep',
          ring_display: '14 Dec 2026, 3:15 PM IST',
          ledger: 'x123',
        },
        after: {
          owner_name: 'Arjun Mehta (buyer)',
          reservation_state: 'overdue',
          booked: false,
          receipt_id: null,
          paused: false,
          cleared: false,
          action: 'request_hold',
          reminder: 'keep',
          ring_display: '14 Dec 2026, 3:15 PM IST',
          ledger: 'x123',
        },
        changes: [],
      }),
      { status: 200 }
    );
  }) as typeof fetch;

  try {
    const sim = await api.simulateChange('1000', 'x29e267e6f08b', 'duplicate_replay');
    assert.equal(sim.idempotent_replay_verified, true);
    assert.match(capturedBody, /duplicate_replay/);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
