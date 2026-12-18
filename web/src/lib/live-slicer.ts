export type LiveSourceKind = 'demo' | 'campaign' | 'upload';

export interface LiveSource {
  source_id: string;
  kind: LiveSourceKind;
  title: string;
  subtitle: string;
  available: boolean;
  cached: boolean;
  duration_ms: number;
  width: number;
  height: number;
  has_subtitles: boolean;
  video_url: string;
  poster_url: string;
  campaign_id: string | null;
  platform: string | null;
}

export interface SubtitleCue {
  index: number;
  start_ms: number;
  end_ms: number;
  text: string;
}

export interface LiveSliceScoreBreakdown {
  hook: number;
  tourism: number;
  rhythm: number;
  engagement: number;
}

export interface LiveSliceCandidate {
  slice_id: string;
  start_ms: number;
  end_ms: number;
  duration_sec: number;
  score: number;
  score_breakdown?: LiveSliceScoreBreakdown;
  category: string;
  hook_title: string;
  subtitle_preview: string;
  reason: string;
  suggested_platform: 'douyin' | 'xiaohongshu' | 'shipinhao' | string;
  hashtags: string[];
  copy_caption: string;
  cover_time_ms: number;
  rule_score?: number;
  ai_score?: number;
  ai_breakdown?: LiveSliceScoreBreakdown;
}

export type LiveAiRerankMode = 'rules' | 'model';

export interface LiveAiConfig {
  copy_provider: string;
  copy_api: string;
  copy_model: string;
  copy_key: string;
}

export interface LiveAiRerankStatus {
  status: LiveAiRerankMode | string;
  model: string;
  scored: number;
  error: string;
}

export interface LiveAnalyzePayload {
  source_id: string;
  target_count?: number;
  min_sec?: number;
  max_sec?: number;
  custom_srt?: string;
  ai_rerank?: LiveAiRerankMode;
  ai?: LiveAiConfig;
}

export interface LiveAnalyzeResult {
  source: LiveSource;
  duration_ms: number;
  has_subtitles: boolean;
  subtitle_source?: 'custom' | 'sidecar' | 'embedded' | 'silence_fallback' | string;
  subtitle_count: number;
  cues: SubtitleCue[];
  slices: LiveSliceCandidate[];
  ai_rerank?: LiveAiRerankStatus;
}

export type LiveAspectMode = '9:16' | 'keep';

export interface LiveExportOptions {
  aspect_mode: LiveAspectMode;
  burn_title_bar: boolean;
  burn_subtitles: boolean;
  generate_cover: boolean;
  show_disclosure: boolean;
}

export interface LiveExportSliceInput {
  slice_id: string;
  start_ms: number;
  end_ms: number;
  hook_title: string;
  category?: string;
  hashtags?: string[];
  copy_caption?: string;
  cover_time_ms?: number;
}

export interface LiveExportPayload extends LiveExportOptions {
  source_id: string;
  slices: LiveExportSliceInput[];
  custom_srt?: string;
}

export interface ExportedLiveSlice {
  slice_id: string;
  hook_title: string;
  category: string;
  start_ms: number;
  end_ms: number;
  duration_sec: number;
  resolution: string;
  video_url: string;
  cover_url: string;
  srt_url: string;
  hashtags: string[];
  copy_caption: string;
}

export interface LiveExportResult {
  batch_id: string;
  source_id: string;
  source_title?: string;
  export_dir_rel: string;
  aspect_mode?: LiveAspectMode;
  total_exported: number;
  slices: ExportedLiveSlice[];
}

export interface ScoreTone {
  label: string;
  variant: 'success' | 'info' | 'warning' | 'secondary';
  accentClass: string;
}

export interface SliceValidationResult {
  valid: boolean;
  error: string | null;
}

export const DEMO_LIVE_SOURCE_ID = 'demo:quyouli_live_replay';
export const LIVE_AI_DEFAULT_MODEL = 'z-ai/glm-5.3-flash';
export const MIN_SLICE_DURATION_MS = 500;
export const MAX_EXPORT_SLICE_COUNT = 12;

