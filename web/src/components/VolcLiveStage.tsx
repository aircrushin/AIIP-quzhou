import { useCallback, useEffect, useRef, useState } from 'react';
import { AvatarSDK, type AvatarSession } from '@volcengine/avatar-web-sdk';
import { Loader2, Mic, MicOff, PhoneCall, PhoneOff, RefreshCw, Settings, Volume2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { fetchVolcConfig, type VolcAiConfig, type VolcConfig } from '@/lib/api';

interface VolcLiveStageProps {
  token: string;
  portraitUrl: string;
  keySaved: boolean;
  aiSettings: VolcAiConfig;
  onOpenSettings: () => void;
}

type ConnectionState = 'idle' | 'connecting' | 'live';

const SPEAKER = 'saturn_zh_female_aojiaonvyou_tob';
// Avatar SDK loops these while the avatar is not speaking. Keep only the
// quietest idle so 衢有礼 stays still between turns instead of cycling
// through gestures (hair-touching, waving, etc.).
const ACTIONS = ['聆听（不说话） - 自然呼吸'];

export function VolcLiveStage({ token, portraitUrl, keySaved, onOpenSettings }: VolcLiveStageProps) {
  const [config, setConfig] = useState<VolcConfig | null>(null);
  const [loadingConfig, setLoadingConfig] = useState(true);
  const [configError, setConfigError] = useState('');
  const [connState, setConnState] = useState<ConnectionState>('idle');
  const [statusText, setStatusText] = useState('就绪，点击「开始实时对话」接入火山 Avatar SDK');
  const [sessionError, setSessionError] = useState('');
  const [micOn, setMicOn] = useState(false);
  const [sessionId, setSessionId] = useState('');
  const canvasRef = useRef<HTMLDivElement | null>(null);
  const sdkRef = useRef<AvatarSDK | null>(null);
  const sessionRef = useRef<AvatarSession | null>(null);

  const configured = Boolean(config?.configured || keySaved);

  const loadConfig = useCallback(async () => {
    setLoadingConfig(true);
    setConfigError('');
    try {
      setConfig(await fetchVolcConfig(token));
    } catch (error) {
      setConfigError(error instanceof Error ? error.message : '无法读取火山数字人配置。');
    } finally {
      setLoadingConfig(false);
    }
  }, [token]);

  useEffect(() => { void loadConfig(); }, [loadConfig, keySaved]);

  const stopSession = useCallback(async (reason = '通话已结束') => {
    const session = sessionRef.current;
    sessionRef.current = null;
    setSessionId('');
    setMicOn(false);
    if (session) {
      try { await session.stopAudioCapture(); } catch { /* already stopped */ }
      try { await session.end(); } catch { /* SDK cleanup is best effort */ }
    }
    sdkRef.current = null;
    setConnState('idle');
    setStatusText(reason);
  }, []);

  useEffect(() => () => { void stopSession(); }, [stopSession]);

  const handleStart = async () => {
    if (connState !== 'idle') return;
    if (!config?.wss_token || !config.avatar_image_url) {
      setSessionError('火山 SDK 会话凭据或形象图 URL 尚未就绪，请刷新配置。');
      return;
    }
    setSessionError('');
    setConnState('connecting');
    setStatusText('正在通过火山 Avatar SDK 建立会话…');
    try {
      const sdk = new AvatarSDK({
        wssToken: config.wss_token,
        environment: 'cn',
        logEnabled: true,
        logLevel: 'info',
      });
      sdkRef.current = sdk;
      const session = sdk.createSession({
        avatarImageUrl: config.avatar_image_url,
        speaker: SPEAKER,
        userPrompt: config.default_system_prompt,
        speechRate: 0,
        loudnessRate: 0,
        enableWebsearch: false,
        actionList: ACTIONS,
      });
      sessionRef.current = session;
      setSessionId(session.localSessionId);
      session.on('start', () => {
        // The SDK emits 'start' once RTC is ready; audio capture is only
        // valid from then on (before it, startAudioCapture throws InvalidState).
        setConnState('live');
        setStatusText('实时通话中 · 正在开启麦克风…');
        session.setAvatarVideoCanvas(canvasRef.current, 'fit');
        session.startAudioCapture().catch((error: unknown) => {
          setMicOn(false);
          setSessionError(`麦克风启动失败：${error instanceof Error ? error.message : String(error)}`);
          setStatusText('实时通话中 · 麦克风未开启，可手动重试');
        });
      });
      session.on('audioCaptureStart', () => {
        setMicOn(true);
        setStatusText('实时通话中 · 麦克风已开启');
      });
      session.on('audioCaptureStop', () => setMicOn(false));
      session.on('audioCaptureFail', (error) => {
        setMicOn(false);
        setSessionError(`麦克风启动失败：${error.message}`);
      });
      session.on('end', (error) => {
        if (sessionRef.current === session) {
          sessionRef.current = null;
          setConnState('idle');
          setMicOn(false);
          setStatusText(error ? `会话结束：${error.message}` : '会话已结束');
        }
      });
      // Resolves once the websocket is open; the session becomes 'started'
      // (and emits 'start') when RTC is ready, which is handled above.
      await session.start();
    } catch (error) {
      await stopSession('未能建立 Avatar SDK 会话');
      setSessionError(error instanceof Error ? error.message : '启动火山 Avatar SDK 会话失败。');
    }
  };

  const toggleMic = async () => {
    const session = sessionRef.current;
    if (!session || connState !== 'live') return;
    try {
      if (micOn) {
        await session.stopAudioCapture();
        setStatusText('实时通话中 · 麦克风已关闭，可重新开启');
      } else {
        await session.startAudioCapture();
      }
    } catch (error) {
      setSessionError(error instanceof Error ? error.message : '切换麦克风失败。');
    }
  };

  const activeError = sessionError || configError;
  const displayStatus = loadingConfig && connState === 'idle' ? '正在准备「衢有礼」实时通话…' : statusText;
  const posterUrl = config?.avatar_image_url || portraitUrl;

  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <div className="overflow-hidden rounded-xl border border-border bg-card shadow-xs">
        <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
          <div className="flex items-center gap-2.5">
            <span className={`h-2.5 w-2.5 rounded-full ${connState === 'live' ? 'animate-pulse bg-emerald-500' : connState === 'connecting' ? 'animate-pulse bg-amber-500' : 'bg-muted-foreground/40'}`} />
            <span className="text-sm font-medium text-foreground">{connState === 'live' ? '实时通话中' : connState === 'connecting' ? '正在连接…' : '待机预览'}</span>
            <span className="hidden text-xs text-muted-foreground sm:inline">· {displayStatus}</span>
          </div>
          {connState === 'idle' ? (
            <Button type="button" size="sm" disabled={!configured || loadingConfig} onClick={() => void handleStart()} className="gap-1.5">
              {loadingConfig ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <PhoneCall className="h-3.5 w-3.5" />}开始实时对话
            </Button>
          ) : (
            <Button type="button" size="sm" variant="destructive" onClick={() => void stopSession('已手动结束通话')} className="gap-1.5"><PhoneOff className="h-3.5 w-3.5" />结束通话</Button>
          )}
        </div>

        <div className="relative aspect-video w-full bg-zinc-950">
          <div ref={canvasRef} className={`h-full w-full overflow-hidden [&>video]:h-full [&>video]:w-full ${connState === 'idle' ? 'opacity-0' : 'opacity-100'}`} />
          {connState === 'idle' && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-gradient-to-b from-zinc-900/70 to-zinc-950/90 p-6 text-center">
              <img src={posterUrl} alt="衢有礼预览" className="h-40 w-40 rounded-full border border-white/15 object-cover object-top shadow-lg" />
              <div className="space-y-1"><p className="font-serif text-base font-medium text-white">南孔圣地 · 衢州有礼</p><p className="text-xs text-zinc-300">{configured ? '已接入火山 Avatar Web SDK，点击右上角开启麦克风实时对话' : '请先在设置中保存火山数字人配置'}</p>{config?.missing.length ? <p className="text-xs text-amber-300">还缺少：{config.missing.join('、')}</p> : null}</div>
              {!configured && !loadingConfig && <Button type="button" size="sm" variant="secondary" onClick={onOpenSettings} className="mt-1 gap-1.5"><Settings className="h-3.5 w-3.5" />打开设置填写配置</Button>}
            </div>
          )}
          {connState === 'connecting' && <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-zinc-950/75 text-white"><Loader2 className="h-7 w-7 animate-spin" /><p className="text-xs text-zinc-200">{statusText}</p></div>}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border bg-muted/30 px-4 py-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" size="sm" variant={micOn ? 'secondary' : 'outline'} disabled={connState !== 'live'} onClick={() => void toggleMic()} className="gap-1.5">{micOn ? <Mic className="h-3.5 w-3.5" /> : <MicOff className="h-3.5 w-3.5" />}{micOn ? '麦克风开启' : '麦克风关闭'}</Button>
            <span className="flex items-center gap-1 text-xs text-muted-foreground"><Volume2 className="h-3.5 w-3.5" />声音由 Avatar SDK 实时驱动</span>
          </div>
          <span className="text-[11px] text-muted-foreground">FlowAct-R1 · Avatar Web SDK · 切换页面自动断开</span>
        </div>
      </div>

      {activeError && <div role="alert" className="flex items-center justify-between gap-3 rounded-lg border border-destructive/40 bg-destructive/10 px-3.5 py-2.5 text-xs text-destructive"><span>{activeError}</span>{configError && <Button type="button" size="sm" variant="ghost" disabled={loadingConfig} onClick={() => void loadConfig()} className="h-7 gap-1 px-2 text-xs text-destructive hover:text-destructive"><RefreshCw className={`h-3 w-3 ${loadingConfig ? 'animate-spin' : ''}`} />重试</Button>}</div>}

      <div className="rounded-xl border border-border bg-card p-4 text-xs text-muted-foreground">
        <p className="font-medium text-foreground">实时语音互动</p>
        <p className="mt-1">请点击“开始实时对话”并允许麦克风权限，直接对「衢有礼」说话。Avatar SDK 会负责音频采集、数字人视频和语音回复，不说话时衢有礼只做自然呼吸，保持安静待机。</p>
        {sessionId && <p className="mt-2 text-[10px]">SDK 会话 {sessionId.slice(0, 8)}…</p>}
      </div>
    </div>
  );
}
