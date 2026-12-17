import { useCallback, useEffect, useRef, useState } from 'react';
import VERTC, { MediaType, StreamIndex } from '@volcengine/rtc';
import {
  Hand,
  Loader2,
  Mic,
  MicOff,
  PhoneCall,
  PhoneOff,
  RefreshCw,
  Send,
  Settings,
  Square,
  Volume2,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  createVolcSession,
  fetchVolcConfig,
  volcChat,
  volcClose,
  volcPrompt,
  volcSpeak,
  volcStatus,
  volcStop,
  type VolcAiConfig,
  type VolcConfig,
} from '@/lib/api';

interface VolcLiveStageProps {
  token: string;
  portraitUrl: string;
  keySaved: boolean;
  aiSettings: VolcAiConfig;
  onOpenSettings: () => void;
}

type ConnectionState = 'idle' | 'connecting' | 'live';
type ChatMessage = { id: string; role: 'user' | 'assistant'; content: string };

const GREETING_TEXT = '各位贵客安好，作揖有礼啦！我是衢州文旅数字推荐官衢有礼，今天想先逛哪一站呀？';
const QUICK_PROMPTS = [
  '水亭门晚上有哪些必逛和必吃的？',
  '衢州三头一掌第一次来推荐怎么点？',
  '带孩子去龙游石窟和孔庙怎么安排一天？',
  '烂柯山为什么被称为世界围棋圣地？',
];
const ACTION_BUTTONS = ['开场 - 招手', '开场 - 双手合十', '开场 - 整理仪态', '感谢礼物与打赏 - 双手并拢比心', '情绪调节与氛围 - 开心笑'];

let msgSeq = 0;
const nextId = () => `m${++msgSeq}-${Date.now().toString(36)}`;

