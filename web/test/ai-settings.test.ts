import assert from 'node:assert/strict';
import test from 'node:test';
import { initialSettings, jobSettings, selectProvider } from '../src/lib/ai-settings.ts';

test('provider changes clear text credentials and only submit the chosen destination', () => {
  const s = { ...initialSettings, copy_key: 'previous', copy_model: 'previous-id', minimax_key: 'voice', skip: true };
  const next = selectProvider(s, 'new-provider', 'https://example.org/v1');
  assert.equal(next.copy_key, '');
  assert.equal(next.copy_model, '');
  assert.equal(next.minimax_key, 'voice');
  assert.deepEqual(jobSettings({ ...next, copy_key: ' key ', copy_model: ' model ' }, 'minimax'), {
    copy_provider: 'new-provider', copy_api: 'https://example.org/v1', copy_model: 'model', copy_key: 'key',
  });
});

test('only send the selected services and keep the studio token out of AI settings', () => {
  const s = { ...initialSettings, copy_key: 'text', minimax_key: 'mm', kling_secret: 'sk', ark_key: 'ark', token: 'private' };
  const payload = jobSettings(s, 'seedance');
  assert.equal(payload.copy_provider, 'openrouter');
  assert.equal('ark_key' in payload && payload.ark_key, 'ark');
  assert.ok(!('kling_secret' in payload) && !('token' in payload));
  assert.deepEqual(jobSettings({ ...s, skip: true, copy_provider: 'template' }, 'kling'), { copy_provider: 'template' });
});


test('Mac preview does not submit cloud credentials or model settings', () => {
  const s = { ...initialSettings, macLocal: true, copy_key: 'x', minimax_key: 'm', kling_secret: 'k', ark_key: 'a' };
  for (const engine of ['minimax', 'kling', 'seedance']) {
    assert.deepEqual(jobSettings(s, engine), { copy_provider: 'template', speech_provider: 'macos_say' });
  }
});
