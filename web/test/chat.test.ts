import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import {
  applyReply, applyTraceEvent, cleanDraft, compactTraceForStorage, draftIssue, emptyChat, hydrateRecordToChatState,
  isValidAgentModel, isValidRecordId, isValidSessionId, parseSseFrame, planPayload, restoreChat,
  type AgentTrace, type ChatState, type HarnessEvent, type HarnessHistoryRecord,
} from '../src/lib/chat.ts';

const shot = { text: '  看水亭门。  ', scene: 'shuitingmen_gate', action: 'action_idle', clip: '/unused', locked: true };
const draft = { title: '  夜游  ', shots: [shot] };

test('submit edited board fields only, not media URLs, API settings or the full transcript', () => {
  const turns = Array.from({length: 8}, (_, i) => ({ message: `${i}`, provider: 'claude' as const, reply: '旧回复' }));
  const state = { ...emptyChat, draft, turns, input: '  换个开头  ', token: 'not-part-of-chat' };
  assert.deepEqual(planPayload(state, 'claude'), {
    platform: 'douyin', message: '换个开头', provider: 'claude', history: turns.slice(-5).map(({ message, reply }) => ({ message, reply })),
    draft: { title: '夜游', shots: [{ text: '看水亭门。', scene: 'shuitingmen_gate', action: 'action_idle' }] },
  });
  assert.equal(shot.text, '  看水亭门。  ');
});

test('history stays with its planner and is limited after filtering', () => {
  const state: ChatState = { ...emptyChat, draft, input: '改第二镜', turns: [] };
  for (let n = 0; n < 6; n++) {
    for (const provider of ['local', 'claude', 'codex'] as const) {
      state.turns.push({ message: `${provider}-${n}`, reply: `${provider}答${n}`, provider });
    }
  }
  for (const provider of ['claude', 'codex'] as const) {
    assert.deepEqual(planPayload(state, provider).history, [1, 2, 3, 4, 5].map(n => ({
      message: `${provider}-${n}`, reply: `${provider}答${n}`,
    })));
  }
  assert.deepEqual(planPayload(state, 'local').history, []);
});

test('history and edited draft are optional independently; local edits always keep the draft', () => {
  const turn = { message: '夜游', reply: '好' };
  const state: ChatState = { ...emptyChat, draft, input: '改第二镜', turns: [{ ...turn, provider: 'codex' }] };
  for (const history of [true, false]) for (const attach of [true, false]) {
    const scope = { history, draft: attach };
    const request = planPayload(state, 'codex', scope);
    assert.deepEqual(request.history, history ? [turn] : []);
    assert.deepEqual(request.draft, attach ? cleanDraft(draft) : null);
    assert.equal(request.message, state.input);
    assert.deepEqual(planPayload(state, 'local', scope).draft, cleanDraft(draft));
  }
});

test('clarification keeps the reviewed draft and a successful reply replaces it', () => {
  let state: ChatState = { ...emptyChat, draft, input: '这一镜多长？' };
  state = applyReply(state, 'codex', { draft: null, reply: '约三秒。' });
  assert.equal(state.draft, draft);
  assert.equal(state.input, '');
  const next = { ...cleanDraft(draft), title: '小礼夜游' };
  for (let n = 0; n < 25; n++) state = applyReply({ ...state, input: `改名${n}` }, 'local', { draft: next, reply: '好' });
  assert.equal(state.turns.length, 20);
  assert.equal(state.turns[19].message, '改名24');
  assert.equal(state.draft?.title, '小礼夜游');
});

test('incomplete drafts cannot be rendered and missing tab storage does not break creation', () => {
  assert.equal(draftIssue(draft), '');
  assert.ok(draftIssue({ ...draft, title: '  ' }));
  assert.ok(draftIssue({ ...draft, shots: [] }));
  assert.ok(draftIssue({ ...draft, shots: Array(9).fill(shot) }));
  assert.ok(draftIssue({ ...draft, shots: [{ ...shot, text: '太'.repeat(61) }] }));
  assert.deepEqual(restoreChat(), emptyChat);
});

test('trace events merge streaming deltas and replace finalized blocks without leaking into planPayload', () => {
  let events: HarnessEvent[] = [];
  events = applyTraceEvent(events, { id: 'ev-1', ts: 0.1, provider: 'claude', kind: 'thinking', title: '思考过程', text: '先', delta: true, item_id: 'm1-b0', status: 'running' });
  events = applyTraceEvent(events, { id: 'ev-2', ts: 0.2, provider: 'claude', kind: 'thinking', title: '思考过程', text: '看水亭门', delta: true, item_id: 'm1-b0', status: 'running' });
  assert.equal(events.length, 1);
  assert.equal(events[0].text, '先看水亭门');
  events = applyTraceEvent(events, { id: 'ev-3', ts: 0.3, provider: 'claude', kind: 'thinking', title: '思考过程', text: '先看水亭门。', replace: true, item_id: 'm1-b0', status: 'done', raw: { type: 'thinking' } });
  assert.equal(events.length, 1);
  assert.equal(events[0].status, 'done');
  assert.equal(events[0].text, '先看水亭门。');

  const trace: AgentTrace = {
    provider: 'claude', sandbox: 'read-only', command: ['claude', '-p'], duration_ms: 300, events,
  };
  const compact = compactTraceForStorage(trace);
  assert.equal('raw' in compact.events[0], false);

  const state = applyReply({ ...emptyChat, input: '拍水亭门' }, 'claude', { reply: '好了', draft: null, trace });
  assert.equal(state.turns[0].trace?.provider, 'claude');
  assert.deepEqual(planPayload({ ...state, input: '再改一下' }, 'claude').history, [{ message: '拍水亭门', reply: '好了' }]);
});

