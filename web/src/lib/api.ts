import { parseCampaignEvent, type CampaignEvent } from './campaign-stream';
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

import {
  parseSseFrame,
  type AgentModelCatalog,
  type AgentTrace,
  type ChatDraft,
  type ChatRender,
  type Connections,
  type HarnessEvent,
  type HarnessHistoryListing,
  type HarnessHistoryRecord,
  type HarnessHistorySummary,
  type ModelPreview,
  type Planner,
  type Reply,
  type planPayload,
} from '@/lib/chat';

export class ChatStreamError extends Error {
  trace?: AgentTrace;
  constructor(message: string, trace?: AgentTrace) {
    super(message);
    this.name = 'ChatStreamError';
    this.trace = trace;
  }
}

type ChatAction =
  | 'status'
  | 'models'
  | 'preview'
  | 'plan'
  | 'render'
  | 'history/list'
  | 'history/get'
  | 'history/update'
  | 'history/delete';

function chatTimeoutMs(action: ChatAction, payload: object): number {
  if (action !== 'plan') return 18_000;
  const mode = (payload as { mode?: unknown }).mode;
  return typeof mode === 'string' && mode !== 'sandbox' ? 315_000 : 135_000;
}

function chatRequest<T>(action: ChatAction, payload: object, token: string, reviewed?: string) {
  return requestJson<T>(`/local/chat/${action}`, {
    method: 'POST', redirect: 'error', mode: 'same-origin',
    headers: {
      'Content-Type': 'application/json', ...(token && { 'X-Studio-Token': token }),
      ...(reviewed && { 'X-Studio-Reviewed': reviewed }),
    },
    body: JSON.stringify(payload), signal: AbortSignal.timeout(chatTimeoutMs(action, payload)),
  });
}

export const checkPlanners = (token: string) => chatRequest<Connections>('status', {}, token);
export const fetchPlannerModels = (token: string) => chatRequest<AgentModelCatalog>('models', {}, token);
export const previewShots = (payload: ReturnType<typeof planPayload>, token: string) => chatRequest<ModelPreview>('preview', payload, token);
export const planShots = (payload: ReturnType<typeof planPayload>, token: string, reviewed?: string) => chatRequest<Reply>('plan', payload, token, reviewed);
export type ProviderStatus = {
  region: 'cn' | 'global'; minimax: boolean; sync: boolean; volc: boolean;
  volc_access_key: boolean; volc_secret_key: boolean; volc_app_id: boolean;
  rtc_app_id: boolean; rtc_app_key: boolean; volc_role_url: boolean;
};
export type ProviderUpdate = {
  region?: ProviderStatus['region'];
  minimax_key?: string | null;
  sync_key?: string | null;
  volc_access_key?: string | null;
  volc_secret_key?: string | null;
  volc_app_id?: string | null;
  rtc_app_id?: string | null;
  rtc_app_key?: string | null;
  volc_role_url?: string | null;
};

export type VolcPortrait = {
  id: 'realistic' | 'virtual_3d';
  label: string;
  display_name: string;
  path: string;
  prepared_path?: string;
};
export type VolcConfig = {
  configured: boolean;
  missing: string[];
  default_system_prompt: string;
  portraits: VolcPortrait[];
  action_prompts: string[];
  defaults: { avatar_type: string; output: string };
};
export type VolcSession = {
  session_id: string;
  live_id: string;
  rtc: { app_id: string; room_id: string; uid: string; token: string; publisher_uid: string };
  avatar_type: string;
};
export type VolcAiConfig = {
  copy_provider: string;
  copy_key: string;
  copy_model: string;
  copy_api?: string;
  openrouter_key?: string;
};
export type VolcVoiceEvent = { kind: string; type?: string; extra_data?: string; at?: number; code?: number; message?: string };
export type VolcStatus = {
  session_id: string;
  live_id: string;
  speaking: boolean;
  closed: boolean;
  error: string;
  events: VolcVoiceEvent[];
};

