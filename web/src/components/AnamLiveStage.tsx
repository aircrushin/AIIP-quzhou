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
  Sparkles,
  Square,
  Upload,
  Volume2,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  createAnamAvatar,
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

function fileUrl(path: string): string {
  return `/files/${path.split('/').map(encodeURIComponent).join('/')}`;
}

type ConnectionState = 'idle' | 'connecting' | 'live';

const VIDEO_ELEMENT_ID = 'anam-live-video';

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

  const [avatarId, setAvatarId] = useState('');
  const [voiceId, setVoiceId] = useState('');
  const [llmId, setLlmId] = useState('');
  const [systemPrompt, setSystemPrompt] = useState('');
  const [maxSeconds, setMaxSeconds] = useState(180);

  const [creatingStyle, setCreatingStyle] = useState<'realistic' | 'virtual_3d' | null>(null);
  const [avatarNotice, setAvatarNotice] = useState('');

  const [connState, setConnState] = useState<ConnectionState>('idle');
  const [statusText, setStatusText] = useState('就绪，点击「开始实时对话」接入 Anam 视频流');
  const [sessionError, setSessionError] = useState('');
  const [muted, setMuted] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [textInput, setTextInput] = useState('');
  const [sendingText, setSendingText] = useState(false);

  const clientRef = useRef<AnamClient | null>(null);
  const transcriptEndRef = useRef<HTMLDivElement | null>(null);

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
      setAvatarId((prev) => (prev && data.avatars.some((a) => a.id === prev) ? prev : data.defaults.avatar_id));
      setVoiceId((prev) => (prev && data.voices.some((v) => v.id === prev) ? prev : data.defaults.voice_id));
      setLlmId((prev) => (prev && data.llms.some((m) => m.id === prev) ? prev : data.defaults.llm_id));
      setSystemPrompt((prev) => prev || data.default_system_prompt);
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

  const handleCreateAvatar = async (style: 'realistic' | 'virtual_3d') => {
    if (creatingStyle) return;
    setCreatingStyle(style);
    setAvatarNotice('');
    setSessionError('');
    try {
      const created = await createAnamAvatar(token, style);
      setConfig((prev) => {
        if (!prev) return prev;
        const rest = prev.avatars.filter((item) => item.id !== created.id);
        return { ...prev, avatars: [created, ...rest] };
      });
      setAvatarId(created.id);
      setAvatarNotice(`已创建专属形象「${created.display_name}」并自动选中。`);
    } catch (e) {
      setSessionError(e instanceof Error ? e.message : '创建专属形象失败。');
    } finally {
      setCreatingStyle(null);
    }
  };

  const handleStart = async () => {
    if (connState !== 'idle') return;
    if (!avatarId || !voiceId || !llmId) {
      setSessionError('请先在右侧选择形象、音色与对话模型。');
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
        max_session_length_seconds: maxSeconds,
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

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1.45fr)_minmax(320px,1fr)]">
      {/* Left: Live Stage + Transcript */}
      <div className="space-y-4">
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
              <span className="hidden text-xs text-muted-foreground sm:inline">· {statusText}</span>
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
                  <PhoneCall className="h-3.5 w-3.5" />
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
            <span className="text-[11px] text-muted-foreground">单次上限 {maxSeconds} 秒 · 切换页面自动断开</span>
          </div>
        </div>

        {sessionError && (
          <div role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 px-3.5 py-2.5 text-xs text-destructive">
            {sessionError}
          </div>
        )}

        {/* Text Input & Quick Prompts */}
        <div className="rounded-xl border border-border bg-card p-4 space-y-3">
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
                        : 'bg-background text-foreground border border-border'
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

      {/* Right: Anam Persona & One-Shot Avatar Panel */}
      <div className="space-y-4">
        {!configured && !loadingConfig && (
          <div className="rounded-xl border border-border bg-card p-4 space-y-3">
            <div className="flex items-center gap-2 text-sm font-medium">
              <Sparkles className="h-4 w-4 text-primary" />
              <span>尚未配置 Anam API Key</span>
            </div>
            <p className="text-xs leading-relaxed text-muted-foreground">
              请打开「设置 → 云端媒体 API」填入 Anam API Key，密钥仅保存在本机私有文件，前端仅接收短期会话令牌。
            </p>
            <Button type="button" size="sm" onClick={onOpenSettings} className="gap-1.5">
              <Settings className="h-3.5 w-3.5" />
              打开设置填入密钥
            </Button>
          </div>
        )}

        <div className="rounded-xl border border-border bg-card p-4 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-medium text-foreground">「衢有礼」Anam 形象与大脑</h2>
              <p className="text-[11px] text-muted-foreground">支持单图一键生成专属形象，自动注入衢州文旅知识</p>
            </div>
            <Button
              type="button"
              size="sm"
              variant="ghost"
              disabled={loadingConfig}
              onClick={() => void loadConfig()}
              aria-label="刷新 Anam 列表"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loadingConfig ? 'animate-spin' : ''}`} />
            </Button>
          </div>

          {configError && (
            <p role="alert" className="text-xs text-destructive">
              {configError}
            </p>
          )}

          {/* One-Shot Avatar Creation from Local Portraits */}
          {configured && config && config.portraits.length > 0 && (
            <div className="space-y-2 rounded-lg border border-border bg-muted/30 p-3">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-foreground">一键上传本机立绘生成专属形象</span>
                <span className="text-[11px] text-muted-foreground">One-Shot Avatar</span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                {config.portraits.map((preset) => (
                  <Button
                    key={preset.id}
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={creatingStyle !== null || connState !== 'idle'}
                    onClick={() => void handleCreateAvatar(preset.id)}
                    className="h-auto justify-start gap-2 px-2.5 py-2 text-left"
                  >
                    <img
                      src={fileUrl(preset.path)}
                      alt={preset.label}
                      className="h-7 w-7 shrink-0 rounded-full object-cover object-top"
                    />
                    <span className="min-w-0 flex-1 truncate text-xs">
                      {creatingStyle === preset.id ? '上传生成中…' : preset.label}
                    </span>
                    <Upload className="h-3 w-3 shrink-0 text-muted-foreground" />
                  </Button>
                ))}
              </div>
              {avatarNotice && <p className="text-[11px] text-primary">{avatarNotice}</p>}
            </div>
          )}

          <fieldset disabled={!configured || loadingConfig || connState !== 'idle'} className="space-y-3">
            <div className="space-y-1">
              <Label htmlFor="anam-avatar">数字人形象</Label>
              <select
                id="anam-avatar"
                value={avatarId}
                onChange={(e) => setAvatarId(e.target.value)}
                className="h-9 w-full rounded-md border border-input bg-background px-2.5 text-sm"
              >
                {(config?.avatars ?? []).map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.is_custom ? '★ ' : ''}
                    {item.display_name}
                    {item.variant_name ? ` (${item.variant_name})` : ''}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <Label htmlFor="anam-voice">中文音色</Label>
              <select
                id="anam-voice"
                value={voiceId}
                onChange={(e) => setVoiceId(e.target.value)}
                className="h-9 w-full rounded-md border border-input bg-background px-2.5 text-sm"
              >
                {(config?.voices ?? []).map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.is_chinese ? '🇨🇳 ' : ''}
                    {item.display_name}
                    {item.gender ? ` · ${item.gender}` : ''}
                    {item.country ? ` (${item.country})` : ''}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <Label htmlFor="anam-llm">对话模型</Label>
              <select
                id="anam-llm"
                value={llmId}
                onChange={(e) => setLlmId(e.target.value)}
                className="h-9 w-full rounded-md border border-input bg-background px-2.5 text-sm"
              >
                {(config?.llms ?? []).map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.display_name}
                    {item.model_name ? ` (${item.model_name})` : ''}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <Label htmlFor="anam-max-sec">单次通话时长上限</Label>
              <select
                id="anam-max-sec"
                value={maxSeconds}
                onChange={(e) => setMaxSeconds(Number(e.target.value))}
                className="h-9 w-full rounded-md border border-input bg-background px-2.5 text-sm"
              >
                <option value={120}>2 分钟（省额度试跑）</option>
                <option value={180}>3 分钟（默认路演演示）</option>
                <option value={300}>5 分钟（完整互动）</option>
              </select>
            </div>

            <div className="space-y-1">
              <Label htmlFor="anam-prompt">角色人设与衢州文旅知识</Label>
              <textarea
                id="anam-prompt"
                rows={7}
                value={systemPrompt}
                onChange={(e) => setSystemPrompt(e.target.value)}
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-xs leading-relaxed text-foreground focus-visible:outline-2 focus-visible:outline-ring"
              />
            </div>
          </fieldset>
        </div>
      </div>
    </div>
  );
}
