import {
  STUDIO_OFFLINE_MESSAGE,
  StudioOfflineError,
  offlineMessageFromPayload,
  responseMeansOffline,
} from '@/lib/studio-status';
import type {
  BoardCommand,
  CampaignDetail,
  GenerateRequest,
  OverviewPayload,
  RecomposeRequest,
  StudioJob,
} from '@/types/studio';

const CLIENT_TIMEOUT_MS = 12_000;

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  let raw = '';
  try {
    response = await fetch(url, {
      ...init,
      cache: 'no-store',
      signal: init?.signal ?? AbortSignal.timeout(CLIENT_TIMEOUT_MS),
    });
    raw = await response.text();
  } catch (error) {
    if (error instanceof StudioOfflineError) throw error;
    throw new StudioOfflineError();
  }

  const contentType = response.headers.get('content-type') ?? '';
  let payload: unknown = null;
  if (raw) {
    try {
      payload = JSON.parse(raw) as unknown;
    } catch {
      payload = null;
    }
  }

  const looksHtml = contentType.includes('text/html') || raw.trimStart().startsWith('<');
  if (responseMeansOffline(response.status, payload, looksHtml)) {
    throw new StudioOfflineError(offlineMessageFromPayload(payload) ?? STUDIO_OFFLINE_MESSAGE);
  }
  if (!response.ok) {
    const message =
      payload &&
      typeof payload === 'object' &&
      typeof (payload as { error?: unknown }).error === 'string'
        ? (payload as { error: string }).error
        : `请求失败 (${response.status})`;
    throw new Error(message);
  }
  return payload as T;
}

export interface CopyProvider {
  id: string;
  name: string;
  api: string;
  pinned: boolean;
  models: { id: string; name: string; date: string }[];
}

export function fetchCopyProviders(refresh = false) {
  return requestJson<{ providers: CopyProvider[]; stale: boolean }>(
    `/api/copy-providers${refresh ? '?refresh=1' : ''}`,
  );
}

export function fetchHealth(): Promise<{ status?: string }> {
  return requestJson<{ status?: string }>('/api/health');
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

export function startGenerateJob(payload: GenerateRequest, token = ''): Promise<StudioJob> {
  return requestJson<StudioJob>('/api/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(token && { 'X-Studio-Token': token }) },
    body: JSON.stringify(payload),
  });
}

export function startRecomposeJob(payload: RecomposeRequest, token = ''): Promise<StudioJob> {
  return requestJson<StudioJob>('/api/recompose', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(token && { 'X-Studio-Token': token }) },
    body: JSON.stringify(payload),
  });
}

export function startBoardJob(payload: BoardCommand & {
  campaign_id: string; platform: string;
  ai?: { minimax_key: string; speech_model: string; region: string };
}, token: string) {
  return requestJson<StudioJob>('/api/storyboard', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(token && { 'X-Studio-Token': token }) },
    body: JSON.stringify(payload),
  });
}