const DEFAULT_DISCLOSURE = '（AI数字人辅助生成）';

async function requestSlicerJson<T>(url: string, init: RequestInit, timeoutMs: number): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      cache: 'no-store',
      signal: init.signal ?? AbortSignal.timeout(timeoutMs),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'TimeoutError') {
      throw new Error('处理超时，请稍后重试或减少单次导出切片数。');
    }
    throw new Error('无法连接本机工坊服务，请确认后端已启动。');
  }

  const raw = await response.text();
  let payload: unknown = null;
  if (raw) {
    try {
      payload = JSON.parse(raw);
    } catch {
      payload = null;
    }
  }

  if (!response.ok) {
    const message =
      payload && typeof payload === 'object' && typeof (payload as { error?: unknown }).error === 'string'
        ? (payload as { error: string }).error
        : `请求失败（HTTP ${response.status}）`;
    throw new Error(message);
  }
  return payload as T;
}

export async function fetchLiveSources(): Promise<LiveSource[]> {
  const data = await requestSlicerJson<{ sources?: LiveSource[] } | LiveSource[]>(
    '/api/live-slicer/sources',
    { method: 'GET' },
    15_000,
  );
  if (Array.isArray(data)) return data;
  return Array.isArray(data?.sources) ? data.sources : [];
}

export async function uploadLiveSource(
  file: File,
  srtText: string | undefined,
  title: string | undefined,
  token: string,
): Promise<LiveSource> {
  const form = new FormData();
  form.append('video', file, file.name);
  if (srtText && srtText.trim()) {
    form.append('srt_text', srtText.trim());
  }
  if (title && title.trim()) {
    form.append('title', title.trim());
  }
  const headers: Record<string, string> = {};
  if (token) headers['X-Studio-Token'] = token;
  const data = await requestSlicerJson<{ source?: LiveSource } | LiveSource>(
    '/api/live-slicer/upload',
    {
      method: 'POST',
      headers,
      body: form,
    },
    120_000,
  );
  if (data && typeof data === 'object' && 'source' in data && data.source) {
    return data.source;
  }
  return data as LiveSource;
}

export function buildAnalyzePayload(
  sourceId: string,
  targetCount: number,
  aiRerank: LiveAiRerankMode,
  ai: LiveAiConfig | undefined,
): LiveAnalyzePayload {
  // `ai` is omitted when the key lives only on this Mac: the backend fills it from saved settings.
  return {
    source_id: sourceId,
    target_count: targetCount,
    ...(aiRerank === 'model' ? { ai_rerank: 'model' as const, ...(ai?.copy_key.trim() ? { ai } : {}) } : {}),
  };
}

export async function analyzeLiveSource(
  payload: LiveAnalyzePayload,
  token: string,
): Promise<LiveAnalyzeResult> {
  return requestSlicerJson<LiveAnalyzeResult>(
    '/api/live-slicer/analyze',
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'X-Studio-Token': token } : {}),
      },
      body: JSON.stringify(payload),
    },
    150_000,
  );
}

export async function exportLiveSlices(
  payload: LiveExportPayload,
  token: string,
): Promise<LiveExportResult> {
  return requestSlicerJson<LiveExportResult>(
    '/api/live-slicer/export',
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'X-Studio-Token': token } : {}),
      },
      body: JSON.stringify(payload),
    },
    300_000,
  );
}