function volcRequest<T>(action: string, token: string, payload: object) {
  return requestJson<T>(`/local/chat/${action}`, {
    method: 'POST',
    redirect: 'error',
    mode: 'same-origin',
    headers: { 'Content-Type': 'application/json', ...(token && { 'X-Studio-Token': token }) },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(action === 'volc-chat' ? 180_000 : 30_000),
  });
}

export const fetchVolcConfig = (token: string) => volcRequest<VolcConfig>('volc-config', token, {});
export const createVolcSession = (token: string) => volcRequest<VolcSession>('volc-session', token, {});
export const volcChat = (token: string, payload: { session_id: string; text: string; ai: VolcAiConfig; system_prompt?: string }) =>
  volcRequest<{ reply: string; speaking: boolean }>('volc-chat', token, payload);
export const volcSpeak = (token: string, session_id: string, text: string, prompt?: string) =>
  volcRequest<{ speaking: boolean }>('volc-speak', token, { session_id, text, ...(prompt && { prompt }) });
export const volcPrompt = (token: string, session_id: string, prompt: string) =>
  volcRequest<{ ok: boolean }>('volc-prompt', token, { session_id, prompt });
export const volcStop = (token: string, session_id: string) =>
  volcRequest<{ speaking: boolean }>('volc-stop', token, { session_id });
export const volcStatus = (token: string, session_id: string) =>
  volcRequest<VolcStatus>('volc-status', token, { session_id });
export const volcClose = (token: string, session_id: string) =>
  volcRequest<{ ok: boolean }>('volc-close', token, { session_id });

export const providerSettings = (token: string, update: ProviderUpdate = {}) =>
  requestJson<ProviderStatus>('/local/chat/provider-settings', {
    method: 'POST', redirect: 'error', mode: 'same-origin',
    headers: { 'Content-Type': 'application/json', ...(token && { 'X-Studio-Token': token }) },
    body: JSON.stringify(update),
  });

export const renderChat = (payload: ChatRender, token: string) => chatRequest<StudioJob>('render', payload, token);
export const fetchChatHistory = (provider?: Planner, token = '') =>
  chatRequest<HarnessHistoryListing>('history/list', provider ? { provider } : {}, token);
export const fetchChatHistoryRecord = (provider: Planner, recordId: string, token = '') =>
  chatRequest<HarnessHistoryRecord>('history/get', { provider, record_id: recordId }, token);
export const updateChatHistoryRecord = (
  payload: {
    provider: Planner;
    record_id: string;
    draft?: ChatDraft;
    title?: string;
    platform?: string;
    cli_session_id?: string;
  },
  token = '',
) => chatRequest<{ record_id: string; provider: Planner; file_path: string; summary: HarnessHistorySummary }>('history/update', payload, token);
export const deleteChatHistoryRecord = (provider: Planner, recordId: string, token = '') =>
  chatRequest<{ deleted: boolean; provider: Planner; record_id: string }>('history/delete', { provider, record_id: recordId }, token);

export function streamShots(
  payload: ReturnType<typeof planPayload>,
  token: string,
  reviewed: string | undefined,
  onEvent: (event: HarnessEvent) => void,
  signal?: AbortSignal,
): Promise<Reply> {
  return streamLocal<Reply>('stream', payload, token, (event, data) => {
    if (event === 'trace') onEvent(data as HarnessEvent);
  }, payload.mode ? 315_000 : 135_000, signal, reviewed);
}

export function streamCampaign(
  payload: Omit<Parameters<typeof planCampaign>[0], 'ai'>,
  token: string,
  onEvent: (event: CampaignEvent) => void,
  signal: AbortSignal,
) {
  return streamLocal<import('./campaign').Draft>('campaign', payload, token, (event, data) => {
    const parsed = parseCampaignEvent(event, data);
    if (parsed) onEvent(parsed);
  }, 315_000, signal);
}

