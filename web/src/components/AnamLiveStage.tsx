import { useCallback, useEffect, useRef, useState } from 'react';
import { AnamEvent, MessageRole, createClient, type AnamClient, type Message } from '@anam-ai/js-sdk';
import {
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
  createAnamSession,
  fetchAnamConfig,
  type AnamConfig,
} from '@/lib/api';

interface AnamLiveStageProps {
  token: string;
  portraitUrl: string;
  keySaved: boolean;
  onOpenSettings: () => void;
}

type ConnectionState = 'idle' | 'connecting' | 'live';

const VIDEO_ELEMENT_ID = 'anam-live-video';
const FIXED_MAX_SECONDS = 180;

const QUICK_PROMPTS = [
  '水亭门晚上有哪些必逛和必吃的？',
  '衢州三头一掌第一次来推荐怎么点？',
  '带孩子去龙游石窟和孔庙怎么安排一天？',
  '烂柯山为什么被称为世界围棋圣地？',
];

const GREETING_TEXT = '各位贵客安好，作揖有礼啦！我是衢州文旅数字推荐官衢有礼，今天想先逛哪一站呀？';

export function AnamLiveStage({ token, portraitUrl, keySaved, onOpenSettings }: AnamLiveStageProps) {
  const [config, setConfig] = useState<AnamConfig | null>(null);
  const [loadingConfig, setLoadingConfig] = useState(true);
  const [configError, setConfigError] = useState('');

  const [connState, setConnState] = useState<ConnectionState>('idle');
  const [statusText, setStatusText] = useState('就绪，点击「开始实时对话」接入 Anam 视频流');
  const [sessionError, setSessionError] = useState('');
  const [muted, setMuted] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [textInput, setTextInput] = useState('');
  const [sendingText, setSendingText] = useState(false);

  const clientRef = useRef<AnamClient | null>(null);
  const transcriptEndRef = useRef<HTMLDivElement | null>(null);

  const avatarId = config?.defaults.avatar_id ?? '';
  const voiceId = config?.defaults.voice_id ?? '';
  const llmId = config?.defaults.llm_id ?? '';
  const systemPrompt = config?.default_system_prompt ?? '';

  const stopSession = useCallback(async (reason?: string) => {
    const active = clientRef.current;
    clientRef.current = null;
    if (active) {
      try {
        await active.stopStreaming();
      } catch {
        // ignore cleanup errors
      }
    }
    setConnState('idle');
    setMuted(false);
    if (reason) {
      setStatusText(reason);
    } else {
      setStatusText('通话已结束');
    }
  }, []);

  const loadConfig = useCallback(async () => {
    setLoadingConfig(true);
    setConfigError('');
    try {
      const data = await fetchAnamConfig(token);
      setConfig(data);
    } catch (e) {
      setConfigError(e instanceof Error ? e.message : '无法读取 Anam 配置。');
    } finally {
      setLoadingConfig(false);
    }
  }, [token]);

  useEffect(() => {
    void loadConfig();
  }, [loadConfig, keySaved]);

  useEffect(() => {
    return () => {
      const active = clientRef.current;
      clientRef.current = null;
      if (active) {
        void active.stopStreaming().catch(() => {});
      }
    };
  }, []);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [messages]);

  const handleStart = async () => {
    if (connState !== 'idle') return;
    if (!avatarId || !voiceId || !llmId) {
      setSessionError('实时对话配置尚未就绪，请稍候重试。');
      return;
    }
    setSessionError('');
    setMessages([]);
    setConnState('connecting');
    setStatusText('正在向本机后端申请 Anam 临时会话令牌…');

    try {
      const session = await createAnamSession(token, {
        avatar_id: avatarId,
        voice_id: voiceId,
        llm_id: llmId,
        system_prompt: systemPrompt,
        max_session_length_seconds: FIXED_MAX_SECONDS,
      });

      setStatusText('正在建立 WebRTC 音视频连接，请允许浏览器麦克风权限…');
      const client = createClient(session.session_token);
      clientRef.current = client;

      client.addListener(AnamEvent.CONNECTION_ESTABLISHED, () => {
        setStatusText('WebRTC 已连通，等待数字人画面就绪…');
      });

      client.addListener(AnamEvent.SESSION_READY, () => {
        setConnState('live');
        setStatusText('实时通话中 · 可直接开口提问或在下方发送文字');
      });

      client.addListener(AnamEvent.VIDEO_PLAY_STARTED, () => {
        setConnState('live');
        setStatusText('实时通话中 · 可直接开口提问或在下方发送文字');
      });

      client.addListener(AnamEvent.MESSAGE_HISTORY_UPDATED, (history) => {
        setMessages(history);
      });

      client.addListener(AnamEvent.MIC_PERMISSION_DENIED, () => {
        setMuted(true);
        setStatusText('麦克风未授权，仍可通过下方文字或快捷问题与小礼实时互动');
      });

      client.addListener(AnamEvent.CONNECTION_CLOSED, (_reason, details) => {
        clientRef.current = null;
        setConnState('idle');
        setMuted(false);
        setStatusText(details ? `连接已断开：${details}` : '连接已断开');
      });

      await client.streamToVideoElement(VIDEO_ELEMENT_ID);
      setConnState('live');
    } catch (e) {
      await stopSession('未能建立实时连接');
      setSessionError(e instanceof Error ? e.message : '启动 Anam 实时会话失败。');
    }
  };

  const handleToggleMute = () => {
    const client = clientRef.current;
    if (!client) return;
    if (muted) {
      const next = client.unmuteInputAudio();
      setMuted(next.isMuted);
    } else {
      const next = client.muteInputAudio();
      setMuted(next.isMuted);
    }
  };

  const handleInterrupt = async () => {
    const client = clientRef.current;
    if (!client) return;
    try {
      await client.interruptPersona();
    } catch {
      // ignore
    }
  };

  const handleGreet = async () => {
    const client = clientRef.current;
    if (!client) return;
    try {
      await client.talk(GREETING_TEXT);
    } catch (e) {
      setSessionError(e instanceof Error ? e.message : '触发播报失败。');
    }
  };

  const handleSendText = async (content?: string) => {
    const text = (content ?? textInput).trim();
    const client = clientRef.current;
    if (!text || !client || connState !== 'live' || sendingText) return;
    setSendingText(true);
    setSessionError('');
    try {
      await client.sendUserMessage(text);
      if (!content) setTextInput('');
    } catch (e) {
      setSessionError(e instanceof Error ? e.message : '发送消息失败。');
    } finally {
      setSendingText(false);
    }
  };

  const selectedAvatar = config?.avatars.find((a) => a.id === avatarId);
  const posterUrl = selectedAvatar?.image_url || portraitUrl;
  const configured = Boolean(config?.configured || keySaved);
  const displayStatus = loadingConfig && connState === 'idle' ? '正在准备「衢有礼」实时通话…' : statusText;
  const activeError = sessionError || configError;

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
                disabled={!configured || loadingConfig || !avatarId}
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
                onClick={() => void stopSession('已手动结束通话')}
                className="gap-1.5"
              >
                <PhoneOff className="h-3.5 w-3.5" />
                结束通话
              </Button>
            )}
          </div>
        </div>

        {/* Video Canvas */}
        <div className="relative aspect-video w-full bg-zinc-950">
          <video
            id={VIDEO_ELEMENT_ID}
            autoPlay
            playsInline
            className={`h-full w-full object-contain ${connState === 'idle' ? 'opacity-0' : 'opacity-100'}`}
          />
          {connState === 'idle' && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-gradient-to-b from-zinc-900/70 to-zinc-950/90 p-6 text-center">
              <img
                src={posterUrl}
                alt="衢有礼预览"
                className="h-40 w-40 rounded-full border border-white/15 object-cover object-top shadow-lg"
              />
              <div className="space-y-1">
                <p className="font-serif text-base font-medium text-white">南孔圣地 · 衢州有礼</p>
                <p className="text-xs text-zinc-300">
                  {configured
                    ? '已接入 Anam 实时音视频引擎，点击右上角即可语音或文字对话'
                    : '请先在设置中保存 Anam API Key 开启实时互动'}
                </p>
              </div>
              {!configured && !loadingConfig && (
                <Button type="button" size="sm" variant="secondary" onClick={onOpenSettings} className="mt-1 gap-1.5">
                  <Settings className="h-3.5 w-3.5" />
                  打开设置填入密钥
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
        </div>

        {/* Live Controls */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border bg-muted/30 px-4 py-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              size="sm"
              variant={muted ? 'secondary' : 'outline'}
              disabled={connState !== 'live'}
              onClick={handleToggleMute}
              className="gap-1.5"
            >
              {muted ? <MicOff className="h-3.5 w-3.5" /> : <Mic className="h-3.5 w-3.5" />}
              {muted ? '已静音' : '麦克风开启'}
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
              disabled={connState !== 'live'}
              onClick={() => void handleInterrupt()}
              className="gap-1.5"
            >
              <Square className="h-3 w-3" />
              打断
            </Button>
          </div>
          <span className="text-[11px] text-muted-foreground">单次上限 {FIXED_MAX_SECONDS} 秒 · 切换页面自动断开</span>
        </div>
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

      {/* Text Input & Quick Prompts */}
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
            <p className="text-muted-foreground">对话开始后，游客提问与「衢有礼」的实时字幕将显示在这里。</p>
          ) : (
            messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex flex-col gap-0.5 ${msg.role === MessageRole.USER ? 'items-end' : 'items-start'}`}
              >
                <span className="text-[10px] text-muted-foreground">
                  {msg.role === MessageRole.USER ? '游客' : '衢有礼'}
                </span>
                <div
                  className={`max-w-[85%] rounded-lg px-3 py-1.5 leading-relaxed ${
                    msg.role === MessageRole.USER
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
      </div>
    </div>
  );
}
