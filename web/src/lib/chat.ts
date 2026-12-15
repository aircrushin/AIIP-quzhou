import type { Skill } from './skills.ts';
import type { ShotEdit } from '../types/studio.ts';

export type Planner = 'local' | 'claude' | 'codex';
export type OnlinePlanner = Exclude<Planner, 'local'>;
export type AgentMode = 'sandbox' | 'workspace-ro' | 'workspace-write';
export type Connections = Record<OnlinePlanner, 'missing' | 'login' | 'ready' | 'unknown'>;
export type AgentModelOption = { id: string; label: string };
export type AgentModelCatalog = Record<OnlinePlanner, AgentModelOption[]>;
export type AgentModels = Record<OnlinePlanner, string>;
export type AgentSessions = Record<OnlinePlanner, string>;
export type ChatDraft = { title: string; shots: ShotEdit[] };
export type CloudFilm = {
  speech_model: 'speech-2.8-hd' | 'speech-2.8-turbo';
  video_model: 'MiniMax-Hailuo-2.3' | 'MiniMax-Hailuo-2.3-Fast';
  sync_model?: 'lipsync-2' | 'lipsync-2-pro';
  voice: string; speed: number; scenes: string[]; confirmed: true;
};
export type ChatRender = { draft: ChatDraft; platforms: string[] } & (
  | { engine: 'local_preview' | 'wav2lip'; cloud?: never }
  | { engine: 'cloud_film'; cloud: CloudFilm }
);
export type HarnessEventKind = 'input' | 'session' | 'thinking' | 'text' | 'tool_use' | 'tool_result' | 'usage' | 'output' | 'stderr' | 'raw';
export type HarnessEvent = {
  id: string;
  ts: number;
  provider: Exclude<Planner, 'local'>;
  kind: HarnessEventKind;
  title: string;
  status?: 'running' | 'done' | 'error';
  item_id?: string;
  text?: string;
  data?: unknown;
  delta?: boolean;
  replace?: boolean;
  raw?: unknown;
};
export type AgentTrace = {
  provider: Exclude<Planner, 'local'>;
  mode?: AgentMode;
  sandbox: 'read-only' | 'workspace-read-only' | 'workspace-write';
  workspace?: string | null;
  command: string[];
  duration_ms: number;
  model?: string | null;
  session_id?: string | null;
  resumed_session_id?: string | null;
  usage?: Record<string, unknown> | null;
  cost_usd?: number | null;
  events: HarnessEvent[];
  raw_output?: unknown;
};
export type HarnessHistorySummary = {
  record_id: string;
  provider: Planner;
  title: string;
  mode?: AgentMode;
  model?: string;
  cli_session_id?: string;
  turn_count: number;
  shot_count: number;
  platform: string;
  last_prompt: string;
  last_reply: string;
  created_at: number;
  updated_at: number;
  file_path: string;
};
export type HarnessHistoryTurn = {
  id?: string;
  prompt?: string;
  message?: string;
  reply: string;
  provider?: Planner;
  model?: string;
  mode?: AgentMode;
  sessionId?: string;
  session_id?: string;
  skill?: Skill;
  updatedDraft?: boolean;
  trace?: AgentTrace;
  createdAt?: number;
};
export type HarnessHistoryRecord = {
  record_id: string;
  provider: Planner;
  title: string;
  platform?: string;
  mode?: AgentMode;
  model?: string;
  cli_session_id?: string;
  created_at: number;
  updated_at: number;
  file_path?: string;
  draft: ChatDraft | null;
  turns: HarnessHistoryTurn[];
};
export type HarnessHistoryListing = {
  history_dir: string;
  absolute_dir: string;
  providers: Planner[];
  counts: Record<Planner, number>;
  records: HarnessHistorySummary[];
};
export type SavedHistoryRef = {
  record_id: string;
  provider: Planner;
  file_path: string;
  summary?: HarnessHistorySummary;
};
export type Reply = { skill?: Skill; reply: string; draft: ChatDraft | null; trace?: AgentTrace; history?: SavedHistoryRef };
export type Turn = {
  skill?: Skill;
  updatedDraft?: boolean;
  message: string;
  reply: string;
  provider: Planner;
  model?: string;
  mode?: AgentMode;
  session_id?: string;
  trace?: AgentTrace;
};
export type ChatState = {
  turns: Turn[];
  draft: ChatDraft | null;
  platform: string;
  input: string;
  sessions?: AgentSessions;
};

