import { useCallback, useEffect, useRef, useState } from 'react';
import { AvatarSDK, type AvatarSession } from '@volcengine/avatar-web-sdk';
import {
  BadgeCheck, Eye, Gift, Heart, Loader2, MessageCircle, Mic, MicOff,
  PhoneOff, Radio, RefreshCw, Settings,
} from 'lucide-react';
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

// 衢有礼音色：豆包实时语音 2.0「知性温婉」，书卷气偏古典，贴合江南文旅讲解。
// 注意只能填 S2S 音色（saturn_* / ICL_uranus_*），TTS 合成音色（mars_* / moon_* / *_bigtts）会报 InvalidSpeaker。
const SPEAKER = 'ICL_uranus_zh_female_zhixingwenwan_tob';
// 语速略放慢、音量略抬，让讲解更从容；取值范围 [-50, 100]。
const SPEECH_RATE = -4;
const LOUDNESS_RATE = 4;
// Avatar SDK loops actionList while the avatar is not speaking. Leave it
// empty so 衢有礼 holds a still, smiling idle pose between turns instead of
// cycling through gestures or breathing loops.
const ACTIONS: string[] = [];

const LIVE_RED = '#fe2c55';
const GOLD = '#ffc94d';

const COMMENTS: { user: string; text: string }[] = [
  { user: '江郎山的风', text: '作揖好标准！' },
  { user: '小鹿爱逛吃', text: '烤饼到底哪家好吃？' },
  { user: '烂柯观棋人', text: '求一份两天一夜路线' },
  { user: '常山胡柚', text: '这是真人还是数字人？' },
  { user: '水亭门夜游人', text: '形象好有气质' },
  { user: '开化龙顶茶', text: '声音也太温柔了' },
  { user: '廿八都小掌柜', text: '南孔圣地 衢州有礼！' },
  { user: '柯城老友', text: '双柚汁在哪里买' },
  { user: '清漾毛氏后人', text: '多讲讲孔庙吧' },
  { user: '龙游石窟迷', text: '石窟怎么预约' },
];

const CAPTIONS = [
  '欢迎新进直播间的家人，点个关注不迷路',
  '衢有礼 点亮了直播间，本场热度 +1',
  '想听哪一站？直接开口问她',
  '南孔圣地，衢州有礼，好客衢州等你来',
];

const GIFTS = [
  { emoji: '🥮', name: '衢州烤饼' },
  { emoji: '🍊', name: '常山胡柚' },
  { emoji: '🍵', name: '开化龙顶' },
  { emoji: '♟️', name: '烂柯棋子' },
];

type Floating = { id: number; emoji: string; x: number; big?: boolean };

let floatSeq = 0;

function formatCount(value: number) {
  return value.toLocaleString('zh-CN');
}

function formatTime(seconds: number) {
  const m = Math.floor(seconds / 60).toString().padStart(2, '0');
  const s = (seconds % 60).toString().padStart(2, '0');
  return `${m}:${s}`;
}

