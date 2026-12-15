import { fieldKeys, keys, limits, type Channel, type Copy } from './campaign.ts';

export type CampaignPhase = 'preparing' | 'writing' | 'checking';
export type CampaignEvent = { type: 'phase'; phase: CampaignPhase } | { type: 'copy'; channel: Channel; fields: Partial<Copy> };
export type CampaignPreview = Partial<Record<Channel, Partial<Copy>>>;

export function parseCampaignEvent(type: string, data: object): CampaignEvent | null {
  if (type === 'phase' && 'phase' in data && (data.phase === 'preparing' || data.phase === 'writing' || data.phase === 'checking')) {
    return { type, phase: data.phase };
  }
  if (type !== 'copy' || !('channel' in data) || !keys.includes(data.channel as Channel) ||
      !('fields' in data) || !data.fields || typeof data.fields !== 'object') return null;
  const raw = data.fields as Partial<Copy>;
  const fields: Partial<Copy> = {};
  for (const field of fieldKeys) {
    const text = raw[field];
    if (typeof text === 'string' && text.trim()) fields[field] = text.slice(0, limits[field]);
  }
  return Object.keys(fields).length ? { type, channel: data.channel as Channel, fields } : null;
}