export const CHAT_KEY = 'quyouli-chat-v1';
export const CHAT_JOB = 'quyouli-chat-job-v1';
export const AGENT_MODELS_KEY = 'quyouli-agent-models-v1';
export const MODEL_ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._:/@[\]-]{0,127}$/;
export const SESSION_ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;
export const RECORD_ID_PATTERN = /^[A-Za-z0-9_-]{4,80}$/;
export const defaultAgentModels: AgentModels = { claude: '', codex: '' };
export const defaultAgentSessions: AgentSessions = { claude: '', codex: '' };
export const agentModes: Record<AgentMode, { label: string; short: string; desc: string }> = {
  sandbox: { label: '只读沙箱', short: '沙箱', desc: '隔离临时目录 · 禁用工具、文件与命令' },
  'workspace-ro': { label: '工作区只读', short: '只读', desc: '可读取检索当前项目文件 · 支持多轮原生会话续接' },
  'workspace-write': { label: '工作区可写', short: '可写', desc: '可读写项目文件与执行命令 · 支持多轮原生会话续接' },
};
export const fallbackModelCatalog: AgentModelCatalog = {
  claude: [
    { id: 'sonnet', label: 'Sonnet（最新默认）' },
    { id: 'opus', label: 'Opus（深度策划）' },
    { id: 'haiku', label: 'Haiku（轻量极速）' },
    { id: 'fable', label: 'Fable' },
    { id: 'claude-sonnet-5-5', label: 'Claude Sonnet 5.5' },
    { id: 'claude-opus-5-5', label: 'Claude Opus 5.5' },
    { id: 'claude-haiku-5-5', label: 'Claude Haiku 5.5' },
    { id: 'claude-fable-5-2', label: 'Claude Fable 5.2' },
  ],
  codex: [
    { id: 'gpt-5.4', label: 'GPT-5.4' },
    { id: 'gpt-5.3-codex', label: 'GPT-5.3 Codex' },
    { id: 'gpt-5.2-codex', label: 'GPT-5.2 Codex' },
    { id: 'gpt-5.1-codex-mini', label: 'GPT-5.1 Codex Mini' },
    { id: 'o3', label: 'o3' },
  ],
};

export function normalizeAgentModel(model: string | null | undefined): string {
  return typeof model === 'string' ? model.trim() : '';
}

export function isValidAgentModel(model: string): boolean {
  const cleaned = model.trim();
  return cleaned === '' || MODEL_ID_PATTERN.test(cleaned);
}

export function isValidSessionId(sessionId: string): boolean {
  const cleaned = sessionId.trim();
  return cleaned === '' || SESSION_ID_PATTERN.test(cleaned);
}

export function isValidRecordId(recordId: string): boolean {
  const cleaned = recordId.trim();
  return cleaned === '' || RECORD_ID_PATTERN.test(cleaned);
}

export function normalizeAgentMode(mode: unknown): AgentMode {
  if (mode === 'workspace-ro' || mode === 'workspace-write') return mode;
  return 'sandbox';
}

export function restoreAgentModels(): AgentModels {
  try {
    const raw = JSON.parse(localStorage.getItem(AGENT_MODELS_KEY) ?? 'null');
    if (raw && typeof raw === 'object') {
      const claude = normalizeAgentModel((raw as Record<string, unknown>).claude as string | undefined);
      const codex = normalizeAgentModel((raw as Record<string, unknown>).codex as string | undefined);
      return {
        claude: isValidAgentModel(claude) ? claude : '',
        codex: isValidAgentModel(codex) ? codex : '',
      };
    }
  } catch { /* Unavailable storage: use defaults. */ }
  return { ...defaultAgentModels };
}

export function saveAgentModels(models: AgentModels): void {
  try {
    localStorage.setItem(AGENT_MODELS_KEY, JSON.stringify({
      claude: normalizeAgentModel(models.claude),
      codex: normalizeAgentModel(models.codex),
    }));
  } catch { /* Storage optional. */ }
}
export const platforms: Record<string, string> = {
  douyin: '抖音 9:16', xiaohongshu: '小红书 3:4', shipinhao: '视频号 9:16', bilibili: 'B 站 16:9', weibo: '微博 1:1',
};
export const planners = { local: '本地编排', claude: 'Claude Code', codex: 'Codex' };
export const emptyChat: ChatState = { turns: [], draft: null, platform: 'douyin', input: '' };

export function cleanDraft(draft: ChatDraft): ChatDraft {
  return { title: draft.title.trim(), shots: draft.shots.map(({ text, action, scene }) => ({ text: text.trim(), action, scene })) };
}