export function VolcLiveStage({ token, portraitUrl, keySaved, aiSettings, onOpenSettings }: VolcLiveStageProps) {
  const [config, setConfig] = useState<VolcConfig | null>(null);
  const [loadingConfig, setLoadingConfig] = useState(true);
  const [configError, setConfigError] = useState('');
  const [connState, setConnState] = useState<ConnectionState>('idle');
  const [statusText, setStatusText] = useState('就绪，点击「开始实时对话」接入火山 FlowAct-R1 视频流');
  const [sessionError, setSessionError] = useState('');
  const [sessionId, setSessionId] = useState('');
  const [speaking, setSpeaking] = useState(false);
  const [listening, setListening] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [textInput, setTextInput] = useState('');
  const [sendingText, setSendingText] = useState(false);

  const engineRef = useRef<ReturnType<typeof VERTC.createEngine> | null>(null);
  const sessionRef = useRef('');
  const containerRef = useRef<HTMLDivElement | null>(null);
  const greetedRef = useRef(false);
  const pollRef = useRef<number | null>(null);
  const recognitionRef = useRef<unknown>(null);
  const transcriptEndRef = useRef<HTMLDivElement | null>(null);

  const configured = Boolean(config?.configured || keySaved);
  const speechSupported = typeof window !== 'undefined'
    && Boolean((window as unknown as Record<string, unknown>).webkitSpeechRecognition
      || (window as unknown as Record<string, unknown>).SpeechRecognition);

  const stopPolling = useCallback(() => {
    if (pollRef.current !== null) {
      window.clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const teardown = useCallback(async (reason?: string, closeRemote = true) => {
    stopPolling();
    const recog = recognitionRef.current as { stop?: () => void } | null;
    recognitionRef.current = null;
    setListening(false);
    try { recog?.stop?.(); } catch { /* ignore */ }
    const sid = sessionRef.current;
    sessionRef.current = '';
    setSessionId('');
    if (closeRemote && sid) {
      try { await volcClose(token, sid); } catch { /* ignore */ }
    }
    const engine = engineRef.current;
    engineRef.current = null;
    if (engine) {
      try { await engine.leaveRoom(); } catch { /* ignore */ }
      try { VERTC.destroyEngine(engine); } catch { /* ignore */ }
    }
    greetedRef.current = false;
    setConnState('idle');
    setSpeaking(false);
    setStatusText(reason || '通话已结束');
  }, [stopPolling, token]);

  const loadConfig = useCallback(async () => {
    setLoadingConfig(true);
    setConfigError('');
    try {
      setConfig(await fetchVolcConfig(token));
    } catch (e) {
      setConfigError(e instanceof Error ? e.message : '无法读取火山数字人配置。');
    } finally {
      setLoadingConfig(false);
    }
  }, [token]);

  useEffect(() => { void loadConfig(); }, [loadConfig, keySaved]);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [messages]);

  useEffect(() => () => { void teardown(undefined, true); }, [teardown]);

  const startPolling = useCallback((sid: string) => {
    stopPolling();
    pollRef.current = window.setInterval(async () => {
      if (sessionRef.current !== sid) return;
      try {
        const status = await volcStatus(token, sid);
        setSpeaking(status.speaking);
        if (status.closed) {
          stopPolling();
          setSessionError(status.error || '火山数字人会话已结束，请重新开始对话。');
          setConnState('idle');
          setSpeaking(false);
        }
      } catch {
        // transient poll failures are ignored; the next tick retries
      }
    }, 1500);
  }, [stopPolling, token]);

  const handleStart = async () => {
    if (connState !== 'idle') return;
    if (!config?.configured && !keySaved) {
      setSessionError('火山数字人配置尚未就绪，请先在设置中补齐。');
      return;
    }
    setSessionError('');
    setMessages([]);
    setConnState('connecting');
    setStatusText('正在向本机后端申请火山数字人会话…');
    let engine: ReturnType<typeof VERTC.createEngine> | null = null;
    try {
      const supported = await VERTC.isSupported().catch(() => true);
      if (!supported) throw new Error('当前浏览器不支持 ByteRTC Web SDK，请使用最新版 Chrome / Safari。');
      const session = await createVolcSession(token);
      sessionRef.current = session.session_id;
      setSessionId(session.session_id);
      setStatusText('正在加入 RTC 房间等待数字人画面…');

      engine = VERTC.createEngine(session.rtc.app_id);
      engineRef.current = engine;
      engine.on(VERTC.events.onUserPublishStream, async ({ userId, mediaType }) => {
        if (userId !== session.rtc.publisher_uid) return;
        try {
          await engine?.subscribeStream(userId, mediaType || MediaType.AUDIO_AND_VIDEO);
          engine?.setRemoteVideoPlayer(StreamIndex.STREAM_INDEX_MAIN, {
            userId,
            renderDom: containerRef.current ?? undefined,
          });
        } catch { /* player binding may retry on next publish event */ }
        setConnState('live');
        setStatusText('实时通话中 · 可直接开口或在下方发送文字');
        if (!greetedRef.current) {
          greetedRef.current = true;
          try {
            await volcSpeak(token, session.session_id, GREETING_TEXT, '开场 - 招手');
            setMessages((prev) => [...prev, { id: nextId(), role: 'assistant', content: GREETING_TEXT }]);
            setSpeaking(true);
          } catch { /* greeting is best-effort */ }
        }
      });
      engine.on(VERTC.events.onUserUnpublishStream, ({ userId }) => {
        if (userId === session.rtc.publisher_uid) {
          setStatusText('数字人推流已暂停，等待画面恢复…');
        }
      });

      await engine.joinRoom(session.rtc.token, session.rtc.room_id, { userId: session.rtc.uid });
      startPolling(session.session_id);
    } catch (e) {
      await teardown('未能建立实时连接');
      setSessionError(e instanceof Error ? e.message : '启动火山实时会话失败。');
    }
  };

  const handleSendText = async (content?: string) => {
    const text = (content ?? textInput).trim();
    const sid = sessionRef.current;
    if (!text || !sid || connState !== 'live' || sendingText) return;
    setSendingText(true);
    setSessionError('');
    setMessages((prev) => [...prev, { id: nextId(), role: 'user', content: text }]);
    if (!content) setTextInput('');
    try {
      const result = await volcChat(token, {
        session_id: sid,
        text,
        ai: aiSettings,
        system_prompt: config?.default_system_prompt,
      });
      setMessages((prev) => [...prev, { id: nextId(), role: 'assistant', content: result.reply }]);
      setSpeaking(true);
    } catch (e) {
      setSessionError(e instanceof Error ? e.message : '发送消息失败。');
    } finally {
      setSendingText(false);
    }
  };

  const handleGreet = async () => {
    const sid = sessionRef.current;
    if (!sid || connState !== 'live') return;
    try {
      await volcSpeak(token, sid, GREETING_TEXT, '开场 - 招手');
      setMessages((prev) => [...prev, { id: nextId(), role: 'assistant', content: GREETING_TEXT }]);
      setSpeaking(true);
    } catch (e) {
      setSessionError(e instanceof Error ? e.message : '触发播报失败。');
    }
  };

  const handleActionPrompt = async (prompt: string) => {
    const sid = sessionRef.current;
    if (!sid || connState !== 'live') return;
    try {
      await volcPrompt(token, sid, prompt);
    } catch (e) {
      setSessionError(e instanceof Error ? e.message : '动作指令发送失败。');
    }
  };

  const handleInterrupt = async () => {
    const sid = sessionRef.current;
    if (!sid) return;
    try {
      await volcStop(token, sid);
      setSpeaking(false);
    } catch { /* ignore */ }
  };

  const handleToggleListen = () => {
    if (listening) {
      const recog = recognitionRef.current as { stop?: () => void } | null;
      recognitionRef.current = null;
      setListening(false);
      try { recog?.stop?.(); } catch { /* ignore */ }
      return;
    }
    const w = window as unknown as Record<string, any>;
    const Ctor = w.webkitSpeechRecognition || w.SpeechRecognition;
    if (!Ctor) {
      setSessionError('当前浏览器不支持语音识别，请改用下方文字输入。');
      return;
    }
    const recog = new Ctor();
    recog.lang = 'zh-CN';
    recog.continuous = true;
    recog.interimResults = true;
    recog.onresult = (event: any) => {
      let finalText = '';
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        if (event.results[i].isFinal) finalText += event.results[i][0].transcript;
      }
      if (finalText.trim()) void handleSendText(finalText.trim());
    };
    recog.onerror = (event: any) => {
      setListening(false);
      if (event.error && event.error !== 'aborted') {
        setSessionError('语音识别中断，仍可通过文字提问。');
      }
    };
    recog.onend = () => setListening(false);
    recognitionRef.current = recog;
    try {
      recog.start();
      setListening(true);
    } catch {
      setSessionError('语音识别启动失败，请检查麦克风权限。');
    }
  };

  const activeError = sessionError || configError;
  const displayStatus = loadingConfig && connState === 'idle' ? '正在准备「衢有礼」实时通话…' : statusText;
  const actionPrompts = ACTION_BUTTONS.filter((p) => !config || config.action_prompts.includes(p));

  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <div className="overflow-hidden rounded-xl border border-border bg-card shadow-xs">
        <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
          <div className="flex items-center gap-2.5">
            <span
              className={`h-2.5 w-2.5 rounded-full ${
                connState === 'live'
                  ? 'animate-pulse bg-emerald-500'
                  : connState === 'connecting'
                    ? 'animate-pulse bg-amber-500'
                    : 'bg-muted-foreground/40'
              }`}
            />
            <span className="text-sm font-medium text-foreground">
              {connState === 'live' ? '实时通话中' : connState === 'connecting' ? '正在连接…' : '待机预览'}
            </span>
            <span className="hidden text-xs text-muted-foreground sm:inline">· {displayStatus}</span>
          </div>
          <div className="flex items-center gap-2">
            {connState === 'idle' ? (
              <Button
                type="button"
                size="sm"
                disabled={!configured || loadingConfig}
                onClick={() => void handleStart()}
                className="gap-1.5"
              >
                {loadingConfig ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <PhoneCall className="h-3.5 w-3.5" />}
                开始实时对话
              </Button>
            ) : (
              <Button
                type="button"
                size="sm"
                variant="destructive"
                onClick={() => void teardown('已手动结束通话')}
                className="gap-1.5"
              >
                <PhoneOff className="h-3.5 w-3.5" />
                结束通话
              </Button>
            )}
          </div>
        </div>

        <div className="relative aspect-video w-full bg-zinc-950">
          <div ref={containerRef} className={`h-full w-full [&>video]:h-full [&>video]:w-full [&>video]:object-contain ${connState === 'idle' ? 'opacity-0' : 'opacity-100'}`} />
          {connState === 'idle' && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-gradient-to-b from-zinc-900/70 to-zinc-950/90 p-6 text-center">
              <img
                src={portraitUrl}
                alt="衢有礼预览"
                className="h-40 w-40 rounded-full border border-white/15 object-cover object-top shadow-lg"
              />
              <div className="space-y-1">
                <p className="font-serif text-base font-medium text-white">南孔圣地 · 衢州有礼</p>
                <p className="text-xs text-zinc-300">
                  {configured
                    ? '已接入火山 FlowAct-R1 实时数字人，点击右上角即可语音或文字对话'
                    : '请先在设置中保存火山数字人配置（AK/SK、RTC 与形象图 URL）'}
                </p>
                {!configured && config && config.missing.length > 0 && (
                  <p className="text-xs text-amber-300">还缺少：{config.missing.join('、')}</p>
                )}
              </div>
              {!configured && !loadingConfig && (
                <Button type="button" size="sm" variant="secondary" onClick={onOpenSettings} className="mt-1 gap-1.5">
                  <Settings className="h-3.5 w-3.5" />
                  打开设置填写配置
                </Button>
              )}
            </div>
          )}
          {connState === 'connecting' && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-zinc-950/75 text-white">
              <Loader2 className="h-7 w-7 animate-spin" />
              <p className="text-xs text-zinc-200">{statusText}</p>
            </div>
          )}
          {speaking && connState === 'live' && (
            <span className="absolute right-3 top-3 rounded-full bg-emerald-500/90 px-2.5 py-1 text-[11px] font-medium text-white">
              播报中…
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border bg-muted/30 px-4 py-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              size="sm"
              variant={listening ? 'secondary' : 'outline'}
              disabled={connState !== 'live' || !speechSupported}
              onClick={handleToggleListen}
              className="gap-1.5"
              title={speechSupported ? '浏览器语音识别（中文）' : '当前浏览器不支持语音识别，请用文字输入'}
            >
              {listening ? <MicOff className="h-3.5 w-3.5" /> : <Mic className="h-3.5 w-3.5" />}
              {listening ? '聆听中…点按停止' : '语音输入'}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={connState !== 'live'}
              onClick={() => void handleGreet()}
              className="gap-1.5"
            >
              <Volume2 className="h-3.5 w-3.5" />
              播报作揖开场白
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={connState !== 'live' || !speaking}
              onClick={() => void handleInterrupt()}
              className="gap-1.5"
            >
              <Square className="h-3 w-3" />
              停止播报
            </Button>
          </div>
          <span className="text-[11px] text-muted-foreground">
            FlowAct-R1 · 480P@25fps · 单次会话占用 1 路并发 · 切换页面自动断开
          </span>
        </div>

        {connState === 'live' && (
          <div className="flex flex-wrap items-center gap-1.5 border-t border-border px-4 py-2.5">
            <span className="flex items-center gap-1 text-[11px] text-muted-foreground">
              <Hand className="h-3.5 w-3.5" /> 动作：
            </span>
            {actionPrompts.map((prompt) => (
              <button
                key={prompt}
                type="button"
                onClick={() => void handleActionPrompt(prompt)}
                className="cursor-pointer rounded-full border border-border bg-muted/50 px-2.5 py-1 text-xs text-foreground/85 transition-colors hover:bg-muted"
              >
                {prompt.replace(/^.*?- /, '')}
              </button>
            ))}
          </div>
        )}
      </div>

      {activeError && (
        <div
          role="alert"
          className="flex items-center justify-between gap-3 rounded-lg border border-destructive/40 bg-destructive/10 px-3.5 py-2.5 text-xs text-destructive"
        >
          <span>{activeError}</span>
          {configError && (
            <Button
              type="button"
              size="sm"
              variant="ghost"
              disabled={loadingConfig}
              onClick={() => void loadConfig()}
              className="h-7 gap-1 px-2 text-xs text-destructive hover:text-destructive"
            >
              <RefreshCw className={`h-3 w-3 ${loadingConfig ? 'animate-spin' : ''}`} />
              重试
            </Button>
          )}
        </div>
      )}

      <div className="space-y-3 rounded-xl border border-border bg-card p-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-medium text-foreground">实时文字互动与对话记录</h2>
          <span className="text-[11px] text-muted-foreground">无麦或嘈杂路演现场可直接点选提问</span>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {QUICK_PROMPTS.map((q) => (
            <button
              key={q}
              type="button"
              disabled={connState !== 'live' || sendingText}
              onClick={() => void handleSendText(q)}
              className="cursor-pointer rounded-full border border-border bg-muted/50 px-2.5 py-1 text-xs text-foreground/85 transition-colors hover:bg-muted disabled:cursor-not-allowed disabled:opacity-45"
            >
              {q}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void handleSendText();
          }}
          className="flex gap-2"
        >
          <Input
            value={textInput}
            onChange={(e) => setTextInput(e.target.value)}
            disabled={connState !== 'live' || sendingText}
            placeholder={connState === 'live' ? '输入问题让「衢有礼」实时作答…' : '开始实时对话后可输入文字提问'}
          />
          <Button type="submit" size="sm" disabled={connState !== 'live' || !textInput.trim() || sendingText} className="gap-1.5">
            <Send className="h-3.5 w-3.5" />
            发送
          </Button>
        </form>

        <div className="max-h-56 space-y-2 overflow-y-auto rounded-lg border border-border/70 bg-muted/20 p-3 text-xs">
          {messages.length === 0 ? (
            <p className="text-muted-foreground">对话开始后，游客提问与「衢有礼」的回复将显示在这里。</p>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex flex-col gap-0.5 ${msg.role === 'user' ? 'items-end' : 'items-start'}`}
              >
                <span className="text-[10px] text-muted-foreground">
                  {msg.role === 'user' ? '游客' : '衢有礼'}
                </span>
                <div
                  className={`max-w-[85%] rounded-lg px-3 py-1.5 leading-relaxed ${
                    msg.role === 'user'
                      ? 'bg-primary text-primary-foreground'
                      : 'border border-border bg-background text-foreground'
                  }`}
                >
                  {msg.content}
                </div>
              </div>
            ))
          )}
          <div ref={transcriptEndRef} />
        </div>
        {sessionId && <p className="text-[10px] text-muted-foreground">会话 {sessionId.slice(0, 8)}… · 语音由浏览器识别或文字输入，回复经本机后端合成音频驱动数字人。</p>}
      </div>
    </div>
  );
}
