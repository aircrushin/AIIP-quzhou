import type {
  CampaignDetail,
  GenerateRequest,
  OverviewPayload,
  RecomposeRequest,
  StudioJob,
} from '@/types/studio';

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  const data = (await response.json()) as T & { error?: string };
  if (!response.ok) {
    throw new Error(data.error || `请求失败 (${response.status})`);
  }
  return data;
}

export function fetchOverview(): Promise<OverviewPayload> {
  return requestJson<OverviewPayload>('/api/overview');
}

export function fetchCampaignDetail(campaignId: string): Promise<CampaignDetail> {
  return requestJson<CampaignDetail>(`/api/campaigns/${encodeURIComponent(campaignId)}`);
}

export function fetchJobStatus(jobId: string): Promise<StudioJob> {
  return requestJson<StudioJob>(`/api/jobs/${encodeURIComponent(jobId)}`);
}

export function startGenerateJob(payload: GenerateRequest): Promise<StudioJob> {
  return requestJson<StudioJob>('/api/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function startRecomposeJob(payload: RecomposeRequest): Promise<StudioJob> {
  return requestJson<StudioJob>('/api/recompose', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}
