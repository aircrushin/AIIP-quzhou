import assert from 'node:assert/strict';
import test from 'node:test';
import { keys, type Draft } from '../src/lib/campaign.ts';
import { draftReply } from '../src/lib/xiaoli-reply.ts';

const original: Draft = {
  topic_id: 'ancient_city_night',
  scripts: Object.fromEntries(keys.map(key => [key, {
    title: '原题', caption_body: '原正文', spoken_script: '原口播', cover_headline: '封面', cover_subheadline: '副标题',
  }])) as Draft['scripts'],
};

test('小礼以已选实景引出内置选题', () => {
  assert.match(draftReply(original), /先看城楼，再找巷灯/);
  assert.doesNotMatch(draftReply({ ...original, topic_id: null, custom_brief: '自定义' }), /城楼|巷灯/);
});

test('改稿回复只提实际改动的字段与平台', () => {
  const next = structuredClone(original);
  next.scripts.xiaohongshu.title = '分你半块烤饼';
  assert.equal(draftReply(next, original), '小红书的标题改好了。其余平台没动。');
  assert.equal(draftReply(original, original, true), '这次没有改动，原稿还在。');
});

test('仅实际缩短口播时提醒人工复读', () => {
  const next = structuredClone(original);
  next.scripts.douyin.spoken_script = '口播';
  assert.match(draftReply(next, original, true), /抖音的口播稿改好了。.*听听结尾顺不顺/);
});
