export const STUDIO_OFFLINE_MESSAGE = '本机工坊未在线';

export type StudioLink = 'checking' | 'online' | 'offline';

export class StudioOfflineError extends Error {
  readonly offline = true;

  constructor(message: string = STUDIO_OFFLINE_MESSAGE) {
    super(message);
    this.name = 'StudioOfflineError';
  }
}

export function isStudioOfflineError(error: unknown): error is StudioOfflineError {
  return error instanceof StudioOfflineError;
}

export function offlineMessageFromPayload(payload: unknown): string | null {
  if (!payload || typeof payload !== 'object') return null;
  const body = payload as { offline?: unknown; status?: unknown; error?: unknown };
  if (body.offline !== true && body.status !== 'offline') return null;
  if (typeof body.error === 'string' && body.error.trim()) return body.error.trim();
  return STUDIO_OFFLINE_MESSAGE;
}

export function resumableJobId(job: { job_id?: string; status?: string } | null | undefined): string | null {
  if (!job || job.status !== 'running' || !job.job_id || job.job_id === 'error') return null;
  return job.job_id;
}

export function responseMeansOffline(status: number, payload: unknown, looksHtml: boolean): boolean {
  if (offlineMessageFromPayload(payload)) return true;
  if (looksHtml) return true;
  if (payload == null && status >= 500) return true;
  return status === 502 || status === 504 || status === 530;
}
