/// <reference types="node" />
import assert from 'node:assert/strict';
import test from 'node:test';
import {
  DEMO_LIVE_SOURCE_ID,
  buildAnalyzePayload,
  buildSliceCopyText,
  clampSliceRange,
  formatClockMs,
  pickAutoLoadDemoSourceId,
  scoreTone,
  validateSliceSelection,
} from './live-slicer.ts';

test('formatClockMs formats milliseconds into mm:ss.d and guards invalid values', () => {
  assert.equal(formatClockMs(0), '00:00.0');
  assert.equal(formatClockMs(-500), '00:00.0');
  assert.equal(formatClockMs(Number.NaN), '00:00.0');
  assert.equal(formatClockMs(14_450), '00:14.4');
  assert.equal(formatClockMs(65_200), '01:05.2');
});

test('clampSliceRange enforces bounds and minimum duration without inversion', () => {
  assert.deepEqual(clampSliceRange(-300, 12_000, 56_000), [0, 12_000]);
  assert.deepEqual(clampSliceRange(10_000, 60_000, 56_000), [10_000, 56_000]);
  assert.deepEqual(clampSliceRange(10_000, 10_200, 56_000, 500), [10_000, 10_500]);
  assert.deepEqual(clampSliceRange(55_800, 56_000, 56_000, 500), [55_500, 56_000]);
  assert.deepEqual(clampSliceRange(0, 1000, 0), [0, 0]);
});

test('scoreTone maps scores to expected tier labels and badge variants', () => {
  assert.equal(scoreTone(94).label, '爆款高光');
  assert.equal(scoreTone(94).variant, 'success');
  assert.equal(scoreTone(82).label, '优质切片');
  assert.equal(scoreTone(82).variant, 'info');
  assert.equal(scoreTone(70).label, '推荐片段');
  assert.equal(scoreTone(70).variant, 'warning');
  assert.equal(scoreTone(60).label, '备选片段');
  assert.equal(scoreTone(60).variant, 'secondary');
});

test('validateSliceSelection rejects empty, oversized, out-of-bounds, short, or untitled slices', () => {
  assert.equal(validateSliceSelection([], 30_000).valid, false);
  assert.equal(
    validateSliceSelection(
      [{ slice_id: 's1', start_ms: 0, end_ms: 300, hook_title: '太短' }],
      30_000,
    ).valid,
    false,
  );
  assert.equal(
    validateSliceSelection(
      [{ slice_id: 's1', start_ms: 0, end_ms: 35_000, hook_title: '超长' }],
      30_000,
    ).valid,
    false,
  );
  assert.equal(
    validateSliceSelection(
      [{ slice_id: 's1', start_ms: 0, end_ms: 5_000, hook_title: '   ' }],
      30_000,
    ).valid,
    false,
  );
  assert.equal(
    validateSliceSelection(
      Array.from({ length: 13 }, (_, i) => ({
        slice_id: `s${i}`,
        start_ms: 0,
        end_ms: 2_000,
        hook_title: '合规标题',
      })),
      30_000,
    ).valid,
    false,
  );
  assert.deepEqual(
    validateSliceSelection(
      [{ slice_id: 'slice_01', start_ms: 200, end_ms: 14_000, hook_title: '水亭门夜游神仙机位' }],
      56_000,
    ),
    { valid: true, error: null },
  );
});

test('buildSliceCopyText appends missing hashtags and AI disclosure without duplication', () => {
  const fresh = buildSliceCopyText({
    hook_title: '水亭门夜游神仙机位',
    copy_caption: '水亭门城楼西侧蓝调机位太出片啦！',
    hashtags: ['水亭门夜游', '#衢有礼'],
  });
  assert.match(fresh, /#水亭门夜游/);
  assert.match(fresh, /#衢有礼/);
  assert.match(fresh, /AI数字人辅助生成/);

  const existing = buildSliceCopyText({
    hook_title: '衢州鸭头必吃',
    copy_caption: '微辣配双柚汁绝了！\n#衢州鸭头（AI数字人辅助生成）',
    hashtags: ['#衢州鸭头'],
  });
  assert.equal(existing.split('AI数字人辅助生成').length - 1, 1);
  assert.equal(existing.split('#衢州鸭头').length - 1, 1);
});

test('buildAnalyzePayload asks for model rerank even when the key is only saved on this Mac', () => {
  const ai = { copy_provider: 'openrouter', copy_api: 'https://openrouter.ai/api/v1', copy_model: 'z-ai/glm-5.3-flash', copy_key: 'sk-or-v1-x' };
  assert.deepEqual(buildAnalyzePayload('demo:quyouli_live_replay', 4, 'rules', ai), {
    source_id: 'demo:quyouli_live_replay', target_count: 4,
  });
  assert.deepEqual(buildAnalyzePayload('demo:quyouli_live_replay', 3, 'model', ai), {
    source_id: 'demo:quyouli_live_replay', target_count: 3, ai_rerank: 'model', ai,
  });
  // 密钥只保存在本机时，请求仍要声明 AI 复评，但不把密钥放进请求体
  assert.deepEqual(buildAnalyzePayload('upload:x', 4, 'model', undefined), {
    source_id: 'upload:x', target_count: 4, ai_rerank: 'model',
  });
  assert.deepEqual(buildAnalyzePayload('upload:x', 4, 'model', { ...ai, copy_key: '  ' }), {
    source_id: 'upload:x', target_count: 4, ai_rerank: 'model',
  });
});

test('pickAutoLoadDemoSourceId returns demo source only when available', () => {
  assert.equal(
    pickAutoLoadDemoSourceId([
      { source_id: 'upload:01', available: true },
      { source_id: DEMO_LIVE_SOURCE_ID, available: true },
    ]),
    DEMO_LIVE_SOURCE_ID,
  );
  assert.equal(
    pickAutoLoadDemoSourceId([{ source_id: DEMO_LIVE_SOURCE_ID, available: false }]),
    null,
  );
  assert.equal(
    pickAutoLoadDemoSourceId([{ source_id: 'upload:01', available: true }]),
    null,
  );
});