export function draftIssue(draft: ChatDraft) {
  if (!draft.title.trim() || draft.title.length > 30) return '片名请写 1 到 30 字。';
  if (!draft.shots.length || draft.shots.length > 8) return '每条短片可安排 1 到 8 镜。';
  const index = draft.shots.findIndex(s => !s.text.trim() || s.text.length > 60 || /[\r\n]/.test(s.text) || !s.scene || !s.action);
  return index < 0 ? '' : `请检查第 ${index + 1} 镜的素材和台词，每镜 1 到 60 字，不换行。`;
}

export type ModelPreview = {
  provider: OnlinePlanner;
  model?: string;
  mode?: AgentMode;
  workspace?: string;
  session_id?: string;
  prompt: string;
  schema: object;
  fingerprint: string;
};
export type ContextScope = { history: boolean; draft: boolean };
export const defaultContext: ContextScope = { history: true, draft: true };
export type PlanOptions = { mode?: AgentMode; sessionId?: string; recordId?: string };

export function planPayload(
  state: ChatState,
  provider: Planner,
  scope = defaultContext,
  model?: string,
  options?: PlanOptions,
) {
  const local = provider === 'local';
  const turns = !local && scope.history ? state.turns.filter(t => t.provider === provider).slice(-5) : [];
  const chosenModel = !local ? normalizeAgentModel(model) : '';
  const mode: AgentMode = !local && options?.mode ? options.mode : 'sandbox';
  const rawSession = !local && mode !== 'sandbox' && typeof options?.sessionId === 'string' ? options.sessionId.trim() : '';
  const sessionId = rawSession && SESSION_ID_PATTERN.test(rawSession) ? rawSession : '';
  const rawRecordId = typeof options?.recordId === 'string' ? options.recordId.trim() : '';
  const recordId = rawRecordId && RECORD_ID_PATTERN.test(rawRecordId) ? rawRecordId : '';
  return {
    provider,
    ...(chosenModel ? { model: chosenModel } : {}),
    ...(mode !== 'sandbox' ? { mode } : {}),
    ...(sessionId ? { session_id: sessionId } : {}),
    ...(recordId ? { record_id: recordId } : {}),
    platform: state.platform, message: state.input.trim(),
    history: turns.map(({ message, reply }) => ({ message, reply: reply.slice(0, 2000) })),
    draft: (local || scope.draft) && state.draft ? cleanDraft(state.draft) : null,
  };
}

export function applyTraceEvent(events: HarnessEvent[], incoming: HarnessEvent): HarnessEvent[] {
  if (incoming.item_id) {
    for (let i = events.length - 1; i >= 0; i--) {
      const current = events[i];
      if (current.item_id === incoming.item_id && current.kind === incoming.kind) {
        const next = events.slice();
        if (incoming.delta) {
          next[i] = {
            ...current,
            text: (current.text ?? '') + (incoming.text ?? ''),
            ts: incoming.ts,
            status: incoming.status ?? current.status,
          };
          return next;
        }
        if (incoming.replace) {
          const { delta: _d, replace: _r, ...rest } = incoming;
          next[i] = { ...rest, id: current.id };
          return next;
        }
        break;
      }
    }
  }
  const { delta: _d, replace: _r, ...stored } = incoming;
  return events.length >= 400 ? events : [...events, stored];
}

export function parseSseFrame(frame: string): { event: string; data: unknown } | null {
  let event = 'message';
  const dataLines: string[] = [];
  for (const rawLine of frame.split(/\r?\n/)) {
    if (!rawLine || rawLine.startsWith(':')) continue;
    if (rawLine.startsWith('event:')) event = rawLine.slice(6).trim();
    else if (rawLine.startsWith('data:')) dataLines.push(rawLine.slice(5).trimStart());
  }
  if (!dataLines.length) return null;
  try {
    return { event, data: JSON.parse(dataLines.join('\n')) as unknown };
  } catch {
    return null;
  }
}

export function compactTraceForStorage(trace: AgentTrace): AgentTrace {
  return {
    ...trace,
    events: trace.events.slice(-80).map(({ raw: _raw, ...ev }) => ev),
  };
}