async function streamLocal<T>(
  route: 'stream' | 'campaign', payload: object, token: string,
  onEvent: (event: string, data: object) => void, timeoutMs: number,
  signal?: AbortSignal, reviewed?: string,
): Promise<T> {
  const timeout = AbortSignal.timeout(timeoutMs);
  const combined = signal ? AbortSignal.any([signal, timeout]) : timeout;
  let response: Response;
  try {
    response = await fetch(`/local/chat/${route}`, {
      method: 'POST',
      redirect: 'error',
      mode: 'same-origin',
      cache: 'no-store',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
        ...(token && { 'X-Studio-Token': token }),
        ...(reviewed && { 'X-Studio-Reviewed': reviewed }),
      },
      body: JSON.stringify(payload),
      signal: combined,
    });
  } catch (error) {
    if (signal?.aborted) throw new ChatStreamError('已停止本次模型调用。');
    if (timeout.aborted) throw new ChatStreamError('等待模型响应超时，请稍后重试。');
    if (error instanceof StudioOfflineError) throw error;
    throw new StudioOfflineError();
  }

  const contentType = response.headers.get('content-type') ?? '';
  if (!response.ok || !contentType.includes('text/event-stream')) {
    const raw = await response.text().catch(() => '');
    let parsed: unknown = null;
    if (raw) {
      try { parsed = JSON.parse(raw) as unknown; } catch { parsed = null; }
    }
    const looksHtml = contentType.includes('text/html') || raw.trimStart().startsWith('<');
    if (responseMeansOffline(response.status, parsed, looksHtml)) {
      throw new StudioOfflineError(offlineMessageFromPayload(parsed) ?? STUDIO_OFFLINE_MESSAGE);
    }
    const message =
      parsed && typeof parsed === 'object' && typeof (parsed as { error?: unknown }).error === 'string'
        ? (parsed as { error: string }).error
        : `请求失败 (${response.status})`;
    throw new Error(message);
  }

  const reader = response.body?.getReader();
  if (!reader) throw new Error('浏览器不支持流式响应读取。');
  const decoder = new TextDecoder();
  let buffer = '';
  let finalReply: T | null = null;
  let streamErr: ChatStreamError | null = null;

  const handleFrame = (frame: string) => {
    const parsed = parseSseFrame(frame);
    if (!parsed?.data || typeof parsed.data !== 'object') return;
    if (parsed.event === 'done') {
      finalReply = parsed.data as T;
    } else if (parsed.event === 'error') {
      const obj = parsed.data as { error?: unknown; trace?: AgentTrace };
      streamErr = new ChatStreamError(
        typeof obj.error === 'string' ? obj.error : '模型未能完成编排。',
        obj.trace,
      );
    } else if (parsed.event !== 'heartbeat') {
      onEvent(parsed.event, parsed.data);
    }
  };

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let sep = buffer.indexOf('\n\n');
      while (sep !== -1) {
        handleFrame(buffer.slice(0, sep));
        buffer = buffer.slice(sep + 2);
        sep = buffer.indexOf('\n\n');
      }
    }
    buffer += decoder.decode();
    if (buffer.trim()) handleFrame(buffer);
  } catch (error) {
    if (signal?.aborted) throw new ChatStreamError('已停止本次模型调用。');
    if (timeout.aborted) throw new ChatStreamError('等待模型响应超时，请稍后重试。');
    throw error;
  } finally {
    reader.releaseLock();
  }

  if (streamErr) throw streamErr;
  if (!finalReply) throw new Error('模型流式响应提前中断，未收到结果。');
  return finalReply;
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

export function planCampaign(payload: {
  draft: import('./campaign').Source | import('./campaign').Draft;
  targets?: string[];
  instruction?: string;
  ai?: ReturnType<typeof import('./ai-settings').jobSettings>;
}, token: string) {
  return requestJson<import('./campaign').Draft>('/api/plan', {
    method: 'POST', signal: AbortSignal.timeout(130_000),
    headers: { 'Content-Type': 'application/json', ...(token && { 'X-Studio-Token': token }) },
    body: JSON.stringify(payload),
  });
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

export function generateXhsCarousel(campaignId: string, token = '') {
  return requestJson<import('./xhs-carousel').CarouselPayload>('/api/xiaohongshu-cards', {
    method: 'POST',
    signal: AbortSignal.timeout(65_000),
    headers: { 'Content-Type': 'application/json', ...(token && { 'X-Studio-Token': token }) },
    body: JSON.stringify({ campaign_id: campaignId }),
  });
}

