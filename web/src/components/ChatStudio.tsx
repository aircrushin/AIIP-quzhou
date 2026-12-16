import { CloudFilmOptions } from './CloudFilmOptions';
import type { ProviderStatus } from '@/lib/api';
import { useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowUp,
  Bookmark,
  Check,
  ChevronDown,
  Clapperboard,
  Copy,
  FolderOpen,
  History,
  Image as ImageIcon,
  Loader2,
  PanelRight,
  Plus,
  Redo2,
  RefreshCw,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  Undo2,
  X,
} from 'lucide-react';
import { skillIds, skillInput, skills, type Skill } from '@/lib/skills';
import { SkillMenu } from './SkillMenu';
import { createReplyStream } from '@/lib/reply-stream';
import { ChatCanvas } from '@/components/ChatCanvas';
import { ChatTimeline } from '@/components/ChatTimeline';
import { Button } from '@/components/ui/button';
import {
  checkPlanners,
  deleteChatHistoryRecord,
  fetchChatHistory,
  fetchChatHistoryRecord,
  fetchPlannerModels,
  planShots,
  previewShots,
  streamShots,
  updateChatHistoryRecord,
} from '@/lib/api';
import {
  agentModes,
  applyReply,
  CHAT_KEY,
  cleanDraft,
  compactTraceForStorage,
  defaultAgentSessions,
  defaultContext,
  draftIssue,
  emptyChat,
  fallbackModelCatalog,
  hydrateRecordToChatState,
  isValidAgentModel,
  normalizeAgentMode,
  normalizeAgentModel,
  planPayload,
  planners,
  platforms,
  restoreAgentModels,
  restoreChat,
  saveAgentModels,
  type AgentMode,
  type AgentModelCatalog,
  type AgentModels,
  type ChatRender,
  type ChatState,
  type Connections,
  type HarnessHistoryListing,
  type HarnessHistorySummary,
  type OnlinePlanner,
  type Planner,
} from '@/lib/chat';
import { activeShotAtTime, buildTimelineClips, STARTER_DIRECTIONS } from '@/lib/timeline';
import type { CampaignDetail, CampaignSummary, Library, StudioJob } from '@/types/studio';
import { WorksVideoImport } from '@/components/WorksVideoImport';

const cliLabels = { ready: '已登录', missing: '未找到', login: '待登录', unknown: '状态未知' };
const ACTIVE_RECORD_KEY = 'quzhou-chat-active-record-v1';
const extraStarter = {
  id: 'qianjiangyuan_park',
  name: '龙游古建到钱江源',
  prompt: '让小礼带我逛龙游民居苑和三门源古村，再去开化钱江源深呼吸。',
};

interface ActiveRecordRef {
  provider: Planner;
  recordId: string;
  filePath?: string;
}

function readActiveRecordMarker(): ActiveRecordRef | 'new' | null {
  try {
    const raw = sessionStorage.getItem(ACTIVE_RECORD_KEY);
    if (!raw) return null;
    if (raw === 'new') return 'new';
    const parsed = JSON.parse(raw) as Partial<ActiveRecordRef>;
    if ((parsed.provider === 'claude' || parsed.provider === 'codex' || parsed.provider === 'local') && typeof parsed.recordId === 'string' && parsed.recordId) {
      return { provider: parsed.provider, recordId: parsed.recordId, filePath: parsed.filePath };
    }
  } catch {
    // Ignore unavailable storage.
  }
  return null;
}

function writeActiveRecordMarker(value: ActiveRecordRef | 'new' | null) {
  try {
    if (value === null) sessionStorage.removeItem(ACTIVE_RECORD_KEY);
    else if (value === 'new') sessionStorage.setItem(ACTIVE_RECORD_KEY, 'new');
    else sessionStorage.setItem(ACTIVE_RECORD_KEY, JSON.stringify(value));
  } catch {
    // Ignore unavailable storage.
  }
}