export function formatClockMs(ms: number): string {
  if (!Number.isFinite(ms) || ms <= 0) return '00:00.0';
  const totalTenths = Math.floor(ms / 100);
  const tenths = totalTenths % 10;
  const totalSeconds = Math.floor(totalTenths / 10);
  const seconds = totalSeconds % 60;
  const minutes = Math.floor(totalSeconds / 60);
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}.${tenths}`;
}

export function clampSliceRange(
  startMs: number,
  endMs: number,
  durationMs: number,
  minMs: number = MIN_SLICE_DURATION_MS,
): [number, number] {
  const safeDuration = Math.max(0, Math.round(Number.isFinite(durationMs) ? durationMs : 0));
  if (safeDuration === 0) return [0, 0];
  const effectiveMin = Math.min(safeDuration, Math.max(100, Math.round(minMs)));
  let start = Math.round(Number.isFinite(startMs) ? startMs : 0);
  let end = Math.round(Number.isFinite(endMs) ? endMs : safeDuration);

  start = Math.max(0, Math.min(safeDuration - effectiveMin, start));
  end = Math.max(start + effectiveMin, Math.min(safeDuration, end));
  if (end - start < effectiveMin) {
    start = Math.max(0, end - effectiveMin);
  }
  return [start, end];
}

export function scoreTone(score: number): ScoreTone {
  const value = Number.isFinite(score) ? score : 0;
  if (value >= 88) {
    return {
      label: '爆款高光',
      variant: 'success',
      accentClass: 'bg-emerald-700/90 text-white dark:bg-emerald-500/85 dark:text-slate-950',
    };
  }
  if (value >= 78) {
    return {
      label: '优质切片',
      variant: 'info',
      accentClass: 'bg-teal-700/85 text-white dark:bg-teal-400/85 dark:text-slate-950',
    };
  }
  if (value >= 68) {
    return {
      label: '推荐片段',
      variant: 'warning',
      accentClass: 'bg-amber-600/90 text-white dark:bg-amber-400/85 dark:text-slate-950',
    };
  }
  return {
    label: '备选片段',
    variant: 'secondary',
    accentClass: 'bg-slate-600/85 text-white dark:bg-slate-400/80 dark:text-slate-950',
  };
}

export function validateSliceSelection(
  slices: Array<Pick<LiveExportSliceInput, 'start_ms' | 'end_ms' | 'hook_title'> & { slice_id?: string }>,
  durationMs: number,
): SliceValidationResult {
  if (!Array.isArray(slices) || slices.length === 0) {
    return { valid: false, error: '请至少勾选 1 条高光切片再导出。' };
  }
  if (slices.length > MAX_EXPORT_SLICE_COUNT) {
    return { valid: false, error: `单次最多批量导出 ${MAX_EXPORT_SLICE_COUNT} 条切片。` };
  }
  const maxEnd = Math.max(0, Math.round(durationMs)) + 150;
  for (let i = 0; i < slices.length; i += 1) {
    const item = slices[i];
    const label = item.slice_id || `第 ${i + 1} 条`;
    if (!Number.isInteger(item.start_ms) || !Number.isInteger(item.end_ms)) {
      return { valid: false, error: `${label} 的起止时间必须为整数毫秒。` };
    }
    if (item.start_ms < 0 || item.end_ms > maxEnd) {
      return { valid: false, error: `${label} 超出原片时长范围。` };
    }
    if (item.end_ms - item.start_ms < MIN_SLICE_DURATION_MS) {
      return { valid: false, error: `${label} 时长不足 0.5 秒。` };
    }
    if (!item.hook_title || !item.hook_title.trim()) {
      return { valid: false, error: `${label} 请填写顶部标题条内容。` };
    }
  }
  return { valid: true, error: null };
}

export function buildSliceCopyText(slice: {
  hook_title: string;
  copy_caption?: string;
  hashtags?: string[];
  category?: string;
}): string {
  const title = slice.hook_title.trim();
  const caption = (slice.copy_caption || '').trim();
  const tags = (slice.hashtags || [])
    .map((tag) => tag.trim())
    .filter(Boolean)
    .map((tag) => (tag.startsWith('#') ? tag : `#${tag}`));

  let text = caption || `${title}\n跟「衢有礼」一起逛吃南孔圣地衢州！`;
  const missingTags = tags.filter((tag) => !text.includes(tag));
  if (missingTags.length > 0) {
    text = `${text}\n${missingTags.join(' ')}`;
  }
  if (!text.includes('AI数字人辅助生成')) {
    text = `${text}${DEFAULT_DISCLOSURE}`;
  }
  return text;
}

export function pickAutoLoadDemoSourceId(
  sources: Array<Pick<LiveSource, 'source_id' | 'available'>>,
): string | null {
  const demo = sources.find((item) => item.source_id === DEMO_LIVE_SOURCE_ID);
  return demo?.available ? demo.source_id : null;
}
