import { useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowUp,
  Bookmark,
  Check,
  ChevronDown,
  Clapperboard,
  Copy,
  Eye,
  History,
  Image as ImageIcon,
  Loader2,
  PanelRight,
  Plus,
  Redo2,
  RefreshCw,
  Send,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  Undo2,
  X,
} from 'lucide-react';
import { AgentTracePanel } from '@/components/AgentTracePanel';
import { ChatCanvas } from '@/components/ChatCanvas';
import { ChatTimeline } from '@/components/ChatTimeline';
import { Button } from '@/components/ui/button';
import { ChatStreamError, checkPlanners, fetchPlannerModels, planShots, previewShots, streamShots } from '@/lib/api';
import {
  agentModes,
  applyReply,
  applyTraceEvent,
  CHAT_KEY,
  cleanDraft,
  compactTraceForStorage,
  defaultAgentSessions,
  defaultContext,
  draftIssue,
  emptyChat,
  fallbackModelCatalog,
  isValidAgentModel,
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
  type AgentTrace,
  type ChatRender,
  type ChatState,
  type Connections,
  type HarnessEvent,
  type ModelPreview,
  type OnlinePlanner,
  type Planner,
} from '@/lib/chat';
import { activeShotAtTime, buildTimelineClips, STARTER_DIRECTIONS } from '@/lib/timeline';
import type { CampaignDetail, Library, StudioJob } from '@/types/studio';

const cliLabels = { ready: '已登录', missing: '未找到', login: '待登录', unknown: '状态未知' };
const extraStarter = {
  id: 'qianjiangyuan_park',
  name: '龙游古建到钱江源',
  prompt: '让小礼带我逛龙游民居苑和三门源古村，再去开化钱江源深呼吸。',
};

interface Props {
  assets: Library;
  portrait: string;
  personaName?: string;
  token: string;
  previewSupported: boolean;
  streamSupported?: boolean;
  workspaceSupported?: boolean;
  workspaceName?: string;
  macos: boolean;
  busy: boolean;
  activeJob?: StudioJob | null;
  campaign: CampaignDetail | null;
  activePlatform: string;
  onRender: (payload: ChatRender) => void;
}

