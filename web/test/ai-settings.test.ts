import assert from 'node:assert/strict';
import test from 'node:test';
import { initialSettings, jobSettings } from '../src/lib/ai-settings.ts';

test('only send the selected services and keep the studio token out of AI settings', () => {
  const s = { ...initialSettings, openrouter_key: 'text', minimax_key: 'mm', kling_secret: 'sk', ark_key: 'ark', token: 'private' };
  const payload = jobSettings(s, 'seedance');
  assert.equal(payload.copy_provider, 'openrouter');
  assert.equal('ark_key' in payload && payload.ark_key, 'ark');
  assert.ok(!('kling_secret' in payload) && !('token' in payload));
  assert.deepEqual(jobSettings({ ...s, skip: true, copy_provider: 'template' }, 'kling'), { copy_provider: 'template' });
});


test('Mac preview does not submit cloud credentials or model settings', () => {
  const s = { ...initialSettings, macLocal: true, openrouter_key: 'x', minimax_key: 'm', kling_secret: 'k', ark_key: 'a' };
  for (const engine of ['minimax', 'kling', 'seedance']) {
    assert.deepEqual(jobSettings(s, engine), { copy_provider: 'template', speech_provider: 'macos_say' });
  }
});
