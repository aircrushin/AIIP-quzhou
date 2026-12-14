import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { draftIssue } from '../src/lib/chat.ts';
import {
  FALLBACK_FINALS_SHOWCASE,
  FALLBACK_RICH_PERSONA,
  actShots,
  buildClipSeedFromAct,
  buildClipSeedFromShot,
  buildQuyouliIntroSeed,
  filterShots,
  formatSec,
  formatTimeRange,
  resolveFinalsShowcase,
  resolveRichPersona,
  shotWidthPercent,
} from '../src/lib/finals.ts';

test('fallback finals showcase captures complete 60s 17-shot 3-act structure', () => {
  const showcase = resolveFinalsShowcase(null);
  assert.equal(showcase.title, '《这一手，你先》');
  assert.equal(showcase.acts.length, 3);
  assert.equal(showcase.shots.length, 17);
  assert.equal(actShots(showcase, 1).length, 4);
  assert.equal(actShots(showcase, 2).length, 5);
  assert.equal(actShots(showcase, 3).length, 8);
  assert.equal(filterShots(showcase.shots, 'on_camera').length, 7);
  assert.ok(filterShots(showcase.shots, 'key_moments').length >= 6);
});

test('time formatting and timeline width percentages sum cleanly to ~100%', () => {
  assert.equal(formatSec(4), '04.00s');
  assert.equal(formatTimeRange(18, 35.6), '18.00–35.60s');
  const totalPct = FALLBACK_FINALS_SHOWCASE.shots.reduce(
    (sum, shot) => sum + shotWidthPercent(shot, 60),
    0,
  );
  assert.ok(totalPct >= 99.5 && totalPct <= 100.5, `Expected ~100%, got ${totalPct}`);
});

test('every act and highlight clip seed passes ChatStudio draftIssue validation', () => {
  const scenes = ['shuitingmen_gate', 'shuitingmen_lanterns', 'lanke_mountain', 'quzhou_kaobing'];
  const actions = ['action_zuoyi', 'action_explain', 'action_recommend', 'action_idle'];

  for (const actNo of [0, 1, 2, 3]) {
    const seed = buildClipSeedFromAct(FALLBACK_FINALS_SHOWCASE, actNo, scenes, actions);
    assert.ok(seed.draft, `act ${actNo} should build a draft`);
    assert.equal(draftIssue(seed.draft), '', `act ${actNo} draft should have zero issues`);
    assert.ok(seed.turns.length === 1);
    for (const shot of seed.draft.shots) {
      assert.ok(scenes.includes(shot.scene));
      assert.ok(actions.includes(shot.action));
    }
  }
});

test('single-shot seed works for both spoken and silent shots with fallback scene validation', () => {
  const spokenShot = FALLBACK_FINALS_SHOWCASE.shots[1]; // Shot 02
  const silentShot = FALLBACK_FINALS_SHOWCASE.shots[15]; // Shot 16 (56.00s stone drop)

  const s1 = buildClipSeedFromShot(spokenShot, FALLBACK_FINALS_SHOWCASE, ['confucius_temple'], ['action_zuoyi']);
  assert.ok(s1.draft);
  assert.equal(draftIssue(s1.draft), '');
  assert.equal(s1.draft.shots[0].scene, 'confucius_temple');
  assert.equal(s1.draft.shots[0].action, 'action_zuoyi');

  const s2 = buildClipSeedFromShot(silentShot, FALLBACK_FINALS_SHOWCASE);
  assert.ok(s2.draft);
  assert.equal(draftIssue(s2.draft), '');
  assert.ok(s2.draft.shots[0].text.includes('落子'));
});

test('QuYouli intro seed and persona resolution produce valid profile and draft', () => {
  const resolved = resolveRichPersona(null, {
    name: '衢有礼',
    brand_slogan: '南孔圣地·衢州有礼',
    role: '衢州文旅 AI 数字人首席礼遇官',
    portrait_url: '/files/assets/avatar/quyouli_real.png',
  });
  assert.equal(resolved.appearance.palette.length, 4);
  assert.equal(resolved.appearance.palette[0].hex, '#1C3D3A');

  const introSeed = buildQuyouliIntroSeed(FALLBACK_RICH_PERSONA);
  assert.ok(introSeed.draft);
  assert.equal(draftIssue(introSeed.draft), '');
  assert.equal(introSeed.draft.shots.length, 4);
});