export function VolcLiveStage({ token, portraitUrl, keySaved, onOpenSettings }: VolcLiveStageProps) {
  const [config, setConfig] = useState<VolcConfig | null>(null);
  const [loadingConfig, setLoadingConfig] = useState(true);
  const [configError, setConfigError] = useState('');
  const [connState, setConnState] = useState<ConnectionState>('idle');
  const [statusText, setStatusText] = useState('准备好了就开始直播');
  const [sessionError, setSessionError] = useState('');
  const [micOn, setMicOn] = useState(false);
  const [viewers, setViewers] = useState(1286);
  const [likes, setLikes] = useState(2317);
  const [elapsed, setElapsed] = useState(0);
  const [comments, setComments] = useState<{ id: number; user: string; text: string }[]>([]);
  const [caption, setCaption] = useState(CAPTIONS[0]);
  const [floats, setFloats] = useState<Floating[]>([]);
  const canvasRef = useRef<HTMLDivElement | null>(null);
  const sdkRef = useRef<AvatarSDK | null>(null);
  const sessionRef = useRef<AvatarSession | null>(null);
  const timersRef = useRef<number[]>([]);
  const commentsRef = useRef(comments);
  commentsRef.current = comments;

  const configured = Boolean(config?.configured || keySaved);
  const posterUrl = config?.avatar_image_url || portraitUrl;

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

  useEffect(() => () => { timersRef.current.forEach(clearTimeout); }, []);

  const pushFloat = useCallback((emoji: string, big = false) => {
    const id = ++floatSeq;
    setFloats(prev => [...prev.slice(-14), { id, emoji, x: 10 + Math.random() * 60, big }]);
    const timer = window.setTimeout(() => {
      setFloats(prev => prev.filter(item => item.id !== id));
    }, big ? 2200 : 1800);
    timersRef.current.push(timer);
  }, []);

  const pushComment = useCallback((user: string, text: string) => {
    const id = ++floatSeq;
    setComments(prev => [...prev.slice(-3), { id, user, text }]);
  }, []);

  const stopSession = useCallback(async (reason = '直播已结束') => {
    const session = sessionRef.current;
    sessionRef.current = null;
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

  // Live clock, viewer drift and the scrolling comment feed.
  useEffect(() => {
    if (connState !== 'live') return;
    const clock = window.setInterval(() => setElapsed(value => value + 1), 1000);
    const crowd = window.setInterval(() => {
      setViewers(value => value + Math.floor(Math.random() * 4) + 1);
      if (Math.random() < 0.35) setLikes(value => value + Math.floor(Math.random() * 5) + 1);
    }, 2600);
    const feed = window.setInterval(() => {
      const last = commentsRef.current.at(-1)?.text;
      const pool = COMMENTS.filter(item => item.text !== last);
      const pick = pool[Math.floor(Math.random() * pool.length)];
      pushComment(pick.user, pick.text);
    }, 3400);
    const captions = window.setInterval(() => {
      setCaption(CAPTIONS[Math.floor(Math.random() * CAPTIONS.length)]);
    }, 7000);
    return () => {
      clearInterval(clock);
      clearInterval(crowd);
      clearInterval(feed);
      clearInterval(captions);
    };
  }, [connState, pushComment]);

  const handleStart = async () => {
    if (connState !== 'idle') return;
    if (!config?.wss_token || !config.avatar_image_url) {
      setSessionError('火山 SDK 会话凭据或形象图 URL 尚未就绪，请刷新配置。');
      return;
    }
    setSessionError('');
    setConnState('connecting');
    setStatusText('正在建立会话');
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
        speechRate: SPEECH_RATE,
        loudnessRate: LOUDNESS_RATE,
        enableWebsearch: false,
        actionList: ACTIONS,
      });
      sessionRef.current = session;
      session.on('start', () => {
        // The SDK emits 'start' once RTC is ready; audio capture is only
        // valid from then on (before it, startAudioCapture throws InvalidState).
        setConnState('live');
        setElapsed(0);
        setStatusText('直播中 · 正在开启麦克风…');
        setComments([]);
        setCaption(CAPTIONS[0]);
        session.setAvatarVideoCanvas(canvasRef.current, 'hidden');
        session.startAudioCapture().catch((error: unknown) => {
          setMicOn(false);
          setSessionError(`麦克风启动失败：${error instanceof Error ? error.message : String(error)}`);
          setStatusText('直播中 · 麦克风未开启，可手动重试');
        });
      });
      session.on('audioCaptureStart', () => {
        setMicOn(true);
        setStatusText('直播中 · 麦克风已开启，直接对衢有礼说话');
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
          setStatusText(error ? `直播中断：${error.message}` : '直播已结束');
        }
      });
      // Resolves once the websocket is open; the session becomes 'started'
      // (and emits 'start') when RTC is ready, which is handled above.
      await session.start();
    } catch (error) {
      await stopSession('未能建立直播会话');
      setSessionError(error instanceof Error ? error.message : '启动火山 Avatar SDK 会话失败。');
    }
  };

  const toggleMic = async () => {
    const session = sessionRef.current;
    if (!session || connState !== 'live') return;
    try {
      if (micOn) {
        await session.stopAudioCapture();
        setStatusText('直播中 · 麦克风已关闭，可重新开启');
      } else {
        await session.startAudioCapture();
      }
    } catch (error) {
      setSessionError(error instanceof Error ? error.message : '切换麦克风失败。');
    }
  };

  const sendGift = () => {
    const gift = GIFTS[Math.floor(Math.random() * GIFTS.length)];
    pushFloat(gift.emoji, true);
    setLikes(value => value + 23);
    pushComment('衢有礼', `送出 ${gift.name} ×1`);
  };

  const like = () => {
    setLikes(value => value + 1);
    pushFloat('❤️');
  };

  const activeError = sessionError || configError;
  const live = connState === 'live';
  const connecting = connState === 'connecting';

  return (
    <div className="relative isolate min-h-[calc(100dvh-3.75rem)] overflow-hidden bg-[#0b0809] px-4 py-5 text-white sm:px-8 sm:py-8">
      {/* Ambient stage light: warm temple lanterns on the left, live red on the right. */}
      <div aria-hidden className="pointer-events-none absolute inset-0 -z-10">
        <div className="absolute -left-32 top-1/4 size-[34rem] rounded-full bg-[radial-gradient(circle,rgba(255,176,84,0.22),transparent_65%)]" />
        <div className="absolute -right-40 bottom-0 size-[38rem] rounded-full bg-[radial-gradient(circle,rgba(254,44,85,0.2),transparent_65%)]" />
        <div className="absolute inset-0 bg-[linear-gradient(rgba(255,255,255,0.035)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,0.035)_1px,transparent_1px)] bg-[size:48px_48px] [mask-image:radial-gradient(ellipse_at_center,black,transparent_75%)]" />
      </div>

      <div className="mx-auto flex max-w-6xl items-center justify-center gap-10 xl:justify-between">
        <aside className="hidden w-64 shrink-0 flex-col gap-7 self-center pb-4 xl:flex">
          <div className="flex items-center gap-2 text-[11px] font-medium tracking-[0.32em] text-white/45">
            <span className="h-px w-8 bg-white/25" />LIVE STUDIO
          </div>
          <div>
            <p className="font-serif text-[2.6rem] leading-[1.12] font-semibold tracking-tight">
              让衢有礼<br />隔着屏幕<br />
              <span className="text-[#ffc94d]">和你对话。</span>
            </p>
            <p className="mt-4 max-w-[15rem] text-[13px] leading-6 text-white/55">
              真人级数字人直播：她听得见你，回答你，每一句口型都实时驱动。
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {['水亭门', '孔氏南宗家庙', '烂柯山', '江郎山', '龙游石窟', '三头一掌'].map(stop => (
              <span key={stop} className="rounded-full border border-white/12 px-2.5 py-1 text-[11px] text-white/70">{stop}</span>
            ))}
          </div>
          <div className="flex items-center gap-2 text-xs text-white/45">
            <span className={`size-2 rounded-full ${live ? 'animate-pulse' : ''}`} style={{ background: live ? LIVE_RED : 'rgba(255,255,255,0.3)' }} />
            {statusText}
          </div>
        </aside>

        {/* The vertical live screen. */}
        <div
          className="relative aspect-[9/16] w-full overflow-hidden rounded-[30px] bg-[#120d0e] shadow-[0_40px_120px_-30px_rgba(254,44,85,0.45),0_0_0_1px_rgba(255,255,255,0.08)]"
          style={{ width: 'min(100%, calc((100dvh - 7.5rem) * 9 / 16))', maxWidth: '460px' }}
        >
          {/* Poster backdrop, blurred and dimmed while offline. */}
          <img src={posterUrl} alt="" aria-hidden className="absolute inset-0 size-full scale-110 object-cover opacity-60 blur-2xl saturate-75" />
          <div className="absolute inset-0 bg-[linear-gradient(180deg,rgba(10,7,8,0.65)_0%,rgba(10,7,8,0.1)_22%,rgba(10,7,8,0.05)_45%,rgba(10,7,8,0.55)_72%,rgba(10,7,8,0.92)_100%)]" />

          {/* RTC canvas from the Avatar SDK. */}
          <div
            ref={canvasRef}
            className={`absolute inset-0 transition-opacity duration-700 [&>div]:size-full [&>video]:size-full [&>video]:object-cover ${live ? 'opacity-100' : 'opacity-0'}`}
          />

          {live && (
            <div aria-hidden className="pointer-events-none absolute inset-x-10 top-16 h-56 rounded-full opacity-70 blur-3xl animate-[live-halo_4.5s_ease-in-out_infinite]" style={{ background: `radial-gradient(circle, rgba(255,201,77,0.28), transparent 70%)` }} />
          )}

          {/* Top chrome */}
          <div className="absolute inset-x-0 top-0 z-20 flex items-start justify-between gap-2 p-3.5">
            <div className="flex min-w-0 items-center gap-2 rounded-full bg-black/35 py-1 pl-1 pr-2.5">
              <img src={posterUrl} alt="" className="size-8 shrink-0 rounded-full object-cover object-top ring-2 ring-white/15" />
              <div className="min-w-0 leading-tight">
                <p className="flex items-center gap-1 whitespace-nowrap text-[12.5px] font-semibold">衢有礼 <BadgeCheck className="size-3.5 shrink-0" style={{ color: GOLD }} /></p>
                <p className="whitespace-nowrap text-[10px] text-white/65">衢州文旅 · 推荐官</p>
              </div>
            </div>
            <div className="flex shrink-0 flex-col items-end gap-1.5">
              <span className="flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-1 text-[11px] font-semibold" style={{ background: LIVE_RED }}>
                <span className="relative flex size-1.5">
                  {live && <span className="absolute inline-flex size-full animate-ping rounded-full bg-white opacity-75" />}
                  <span className="relative inline-flex size-1.5 rounded-full bg-white" />
                </span>
                {live ? `直播中 ${formatTime(elapsed)}` : connecting ? '连接中' : '未开播'}
              </span>
              <span className="flex items-center gap-1 rounded-full bg-black/35 px-2.5 py-0.5 text-[10.5px] font-medium">
                <Eye className="size-3 text-white/70" />{formatCount(viewers)}
              </span>
            </div>
          </div>

          {/* Idle hero */}
          {connState === 'idle' && (
            <div className="absolute inset-0 z-10 flex flex-col items-center justify-center px-14 text-center">
              <div className="relative">
                <div aria-hidden className="absolute -inset-3 rounded-full border border-white/10" />
                <div aria-hidden className="absolute -inset-8 rounded-full border border-dashed border-white/8" />
                <img src={posterUrl} alt="衢有礼" className="size-32 rounded-full object-cover object-top ring-4 ring-white/10 sm:size-36" />
              </div>
              <p className="mt-6 font-serif text-2xl font-semibold tracking-wide">衢有礼</p>
              <p className="mt-1 text-[12px] tracking-[0.2em] text-white/55">南孔圣地 · 衢州有礼</p>
              <p className="mt-5 max-w-[16rem] text-[13px] leading-6 text-white/75">
                {configured ? '准备好了吗？开播后直接对她说句话，她会看着你回答。' : '请先在设置中保存火山数字人配置。'}
              </p>
              {config?.missing.length ? <p className="mt-2 text-[11px]" style={{ color: GOLD }}>还缺少：{config.missing.join('、')}</p> : null}
              {!configured && !loadingConfig && (
                <Button type="button" size="sm" variant="secondary" onClick={onOpenSettings} className="mt-4 gap-1.5">
                  <Settings className="size-3.5" />打开设置填写配置
                </Button>
              )}
            </div>
          )}

          {connecting && (
            <div className="absolute inset-0 z-10 flex flex-col items-center justify-center gap-4 bg-black/45">
              <div className="relative flex size-20 items-center justify-center">
                <span className="absolute size-20 animate-ping rounded-full opacity-30" style={{ background: LIVE_RED }} />
                <span className="absolute size-14 animate-pulse rounded-full opacity-50" style={{ background: LIVE_RED }} />
                <Radio className="relative size-7" />
              </div>
              <p className="text-[13px] tracking-widest text-white/80">{statusText}</p>
            </div>
          )}

          {/* Floating hearts and gifts */}
          <div aria-hidden className="pointer-events-none absolute inset-0 z-30 overflow-hidden">
            {floats.map(item => (
              <span
                key={item.id}
                className={`absolute bottom-32 ${item.big ? 'text-5xl' : 'text-2xl'}`}
                style={{ left: `${item.x}%`, animation: `${item.big ? 'live-gift' : 'live-rise'} ${item.big ? '2.2s' : '1.8s'} cubic-bezier(0.2,0.8,0.2,1) forwards` }}
              >
                {item.emoji}
              </span>
            ))}
          </div>

          {/* Caption + comment feed */}
          {live && (
            <div className={`absolute inset-x-3 z-20 max-w-[calc(100%-4.5rem)] space-y-1.5 ${activeError ? 'bottom-[7.6rem]' : 'bottom-24'}`}>
              <p key={caption} className="inline-block rounded-md bg-black/30 px-2 py-1 text-[11.5px] animate-[live-feed-in_0.5s_cubic-bezier(0.16,1,0.3,1)]" style={{ color: GOLD }}>
                {caption}
              </p>
              <div className="flex flex-col gap-1">
                {comments.map(comment => (
                  <p key={comment.id} className="w-fit max-w-full rounded-md bg-black/30 px-2 py-1 text-[12px] leading-5 animate-[live-feed-in_0.45s_cubic-bezier(0.16,1,0.3,1)]">
                    <span className="text-white/55">{comment.user}：</span>{comment.text}
                  </p>
                ))}
              </div>
            </div>
          )}

          {/* Right action rail, Douyin style */}
          <div className="absolute bottom-40 right-2.5 z-20 flex flex-col items-center gap-4">
            <button type="button" onClick={like} aria-label="点赞" className="flex flex-col items-center gap-1 text-white/90 transition-transform active:scale-90 motion-reduce:transition-none">
              <Heart className="size-7 drop-shadow-[0_2px_6px_rgba(0,0,0,0.5)]" fill={live ? LIVE_RED : 'currentColor'} stroke={live ? 'none' : 'currentColor'} />
              <span className="text-[10px] tabular-nums">{formatCount(likes)}</span>
            </button>
            <button type="button" onClick={() => pushComment('你', '说话即可互动，评论功能即将开放')} aria-label="评论" className="flex flex-col items-center gap-1 text-white/90 transition-transform active:scale-90">
              <MessageCircle className="size-7 drop-shadow-[0_2px_6px_rgba(0,0,0,0.5)]" />
              <span className="text-[10px]">评论</span>
            </button>
            <button type="button" onClick={sendGift} aria-label="送礼" className="flex flex-col items-center gap-1 text-white/90 transition-transform active:scale-90">
              <Gift className="size-7 drop-shadow-[0_2px_6px_rgba(0,0,0,0.5)]" />
              <span className="text-[10px]">礼物</span>
            </button>
          </div>

          {/* Bottom bar */}
          <div className="absolute inset-x-0 bottom-0 z-20 flex items-center gap-2 p-3">
            {live ? (
              <>
                <div className="min-w-0 flex-1 truncate rounded-full border border-white/15 bg-white/10 px-3.5 py-2.5 text-[12px] text-white/60">
                  {micOn ? '麦克风已开启，直接说：衢有礼，你好' : '点麦克风开启对话'}
                </div>
                <button
                  type="button"
                  onClick={() => void toggleMic()}
                  aria-pressed={micOn}
                  aria-label={micOn ? '关闭麦克风' : '开启麦克风'}
                  className={`grid size-11 shrink-0 place-items-center rounded-full shadow-lg transition-colors ${micOn ? 'text-white' : 'bg-white text-zinc-900'}`}
                  style={micOn ? { background: LIVE_RED } : undefined}
                >
                  {micOn ? <Mic className="size-5" /> : <MicOff className="size-5" />}
                </button>
                <button
                  type="button"
                  onClick={() => void stopSession('已手动结束直播')}
                  aria-label="结束直播"
                  title="结束直播"
                  className="grid size-11 shrink-0 place-items-center rounded-full bg-black/40 text-white/85 transition-colors hover:bg-black/60 hover:text-white"
                >
                  <PhoneOff className="size-5" />
                </button>
              </>
            ) : (
              <Button
                type="button"
                disabled={!configured || loadingConfig || connecting}
                onClick={() => void handleStart()}
                className="h-12 w-full gap-2 rounded-full text-[15px] font-semibold text-white shadow-[0_12px_32px_-8px_rgba(254,44,85,0.8)]"
                style={{ background: LIVE_RED }}
              >
                {connecting || loadingConfig ? <Loader2 className="size-4 animate-spin" /> : <Radio className="size-4" />}
                {connecting ? '正在建立会话' : loadingConfig ? '正在准备…' : '开始直播'}
              </Button>
            )}
          </div>

          {activeError && (
            <div role="alert" className="absolute inset-x-3 bottom-[4.4rem] z-30 flex items-center justify-between gap-3 rounded-lg border border-white/15 bg-black/70 px-3 py-2 text-[11.5px] text-white">
              <span className="min-w-0">{activeError}</span>
              {configError && (
                <button type="button" disabled={loadingConfig} onClick={() => void loadConfig()} className="flex shrink-0 items-center gap-1 text-white/80">
                  <RefreshCw className={`size-3 ${loadingConfig ? 'animate-spin' : ''}`} />重试
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
