import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import type { HarnessEvent } from '../src/lib/chat.ts';
import { createReplyStream } from '../src/lib/reply-stream.ts';

function capture() {
  const updates: string[] = [];
  const receive = createReplyStream(text => updates.push(text));
  const send = (event: Partial<HarnessEvent>) => receive({
    kind: 'text', id: '1', item_id: 'block', title: '', ts: 0, provider: 'claude', ...event,
  });
  return { send, updates };
}

test('Claude StructuredOutput shows only reply as its JSON arrives', () => {
  const { send, updates } = capture();
  const tool = { kind: 'tool_use', delta: true } as const;
  send({ ...tool, data: { name: 'StructuredOutput' } });
  send({ ...tool, text: '{"reply":"[昵' });
  assert.deepEqual(updates, []);
  send({ ...tool, text: '称]说：\\"你\\u59' });
  assert.deepEqual(updates, ['小礼说："你']);
  send({ ...tool, text: '7d\\"\\n欢迎。","shots":[' });
  send({ ...tool, text: '{"text":"台词"}]}' });
  send({ kind: 'tool_use', replace: true, data: { name: 'StructuredOutput', input: { reply: '[昵称]说："你好"\n欢迎。' } } });
  assert.deepEqual(updates, ['小礼说："你', '小礼说："你好"\n欢迎。']);
});

test('plain deltas append, snapshots replace, unrelated events never show up', () => {
  const { send, updates } = capture();
  send({ kind: 'thinking', text: 'hidden' });
  send({ kind: 'tool_use', data: { name: 'Other' } });
  send({ kind: 'tool_use', delta: true, text: '{"reply":"hidden"}' });
  send({ kind: 'stderr', text: 'hidden' });
  send({ delta: true, text: '夜游' });
  send({ delta: true, text: '水亭门' });
  send({ replace: true, text: '夜游水亭门' });
  assert.deepEqual(updates, ['夜游', '夜游水亭门']);
});

test('Codex snapshots may contain partial or fenced JSON and must not expose shots', () => {
  const { send, updates } = capture();
  const item = { provider: 'codex', replace: true } as const;
  send({ ...item, text: '```json\n{"title":"片名", "rep' });
  send({ ...item, text: '```json\n{"title":"片名", "reply":"夜游' });
  send({ ...item, text: '```json\n{"title":"片名", "reply":"夜游衢州", "shots":[]}\n```' });
  assert.deepEqual(updates, ['夜游', '夜游衢州']);
});
