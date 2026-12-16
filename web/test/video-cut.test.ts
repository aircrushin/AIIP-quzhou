import assert from 'node:assert/strict';
import test from 'node:test';
import { splitAt, trim, validCuts } from '../src/lib/video-cut.ts';

test('split preserves duration and respects gaps and minimum length', () => {
  assert.deepEqual(splitAt([[0, 2000]], 800), [[0, 800], [800, 2000]]);
  assert.equal(splitAt([[0, 2000]], 195), null);
  assert.equal(splitAt([[0, 2000], [4000, 5000]], 2500), null);
});

test('trim clamps to adjacent spans and minimum length without mutating history', () => {
  const spans: [number, number][] = [[0, 400], [800, 2000], [3000, 4000]];
  assert.deepEqual(trim(spans, 1, 0, 0, 4000)[1], [400, 2000]);
  assert.deepEqual(trim(spans, 1, 1, 4000, 4000)[1], [800, 3000]);
  assert.deepEqual(trim(spans, 1, 0, 2100, 4000)[1], [1800, 2000]);
  assert.deepEqual(spans[1], [800, 2000]);
});

test('restored drafts must match source duration and contain ordered spans', () => {
  assert.equal(validCuts([[0, 1000], [1100, 3000]], 3000), true);
  assert.equal(validCuts([[0, 1000], [500, 3000]], 3000), false);
  assert.equal(validCuts([[0, 3001]], 3000), false);
});