export function applyReply(
  state: ChatState,
  provider: Planner,
  response: Reply,
  model?: string,
  mode: AgentMode = 'sandbox',
): ChatState {
  const resolvedModel = response.trace?.model || (provider !== 'local' ? normalizeAgentModel(model) : '');
  const resolvedMode = response.trace?.mode ?? (provider !== 'local' ? mode : undefined);
  const sessionId = typeof response.trace?.session_id === 'string' && SESSION_ID_PATTERN.test(response.trace.session_id.trim())
    ? response.trace.session_id.trim()
    : '';
  const turn: Turn = {
    message: state.input.trim(),
    provider,
    ...(resolvedModel ? { model: resolvedModel } : {}),
    ...(resolvedMode && resolvedMode !== 'sandbox' ? { mode: resolvedMode } : {}),
    ...(sessionId && resolvedMode && resolvedMode !== 'sandbox' ? { session_id: sessionId } : {}),
    reply: response.reply,
    ...(response.skill ? { skill: response.skill, updatedDraft: !!response.draft } : {}),
    ...(response.trace ? { trace: response.trace } : {}),
  };
  const nextSessions = provider !== 'local' && resolvedMode && resolvedMode !== 'sandbox' && sessionId
    ? { ...(state.sessions ?? defaultAgentSessions), [provider]: sessionId }
    : state.sessions;
  return {
    ...state,
    input: '',
    turns: [...state.turns.slice(-19), turn],
    draft: response.draft ?? state.draft,
    ...(nextSessions ? { sessions: nextSessions } : {}),
  };
}

export function hydrateRecordToChatState(record: HarnessHistoryRecord): ChatState {
  const defaultProvider: Planner = Object.hasOwn(planners, record.provider) ? record.provider : 'local';
  const turns: Turn[] = Array.isArray(record.turns)
    ? record.turns
        .filter((t): t is HarnessHistoryTurn => Boolean(t && typeof t === 'object'))
        .map(t => {
          const turnProvider: Planner = t.provider && Object.hasOwn(planners, t.provider) ? t.provider : defaultProvider;
          const turnMode = t.mode ? normalizeAgentMode(t.mode) : undefined;
          const rawSid = typeof t.sessionId === 'string' ? t.sessionId : typeof t.session_id === 'string' ? t.session_id : '';
          const validSid = rawSid && SESSION_ID_PATTERN.test(rawSid.trim()) ? rawSid.trim() : '';
          return {
            message: typeof t.prompt === 'string' ? t.prompt : typeof t.message === 'string' ? t.message : '',
            reply: typeof t.reply === 'string' ? t.reply : '',
            provider: turnProvider,
            ...(typeof t.model === 'string' && t.model.trim() ? { model: t.model.trim() } : {}),
            ...(turnMode && turnMode !== 'sandbox' ? { mode: turnMode } : {}),
            ...(validSid ? { session_id: validSid } : {}),
            ...(t.skill ? { skill: t.skill } : {}),
            ...(typeof t.updatedDraft === 'boolean' ? { updatedDraft: t.updatedDraft } : {}),
            ...(t.trace ? { trace: t.trace } : {}),
          };
        })
    : [];

  const draft =
    record.draft &&
    typeof record.draft.title === 'string' &&
    Array.isArray(record.draft.shots) &&
    record.draft.shots.every(s => s && [s.text, s.scene, s.action].every(v => typeof v === 'string'))
      ? cleanDraft(record.draft)
      : null;

  const platform = record.platform && Object.hasOwn(platforms, record.platform) ? record.platform : 'douyin';

  const rawCliSid = typeof record.cli_session_id === 'string' ? record.cli_session_id.trim() : '';
  const cliSid = rawCliSid && SESSION_ID_PATTERN.test(rawCliSid) ? rawCliSid : '';
  const sessions =
    defaultProvider !== 'local' && cliSid
      ? { ...defaultAgentSessions, [defaultProvider]: cliSid }
      : undefined;

  return {
    turns,
    draft,
    platform,
    input: '',
    ...(sessions ? { sessions } : {}),
  };
}

export function restoreChat(): ChatState {
  try {
    const state = JSON.parse(sessionStorage.getItem(CHAT_KEY) ?? 'null');
    if (state && Object.hasOwn(platforms, state.platform) && typeof state.input === 'string'
      && Array.isArray(state.turns) && state.turns.every((t: Turn) => typeof t.message === 'string' && typeof t.reply === 'string' && Object.hasOwn(planners, t.provider))
      && (!state.draft || (Array.isArray(state.draft.shots) && typeof state.draft.title === 'string'
        && state.draft.shots.every((s: ShotEdit) => [s.text, s.scene, s.action].every(v => typeof v === 'string'))))) return state;
  } catch { /* Unavailable storage or an outdated tab: start fresh. */ }
  return emptyChat;
}
