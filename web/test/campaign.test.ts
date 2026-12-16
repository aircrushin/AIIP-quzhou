import assert from 'node:assert/strict';
import test from 'node:test';
import { keys, localChange, patch, scopeFor, type Draft } from '../src/lib/campaign.ts';

const draft: Draft = { custom_brief: '古城夜景', scripts: Object.fromEntries(keys.map(key => [key, {
  title: key, caption_body: '原稿', spoken_script: '见面有礼。一起去吃烤饼。', cover_headline: '夜游', cover_subheadline: '古城',
}])) as Draft['scripts'] };

test('named edit preserves prior manual changes, previous snapshot and all other channels', () => {
  const edited = patch(draft, ['douyin'], copy => ({ ...copy, title: '手改标题' }));
  const text = '小红书标题改成：抖音里的水亭门';
  const next = localChange(edited, scopeFor(text, 'douyin'), text)!;
  assert.equal(next.scripts.xiaohongshu.title, '抖音里的水亭门');
  assert.equal(next.scripts.douyin.title, '手改标题');
  assert.equal(edited.scripts.xiaohongshu.title, 'xiaohongshu');
  for (const key of keys) if (key !== 'xiaohongshu') assert.equal(next.scripts[key], edited.scripts[key]);
});

test('unscoped requests stay on active channel and explicit global changes affect six', () => {
  assert.deepEqual(scopeFor('再活泼些', 'weibo'), ['weibo']);
  assert.deepEqual(scopeFor('视频号和B站更亲切', 'douyin'), ['shipinhao', 'bilibili']);
  const text = '六端封面标题改成：分你半块';
  const next = localChange(draft, scopeFor(text, 'weibo'), text)!;
  for (const key of keys) assert.equal(next.scripts[key].cover_headline, '分你半块');
  assert.equal(localChange(draft, ['weibo'], '更年轻些'), null);
});