function formatHistoryTime(epochSeconds: number): string {
  if (!epochSeconds) return '';
  const date = new Date(epochSeconds * 1000);
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  if (diffMs < 60_000) return '刚刚';
  const hh = String(date.getHours()).padStart(2, '0');
  const mm = String(date.getMinutes()).padStart(2, '0');
  if (date.toDateString() === now.toDateString()) return `今天 ${hh}:${mm}`;
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${month}-${day} ${hh}:${mm}`;
}

interface Props {
  initialClip?: ChatState;
  assets: Library;
  portrait: string;
  personaName?: string;
  token: string;
  previewSupported: boolean;
  streamSupported?: boolean;
  workspaceSupported?: boolean;
  historySupported?: boolean;
  workspaceName?: string;
  macos: boolean;
  busy: boolean;
  activeJob?: StudioJob | null;
  campaign: CampaignDetail | null;
  campaigns?: CampaignSummary[];
  activePlatform: string;
  savedProviders: ProviderStatus | null;
  onRender: (payload: ChatRender) => void;
}

const exportPlatforms = Object.keys(platforms);

type OpenMenu = null | 'history' | 'export' | 'planner' | 'mention' | 'skill';

function extractMentions(message: string, assets: Library) {
  const matched: { id: string; label: string; kind: '实景素材' | '小礼动作'; url?: string }[] = [];
  const seen = new Set<string>();
  for (const scene of assets.scenes) {
    if ((message.includes(`@${scene.label}`) || message.includes(scene.label)) && !seen.has(`s:${scene.id}`)) {
      seen.add(`s:${scene.id}`);
      matched.push({ id: scene.id, label: scene.label, kind: '实景素材', url: scene.url });
    }
  }
  for (const action of assets.actions) {
    if (message.includes(`@${action.label}`) && !seen.has(`a:${action.id}`)) {
      seen.add(`a:${action.id}`);
      matched.push({ id: action.id, label: action.label, kind: '小礼动作', url: action.url });
    }
  }
  return matched.slice(0, 2);
}

export function ChatStudio({
  initialClip,
  assets,
  portrait,
  personaName = '衢有礼',
  token,
  previewSupported,
  streamSupported = false,
  workspaceSupported = false,
  historySupported = false,
  workspaceName = '',
  macos,
  busy,
  activeJob,
  campaign,
  campaigns = [],
  activePlatform,
  savedProviders,
  onRender,
}: Props) {
  const [state, updateChat] = useState(() => initialClip ?? restoreChat());
  const [undo, setUndo] = useState<ChatState[]>([]);
  const [redo, setRedo] = useState<ChatState[]>([]);
  const [provider, setProvider] = useState<Planner>('local');
  const [agentMode, setAgentMode] = useState<AgentMode>('sandbox');
  const [resumeSession, setResumeSession] = useState(true);
  const [agentModels, setAgentModels] = useState<AgentModels>(restoreAgentModels);
  const [modelCatalog, setModelCatalog] = useState<AgentModelCatalog>(fallbackModelCatalog);
  const [customModelOpen, setCustomModelOpen] = useState(false);
  const [customModelDraft, setCustomModelDraft] = useState('');
  const [customModelError, setCustomModelError] = useState('');
  const [exportSelection, setExportSelection] = useState<string[] | null>(null);
  const [engine, setEngine] = useState<ChatRender['engine']>('local_preview');
  const [status, setStatus] = useState<Connections | null>(null);
  const [scope, setScope] = useState(defaultContext);
  const [pending, setPending] = useState<'check' | 'message' | null>(null);
  const [liveReply, setLiveReply] = useState('');
  const [error, setError] = useState('');
  const [activeRecord, setActiveRecord] = useState<ActiveRecordRef | null>(() => {
    const marker = readActiveRecordMarker();
    return marker && marker !== 'new' ? marker : null;
  });
  const [historyListing, setHistoryListing] = useState<HarnessHistoryListing | null>(null);
  const [historyFilter, setHistoryFilter] = useState<'all' | Planner>('all');
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState('');

  // ChatCut workspace interactive UI state
  const [selectedShot, setSelectedShot] = useState(0);
  const [playhead, setPlayhead] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [openMenu, setOpenMenu] = useState<OpenMenu>(null);
  const [mobilePane, setMobilePane] = useState<'chat' | 'stage'>('chat');
  const [editingTitle, setEditingTitle] = useState(false);
  const [skill, setSkill] = useState<Skill>('auto');
  const [skillIndex, setSkillIndex] = useState(0);
  const slash = skillInput(state.input);
  const options = slash?.options ?? skillIds;
  const [mentionFilter, setMentionFilter] = useState('');
  const [copiedTurn, setCopiedTurn] = useState<number | null>(null);
  const [feedback, setFeedback] = useState<Record<number, 'up' | 'down' | null>>({});
  const [savedTurns, setSavedTurns] = useState<Record<number, boolean>>({});

  const inputRef = useRef<HTMLTextAreaElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const rafRef = useRef<number | null>(null);
  const lastTickRef = useRef<number>(0);
  const lastSyncedKeyRef = useRef<string>('');

  const { draft, turns, platform } = state;
  const selectedPlatforms = exportSelection ?? [platform];
  const issue = draft ? draftIssue(draft) : '';
  const disabled = busy || !!pending;
  const online = provider !== 'local';
  const onlineProvider: OnlinePlanner | null = online ? provider : null;
  const effectiveMode: AgentMode = online && workspaceSupported ? agentMode : 'sandbox';
  const savedSessionId = onlineProvider ? (state.sessions?.[onlineProvider] ?? '') : '';
  const activeSessionId = effectiveMode !== 'sandbox' && resumeSession ? savedSessionId : '';
  const activeRecordIdForPayload = activeRecord && activeRecord.provider === provider ? activeRecord.recordId : undefined;
  const activeModel = onlineProvider ? normalizeAgentModel(agentModels[onlineProvider]) : '';
  const activeModelOptions = onlineProvider ? modelCatalog[onlineProvider] : [];
  const activeModelIsCustom = Boolean(activeModel && !activeModelOptions.some(item => item.id === activeModel));
  const payload = {
    ...planPayload(state, provider, scope, activeModel, {
      mode: effectiveMode,
      sessionId: activeSessionId,
      recordId: activeRecordIdForPayload,
    }),
    skill,
  };
  const needsRestart = online && !previewSupported;
  const canSend = !slash && !disabled && !needsRestart && !!payload.message && !(payload.draft && issue);

  const source = campaign?.platforms[activePlatform];
  const fromBoard =
    source?.board && Object.hasOwn(platforms, activePlatform)
      ? cleanDraft({ title: source.script.title.slice(0, 30), shots: source.board.shots })
      : null;

  const timeline = useMemo(() => {
    if (!draft) return { clips: [], totalDuration: 10.2, sfx: [] };
    return buildTimelineClips(draft, assets);
  }, [draft, assets]);

  const effectiveTotal = draft ? timeline.totalDuration : 10.2;
  const safeSelectedShot = draft ? Math.min(selectedShot, Math.max(0, draft.shots.length - 1)) : 0;
  const safePlayhead = playhead > effectiveTotal ? 0 : playhead;
  const activePlayShot = useMemo(
    () => (draft ? activeShotAtTime(timeline.clips, safePlayhead) : 0),
    [draft, timeline.clips, safePlayhead],
  );

  // Persist chat to sessionStorage
  useEffect(() => {
    try {
      const stored: ChatState = {
        ...state,
        turns: state.turns.map(t => (t.trace ? { ...t, trace: compactTraceForStorage(t.trace) } : t)),
      };
      sessionStorage.setItem(CHAT_KEY, JSON.stringify(stored));
    } catch {
      /* storage optional */
    }
  }, [state]);

  // Persist selected CLI models to localStorage
  useEffect(() => {
    saveAgentModels(agentModels);
  }, [agentModels]);

  // Load live CLI model lists from local studio when available
  useEffect(() => {
    if (!previewSupported) return;
    let cancelled = false;
    void fetchPlannerModels(token)
      .then(catalog => {
        if (cancelled || !catalog) return;
        setModelCatalog({
          claude: catalog.claude?.length ? catalog.claude : fallbackModelCatalog.claude,
          codex: catalog.codex?.length ? catalog.codex : fallbackModelCatalog.codex,
        });
      })
      .catch(() => {
        /* Fallback catalog stays active when offline or on an older server. */
      });
    return () => {
      cancelled = true;
    };
  }, [previewSupported, token]);

  // Scroll chat log to bottom on new turns
  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [turns, pending, liveReply]);

  useEffect(() => () => { abortRef.current?.abort(); }, []);

  // Load persisted harness history from the project folder on mount
  useEffect(() => {
    if (!historySupported) return;
    let cancelled = false;
    async function bootHistory() {
      setHistoryLoading(true);
      setHistoryError('');
      try {
        const listing = await fetchChatHistory(undefined, token);
        if (cancelled) return;
        setHistoryListing(listing);
        if (initialClip) return;
        const marker = readActiveRecordMarker();
        if (marker === 'new') return;
        const target =
          marker && listing.records.some(r => r.provider === marker.provider && r.record_id === marker.recordId)
            ? marker
            : state.turns.length === 0 && !state.draft && listing.records.length > 0
              ? { provider: listing.records[0].provider, recordId: listing.records[0].record_id }
              : null;
        if (!target) return;
        const detail = await fetchChatHistoryRecord(target.provider, target.recordId, token);
        if (cancelled) return;
        const nextRef: ActiveRecordRef = {
          provider: detail.provider,
          recordId: detail.record_id,
          filePath: detail.file_path,
        };
        setProvider(detail.provider);
        if (detail.provider !== 'local' && detail.mode) {
          setAgentMode(normalizeAgentMode(detail.mode));
        }
        const hydrated = hydrateRecordToChatState(detail);
        lastSyncedKeyRef.current = `${nextRef.provider}:${nextRef.recordId}:${hydrated.platform}:${JSON.stringify(hydrated.draft)}`;
        setActiveRecord(nextRef);
        writeActiveRecordMarker(nextRef);
        updateChat(hydrated);
      } catch (e) {
        if (!cancelled) setHistoryError(e instanceof Error ? e.message : '读取本机历史记录失败');
      } finally {
        if (!cancelled) setHistoryLoading(false);
      }
    }
    void bootHistory();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [historySupported, token]);

  // Refresh history listing whenever the history menu opens
  useEffect(() => {
    if (openMenu !== 'history' || !historySupported) return;
    void refreshHistory();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openMenu, historySupported]);

  // Persist manual draft or platform edits back to the active harness history file
  useEffect(() => {
    if (!historySupported || !activeRecord || pending || !draft || issue) return;
    const cleaned = cleanDraft(draft);
    const key = `${activeRecord.provider}:${activeRecord.recordId}:${platform}:${JSON.stringify(cleaned)}`;
    if (key === lastSyncedKeyRef.current) return;
    const timer = window.setTimeout(() => {
      lastSyncedKeyRef.current = key;
      void updateChatHistoryRecord(
        {
          provider: activeRecord.provider,
          record_id: activeRecord.recordId,
          draft: cleaned,
          platform,
        },
        token,
      ).catch(() => {
        /* Non-blocking background sync */
      });
    }, 600);
    return () => window.clearTimeout(timer);
  }, [historySupported, activeRecord, pending, draft, platform, issue, token]);

  // Close popovers on Escape & toggle play on Space
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpenMenu(null);
        setEditingTitle(false);
      }
      const tag = (e.target as HTMLElement | null)?.tagName;
      const inField = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';
      if (!inField && tag !== 'BUTTON' && e.code === 'Space' && !e.metaKey && !e.ctrlKey && !e.altKey) {
        e.preventDefault();
        setPlaying(prev => !prev);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  // Smooth playback loop
  useEffect(() => {
    if (!playing) {
      if (rafRef.current != null) cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
      return;
    }
    lastTickRef.current = performance.now();
    const step = (now: number) => {
      const dt = (now - lastTickRef.current) / 1000;
      lastTickRef.current = now;
      setPlayhead(prev => {
        const next = prev + dt;
        if (next >= effectiveTotal) {
          setPlaying(false);
          return effectiveTotal;
        }
        return next;
      });
      rafRef.current = requestAnimationFrame(step);
    };
    rafRef.current = requestAnimationFrame(step);
    return () => {
      if (rafRef.current != null) cancelAnimationFrame(rafRef.current);
    };
  }, [playing, effectiveTotal]);

  function checkpoint() {
    setUndo(previous => [...previous.slice(-14), state]);
    setRedo([]);
  }

  function handleUndo() {
    if (!undo.length || disabled) return;
    const prev = undo[undo.length - 1];
    setRedo(r => [...r.slice(-14), state]);
    setUndo(undo.slice(0, -1));
    updateChat(prev);
    setError('');
  }

  function handleRedo() {
    if (!redo.length || disabled) return;
    const next = redo[redo.length - 1];
    setUndo(u => [...u.slice(-14), state]);
    setRedo(redo.slice(0, -1));
    updateChat(next);
    setError('');
  }

  function suggest(text: string) {
    updateChat({ ...state, input: text });
    setMobilePane('chat');
    requestAnimationFrame(() => inputRef.current?.focus());
  }

  function handleTogglePlay() {
    if (!playing && safePlayhead >= effectiveTotal - 0.05) {
      setPlayhead(0);
    }
    setPlaying(prev => !prev);
  }

  function handleAddShot() {
    if (!draft || draft.shots.length >= 8 || disabled) return;
    checkpoint();
    const base = draft.shots[draft.shots.length - 1];
    const nextShots = [...draft.shots, { ...base, text: '' }];
    updateChat({ ...state, draft: { ...draft, shots: nextShots } });
    setSelectedShot(nextShots.length - 1);
    setInspectorOpen(true);
  }

  function insertMention(label: string) {
    const current = state.input;
    const cleaned = current.replace(/@[^\s@]*$/, '');
    const spacer = cleaned && !cleaned.endsWith(' ') ? ' ' : '';
    updateChat({ ...state, input: `${cleaned}${spacer}@${label} ` });
    setOpenMenu(null);
    setMentionFilter('');
    requestAnimationFrame(() => inputRef.current?.focus());
  }

  function chooseSkill(id: Skill) {
    setSkill(id);
    if (slash) updateChat({ ...state, input: '' });
    setOpenMenu(null);
    requestAnimationFrame(() => inputRef.current?.focus());
  }

  function handleInputChange(value: string) {
    const input = skillInput(value);
    if (input?.command) {
      setSkill(input.command.id);
      value = input.command.message;
    } else if (input) {
      updateChat({ ...state, input: value });
      setSkillIndex(0);
      setOpenMenu('skill');
      return;
    }
    if (openMenu === 'skill') setOpenMenu(null);
    updateChat({ ...state, input: value });
    const match = value.match(/@([^\s@]{0,16})$/);
    if (match) {
      setMentionFilter(match[1]);
      setOpenMenu('mention');
    } else if (openMenu === 'mention') {
      setOpenMenu(null);
      setMentionFilter('');
    }
  }

  function selectAgentModel(target: OnlinePlanner, nextModel: string) {
    const cleaned = normalizeAgentModel(nextModel);
    setAgentModels(prev => ({ ...prev, [target]: cleaned }));
    setError('');
    setCustomModelError('');
  }

  function applyCustomModel() {
    if (!onlineProvider) return;
    const cleaned = normalizeAgentModel(customModelDraft);
    if (!isValidAgentModel(cleaned)) {
      setCustomModelError('模型名仅支持字母、数字及常见分隔符，且不能以 - 开头。');
      return;
    }
    selectAgentModel(onlineProvider, cleaned);
    setCustomModelOpen(false);
    setCustomModelDraft('');
  }

  async function detect() {
    setPending('check');
    setError('');
    try {
      const [nextStatus, nextCatalog] = await Promise.all([
        checkPlanners(token),
        fetchPlannerModels(token).catch(() => null),
      ]);
      setStatus(nextStatus);
      if (nextCatalog) {
        setModelCatalog({
          claude: nextCatalog.claude?.length ? nextCatalog.claude : fallbackModelCatalog.claude,
          codex: nextCatalog.codex?.length ? nextCatalog.codex : fallbackModelCatalog.codex,
        });
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : '未能检测本机 CLI。');
    } finally {
      setPending(null);
    }
  }

  async function send(overrideMessage?: string) {
    const nextState = overrideMessage === undefined ? state : { ...state, input: overrideMessage };
    const nextPayload = overrideMessage === undefined ? payload : { ...payload, message: overrideMessage.trim() };
    if ((overrideMessage === undefined && slash) || disabled || abortRef.current || needsRestart || !nextPayload.message || (nextPayload.draft && issue)) return;
    if (overrideMessage !== undefined) updateChat(nextState);

    const controller = new AbortController();
    abortRef.current = controller;
    setPending('message');
    setError('');
    setOpenMenu(null);
    try {
      // Keep the server's payload consistency check within the same send action.
      const fingerprint = online ? (await previewShots(nextPayload, token)).fingerprint : undefined;
      if (controller.signal.aborted) return;
      const response = online && streamSupported
        ? await streamShots(nextPayload, token, fingerprint, createReplyStream(setLiveReply), controller.signal)
        : await planShots(nextPayload, token, fingerprint);
      if (controller.signal.aborted) return;
      checkpoint();
      const nextChat = applyReply(nextState, provider, response, activeModel, effectiveMode);
      updateChat(nextChat);
      if (response.history?.record_id) {
        const nextRef: ActiveRecordRef = {
          provider: response.history.provider,
          recordId: response.history.record_id,
          filePath: response.history.file_path,
        };
        lastSyncedKeyRef.current = `${nextRef.provider}:${nextRef.recordId}:${nextChat.platform}:${JSON.stringify(nextChat.draft)}`;
        setActiveRecord(nextRef);
        writeActiveRecordMarker(nextRef);
        if (historySupported) void refreshHistory();
      }
      setSkill('auto');
    } catch (e) {
      if (!controller.signal.aborted) setError(e instanceof Error ? e.message : '本轮未完成，原稿已保留。');
    } finally {
      abortRef.current = null;
      setLiveReply('');
      setPending(null);
    }
  }

  async function refreshHistory() {
    if (!historySupported) return;
    setHistoryLoading(true);
    setHistoryError('');
    try {
      const listing = await fetchChatHistory(undefined, token);
      setHistoryListing(listing);
    } catch (e) {
      setHistoryError(e instanceof Error ? e.message : '读取本机历史记录失败');
    } finally {
      setHistoryLoading(false);
    }
  }

  async function handleSelectHistoryRecord(summary: HarnessHistorySummary) {
    if (disabled) return;
    setHistoryLoading(true);
    setHistoryError('');
    try {
      const detail = await fetchChatHistoryRecord(summary.provider, summary.record_id, token);
      const nextRef: ActiveRecordRef = {
        provider: detail.provider,
        recordId: detail.record_id,
        filePath: detail.file_path ?? summary.file_path,
      };
      const hydrated = hydrateRecordToChatState(detail);
      lastSyncedKeyRef.current = `${nextRef.provider}:${nextRef.recordId}:${hydrated.platform}:${JSON.stringify(hydrated.draft)}`;
      setUndo([]);
      setRedo([]);
      setProvider(detail.provider);
      if (detail.provider !== 'local') {
        setAgentMode(normalizeAgentMode(detail.mode));
      }
      setActiveRecord(nextRef);
      writeActiveRecordMarker(nextRef);
      updateChat(hydrated);
      setSkill('auto');
      setError('');
      setPlaying(false);
      setPlayhead(0);
      setOpenMenu(null);
    } catch (e) {
      setHistoryError(e instanceof Error ? e.message : '加载历史会话失败');
    } finally {
      setHistoryLoading(false);
    }
  }

  async function handleDeleteHistoryRecord(e: React.MouseEvent, summary: HarnessHistorySummary) {
    e.stopPropagation();
    if (disabled) return;
    setHistoryError('');
    try {
      await deleteChatHistoryRecord(summary.provider, summary.record_id, token);
      setHistoryListing(prev => {
        if (!prev) return prev;
        const nextRecords = prev.records.filter(
          item => !(item.provider === summary.provider && item.record_id === summary.record_id),
        );
        return {
          ...prev,
          counts: {
            ...prev.counts,
            [summary.provider]: Math.max(0, (prev.counts[summary.provider] ?? 1) - 1),
          },
          records: nextRecords,
        };
      });
      if (activeRecord?.provider === summary.provider && activeRecord.recordId === summary.record_id) {
        setActiveRecord(null);
        writeActiveRecordMarker('new');
        lastSyncedKeyRef.current = '';
      }
    } catch (err) {
      setHistoryError(err instanceof Error ? err.message : '删除历史会话失败');
    }
  }

  function handleResetChat() {
    checkpoint();
    updateChat(emptyChat);
    setActiveRecord(null);
    writeActiveRecordMarker('new');
    lastSyncedKeyRef.current = '';
    setSkill('auto');
    setError('');
    setProvider('local');
    setAgentMode('sandbox');
    setEngine('local_preview');
    setScope(defaultContext);
    setPlaying(false);
    setPlayhead(0);
    setInspectorOpen(false);
    setOpenMenu(null);
  }

  function resetNativeSession(target: OnlinePlanner) {
    updateChat({
      ...state,
      sessions: { ...(state.sessions ?? defaultAgentSessions), [target]: '' },
    });
    if (historySupported && activeRecord && activeRecord.provider === target) {
      void updateChatHistoryRecord(
        { provider: target, record_id: activeRecord.recordId, cli_session_id: '' },
        token,
      ).catch(() => {});
    }
    setError('');
  }

  function handleCopy(index: number, text: string) {
    navigator.clipboard?.writeText(text).catch(() => {});
    setCopiedTurn(index);
    window.setTimeout(() => setCopiedTurn(prev => (prev === index ? null : prev)), 1500);
  }

  const filteredScenes = useMemo(() => {
    const q = mentionFilter.trim().toLowerCase();
    if (!q) return assets.scenes;
    return assets.scenes.filter(s => s.label.toLowerCase().includes(q) || s.id.toLowerCase().includes(q));
  }, [assets.scenes, mentionFilter]);

  const filteredActions = useMemo(() => {
    const q = mentionFilter.trim().toLowerCase();
    if (!q) return assets.actions;
    return assets.actions.filter(a => a.label.toLowerCase().includes(q) || a.id.toLowerCase().includes(q));
  }, [assets.actions, mentionFilter]);

  const filteredHistoryRecords = useMemo(() => {
    const all = historyListing?.records ?? [];
    if (historyFilter === 'all') return all;
    return all.filter(item => item.provider === historyFilter);
  }, [historyListing, historyFilter]);

  const totalHistoryCount = historyListing
    ? (historyListing.counts.claude ?? 0) + (historyListing.counts.codex ?? 0) + (historyListing.counts.local ?? 0)
    : 0;

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-hidden bg-background text-foreground">
      {/* Click-outside backdrop for popovers */}
      {openMenu && (
        <div
          aria-hidden="true"
          className="fixed inset-0 z-30"
          onClick={() => setOpenMenu(null)}
        />
      )}

      {/* Editor Sub-Header Bar (Monochrome ChatCut toolbar) */}
      <div className="relative z-40 flex h-11 shrink-0 items-center justify-between border-b border-border bg-background px-3.5">
        {/* Left: Mobile switcher + Project Title */}
        <div className="flex min-w-0 items-center gap-2.5">
          <div className="flex items-center rounded-lg border border-border bg-muted p-0.5 lg:hidden">
            <button
              type="button"
              onClick={() => setMobilePane('chat')}
              className={`rounded-md px-2.5 py-0.5 text-[11px] font-medium ${mobilePane === 'chat' ? 'bg-background text-foreground shadow-xs' : 'text-muted-foreground'}`}
            >
              对话
            </button>
            <button
              type="button"
              onClick={() => setMobilePane('stage')}
              className={`rounded-md px-2.5 py-0.5 text-[11px] font-medium ${mobilePane === 'stage' ? 'bg-background text-foreground shadow-xs' : 'text-muted-foreground'}`}
            >
              画布
            </button>
          </div>

          <div className="flex min-w-0 items-center gap-1.5">
            <span className="hidden text-xs font-medium text-muted-foreground sm:inline">
              {personaName}
            </span>
            <span className="hidden text-muted-foreground/40 sm:inline">/</span>
            {draft && editingTitle ? (
              <input
                autoFocus
                aria-label="片名"
                value={draft.title}
                maxLength={30}
                onFocus={checkpoint}
                onBlur={() => setEditingTitle(false)}
                onKeyDown={e => {
                  if (e.key === 'Enter') setEditingTitle(false);
                }}
                onChange={e => updateChat({ ...state, draft: { ...draft, title: e.target.value } })}
                className="w-44 rounded-md border border-foreground bg-background px-2 py-0.5 text-[13px] font-medium text-foreground outline-none sm:w-56"
              />
            ) : (
              <button
                type="button"
                disabled={!draft || disabled}
                onClick={() => draft && setEditingTitle(true)}
                title={draft ? '点击修改片名' : undefined}
                className="max-w-[180px] truncate rounded-md px-1.5 py-0.5 text-[13px] font-medium text-foreground transition-colors hover:bg-muted disabled:cursor-default disabled:hover:bg-transparent sm:max-w-[280px]"
              >
                {draft ? draft.title : '文旅短片剪辑'}
              </button>
            )}

            {activeJob?.status === 'running' && (
              <span className="inline-flex items-center gap-1 rounded-full border border-border bg-muted px-2 py-0.5 text-[11px] font-medium text-foreground">
                <Loader2 className="size-3 animate-spin" />
                <span className="hidden sm:inline">正在出片</span>
              </span>
            )}
          </div>
        </div>

        {/* Right: Undo, Redo, History, Inspector Toggle, Export CTA */}
        <div className="flex items-center gap-1 sm:gap-1.5">
          <button
            type="button"
            disabled={!undo.length || disabled}
            onClick={handleUndo}
            aria-label="撤回"
            title="撤回"
            className="flex size-7.5 cursor-pointer items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:cursor-not-allowed disabled:opacity-35"
          >
            <Undo2 className="size-[15px]" strokeWidth={1.75} />
          </button>
          <button
            type="button"
            disabled={!redo.length || disabled}
            onClick={handleRedo}
            aria-label="重做"
            title="重做"
            className="flex size-7.5 cursor-pointer items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:cursor-not-allowed disabled:opacity-35"
          >
            <Redo2 className="size-[15px]" strokeWidth={1.75} />
          </button>

          <WorksVideoImport campaigns={campaigns} token={token} />

          {/* History & Session Popover */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setOpenMenu(m => (m === 'history' ? null : 'history'))}
              aria-label="会话与历史操作"
              title={historySupported ? `本机 Harness 历史记录（${totalHistoryCount} 条）` : '会话记录与工具'}
              className={`relative flex h-7.5 cursor-pointer items-center justify-center gap-1 rounded-md px-1.5 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground ${
                openMenu === 'history' ? 'bg-muted text-foreground' : ''
              }`}
            >
              <History className="size-[15px]" strokeWidth={1.75} />
              {historySupported && totalHistoryCount > 0 && (
                <span className="rounded bg-muted px-1 py-0.25 text-[10px] font-medium text-foreground">
                  {totalHistoryCount}
                </span>
              )}
            </button>

            {openMenu === 'history' && (
              <div className="absolute top-9 right-0 z-50 w-80 sm:w-96 space-y-2.5 rounded-xl border border-border bg-popover p-3 text-xs text-popover-foreground shadow-xl">
                <div className="flex items-center justify-between gap-2 border-b border-border pb-2">
                  <div className="min-w-0">
                    <div className="font-semibold text-foreground">本机 Harness 历史记录</div>
                    <div className="mt-0.5 flex items-center gap-1 truncate font-mono text-[10.5px] text-muted-foreground">
                      <FolderOpen className="size-3 shrink-0" />
                      <span className="truncate">{historyListing?.history_dir ?? 'harness_history'}/</span>
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-1">
                    {historySupported && (
                      <button
                        type="button"
                        disabled={historyLoading}
                        onClick={() => void refreshHistory()}
                        aria-label="刷新历史记录"
                        title="重新扫描项目目录"
                        className="flex size-6.5 cursor-pointer items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-45"
                      >
                        <RefreshCw className={`size-3.5 ${historyLoading ? 'animate-spin' : ''}`} />
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={disabled}
                      onClick={handleResetChat}
                      className="inline-flex h-6.5 cursor-pointer items-center gap-1 rounded-md border border-border bg-muted px-2 text-[11px] font-medium text-foreground transition-colors hover:bg-neutral-200 disabled:opacity-45 dark:hover:bg-neutral-700"
                    >
                      <Plus className="size-3" />
                      新对话
                    </button>
                  </div>
                </div>

                {historySupported ? (
                  <>
                    {/* Per-harness filter tabs */}
                    <div role="tablist" aria-label="按 Harness 筛选历史" className="grid grid-cols-4 gap-1 rounded-lg bg-muted p-0.5">
                      {([
                        { key: 'all' as const, label: '全部', count: totalHistoryCount },
                        { key: 'claude' as const, label: 'Claude', count: historyListing?.counts.claude ?? 0 },
                        { key: 'codex' as const, label: 'Codex', count: historyListing?.counts.codex ?? 0 },
                        { key: 'local' as const, label: '本地', count: historyListing?.counts.local ?? 0 },
                      ]).map(tab => (
                        <button
                          key={tab.key}
                          type="button"
                          role="tab"
                          aria-selected={historyFilter === tab.key}
                          onClick={() => setHistoryFilter(tab.key)}
                          className={`cursor-pointer rounded-md px-1.5 py-1 text-[11px] font-medium transition-colors ${
                            historyFilter === tab.key
                              ? 'bg-background text-foreground shadow-2xs'
                              : 'text-muted-foreground hover:text-foreground'
                          }`}
                        >
                          {tab.label}
                          <span className="ml-1 text-[10px] opacity-70">{tab.count}</span>
                        </button>
                      ))}
                    </div>

                    {historyError && (
                      <p role="alert" className="rounded-lg border border-destructive/20 bg-destructive/10 px-2.5 py-1.5 text-[11px] text-destructive-foreground">
                        {historyError}
                      </p>
                    )}

                    <div className="max-h-72 space-y-1 overflow-y-auto pr-0.5">
                      {historyLoading && !historyListing ? (
                        <div className="flex items-center justify-center gap-2 py-6 text-muted-foreground">
                          <Loader2 className="size-3.5 animate-spin" />
                          <span>正在读取本机记录…</span>
                        </div>
                      ) : filteredHistoryRecords.length === 0 ? (
                        <div className="rounded-lg border border-dashed border-border px-3 py-5 text-center text-[11px] leading-5 text-muted-foreground">
                          {historyFilter === 'all'
                            ? '暂无已保存会话。发送首条消息后会自动写入 harness_history/<harness>/ 目录，下次启动自动读取。'
                            : `harness_history/${historyFilter}/ 目录下暂无记录。`}
                        </div>
                      ) : (
                        filteredHistoryRecords.map(rec => {
                          const isActive =
                            activeRecord?.provider === rec.provider && activeRecord.recordId === rec.record_id;
                          return (
                            <div
                              key={`${rec.provider}-${rec.record_id}`}
                              role="button"
                              tabIndex={0}
                              onClick={() => void handleSelectHistoryRecord(rec)}
                              onKeyDown={e => {
                                if (e.key === 'Enter' || e.key === ' ') {
                                  e.preventDefault();
                                  void handleSelectHistoryRecord(rec);
                                }
                              }}
                              className={`group flex cursor-pointer items-start justify-between gap-2 rounded-lg border px-2.5 py-2 transition-colors ${
                                isActive
                                  ? 'border-foreground/40 bg-muted/80'
                                  : 'border-transparent hover:border-border hover:bg-muted/50'
                              }`}
                            >
                              <div className="min-w-0 flex-1 space-y-1">
                                <div className="flex items-center gap-1.5">
                                  <span className="truncate font-medium text-foreground">
                                    {rec.title || '未命名会话'}
                                  </span>
                                  {isActive && (
                                    <span className="shrink-0 rounded bg-primary/15 px-1 py-0.25 text-[9.5px] font-medium text-primary">
                                      当前
                                    </span>
                                  )}
                                </div>
                                <div className="flex flex-wrap items-center gap-1.5 text-[10.5px] text-muted-foreground">
                                  <span className="rounded border border-border/80 bg-background px-1 py-0.25 text-[10px] font-medium text-foreground">
                                    {planners[rec.provider]}
                                  </span>
                                  {rec.provider !== 'local' && rec.mode && rec.mode !== 'sandbox' && (
                                    <span className="rounded bg-blue-500/10 px-1 py-0.25 text-[10px] text-blue-700 dark:text-blue-300">
                                      {agentModes[rec.mode].short}
                                    </span>
                                  )}
                                  <span>{rec.turn_count} 轮</span>
                                  {rec.shot_count > 0 && <span>· {rec.shot_count} 镜</span>}
                                  {rec.updated_at > 0 && <span>· {formatHistoryTime(rec.updated_at)}</span>}
                                </div>
                                {rec.last_prompt && (
                                  <p className="truncate text-[11px] text-muted-foreground">
                                    {rec.last_prompt}
                                  </p>
                                )}
                              </div>
                              <button
                                type="button"
                                disabled={disabled}
                                onClick={e => void handleDeleteHistoryRecord(e, rec)}
                                aria-label={`删除记录 ${rec.title}`}
                                title="删除此本机记录文件"
                                className="mt-0.5 flex size-6 shrink-0 cursor-pointer items-center justify-center rounded-md text-muted-foreground opacity-60 transition-opacity hover:bg-destructive/15 hover:text-destructive group-hover:opacity-100 disabled:opacity-30"
                              >
                                <Trash2 className="size-3.5" />
                              </button>
                            </div>
                          );
                        })
                      )}
                    </div>

                    {activeRecord?.filePath && (
                      <div className="truncate rounded-md bg-muted/60 px-2 py-1 font-mono text-[10px] text-muted-foreground" title={activeRecord.filePath}>
                        当前文件：{activeRecord.filePath}
                      </div>
                    )}
                  </>
                ) : (
                  <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                    <span>当前会话</span>
                    <span>
                      {turns.length} 轮对话 · {undo.length} 步可撤回
                    </span>
                  </div>
                )}

                {fromBoard && !draftIssue(fromBoard) && (
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => {
                      checkpoint();
                      updateChat({ ...state, draft: fromBoard, platform: activePlatform });
                      setOpenMenu(null);
                    }}
                    className="flex w-full cursor-pointer items-center gap-2 rounded-lg border border-border bg-background px-2.5 py-2 text-left text-foreground transition-colors hover:border-foreground/40 hover:bg-muted/50"
                  >
                    <Clapperboard className="size-3.5 shrink-0" />
                    <span className="truncate">沿用分镜：{fromBoard.title}</span>
                  </button>
                )}
              </div>
            )}
          </div>

          {/* Layout / Inspector Toggle */}
          <button
            type="button"
            disabled={!draft}
            onClick={() => setInspectorOpen(v => !v)}
            aria-label={inspectorOpen ? '切换多镜画布视图' : '打开单镜微调面板'}
            title={inspectorOpen ? '返回多镜预览画布' : '打开单镜参数微调'}
            className={`flex size-7.5 cursor-pointer items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:cursor-not-allowed disabled:opacity-35 ${
              inspectorOpen && draft ? 'bg-muted text-foreground' : ''
            }`}
          >
            <PanelRight className="size-[15px]" strokeWidth={1.75} />
          </button>

          {/* Export CTA & Popover */}
          <div className="relative ml-1">
            <button
              type="button"
              onClick={() => setOpenMenu(m => (m === 'export' ? null : 'export'))}
              className="flex h-7.5 cursor-pointer items-center gap-1.5 rounded-md bg-primary px-3.5 text-[12.5px] font-medium text-primary-foreground shadow-xs transition-colors hover:bg-primary/90 active:translate-y-px"
            >
              <span>{busy ? '出片中…' : '导出'}</span>
            </button>

            {openMenu === 'export' && (
              <div className="absolute top-9 right-0 z-50 max-h-[calc(100dvh-7rem)] w-84 max-w-[calc(100vw-2rem)] space-y-3 overflow-y-auto rounded-xl border border-border bg-popover p-4 text-xs text-popover-foreground shadow-xl">
                <div className="flex items-center justify-between border-b border-border pb-2.5">
                  <span className="text-[13px] font-semibold text-foreground">导出衢有礼短片</span>
                  <button
                    type="button"
                    onClick={() => setOpenMenu(null)}
                    aria-label="关闭导出面板"
                    className="cursor-pointer rounded p-0.5 text-muted-foreground hover:bg-muted hover:text-foreground"
                  >
                    <X className="size-3.5" />
                  </button>
                </div>

                {!draft ? (
                  <p className="leading-relaxed text-muted-foreground">
                    先在左侧对话区告诉小礼想拍哪一站，或在画布选择一条方向起稿，生成分镜后即可选择本机或云端出片。
                  </p>
                ) : (
                  <>
                    <div className="rounded-lg border border-border bg-muted/50 px-3 py-2">
                      <div className="font-medium text-foreground">{draft.title || '未命名短片'}</div>
                      <div className="mt-0.5 text-[11px] text-muted-foreground">
                        {draft.shots.length} 镜 · 预计 {Math.ceil(timeline.totalDuration)} 秒
                      </div>
                    </div>

                    <fieldset disabled={disabled} className="space-y-1.5">
                      <legend className="text-[11px] font-medium text-muted-foreground">发布平台与画幅（可多选）</legend>
                      <div className="grid grid-cols-2 gap-1.5">
                        {exportPlatforms.map(key => (
                          <label key={key} className="flex cursor-pointer items-center gap-2 rounded-md border border-input bg-background px-2 py-1.5 has-checked:border-ring has-disabled:cursor-not-allowed has-disabled:opacity-50">
                            <input type="checkbox" className="shrink-0 accent-primary focus-visible:outline-2 focus-visible:outline-ring"
                              checked={selectedPlatforms.includes(key)} onChange={e => {
                                const checked = e.target.checked;
                                setExportSelection(previous => exportPlatforms.filter(id => id === key
                                  ? checked : (previous ?? [platform]).includes(id)));
                              }} />
                            {platforms[key]}
                          </label>
                        ))}
                      </div>
                    </fieldset>

                    <label className="block space-y-1">
                      <span className="text-[11px] font-medium text-muted-foreground">出片引擎</span>
                      <select
                        aria-label="出片引擎"
                        disabled={disabled}
                        value={engine}
                        onChange={e => setEngine(e.target.value as ChatRender['engine'])}
                        className="w-full rounded-lg border border-input bg-background px-2.5 py-1.5 text-[12.5px] text-foreground outline-none focus:border-foreground"
                      >
                        <option value="local_preview">有声预览 · 不同步口型</option>
                        <option value="cloud_film" disabled={!macos}>云端精剪 · 自选模型</option>
                        <option value="wav2lip">Wav2Lip · 内部评估</option>
                      </select>
                    </label>

                    {issue && (
                      <p role="alert" className="rounded-lg border border-destructive/20 bg-destructive/10 px-2.5 py-1.5 text-destructive-foreground">
                        {issue}
                      </p>
                    )}

                    {activeJob?.kind === 'chat' && activeJob.status === 'running' && (
                      <p role="status" className="text-muted-foreground">{activeJob.note}</p>
                    )}

                    {activeJob && activeJob.status === 'failed' && activeJob.error && (
                      <p role="alert" className="rounded-lg border border-destructive/20 bg-destructive/10 px-2.5 py-1.5 text-destructive-foreground">
                        {activeJob.note}：{activeJob.error}
                      </p>
                    )}

                    {engine === 'cloud_film' && macos ? (
                      <CloudFilmOptions draft={draft} assets={assets} disabled={disabled || !!issue}
                        savedProviders={savedProviders} selectedCount={selectedPlatforms.length} allCount={exportPlatforms.length}
                        onSubmit={(cloud, all) => onRender({ draft: cleanDraft(draft),
                          platforms: all ? exportPlatforms : selectedPlatforms, engine: 'cloud_film', cloud })} />
                    ) : (
                      <>
                        <p className="text-[11px] leading-5 text-muted-foreground">
                          {!macos
                            ? '请在 Mac 上打开工坊以生成视频。'
                            : `${engine === 'wav2lip' ? '口型版仅供非商业内部评估。' : ''}各平台按对应画幅在本机生成，成片会进入工坊历史。`}
                        </p>

                        <div className="grid grid-cols-2 gap-2">
                          <button
                            type="button"
                            disabled={!macos || !!issue || disabled || !selectedPlatforms.length}
                            onClick={() => {
                              if (engine !== 'cloud_film') onRender({ draft: cleanDraft(draft), platforms: selectedPlatforms, engine });
                            }}
                            className="flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-primary py-2 text-[12.5px] font-medium text-primary-foreground shadow-xs transition-colors hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-45"
                          >
                            <Clapperboard className="size-3.5" />
                            导出所选（{selectedPlatforms.length}）
                          </button>
                          <button type="button" disabled={!macos || !!issue || disabled}
                            onClick={() => {
                              if (engine !== 'cloud_film') onRender({ draft: cleanDraft(draft), platforms: exportPlatforms, engine });
                            }}
                            className="cursor-pointer rounded-lg border border-input bg-background py-2 text-[12.5px] font-medium hover:bg-muted disabled:cursor-not-allowed disabled:opacity-45">
                            一键导出全平台
                          </button>
                        </div>
                      </>
                    )}
                  </>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Main 2-Column ChatCut Body */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        {/* LEFT CHAT COLUMN: AI Chat Stream & Composer */}
        <aside
          aria-label="对话创作"
          className={`flex min-h-0 w-full flex-col border-r border-border bg-background lg:w-[332px] lg:shrink-0 xl:w-[360px] ${
            mobilePane === 'chat' ? 'flex' : 'hidden lg:flex'
          }`}
        >
          {/* Scrollable Message Log */}
          <div
            ref={logRef}
            role="log"
            aria-label="对话记录"
            className="min-h-0 flex-1 space-y-5 overflow-y-auto px-4 py-4 text-[13.5px] leading-[1.7] text-foreground [overflow-wrap:anywhere]"
          >
            {/* Empty Greeting — ChatCut editorial layout */}
            {!turns.length && pending !== 'message' && (
              <div className="space-y-4">
                <div className="ml-auto max-w-[92%] rounded-[14px] bg-neutral-100 px-3.5 py-3 text-[13px] leading-[1.65] text-foreground dark:bg-neutral-800">
                  <p>
                    我想用「{personaName}」数字人做一组衢州文旅短视频，适配抖音、视频号和小红书。请结合衢州实景，帮我准备三个不同风格的方向。
                  </p>
                  <div className="mt-2.5 flex items-center gap-2.5 rounded-[10px] border border-border bg-background px-2.5 py-2">
                    {portrait ? (
                      <img src={portrait} alt={personaName} className="size-8 shrink-0 rounded-md object-cover object-top" />
                    ) : (
                      <div className="flex size-8 shrink-0 items-center justify-center rounded-md bg-muted text-foreground">
                        <ImageIcon className="size-4" />
                      </div>
                    )}
                    <div className="min-w-0">
                      <div className="truncate text-[11.5px] font-medium text-foreground">
                        {personaName}实景素材库
                      </div>
                      <div className="truncate text-[10.5px] text-muted-foreground">
                        {assets.scenes.length} 处衢州实景 · {assets.actions.length} 组数字人动作
                      </div>
                    </div>
                  </div>
                </div>

                <div className="space-y-2.5">
                  <p>我为这次衢州文旅宣传规划了三个方向：</p>
                  {STARTER_DIRECTIONS.map(dir => (
                    <p key={dir.id}>
                      <strong className="font-semibold text-foreground">{dir.tag}</strong> — {dir.subtitle}
                    </p>
                  ))}
                  <p className="text-muted-foreground">
                    {draft
                      ? '当前拍摄稿已放入右侧画布与时间线，可直接点选镜头微调，或在下方继续对话修改。'
                      : '点击右侧任意方向卡，或选择下方快捷指令立即起稿入轨。'}
                  </p>
                </div>

                {/* Quick Action Pills */}
                <div className="flex flex-wrap gap-1.5 pt-0.5">
                  {[...STARTER_DIRECTIONS, extraStarter].map(dir => (
                    <button
                      key={dir.id}
                      type="button"
                      disabled={disabled}
                      onClick={() => {
                        if (provider === 'local') {
                          void send(dir.prompt);
                        } else {
                          suggest(dir.prompt);
                        }
                      }}
                      className="cursor-pointer rounded-full border border-border bg-background px-3 py-1 text-[12px] font-medium text-foreground shadow-2xs transition-colors hover:border-foreground/40 hover:bg-muted disabled:opacity-50"
                    >
                      {dir.name}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Conversation Turns */}
            {turns.map((t, i) => {
              const mentions = extractMentions(t.message, assets);
              const isLatest = i === turns.length - 1;
              return (
                <div key={i} className="space-y-4">
                  {/* User Bubble */}
                  <div className="ml-auto w-fit max-w-[92%] rounded-[14px] bg-neutral-100 px-3.5 py-3 text-[13.5px] leading-[1.65] text-foreground whitespace-pre-wrap dark:bg-neutral-800">
                    <div>{t.message}</div>
                    {mentions.length > 0 && (
                      <div className="mt-2.5 space-y-1.5">
                        {mentions.map(m => (
                          <div
                            key={`${m.kind}-${m.id}`}
                            className="flex items-center gap-2.5 rounded-[10px] border border-border bg-background px-2.5 py-1.5"
                          >
                            {m.url && m.kind === '实景素材' ? (
                              <img src={m.url} alt={m.label} className="size-7 shrink-0 rounded object-cover" />
                            ) : (
                              <div className="flex size-7 shrink-0 items-center justify-center rounded bg-muted text-foreground">
                                <Sparkles className="size-3.5" />
                              </div>
                            )}
                            <div className="min-w-0">
                              <div className="truncate text-[11.5px] font-medium text-foreground">{m.label}</div>
                              <div className="text-[10px] text-muted-foreground">{m.kind}</div>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Assistant Editorial Response */}
                  <div className="space-y-2.5">
                    <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
                      <span>小礼</span>
                      {t.skill && skills[t.skill] && <span>· {skills[t.skill].label}{t.provider === 'local' && t.skill !== 'storyboard' ? '（本地模板）' : ''}</span>}
                      {draft && isLatest && t.updatedDraft && <span>· 已更新{platforms[platform]}拍摄稿</span>}
                    </div>
                    <div className="space-y-2 whitespace-pre-wrap text-[13.5px] leading-[1.7] text-foreground">
                      {t.reply}
                    </div>

                    {/* Quick Action Pills on Latest Turn */}
                    {isLatest && draft && t.updatedDraft !== false && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        <button
                          type="button"
                          onClick={handleTogglePlay}
                          className="cursor-pointer rounded-full border border-border bg-background px-3 py-1 text-[12px] font-medium text-foreground shadow-2xs transition-colors hover:border-foreground/40 hover:bg-muted"
                        >
                          {playing ? '暂停预览' : '播放预览'}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setInspectorOpen(true);
                            setMobilePane('stage');
                          }}
                          className="cursor-pointer rounded-full border border-border bg-background px-3 py-1 text-[12px] font-medium text-foreground shadow-2xs transition-colors hover:border-foreground/40 hover:bg-muted"
                        >
                          调整字卡
                        </button>
                        <button
                          type="button"
                          disabled={disabled}
                          onClick={() => suggest('再短一点')}
                          className="cursor-pointer rounded-full border border-border bg-background px-3 py-1 text-[12px] font-medium text-foreground shadow-2xs transition-colors hover:border-foreground/40 hover:bg-muted disabled:opacity-50"
                        >
                          再短一点
                        </button>
                        <button
                          type="button"
                          onClick={() => setOpenMenu('export')}
                          className="cursor-pointer rounded-full border border-border bg-background px-3 py-1 text-[12px] font-medium text-foreground shadow-2xs transition-colors hover:border-foreground/40 hover:bg-muted"
                        >
                          导出短片
                        </button>
                      </div>
                    )}

                    {/* Subtle Feedback Row */}
                    <div className="flex items-center gap-1 pt-0.5 text-muted-foreground">
                      <button
                        type="button"
                        onClick={() => handleCopy(i, t.reply)}
                        aria-label="复制回复"
                        title="复制回复"
                        className="flex size-6 cursor-pointer items-center justify-center rounded-md transition-colors hover:bg-muted hover:text-foreground"
                      >
                        {copiedTurn === i ? <Check className="size-3.5 text-foreground" /> : <Copy className="size-3.5" />}
                      </button>
                      <button
                        type="button"
                        onClick={() => setFeedback(f => ({ ...f, [i]: f[i] === 'up' ? null : 'up' }))}
                        aria-label="赞同"
                        className={`flex size-6 cursor-pointer items-center justify-center rounded-md transition-colors hover:bg-muted ${
                          feedback[i] === 'up' ? 'text-foreground' : 'hover:text-foreground'
                        }`}
                      >
                        <ThumbsUp className={`size-3.5 ${feedback[i] === 'up' ? 'fill-current' : ''}`} />
                      </button>
                      <button
                        type="button"
                        onClick={() => setFeedback(f => ({ ...f, [i]: f[i] === 'down' ? null : 'down' }))}
                        aria-label="需改进"
                        className={`flex size-6 cursor-pointer items-center justify-center rounded-md transition-colors hover:bg-muted ${
                          feedback[i] === 'down' ? 'text-foreground' : 'hover:text-foreground'
                        }`}
                      >
                        <ThumbsDown className={`size-3.5 ${feedback[i] === 'down' ? 'fill-current' : ''}`} />
                      </button>
                      <button
                        type="button"
                        onClick={() => setSavedTurns(s => ({ ...s, [i]: !s[i] }))}
                        aria-label="收藏方案"
                        className={`flex size-6 cursor-pointer items-center justify-center rounded-md transition-colors hover:bg-muted ${
                          savedTurns[i] ? 'text-foreground' : 'hover:text-foreground'
                        }`}
                      >
                        <Bookmark className={`size-3.5 ${savedTurns[i] ? 'fill-current' : ''}`} />
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}

            {pending === 'message' && (
              <div className="space-y-2">
                <p className="ml-auto w-fit max-w-[92%] rounded-[14px] bg-muted px-3.5 py-2.5 whitespace-pre-wrap">
                  {payload.message}
                </p>
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  <Loader2 className="size-3.5 animate-spin" />
                  <span role="status">{skill === 'auto' ? '小礼正在回复…' : `${skills[skill].label}处理中…`}</span>
                  {online && streamSupported && <Button size="xs" variant="outline" onClick={() => abortRef.current?.abort()}>停止</Button>}
                </div>
                {liveReply && (
                  <div className="whitespace-pre-wrap text-[13.5px] leading-[1.7] [overflow-wrap:anywhere]">
                    {liveReply}
                  </div>
                )}
              </div>
            )}

            {/* Needs Restart Warning */}
            {needsRestart && (
              <div className="space-y-2 rounded-xl border border-border bg-muted/60 p-3 text-xs leading-5 text-foreground">
                <p role="status">
                  当前工坊后台不支持在线编排校验，在线编排已暂停。请重启工坊并刷新页面，或先改用本地编排。
                </p>
                <Button
                  size="xs"
                  variant="outline"
                  disabled={disabled}
                  onClick={() => {
                    setProvider('local');
                    setError('');
                    inputRef.current?.focus();
                  }}
                >
                  改用本地编排
                </Button>
              </div>
            )}

            {error && (
              <p role="alert" className="rounded-xl border border-destructive/20 bg-destructive/10 px-3 py-2 text-xs text-destructive-foreground">
                {error}
              </p>
            )}
          </div>

          {/* BOTTOM ELEVATED COMPOSER */}
          <div className="relative z-40 shrink-0 px-3.5 pt-2 pb-3.5">
            {openMenu === 'skill' && (
              <SkillMenu options={options} selected={skill} active={skillIndex} online={online} onSelect={chooseSkill} />
            )}
            {/* @ Mention Material Picker Popover */}
            {openMenu === 'mention' && (
              <div className="absolute right-3.5 bottom-[calc(100%-4px)] left-3.5 z-50 max-h-64 overflow-y-auto rounded-xl border border-border bg-popover p-2 text-popover-foreground shadow-xl">
                <div className="mb-1.5 flex items-center justify-between px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                  <span>引用衢州实景与小礼动作</span>
                  <button
                    type="button"
                    onClick={() => setOpenMenu(null)}
                    className="cursor-pointer hover:text-foreground"
                  >
                    <X className="size-3.5" />
                  </button>
                </div>
                {filteredScenes.length > 0 && (
                  <div className="space-y-0.5">
                    <div className="px-2 pt-1 pb-0.5 text-[10px] font-medium text-muted-foreground">衢州实景</div>
                    {filteredScenes.map(scene => (
                      <button
                        key={scene.id}
                        type="button"
                        onClick={() => insertMention(scene.label)}
                        className="flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2 py-1.5 text-left text-xs text-foreground transition-colors hover:bg-muted"
                      >
                        <img src={scene.url} alt="" className="size-7 shrink-0 rounded object-cover" />
                        <div className="min-w-0 flex-1">
                          <div className="truncate font-medium">{scene.label}</div>
                          {scene.description && (
                            <div className="truncate text-[10.5px] text-muted-foreground">{scene.description}</div>
                          )}
                        </div>
                      </button>
                    ))}
                  </div>
                )}
                {filteredActions.length > 0 && (
                  <div className="mt-1.5 space-y-0.5 border-t border-border pt-1.5">
                    <div className="px-2 pb-0.5 text-[10px] font-medium text-muted-foreground">小礼动作</div>
                    {filteredActions.map(action => (
                      <button
                        key={action.id}
                        type="button"
                        onClick={() => insertMention(action.label)}
                        className="flex w-full cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-left text-xs text-foreground transition-colors hover:bg-muted"
                      >
                        <Sparkles className="size-3.5 shrink-0 text-muted-foreground" />
                        <span className="truncate font-medium">{action.label}</span>
                      </button>
                    ))}
                  </div>
                )}
                {filteredScenes.length === 0 && filteredActions.length === 0 && (
                  <p className="px-2 py-3 text-center text-xs text-muted-foreground">没有匹配的素材</p>
                )}
              </div>
            )}

            {/* Planner / Agent Selector Popover */}
            {openMenu === 'planner' && (
              <div className="absolute bottom-[calc(100%-4px)] left-3.5 z-50 w-80 space-y-2.5 rounded-xl border border-border bg-popover p-3 text-xs text-popover-foreground shadow-xl">
                <div className="font-semibold text-foreground">编排设置</div>
                <div className="space-y-1">
                  {(Object.entries(planners) as [Planner, string][]).map(([key, name]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => {
                        setProvider(key);
                        setError('');
                        setCustomModelOpen(false);
                        setCustomModelError('');
                        if (key === 'local') setOpenMenu(null);
                      }}
                      className={`flex w-full cursor-pointer items-center justify-between rounded-lg px-2.5 py-2 text-left transition-colors ${
                        provider === key
                          ? 'bg-muted font-medium text-foreground'
                          : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground'
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <span>{name}</span>
                          {key !== 'local' && agentModels[key] && (
                            <span className="max-w-[130px] truncate rounded bg-background/80 px-1.5 py-0.5 font-mono text-[10px] font-normal text-muted-foreground border border-border/60">
                              {agentModels[key]}
                            </span>
                          )}
                        </div>
                        <div className="text-[10.5px] font-normal text-muted-foreground">
                          {key === 'local'
                            ? '本机规则引擎 · 极速不联网'
                            : workspaceSupported
                              ? '本机原生 CLI · 支持沙箱 / 工作区与会话续接'
                              : '本机 CLI 只读沙箱 · 发送可能消耗额度'}
                        </div>
                      </div>
                      {provider === key && <Check className="size-3.5 shrink-0 text-foreground" />}
                    </button>
                  ))}
                </div>

                {onlineProvider && (
                  <div className="space-y-1.5 border-t border-border pt-2">
                    <div className="flex items-center justify-between">
                      <label htmlFor="agent-model-select" className="font-medium text-foreground">
                        {planners[onlineProvider]} 模型
                      </label>
                      <button
                        type="button"
                        onClick={() => {
                          if (customModelOpen) {
                            setCustomModelOpen(false);
                            setCustomModelError('');
                          } else {
                            setCustomModelDraft(activeModel);
                            setCustomModelError('');
                            setCustomModelOpen(true);
                          }
                        }}
                        className="cursor-pointer text-[11px] font-medium text-primary hover:underline"
                      >
                        {customModelOpen ? '返回预设列表' : '自定义模型 ID'}
                      </button>
                    </div>

                    {customModelOpen ? (
                      <div className="space-y-1.5">
                        <div className="flex items-center gap-1.5">
                          <input
                            type="text"
                            aria-label="自定义模型名称"
                            value={customModelDraft}
                            onChange={e => {
                              setCustomModelDraft(e.target.value);
                              setCustomModelError('');
                            }}
                            onKeyDown={e => {
                              if (e.key === 'Enter') {
                                e.preventDefault();
                                applyCustomModel();
                              }
                            }}
                            placeholder={onlineProvider === 'claude' ? '如 sonnet、claude-opus-5-5' : '如 gpt-6.2-sol、o3'}
                            className="min-w-0 flex-1 rounded-lg border border-border bg-background px-2.5 py-1.5 font-mono text-[11.5px] text-foreground outline-none focus:border-foreground/50"
                          />
                          <Button type="button" size="xs" onClick={applyCustomModel}>
                            应用
                          </Button>
                        </div>
                        {customModelError ? (
                          <p className="text-[10.5px] text-destructive">{customModelError}</p>
                        ) : (
                          <p className="text-[10.5px] text-muted-foreground">留空并应用可恢复 CLI 默认模型</p>
                        )}
                      </div>
                    ) : (
                      <select
                        id="agent-model-select"
                        aria-label="选择智能体模型"
                        value={activeModel}
                        onChange={e => selectAgentModel(onlineProvider, e.target.value)}
                        className="w-full cursor-pointer rounded-lg border border-border bg-background px-2.5 py-1.5 text-[11.5px] text-foreground outline-none focus:border-foreground/50"
                      >
                        <option value="">默认（跟随 {planners[onlineProvider]} CLI 配置）</option>
                        {activeModelOptions.map(opt => (
                          <option key={opt.id} value={opt.id}>
                            {opt.label === opt.id ? opt.id : `${opt.label} (${opt.id})`}
                          </option>
                        ))}
                        {activeModelIsCustom && (
                          <option value={activeModel}>自定义：{activeModel}</option>
                        )}
                      </select>
                    )}
                  </div>
                )}

                {onlineProvider && workspaceSupported && (
                  <div className="space-y-1.5 border-t border-border pt-2">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-foreground">执行权限模式</span>
                      {workspaceName && effectiveMode !== 'sandbox' && (
                        <span className="max-w-[140px] truncate font-mono text-[10px] text-muted-foreground">
                          {workspaceName}
                        </span>
                      )}
                    </div>
                    <div role="radiogroup" aria-label="Agent 执行模式" className="grid grid-cols-3 gap-1 rounded-lg bg-muted p-1">
                      {(['sandbox', 'workspace-ro', 'workspace-write'] as AgentMode[]).map(m => (
                        <button
                          key={m}
                          type="button"
                          role="radio"
                          aria-checked={agentMode === m}
                          onClick={() => {
                            setAgentMode(m);
                            setError('');
                          }}
                          className={`cursor-pointer rounded-md px-1.5 py-1 text-[11px] font-medium transition-colors ${
                            agentMode === m
                              ? m === 'workspace-write'
                                ? 'bg-amber-500/20 text-amber-900 shadow-2xs dark:text-amber-200'
                                : 'bg-background text-foreground shadow-2xs'
                              : 'text-muted-foreground hover:text-foreground'
                          }`}
                        >
                          {agentModes[m].label}
                        </button>
                      ))}
                    </div>
                    <p className="text-[10.5px] leading-4 text-muted-foreground">{agentModes[effectiveMode].desc}</p>
                    {effectiveMode !== 'sandbox' && (
                      <div className="flex items-center justify-between gap-2 pt-0.5">
                        <label className="flex cursor-pointer items-center gap-1.5 text-[11px] text-foreground">
                          <input
                            type="checkbox"
                            checked={resumeSession}
                            onChange={e => {
                              setResumeSession(e.target.checked);
                            }}
                          />
                          <span>
                            续接原生会话
                            {savedSessionId ? `（${savedSessionId.slice(0, 8)}…）` : '（首轮自动创建）'}
                          </span>
                        </label>
                        {savedSessionId && (
                          <button
                            type="button"
                            onClick={() => resetNativeSession(onlineProvider)}
                            className="shrink-0 cursor-pointer text-[10.5px] text-muted-foreground hover:text-foreground hover:underline"
                          >
                            重置
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                )}

                {online && (
                  <div className="space-y-1.5 border-t border-border pt-2">
                    <label className="flex cursor-pointer items-center gap-2 text-[11.5px] text-foreground">
                      <input
                        type="checkbox"
                        checked={scope.history}
                        onChange={e => {
                          setScope({ ...scope, history: e.target.checked });
                        }}
                      />
                      附带 {planners[provider]} 最近问答（最多 5 轮）
                    </label>
                    <label className="flex cursor-pointer items-center gap-2 text-[11.5px] text-foreground">
                      <input
                        type="checkbox"
                        checked={scope.draft}
                        onChange={e => {
                          setScope({ ...scope, draft: e.target.checked });
                        }}
                      />
                      附带当前拍摄稿{draft ? `（${draft.shots.length} 镜）` : '（暂无）'}
                    </label>
                  </div>
                )}

                <div className="flex items-center justify-between border-t border-border pt-2">
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => void detect()}
                    className="inline-flex cursor-pointer items-center gap-1 text-[11px] font-medium text-muted-foreground hover:text-foreground"
                  >
                    <RefreshCw className={`size-3 ${pending === 'check' ? 'animate-spin' : ''}`} />
                    {pending === 'check' ? '检测中…' : '检测本机 CLI'}
                  </button>
                  {status && (
                    <span className="text-[10.5px] text-muted-foreground">
                      C:{cliLabels[status.claude]} · X:{cliLabels[status.codex]}
                    </span>
                  )}
                </div>
              </div>
            )}

            {/* Composer Card */}
            <div className="rounded-[16px] border border-border bg-card px-3.5 pt-3 pb-2.5 shadow-xs transition-all focus-within:border-foreground/45 focus-within:ring-2 focus-within:ring-foreground/10">
              {effectiveMode === 'workspace-write' && (
                <p className="mb-1 text-[11px] text-amber-700 dark:text-amber-300">
                  发送后，{planners[provider]} 可在项目中执行命令和修改文件。
                </p>
              )}
              <textarea
                ref={inputRef}
                aria-label="给小礼的消息"
                rows={2}
                disabled={disabled}
                maxLength={1000}
                value={pending === 'message' ? '' : state.input}
                onChange={e => handleInputChange(e.target.value)}
                placeholder={skills[skill].example}
                aria-controls={openMenu === 'skill' ? 'skill-options' : undefined}
                aria-activedescendant={openMenu === 'skill' && options[skillIndex] ? `skill-${options[skillIndex]}` : undefined}
                onKeyDown={e => {
                  if (e.nativeEvent.isComposing || e.keyCode === 229) return;
                  if (openMenu === 'skill') {
                    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
                      e.preventDefault();
                      const delta = e.key === 'ArrowDown' ? 1 : -1;
                      if (options.length) setSkillIndex((skillIndex + delta + options.length) % options.length);
                      return;
                    }
                    if (e.key === 'Escape' && slash) updateChat({ ...state, input: '' });
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      if (options[skillIndex]) chooseSkill(options[skillIndex]);
                      return;
                    }
                  }
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    void send();
                  }
                }}
                className="min-h-[60px] max-h-[150px] w-full resize-none bg-transparent text-[13.5px] leading-6 text-foreground outline-none placeholder:text-muted-foreground/75 disabled:opacity-60"
              />
              <div className="mt-1.5 flex items-center justify-between gap-2">
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => setOpenMenu(m => (m === 'planner' ? null : 'planner'))}
                  aria-label="编排方式"
                  className="inline-flex min-w-0 max-w-[240px] cursor-pointer items-center gap-1.5 rounded-lg px-2 py-1 text-[12px] font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-50"
                >
                  <Sparkles className="size-3.5 shrink-0" strokeWidth={1.75} />
                  <span className="truncate">
                    {provider === 'local' ? '本地编排' : planners[provider]}
                  </span>
                  {online && effectiveMode !== 'sandbox' && (
                    <span
                      className={`shrink-0 rounded px-1 py-0.5 text-[10px] font-medium ${
                        effectiveMode === 'workspace-write'
                          ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300'
                          : 'bg-blue-500/15 text-blue-700 dark:text-blue-300'
                      }`}
                    >
                      {agentModes[effectiveMode].short}
                    </span>
                  )}
                  <ChevronDown className="size-3 shrink-0 opacity-70" />
                </button>

                <div className="flex shrink-0 items-center gap-1">
                  <button
                    type="button"
                    disabled={disabled}
                    aria-label={`技能：${skills[skill].label}`}
                    aria-haspopup="listbox"
                    aria-expanded={openMenu === 'skill'}
                    title="选择本次技能 (/)"
                    onClick={() => {
                      setSkillIndex(Math.max(0, options.indexOf(skill)));
                      setOpenMenu(m => m === 'skill' ? null : 'skill');
                      inputRef.current?.focus();
                    }}
                    className={`inline-flex h-7 cursor-pointer items-center gap-1 rounded-lg px-2 text-xs font-medium hover:bg-muted disabled:opacity-50 ${skill === 'auto' ? 'text-muted-foreground' : 'bg-primary/10 text-primary'}`}
                  >
                    <span>{skill === 'auto' ? '技能' : skills[skill].label}</span>
                    <ChevronDown className="size-3" />
                  </button>
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => {
                      setMentionFilter('');
                      setOpenMenu(m => (m === 'mention' ? null : 'mention'));
                    }}
                    aria-label="引用素材"
                    title="引用衢州实景或动作 (@)"
                    className="flex size-7 cursor-pointer items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-45"
                  >
                    <Plus className="size-4" strokeWidth={1.8} />
                  </button>
                  <button
                    type="button"
                    disabled={!canSend}
                    onClick={() => void send()}
                    aria-label="发送"
                    title={online ? `发送给 ${planners[provider]} (Enter)` : '发送 (Enter)'}
                    className="flex size-7 cursor-pointer items-center justify-center rounded-full bg-primary text-primary-foreground shadow-xs transition-colors hover:bg-primary/90 disabled:cursor-not-allowed disabled:bg-muted disabled:text-muted-foreground disabled:shadow-none"
                  >
                    {pending === 'message' ? (
                      <Loader2 className="size-3.5 animate-spin" />
                    ) : (
                      <ArrowUp className="size-4" strokeWidth={2.2} />
                    )}
                  </button>
                </div>
              </div>
            </div>
          </div>
        </aside>

        {/* RIGHT WORKSPACE: Preview Canvas + Bottom Multi-Track Timeline */}
        <section
          aria-label="预览画布与时间线"
          className={`min-w-0 flex-1 flex-col overflow-hidden bg-neutral-50 dark:bg-neutral-950/60 ${
            mobilePane === 'stage' ? 'flex' : 'hidden lg:flex'
          }`}
        >
          <ChatCanvas
            draft={draft}
            clips={timeline.clips}
            assets={assets}
            portrait={portrait}
            platform={platform}
            selectedShot={safeSelectedShot}
            activePlayShot={activePlayShot}
            playing={playing}
            playhead={safePlayhead}
            inspectorOpen={inspectorOpen}
            disabled={disabled}
            issue={issue}
            fromBoard={fromBoard && !draftIssue(fromBoard) ? fromBoard : null}
            onSelectShot={idx => setSelectedShot(idx)}
            onSeek={sec => setPlayhead(sec)}
            onChangeDraft={nextDraft => updateChat({ ...state, draft: nextDraft })}
            onCheckpoint={checkpoint}
            onPickStarter={prompt => {
              if (provider === 'local') {
                void send(prompt);
              } else {
                suggest(prompt);
              }
            }}
            onImportBoard={() => {
              if (!fromBoard) return;
              checkpoint();
              updateChat({ ...state, draft: fromBoard, platform: activePlatform });
            }}
            onToggleInspector={open => setInspectorOpen(open)}
          />

          <ChatTimeline
            hasDraft={!!draft}
            clips={timeline.clips}
            sfx={timeline.sfx}
            totalDuration={timeline.totalDuration}
            playhead={safePlayhead}
            playing={playing}
            selectedShot={safeSelectedShot}
            platform={platform}
            disabled={disabled}
            canAddShot={!!draft && draft.shots.length < 8}
            onSeek={sec => setPlayhead(sec)}
            onTogglePlay={handleTogglePlay}
            onSelectShot={idx => setSelectedShot(idx)}
            onAddShot={handleAddShot}
            onChangePlatform={nextPlatform => updateChat({ ...state, platform: nextPlatform })}
            onSelectStarter={prompt => {
              if (provider === 'local') {
                void send(prompt);
              } else {
                suggest(prompt);
              }
            }}
          />
        </section>
      </div>
    </div>
  );
}
