import assert from 'node:assert/strict';
import { test } from 'node:test';
import { keys, type Copy, type Draft } from '../src/lib/campaign.ts';
import { changedFields, editSpan } from '../src/lib/campaign-review.ts';

const copy: Copy = {
  title: '入夜后去水亭门', caption_body: '看看街巷的灯。', spoken_script: '跟小礼走走。',
  cover_headline: '水亭门夜游', cover_subheadline: '衢州古城',
};
const before: Draft = { topic_id: 'ancient_city_night', scripts: Object.fromEntries(keys.map(key => [key, copy])) as Draft['scripts'] };

test('only reports replaced fields on the affected platform', () => {
  const after = { ...before, scripts: { ...before.scripts, douyin: { ...copy, title: '水亭门灯亮啦' } } };
  assert.deepEqual(changedFields(before, after), { douyin: ['title'] });
  assert.deepEqual(changedFields(before, before), {});
  assert.deepEqual(changedFields(undefined, before), {});
});

test('marks only the replacement and preserves context for CJK and emoji', () => {
  assert.deepEqual(editSpan('水亭门🏮亮了', '水亭门🌙亮了'), {
    prefix: '水亭门', removed: '🏮', added: '🌙', suffix: '亮了',
  });
  assert.deepEqual(editSpan('去水亭门', '去水亭门夜游'), {
    prefix: '去水亭门', removed: '', added: '夜游', suffix: '',
  });
  assert.deepEqual(editSpan('去水亭门夜游', '去夜游'), {
    prefix: '去', removed: '水亭门', added: '', suffix: '夜游',
  });
});
