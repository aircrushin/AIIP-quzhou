import assert from 'node:assert/strict';
import test from 'node:test';
import { skillIds, skillInput } from '../src/lib/skills.ts';
import { applyReply, emptyChat } from '../src/lib/chat.ts';

test('slash commands narrow choices without consuming normal messages', () => {
  assert.deepEqual(skillInput('/')?.options, skillIds);
  assert.deepEqual(skillInput('／策划')?.options, ['strategy']);
  assert.deepEqual(skillInput('/quzhou-exp')?.options, ['experiment']);
  assert.deepEqual(skillInput('/quzhou-experiment 水亭门')?.command, { id: 'experiment', message: '水亭门' });
  assert.deepEqual(skillInput('/social 烤饼 @水亭门')?.command, { id: 'social', message: '烤饼 @水亭门' });
  assert.deepEqual(skillInput('/quzhou-strategy 水亭门')?.command, { id: 'strategy', message: '水亭门' });
  assert.equal(skillInput('测 A/B'), null);
});

test('text results preserve draft and record the skill actually used', () => {
  const draft = { title: '原稿', shots: [{ text: '手改', action: 'a', scene: 's' }] };
  const next = applyReply({ ...emptyChat, draft, input: '测试开场' }, 'local', { skill: 'experiment', reply: '方案', draft: null });
  assert.equal(next.draft, draft);
  assert.equal(next.turns[0].skill, 'experiment');
  assert.equal(next.turns[0].updatedDraft, false);
});