test('parseSseFrame decodes named events and ignores comments', () => {
  assert.equal(parseSseFrame(': keepalive'), null);
  assert.deepEqual(parseSseFrame('event: trace\ndata: {"id":"ev-1","kind":"input"}'), {
    event: 'trace',
    data: { id: 'ev-1', kind: 'input' },
  });
});

test('agent model selection validates safely, passes to online planners only, and records on turn', () => {
  assert.equal(isValidAgentModel(''), true);
  assert.equal(isValidAgentModel('sonnet'), true);
  assert.equal(isValidAgentModel('claude-opus-5-5[1m]'), true);
  assert.equal(isValidAgentModel('gpt-6.2-sol'), true);
  assert.equal(isValidAgentModel('--flag'), false);
  assert.equal(isValidAgentModel('bad model'), false);

  const base: ChatState = { ...emptyChat, input: '拍水亭门' };
  assert.equal('model' in planPayload(base, 'local', undefined, 'sonnet'), false);
  assert.equal('model' in planPayload(base, 'claude', undefined, '   '), false);
  assert.equal(planPayload(base, 'claude', undefined, ' opus ').model, 'opus');
  assert.equal(planPayload(base, 'codex', undefined, 'gpt-6.2-sol').model, 'gpt-6.2-sol');

  const next = applyReply(base, 'codex', { reply: '好了', draft: null }, 'gpt-6.2-sol');
  assert.equal(next.turns[0].model, 'gpt-6.2-sol');
});

test('workspace mode and native session resume validate safely and persist per online provider', () => {
  assert.equal(isValidSessionId(''), true);
  assert.equal(isValidSessionId('sess-ws-1:abc_2'), true);
  assert.equal(isValidSessionId('--resume'), false);
  assert.equal(isValidSessionId('bad id'), false);

  const base: ChatState = { ...emptyChat, input: '检查素材配置' };
  assert.equal('mode' in planPayload(base, 'local', undefined, '', { mode: 'workspace-write', sessionId: 'sess-1' }), false);
  assert.equal('session_id' in planPayload(base, 'claude', undefined, '', { mode: 'sandbox', sessionId: 'sess-1' }), false);
  assert.deepEqual(planPayload(base, 'claude', undefined, 'sonnet', { mode: 'workspace-ro', sessionId: 'sess-1' }), {
    provider: 'claude',
    model: 'sonnet',
    mode: 'workspace-ro',
    session_id: 'sess-1',
    platform: 'douyin',
    message: '检查素材配置',
    history: [],
    draft: null,
  });

  const wsTrace: AgentTrace = {
    provider: 'codex',
    mode: 'workspace-ro',
    sandbox: 'workspace-read-only',
    workspace: 'AIIP-quzhou',
    command: ['codex', 'exec'],
    duration_ms: 420,
    session_id: 'th-ws-1',
    events: [],
  };
  const afterWs = applyReply(base, 'codex', { reply: '已检查', draft: null, trace: wsTrace }, 'gpt-5.4', 'workspace-ro');
  assert.equal(afterWs.turns[0].mode, 'workspace-ro');
  assert.equal(afterWs.turns[0].session_id, 'th-ws-1');
  assert.equal(afterWs.sessions?.codex, 'th-ws-1');
  assert.equal(afterWs.sessions?.claude, '');

  // Sandbox mode must not persist native session IDs.
  const sandboxTrace: AgentTrace = { ...wsTrace, mode: 'sandbox', sandbox: 'read-only', session_id: 'ephemeral-1' };
  const afterSandbox = applyReply(base, 'codex', { reply: '已排稿', draft: null, trace: sandboxTrace }, 'gpt-5.4', 'sandbox');
  assert.equal(afterSandbox.sessions, undefined);
});

test('harness history record_id validates safely and hydrates saved records back into ChatState', () => {
  assert.equal(isValidRecordId(''), true);
  assert.equal(isValidRecordId('20261214_231000_abcd1234'), true);
  assert.equal(isValidRecordId('../escape'), false);
  assert.equal(isValidRecordId('ab'), false);

  const base: ChatState = { ...emptyChat, input: '续写一镜' };
  assert.equal(planPayload(base, 'local', undefined, '', { recordId: '20261214_231000_abcd1234' }).record_id, '20261214_231000_abcd1234');
  assert.equal('record_id' in planPayload(base, 'local', undefined, '', { recordId: '../bad' }), false);

  const saved: HarnessHistoryRecord = {
    record_id: '20261214_231000_abcd1234',
    provider: 'claude',
    title: '夜游水亭门',
    platform: 'xiaohongshu',
    mode: 'workspace-ro',
    model: 'sonnet',
    cli_session_id: 'claude-sess-77',
    created_at: 1734190000,
    updated_at: 1734190010,
    file_path: 'harness_history/claude/20261214_231000_abcd1234.json',
    draft,
    turns: [
      {
        id: 't1',
        prompt: '夜游水亭门',
        reply: '已排三镜',
        provider: 'claude',
        model: 'sonnet',
        mode: 'workspace-ro',
        sessionId: 'claude-sess-77',
        skill: 'storyboard',
        updatedDraft: true,
      },
    ],
  };

  const hydrated = hydrateRecordToChatState(saved);
  assert.equal(hydrated.platform, 'xiaohongshu');
  assert.equal(hydrated.draft?.title, '夜游');
  assert.equal(hydrated.turns.length, 1);
  assert.equal(hydrated.turns[0].message, '夜游水亭门');
  assert.equal(hydrated.turns[0].session_id, 'claude-sess-77');
  assert.equal(hydrated.sessions?.claude, 'claude-sess-77');
  assert.equal(hydrated.sessions?.codex, '');
});
