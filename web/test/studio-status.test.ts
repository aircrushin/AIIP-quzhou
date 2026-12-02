import assert from 'node:assert/strict';
import test from 'node:test';
import {
  STUDIO_OFFLINE_MESSAGE,
  offlineMessageFromPayload,
  responseMeansOffline,
} from '../src/lib/studio-status.ts';

test('offline payload uses the studio message', () => {
  assert.equal(
    offlineMessageFromPayload({ offline: true, status: 'offline', error: STUDIO_OFFLINE_MESSAGE }),
    STUDIO_OFFLINE_MESSAGE,
  );
  assert.equal(offlineMessageFromPayload({ status: 'offline' }), STUDIO_OFFLINE_MESSAGE);
  assert.equal(offlineMessageFromPayload({ error: 'Campaign not found' }), null);
  assert.equal(offlineMessageFromPayload(null), null);
});

test('gateway and tunnel failures count as offline', () => {
  assert.equal(responseMeansOffline(502, null, false), true);
  assert.equal(responseMeansOffline(503, { offline: true, error: STUDIO_OFFLINE_MESSAGE }, false), true);
  assert.equal(responseMeansOffline(530, null, true), true);
  assert.equal(responseMeansOffline(500, { error: '生成失败' }, false), false);
  assert.equal(responseMeansOffline(404, { error: 'Campaign not found' }, false), false);
  assert.equal(responseMeansOffline(401, { error: '需要有效的生成口令' }, false), false);
});
