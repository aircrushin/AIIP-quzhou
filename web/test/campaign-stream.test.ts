import assert from 'node:assert/strict';
import { test } from 'node:test';
import { parseCampaignEvent } from '../src/lib/campaign-stream.ts';

test('accepts campaign phases and only known visible copy fields', () => {
  assert.deepEqual(parseCampaignEvent('phase', { phase: 'checking' }), { type: 'phase', phase: 'checking' });
  assert.deepEqual(parseCampaignEvent('copy', {
    channel: 'weibo', fields: { title: '夜游', caption_body: '小礼在水亭门等你。', tool: 'ignore', spoken_script: ['bad'] },
  }), { type: 'copy', channel: 'weibo', fields: { title: '夜游', caption_body: '小礼在水亭门等你。' } });
  assert.equal(parseCampaignEvent('trace', { thinking: 'ignored' }), null);
  assert.equal(parseCampaignEvent('phase', { phase: 'unknown' }), null);
  assert.equal(parseCampaignEvent('copy', { channel: '__proto__', fields: { title: 'ignored' } }), null);
  assert.equal(parseCampaignEvent('copy', { channel: 'weibo', fields: { title: ' ' } }), null);
});
