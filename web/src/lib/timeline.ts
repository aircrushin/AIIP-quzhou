import type { ChatDraft } from './chat.ts';
import type { Library } from '../types/studio.ts';

export interface TimelineClip {
  index: number;
  start: number;
  duration: number;
  end: number;
  sceneId: string;
  sceneLabel: string;
  sceneUrl: string;
  actionId: string;
  actionLabel: string;
  text: string;
  shortText: string;
}

export interface SfxClip {
  id: string;
  label: string;
  start: number;
  duration: number;
}

export interface StarterDirection {
  id: string;
  sceneId: string;
  tag: string;
  name: string;
  subtitle: string;
  prompt: string;
  duration: number;
}

export const STARTER_DIRECTIONS: StarterDirection[] = [
  {
    id: 'night_lanterns',
    sceneId: 'shuitingmen_lanterns',
    tag: '夜游导览',
    name: '水亭门亮灯了',
    subtitle: '以灯笼夜景切入，小礼作揖迎客，再转场刚出炉的衢州烤饼。',
    prompt: '让小礼带我夜游水亭门，再去吃一只刚出炉的烤饼。',
    duration: 9.6,
  },
  {
    id: 'xianla_food',
    sceneId: 'xianla_braised',
    tag: '鲜辣逛吃',
    name: '鲜辣之后，来一口甜',
    subtitle: '从三头一掌热气开场，再切常山双柚汁收尾，节奏明快适合种草。',
    prompt: '从三头一掌讲到常山双柚汁，拍一段逛吃衢州的短片。',
    duration: 7.8,
  },
  {
    id: 'lanke_story',
    sceneId: 'lanke_mountain',
    tag: '人文故事',
    name: '一局棋的工夫',
    subtitle: '在烂柯山娓娓道来观棋典故，最后推远望向江郎山三爿石。',
    prompt: '让小礼在烂柯山讲一个观棋的故事，最后望向江郎山。',
    duration: 6.2,
  },
];

export function estimateShotDuration(text: string): number {
  const chars = text.trim().length;
  if (!chars) return 3;
  return Math.max(2.6, Math.round((chars / 4) * 10) / 10);
}

export function buildTimelineClips(draft: ChatDraft, assets: Library): { clips: TimelineClip[]; totalDuration: number; sfx: SfxClip[] } {
  let cursor = 0;
  const clips: TimelineClip[] = draft.shots.map((shot, index) => {
    const duration = estimateShotDuration(shot.text);
    const scene = assets.scenes.find(s => s.id === shot.scene);
    const action = assets.actions.find(a => a.id === shot.action);
    const trimmed = shot.text.trim();
    const clip: TimelineClip = {
      index,
      start: cursor,
      duration,
      end: cursor + duration,
      sceneId: shot.scene,
      sceneLabel: scene?.label ?? shot.scene,
      sceneUrl: scene?.url ?? '',
      actionId: shot.action,
      actionLabel: action?.label ?? shot.action,
      text: trimmed,
      shortText: trimmed ? (trimmed.length > 12 ? `${trimmed.slice(0, 12)}…` : trimmed) : `第 ${index + 1} 镜字幕`,
    };
    cursor += duration;
    return clip;
  });

  const totalDuration = Math.max(cursor, 3);
  const sfxNames = ['古琴轻响', '风声掠过', '水滴转场', '铜铃轻响', '木鱼清音', '竹叶轻拂'];
  const sfx: SfxClip[] = clips.map((clip, i) => ({
    id: `sfx-${i}`,
    label: sfxNames[i % sfxNames.length],
    start: i === 0 ? 0.15 : Math.max(0.15, clip.start - 0.15),
    duration: Math.min(1.1, Math.max(0.65, clip.duration * 0.28)),
  }));

  return { clips, totalDuration, sfx };
}

export function activeShotAtTime(clips: TimelineClip[], timeSec: number): number {
  if (!clips.length) return 0;
  const idx = clips.findIndex(c => timeSec >= c.start && timeSec < c.end);
  if (idx >= 0) return idx;
  return timeSec <= 0 ? 0 : clips.length - 1;
}

export function formatTimecode(seconds: number, colonFrames = false): string {
  const clamped = Math.max(0, Number.isFinite(seconds) ? seconds : 0);
  const mins = Math.floor(clamped / 60);
  const secs = Math.floor(clamped % 60);
  const hundredths = Math.floor((clamped - Math.floor(clamped)) * 100);
  const mm = String(mins).padStart(2, '0');
  const ss = String(secs).padStart(2, '0');
  const ff = String(Math.min(99, hundredths)).padStart(2, '0');
  return colonFrames ? `${mm}:${ss}:${ff}` : `${mm}:${ss}.${ff}`;
}

export function formatRulerTick(seconds: number): string {
  const clamped = Math.max(0, Math.round(seconds));
  const mins = Math.floor(clamped / 60);
  const secs = clamped % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}:00`;
}

export function platformAspectClass(platform: string): string {
  switch (platform) {
    case 'xiaohongshu':
      return 'aspect-[3/4]';
    case 'bilibili':
      return 'aspect-[16/9]';
    case 'weibo':
      return 'aspect-square';
    default:
      return 'aspect-[9/16]';
  }
}

export function platformRatioLabel(platform: string): string {
  switch (platform) {
    case 'xiaohongshu':
      return '3:4';
    case 'bilibili':
      return '16:9';
    case 'weibo':
      return '1:1';
    default:
      return '9:16';
  }
}

export function waveformBars(seed: number, count: number): number[] {
  const bars: number[] = [];
  let x = (seed + 1) * 9301 + 49297;
  for (let i = 0; i < count; i++) {
    x = (x * 48271) % 2147483647;
    const n = (x % 1000) / 1000;
    const envelope = Math.sin(((i + 0.5) / count) * Math.PI);
    const height = Math.max(0.18, Math.min(0.96, (0.28 + n * 0.72) * (0.45 + 0.55 * envelope)));
    bars.push(height);
  }
  return bars;
}