type OpenMenu = null | 'history' | 'export' | 'planner' | 'mention';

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
  assets,
  portrait,
  personaName = '衢有礼',
  token,
  previewSupported,
  streamSupported = false,
  workspaceSupported = false,
  workspaceName = '',
  macos,
  busy,
  activeJob,
  campaign,
  activePlatform,
  onRender,
}: Props) {
  const [state, storeChat] = useState(restoreChat);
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
  const [engine, setEngine] = useState<ChatRender['engine']>('local_preview');
  const [status, setStatus] = useState<Connections | null>(null);
  const [scope, setScope] = useState(defaultContext);
  const [preview, setPreview] = useState<{ request: string; data: ModelPreview } | null>(null);
  const [pending, setPending] = useState<'check' | 'preview' | 'message' | null>(null);
  const [liveRun, setLiveRun] = useState<{ provider: Exclude<Planner, 'local'>; mode: AgentMode; message: string; events: HarnessEvent[] } | null>(null);
  const [failedTrace, setFailedTrace] = useState<{ provider: Exclude<Planner, 'local'>; trace: AgentTrace } | null>(null);
  const [error, setError] = useState('');

  // ChatCut workspace interactive UI state
  const [selectedShot, setSelectedShot] = useState(0);
  const [playhead, setPlayhead] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [openMenu, setOpenMenu] = useState<OpenMenu>(null);
  const [mobilePane, setMobilePane] = useState<'chat' | 'stage'>('chat');
  const [editingTitle, setEditingTitle] = useState(false);
  const [mentionFilter, setMentionFilter] = useState('');
  const [copiedTurn, setCopiedTurn] = useState<number | null>(null);
  const [feedback, setFeedback] = useState<Record<number, 'up' | 'down' | null>>({});
  const [savedTurns, setSavedTurns] = useState<Record<number, boolean>>({});

  const inputRef = useRef<HTMLTextAreaElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const previewTitleRef = useRef<HTMLHeadingElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const liveEventsRef = useRef<HarnessEvent[]>([]);
  const rafRef = useRef<number | null>(null);
  const lastTickRef = useRef<number>(0);

  const { draft, turns, platform } = state;
  const issue = draft ? draftIssue(draft) : '';
  const disabled = busy || !!pending;
  const online = provider !== 'local';
  const onlineProvider: OnlinePlanner | null = online ? provider : null;
  const effectiveMode: AgentMode = online && workspaceSupported ? agentMode : 'sandbox';
  const savedSessionId = onlineProvider ? (state.sessions?.[onlineProvider] ?? '') : '';
  const activeSessionId = effectiveMode !== 'sandbox' && resumeSession ? savedSessionId : '';
  const activeModel = onlineProvider ? normalizeAgentModel(agentModels[onlineProvider]) : '';
  const activeModelOptions = onlineProvider ? modelCatalog[onlineProvider] : [];
  const activeModelIsCustom = Boolean(activeModel && !activeModelOptions.some(item => item.id === activeModel));
  const payload = planPayload(state, provider, scope, activeModel, { mode: effectiveMode, sessionId: activeSessionId });
  const needsRestart = online && !previewSupported;
  const canSend = !disabled && !needsRestart && !!payload.message && !(payload.draft && issue);
  const reviewed =
    online &&
    previewSupported &&
    preview?.request === JSON.stringify(payload) &&
    preview.data.provider === provider &&
    (preview.data.model ?? '') === activeModel &&
    (preview.data.mode ?? 'sandbox') === effectiveMode &&
    (preview.data.session_id ?? '') === activeSessionId
      ? preview.data
      : null;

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

  // Scroll chat log to bottom on new turns / live events
  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [turns, pending, liveRun?.events.length]);

  useEffect(() => () => { abortRef.current?.abort(); }, []);

  useEffect(() => {
    if (reviewed) previewTitleRef.current?.focus();
  }, [reviewed]);

  // Close popovers on Escape & toggle play on Space
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpenMenu(null);
        setEditingTitle(false);
      }
      const tag = (e.target as HTMLElement | null)?.tagName;
      const inField = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';
      if (!inField && e.code === 'Space' && !e.metaKey && !e.ctrlKey && !e.altKey) {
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

  function updateChat(next: ChatState) {
    setPreview(null);
    storeChat(next);
  }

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

  function handleInputChange(value: string) {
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
    setPreview(null);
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

  async function send(confirmOnline = false, overrideMessage?: string) {
    const nextState = overrideMessage !== undefined ? { ...state, input: overrideMessage } : state;
    const nextPayload = planPayload(nextState, provider, scope, activeModel, {
      mode: effectiveMode,
      sessionId: activeSessionId,
    });
    const nextCanSend = !disabled && !needsRestart && !!nextPayload.message && !(nextPayload.draft && issue);
    if (!nextCanSend || (confirmOnline && !reviewed)) return;
    if (overrideMessage !== undefined) {
      storeChat(nextState);
    }

    const previewOnly = online && !confirmOnline;
    setPending(previewOnly ? 'preview' : 'message');
    setError('');
    setPreview(null);
    setFailedTrace(null);
    setOpenMenu(null);
    const startedAt = Date.now();

    try {
      if (previewOnly) {
        const data = await previewShots(nextPayload, token);
        setPreview({ request: JSON.stringify(nextPayload), data });
        return;
      }
      if (online && streamSupported) {
        const activeProvider = provider as Exclude<Planner, 'local'>;
        const controller = new AbortController();
        abortRef.current = controller;
        liveEventsRef.current = [];
        setLiveRun({ provider: activeProvider, mode: effectiveMode, message: nextPayload.message, events: [] });
        const response = await streamShots(
          nextPayload,
          token,
          reviewed?.fingerprint,
          ev => {
            liveEventsRef.current = applyTraceEvent(liveEventsRef.current, ev);
            setLiveRun(prev => (prev ? { ...prev, events: liveEventsRef.current } : prev));
          },
          controller.signal,
        );
        setLiveRun(null);
        checkpoint();
        updateChat(applyReply(nextState, provider, response, activeModel, effectiveMode));
        return;
      }
      const response = await planShots(nextPayload, token, reviewed?.fingerprint);
      checkpoint();
      updateChat(applyReply(nextState, provider, response, activeModel, effectiveMode));
    } catch (e) {
      setLiveRun(null);
      if (online) {
        const activeProvider = provider as Exclude<Planner, 'local'>;
        if (e instanceof ChatStreamError && e.trace) {
          setFailedTrace({ provider: activeProvider, trace: e.trace });
        } else if (liveEventsRef.current.length > 0) {
          setFailedTrace({
            provider: activeProvider,
            trace: {
              provider: activeProvider,
              mode: effectiveMode,
              sandbox: effectiveMode === 'sandbox' ? 'read-only' : effectiveMode === 'workspace-ro' ? 'workspace-read-only' : 'workspace-write',
              command: [],
              duration_ms: Date.now() - startedAt,
              events: liveEventsRef.current,
            },
          });
        }
      }
      setError(e instanceof Error ? e.message : '本轮未完成，原稿已保留。');
    } finally {
      abortRef.current = null;
      setPending(null);
    }
  }

  function handleResetChat() {
    checkpoint();
    updateChat(emptyChat);
    setError('');
    setProvider('local');
    setAgentMode('sandbox');
    setEngine('local_preview');
    setPreview(null);
    setFailedTrace(null);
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

          {/* History & Session Popover */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setOpenMenu(m => (m === 'history' ? null : 'history'))}
              aria-label="会话与历史操作"
              title="会话记录与工具"
              className={`flex size-7.5 cursor-pointer items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground ${
                openMenu === 'history' ? 'bg-muted text-foreground' : ''
              }`}
            >
              <History className="size-[15px]" strokeWidth={1.75} />
            </button>

            {openMenu === 'history' && (
              <div className="absolute top-9 right-0 z-50 w-64 space-y-2 rounded-xl border border-border bg-popover p-3 text-xs text-popover-foreground shadow-lg">
                <div className="flex items-center justify-between border-b border-border pb-2">
                  <span className="font-semibold text-foreground">当前会话</span>
                  <span className="text-[11px] text-muted-foreground">
                    {turns.length} 轮对话 · {undo.length} 步可撤回
                  </span>
                </div>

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

                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => void detect()}
                  className="flex w-full cursor-pointer items-center justify-between rounded-lg border border-border bg-background px-2.5 py-2 text-foreground transition-colors hover:bg-muted/60"
                >
                  <span className="inline-flex items-center gap-2">
                    <RefreshCw className={`size-3.5 text-muted-foreground ${pending === 'check' ? 'animate-spin' : ''}`} />
                    {pending === 'check' ? '检测本机 CLI 中…' : '检测本机 CLI 状态'}
                  </span>
                </button>
                {status && (
                  <div role="status" className="rounded-lg bg-muted px-2.5 py-1.5 text-[11px] text-muted-foreground">
                    Claude Code {cliLabels[status.claude]} · Codex {cliLabels[status.codex]}
                  </div>
                )}

                {(draft || turns.length > 0) && (
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={handleResetChat}
                    className="flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-border bg-muted px-2.5 py-1.5 font-medium text-foreground transition-colors hover:bg-neutral-200 dark:hover:bg-neutral-700"
                  >
                    <Plus className="size-3.5" />
                    开启新对话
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
              <div className="absolute top-9 right-0 z-50 w-76 space-y-3 rounded-xl border border-border bg-popover p-4 text-xs text-popover-foreground shadow-xl">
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
                    先在左侧对话区告诉小礼想拍哪一站，或在画布选择一条方向起稿，生成分镜后即可一键本机出片。
                  </p>
                ) : (
                  <>
                    <div className="rounded-lg border border-border bg-muted/50 px-3 py-2">
                      <div className="font-medium text-foreground">{draft.title || '未命名短片'}</div>
                      <div className="mt-0.5 text-[11px] text-muted-foreground">
                        {draft.shots.length} 镜 · 预计 {Math.ceil(timeline.totalDuration)} 秒 · {platforms[platform]}
                      </div>
                    </div>

                    <label className="block space-y-1">
                      <span className="text-[11px] font-medium text-muted-foreground">发布平台与画幅</span>
                      <select
                        aria-label="导出画幅"
                        disabled={disabled}
                        value={platform}
                        onChange={e => updateChat({ ...state, platform: e.target.value })}
                        className="w-full rounded-lg border border-input bg-background px-2.5 py-1.5 text-[12.5px] text-foreground outline-none focus:border-foreground"
                      >
                        {Object.entries(platforms).map(([key, name]) => (
                          <option key={key} value={key}>
                            {name}
                          </option>
                        ))}
                      </select>
                    </label>

                    <label className="block space-y-1">
                      <span className="text-[11px] font-medium text-muted-foreground">本机出片引擎（Mac 中文配音）</span>
                      <select
                        aria-label="出片引擎"
                        disabled={disabled}
                        value={engine}
                        onChange={e => setEngine(e.target.value as ChatRender['engine'])}
                        className="w-full rounded-lg border border-input bg-background px-2.5 py-1.5 text-[12.5px] text-foreground outline-none focus:border-foreground"
                      >
                        <option value="local_preview">有声预览 · 不同步口型</option>
                        <option value="wav2lip">Wav2Lip · 内部评估</option>
                      </select>
                    </label>

                    {issue && (
                      <p role="alert" className="rounded-lg border border-destructive/20 bg-destructive/10 px-2.5 py-1.5 text-destructive-foreground">
                        {issue}
                      </p>
                    )}

                    {activeJob && activeJob.status === 'failed' && activeJob.error && (
                      <p role="alert" className="rounded-lg border border-destructive/20 bg-destructive/10 px-2.5 py-1.5 text-destructive-foreground">
                        {activeJob.note}：{activeJob.error}
                      </p>
                    )}

                    <p className="text-[11px] leading-5 text-muted-foreground">
                      {!macos
                        ? '请在 Mac 上打开工坊以生成视频。'
                        : `${engine === 'wav2lip' ? '口型版仅供非商业内部评估。' : ''}确认后在本机渲染，不调用云端。成片会进入工坊历史。`}
                    </p>

                    <button
                      type="button"
                      disabled={!macos || !!issue || disabled}
                      onClick={() => {
                        setOpenMenu(null);
                        onRender({ draft: cleanDraft(draft), platform, engine });
                      }}
                      className="flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-primary py-2 text-[12.5px] font-medium text-primary-foreground shadow-xs transition-colors hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-45"
                    >
                      <Clapperboard className="size-3.5" />
                      {busy ? '任务进行中…' : engine === 'wav2lip' ? '确认生成口型视频' : '确认生成有声预览'}
                    </button>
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
            {!turns.length && !liveRun && (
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
                          void send(false, dir.prompt);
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
                      <span>
                        {planners[t.provider]}
                        {t.model ? ` · ${t.model}` : ''}
                        {t.mode && t.mode !== 'sandbox' ? ` · ${agentModes[t.mode].label}` : ''}
                      </span>
                      {draft && isLatest && <span>· 已按 {platforms[platform]} 同步至时间线</span>}
                    </div>
                    <div className="space-y-2 whitespace-pre-wrap text-[13.5px] leading-[1.7] text-foreground">
                      {t.reply}
                    </div>

                    {t.trace && (
                      <AgentTracePanel provider={t.trace.provider} events={t.trace.events} trace={t.trace} />
                    )}

                    {/* Quick Action Pills on Latest Turn */}
                    {isLatest && draft && (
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

            {/* Live Streaming Run */}
            {pending === 'message' &&
              (liveRun ? (
                <div className="space-y-3">
                  <p className="ml-auto w-fit max-w-[92%] rounded-[14px] bg-neutral-100 px-3.5 py-2.5 whitespace-pre-wrap dark:bg-neutral-800">
                    {liveRun.message}
                  </p>
                  <AgentTracePanel
                    provider={liveRun.provider}
                    mode={liveRun.mode}
                    events={liveRun.events}
                    live
                    onStop={() => abortRef.current?.abort()}
                    defaultOpen
                  />
                </div>
              ) : (
                <div className="space-y-2">
                  <p className="ml-auto w-fit max-w-[92%] rounded-[14px] bg-neutral-100 px-3.5 py-2.5 whitespace-pre-wrap dark:bg-neutral-800">
                    {state.input}
                  </p>
                  <p role="status" className="flex items-center gap-2 text-xs text-muted-foreground">
                    <Loader2 className="size-3.5 animate-spin text-foreground" />
                    {planners[provider]} 正在编排镜头…
                  </p>
                </div>
              ))}

            {/* Failed Trace */}
            {failedTrace && !liveRun && (
              <AgentTracePanel
                provider={failedTrace.provider}
                events={failedTrace.trace.events}
                trace={failedTrace.trace}
                error={error || '调用未完成'}
                defaultOpen
              />
            )}

            {/* Needs Restart Warning */}
            {needsRestart && (
              <div className="space-y-2 rounded-xl border border-border bg-muted/60 p-3 text-xs leading-5 text-foreground">
                <p role="status">
                  当前工坊后台不支持发送前预览，在线编排已暂停。请重启工坊并刷新页面，或先改用本地编排。
                </p>
                <Button
                  size="xs"
                  variant="outline"
                  disabled={disabled}
                  onClick={() => {
                    setProvider('local');
                    setPreview(null);
                    setError('');
                    inputRef.current?.focus();
                  }}
                >
                  改用本地编排
                </Button>
              </div>
            )}

            {/* Online Send-Before-Confirm Preview Card */}
            {reviewed && (
              <section
                aria-label="发送前预览"
                className="space-y-2.5 rounded-xl border border-border bg-card p-3.5 text-xs shadow-xs"
              >
                <h3 ref={previewTitleRef} tabIndex={-1} className="font-semibold text-foreground outline-none">
                  发给 {planners[provider]}
                  {reviewed.model ? `（${reviewed.model}）` : ''} 的内容 · 尚未发送
                </h3>
                <p className="text-[11px] text-muted-foreground">
                  模式：{agentModes[reviewed.mode ?? 'sandbox'].label}
                  {reviewed.workspace ? `（${reviewed.workspace}）` : ''} · 模型：{reviewed.model ?? 'CLI 默认'}
                  {reviewed.mode && reviewed.mode !== 'sandbox'
                    ? reviewed.session_id
                      ? ` · 续接会话 ${reviewed.session_id.slice(0, 8)}…`
                      : ' · 新建原生会话'
                    : ''}
                  {' '}· {payload.history.length} 轮问答 ·{' '}
                  {payload.draft ? `${payload.draft.shots.length} 镜拍摄稿` : '不附带拍摄稿'}
                </p>
                {reviewed.mode === 'workspace-write' && (
                  <p className="rounded-lg border border-amber-500/35 bg-amber-500/10 px-2.5 py-1.5 text-[11px] leading-4 text-amber-800 dark:text-amber-200">
                    工作区可写模式：确认后本机 CLI 可在项目目录中执行命令与修改文件，请在下方确认提示词后再发送。
                  </p>
                )}
                <pre
                  tabIndex={0}
                  aria-label="工坊提供的完整提示词"
                  className="max-h-44 overflow-auto rounded-lg bg-muted p-2.5 font-sans text-[12px] leading-5 whitespace-pre-wrap text-foreground [overflow-wrap:anywhere]"
                >
                  {reviewed.prompt}
                </pre>
                <details className="text-[11.5px] text-muted-foreground">
                  <summary className="cursor-pointer">查看输出格式和素材选项</summary>
                  <pre
                    tabIndex={0}
                    className="mt-1.5 max-h-36 overflow-auto rounded-lg bg-muted p-2 font-mono text-[10.5px] leading-4 whitespace-pre-wrap [overflow-wrap:anywhere]"
                  >
                    {JSON.stringify(reviewed.schema, null, 2)}
                  </pre>
                </details>
                <p className="text-[11px] leading-4 text-muted-foreground">
                  确认后会连接本机 CLI 模型服务，可能消耗账号额度，不会自动生成视频。
                </p>
                <div className="flex justify-end gap-2 pt-0.5">
                  <Button
                    size="xs"
                    variant="outline"
                    disabled={disabled}
                    onClick={() => {
                      setPreview(null);
                      inputRef.current?.focus();
                    }}
                  >
                    返回修改
                  </Button>
                  <Button size="xs" disabled={!canSend} onClick={() => void send(true)}>
                    <Send className="size-3" />
                    确认发送给 {planners[provider]}
                  </Button>
                </div>
              </section>
            )}

            {error && (
              <p role="alert" className="rounded-xl border border-destructive/20 bg-destructive/10 px-3 py-2 text-xs text-destructive-foreground">
                {error}
              </p>
            )}
          </div>

          {/* BOTTOM ELEVATED COMPOSER */}
          <div className="relative z-40 shrink-0 px-3.5 pt-2 pb-3.5">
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
                <div className="font-semibold text-foreground">选择编排智能体</div>
                <div className="space-y-1">
                  {(Object.entries(planners) as [Planner, string][]).map(([key, name]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => {
                        setProvider(key);
                        setPreview(null);
                        setFailedTrace(null);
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
                              : '本机 CLI 只读沙箱 · 发送前可预览'}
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
                            setPreview(null);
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
                              setPreview(null);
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
                          setPreview(null);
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
                          setPreview(null);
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
              <textarea
                ref={inputRef}
                aria-label="给小礼的消息"
                rows={2}
                disabled={disabled}
                maxLength={1000}
                value={state.input}
                onChange={e => handleInputChange(e.target.value)}
                placeholder="告诉 AI 你想怎么改，用 @ 引用素材"
                onKeyDown={e => {
                  if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing && e.keyCode !== 229) {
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
                  className="inline-flex max-w-[240px] cursor-pointer items-center gap-1.5 rounded-lg px-2 py-1 text-[12px] font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-50"
                >
                  <Sparkles className="size-3.5 shrink-0" strokeWidth={1.75} />
                  <span className="truncate">
                    {provider === 'local'
                      ? '智能体 · 本地'
                      : activeModel
                        ? `${planners[provider]} · ${activeModel}`
                        : planners[provider]}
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

                <div className="flex items-center gap-1.5">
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
                    disabled={!canSend || !!reviewed}
                    onClick={() => void send()}
                    aria-label={online ? '预览发送内容' : '发送'}
                    title={online ? '预览发送内容' : '发送 (Enter)'}
                    className="flex size-7 cursor-pointer items-center justify-center rounded-full bg-primary text-primary-foreground shadow-xs transition-colors hover:bg-primary/90 disabled:cursor-not-allowed disabled:bg-muted disabled:text-muted-foreground disabled:shadow-none"
                  >
                    {pending === 'preview' || pending === 'message' ? (
                      <Loader2 className="size-3.5 animate-spin" />
                    ) : online ? (
                      <Eye className="size-3.5" strokeWidth={2} />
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
                void send(false, prompt);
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
            onToggleInspector={() => {
              if (draft) setInspectorOpen(v => !v);
            }}
            onSelectStarter={prompt => {
              if (provider === 'local') {
                void send(false, prompt);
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
