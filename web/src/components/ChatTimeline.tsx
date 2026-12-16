import { useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react';
import { ChevronUp, Pause, Play, Plus } from 'lucide-react';
import { platforms } from '@/lib/chat';
import {
  formatRulerTick,
  formatTimecode,
  platformRatioLabel,
  STARTER_DIRECTIONS,
  waveformBars,
  type SfxClip,
  type TimelineClip,
} from '@/lib/timeline';

interface Props {
  hasDraft: boolean;
  clips: TimelineClip[];
  sfx: SfxClip[];
  totalDuration: number;
  playhead: number;
  playing: boolean;
  selectedShot: number;
  platform: string;
  disabled: boolean;
  canAddShot: boolean;
  onSeek: (sec: number) => void;
  onTogglePlay: () => void;
  onSelectShot: (index: number) => void;
  onAddShot: () => void;
  onChangePlatform: (platform: string) => void;
  onSelectStarter?: (prompt: string) => void;
}

function Waveform({ seed, barCount = 48 }: { seed: number; barCount?: number }) {
  const bars = useMemo(() => waveformBars(seed, barCount), [seed, barCount]);
  return (
    <svg
      aria-hidden="true"
      viewBox={`0 0 ${barCount * 3} 28`}
      preserveAspectRatio="none"
      className="pointer-events-none absolute inset-x-1 top-1 bottom-2.5 h-[calc(100%-12px)] w-[calc(100%-8px)] text-neutral-700 opacity-35 dark:text-neutral-300 dark:opacity-40"
    >
      {bars.map((h, i) => {
        const barH = Math.max(3, h * 22);
        const y = (24 - barH) / 2;
        return (
          <rect
            key={i}
            x={i * 3 + 0.6}
            y={y}
            width={1.5}
            height={barH}
            rx={0.6}
            fill="currentColor"
          />
        );
      })}
    </svg>
  );
}

const TRACK_ROWS = [
  { id: 'V1', kind: 'video' as const, title: '实景镜头' },
  { id: 'V2', kind: 'video' as const, title: '小礼动作' },
  { id: 'V3', kind: 'video' as const, title: '字卡字幕' },
  { id: 'A1', kind: 'audio' as const, title: '小礼配音' },
  { id: 'A2', kind: 'audio' as const, title: '氛围配乐' },
  { id: 'A3', kind: 'audio' as const, title: '音效点缀' },
];

const STARTER_TOTAL = 10.2;
const STARTER_A1 = [
  { label: '开场迎客', start: 0, duration: 2.3, seed: 11 },
  { label: '实景漫游', start: 2.38, duration: 3.1, seed: 23 },
  { label: '风味收尾', start: 5.56, duration: 4.1, seed: 37 },
];
const STARTER_A3 = [
  { label: '古琴轻响', start: 0.15, duration: 0.72, seed: 41 },
  { label: '水滴', start: 2.3, duration: 0.85, seed: 53 },
  { label: '掠过', start: 4.65, duration: 0.85, seed: 67 },
  { label: '铃声', start: 6.35, duration: 1.05, seed: 79 },
];

export function ChatTimeline({
  hasDraft,
  clips,
  sfx,
  totalDuration,
  playhead,
  playing,
  selectedShot,
  platform,
  disabled,
  canAddShot,
  onSeek,
  onTogglePlay,
  onSelectShot,
  onAddShot,
  onChangePlatform,
  onSelectStarter,
}: Props) {
  const tracksRef = useRef<HTMLDivElement>(null);
  const scrubbingRef = useRef(false);

  const [expanded, setExpanded] = useState(false);
  const effectiveTotal = hasDraft ? Math.max(totalDuration, 4) : STARTER_TOTAL;
  const rulerScaleMax = Math.max(effectiveTotal * 1.15, 10.5);

  const tickInterval = rulerScaleMax <= 14 ? 5 : rulerScaleMax <= 32 ? 10 : 15;
  const ticks = useMemo(() => {
    const list: number[] = [];
    for (let t = 0; t <= rulerScaleMax; t += tickInterval) {
      list.push(t);
    }
    return list;
  }, [rulerScaleMax, tickInterval]);

  function timeFromClientX(clientX: number): number {
    const el = tracksRef.current;
    if (!el) return 0;
    const rect = el.getBoundingClientRect();
    const ratio = (clientX - rect.left) / Math.max(rect.width, 1);
    return Math.max(0, Math.min(effectiveTotal, ratio * rulerScaleMax));
  }

  function handlePointerDown(e: ReactPointerEvent<HTMLDivElement>) {
    if ((e.target as HTMLElement).closest('button[data-clip="true"]')) return;
    scrubbingRef.current = true;
    e.currentTarget.setPointerCapture(e.pointerId);
    onSeek(timeFromClientX(e.clientX));
  }

  function handlePointerMove(e: ReactPointerEvent<HTMLDivElement>) {
    if (!scrubbingRef.current) return;
    onSeek(timeFromClientX(e.clientX));
  }

  function handlePointerUp(e: ReactPointerEvent<HTMLDivElement>) {
    if (!scrubbingRef.current) return;
    scrubbingRef.current = false;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
  }

  const pct = (sec: number) => `${Math.max(0, Math.min(100, (sec / rulerScaleMax) * 100))}%`;
  const widthPct = (dur: number) => `${Math.max(1.2, Math.min(100, (dur / rulerScaleMax) * 100))}%`;
  const playheadLeft = pct(Math.min(playhead, effectiveTotal));

  return (
    <section
      aria-label="多轨时间线"
      className={`flex shrink-0 flex-col border-t border-border bg-muted select-none ${expanded ? 'h-[236px] sm:h-[248px]' : ''}`}
    >
      {/* Top Transport Strip */}
      <div className="flex h-9 shrink-0 items-center justify-between border-b border-border bg-background px-3">
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={disabled || !hasDraft || !canAddShot}
            onClick={onAddShot}
            title={hasDraft ? (canAddShot ? '添加一镜' : '最多 8 镜') : '先在左侧或上方选择主题起稿'}
            aria-label="添加一镜"
            className="flex size-6 cursor-pointer items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Plus className="size-4" strokeWidth={1.8} />
          </button>
          <select
            aria-label="发布平台"
            disabled={disabled}
            value={platform}
            onChange={e => onChangePlatform(e.target.value)}
            className="h-6 cursor-pointer rounded-md border border-transparent bg-transparent px-1.5 text-[11px] font-medium text-muted-foreground transition-colors outline-none hover:border-border hover:bg-muted/60 hover:text-foreground focus-visible:border-foreground"
          >
            {Object.entries(platforms).map(([key, name]) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={onTogglePlay}
            aria-label={playing ? '暂停预览' : '播放预览'}
            className="flex size-6 cursor-pointer items-center justify-center rounded-md text-foreground transition-colors hover:bg-muted"
          >
            {playing ? <Pause className="size-3.5 fill-current" /> : <Play className="size-3.5 fill-current" />}
          </button>
          <span className="hidden min-[420px]:inline font-mono text-[11.5px] tracking-tight text-muted-foreground tabular-nums">
            <span className="font-medium text-foreground">{formatTimecode(playhead)}</span>
            <span className="mx-1 opacity-50">/</span>
            <span>{formatTimecode(effectiveTotal)}</span>
          </span>
        </div>

        <div className="flex items-center gap-1.5">
          <span className="hidden rounded border border-border bg-muted px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground sm:inline">
            {platformRatioLabel(platform)}
          </span>
          <button
            type="button"
            onClick={() => setExpanded(open => !open)}
            aria-expanded={expanded}
            className="flex h-7 shrink-0 items-center gap-1 rounded-md px-1 text-xs text-muted-foreground hover:bg-muted hover:text-foreground"
          >
            时间线<ChevronUp className={`size-3.5 ${expanded ? 'rotate-180' : ''}`} />
          </button>
        </div>
      </div>

      {/* Timeline Grid */}
      {expanded && <div className="flex min-h-0 flex-1 overflow-hidden">
        {/* Left Track Headers */}
        <div className="flex w-[72px] shrink-0 flex-col border-r border-border bg-background sm:w-[82px]">
          <div className="flex h-7 shrink-0 items-center justify-center border-b border-border font-mono text-[10.5px] font-medium text-muted-foreground tabular-nums">
            {formatTimecode(playhead, true)}
          </div>
          <div className="flex flex-1 flex-col">
            {TRACK_ROWS.map(row => (
              <div
                key={row.id}
                title={row.title}
                className="flex flex-1 items-center border-b border-border/70 px-2.5 last:border-b-0"
              >
                <span
                  className={`inline-flex h-[18px] min-w-[26px] items-center justify-center rounded-[5px] px-1.5 font-mono text-[10px] font-semibold tracking-wide ${
                    row.kind === 'video'
                      ? 'bg-neutral-900 text-white dark:bg-neutral-100 dark:text-neutral-950'
                      : 'border border-neutral-300 bg-neutral-100 text-neutral-700 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200'
                  }`}
                >
                  {row.id}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Right Interactive Tracks Area */}
        <div
          ref={tracksRef}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          className="relative flex min-w-0 flex-1 cursor-ew-resize flex-col bg-neutral-50/70 dark:bg-neutral-950"
        >
          {/* Time Ruler */}
          <div className="relative h-7 shrink-0 border-b border-border bg-neutral-50 dark:bg-neutral-900/60">
            {ticks.map(t => (
              <div
                key={t}
                style={{ left: pct(t) }}
                className="pointer-events-none absolute top-0 bottom-0 border-l border-border pl-1.5"
              >
                <span className="block pt-1 font-mono text-[10px] leading-none text-muted-foreground tabular-nums">
                  {formatRulerTick(t)}
                </span>
              </div>
            ))}
            {!hasDraft && (
              <span className="pointer-events-none absolute top-1.5 right-2.5 rounded border border-border bg-background px-1.5 py-0.5 text-[10px] text-muted-foreground">
                示例轨道 · 点击方向起稿
              </span>
            )}
          </div>

          {/* 6 Monochrome Tracks */}
          <div className="relative flex flex-1 flex-col">
            {/* V1: Scene / Direction 1 */}
            <div className="relative flex-1 border-b border-border/60">
              {hasDraft
                ? clips.map(clip => {
                    const active = clip.index === selectedShot;
                    return (
                      <button
                        key={`v1-${clip.index}`}
                        type="button"
                        data-clip="true"
                        onClick={() => {
                          onSelectShot(clip.index);
                          onSeek(clip.start);
                        }}
                        style={{ left: pct(clip.start), width: widthPct(Math.max(clip.duration - 0.08, 0.5)) }}
                        className={`absolute top-[3px] bottom-[3px] flex cursor-pointer items-end overflow-hidden rounded-[5px] border px-2 pb-1 text-left transition-all ${
                          active
                            ? 'z-10 border-neutral-950 bg-neutral-950 text-white ring-1 ring-neutral-950 ring-offset-1 ring-offset-background dark:border-white dark:bg-white dark:text-neutral-950 dark:ring-white'
                            : 'border-neutral-800 bg-neutral-800 text-neutral-100 hover:bg-neutral-900 dark:border-neutral-300 dark:bg-neutral-200 dark:text-neutral-900 dark:hover:bg-white'
                        }`}
                      >
                        <span className="pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-white/20 dark:bg-black/15" />
                        <span className="truncate text-[10.5px] font-medium leading-none">
                          {clip.sceneLabel}
                        </span>
                      </button>
                    );
                  })
                : (
                  <button
                    type="button"
                    data-clip="true"
                    onClick={() => onSelectStarter?.(STARTER_DIRECTIONS[0].prompt)}
                    style={{ left: '0%', width: widthPct(STARTER_DIRECTIONS[0].duration) }}
                    className="absolute top-[3px] bottom-[3px] flex cursor-pointer items-end overflow-hidden rounded-[5px] border border-neutral-900 bg-neutral-900 px-2.5 pb-1 text-left text-white transition-colors hover:bg-black dark:border-neutral-200 dark:bg-neutral-200 dark:text-neutral-950 dark:hover:bg-white"
                  >
                    <span className="pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-white/20 dark:bg-black/15" />
                    <span className="truncate text-[10.5px] font-medium leading-none">
                      {STARTER_DIRECTIONS[0].tag} · {STARTER_DIRECTIONS[0].name}
                    </span>
                  </button>
                )}
            </div>

            {/* V2: Avatar Action / Direction 2 */}
            <div className="relative flex-1 border-b border-border/60">
              {hasDraft
                ? clips.map(clip => {
                    const active = clip.index === selectedShot;
                    return (
                      <button
                        key={`v2-${clip.index}`}
                        type="button"
                        data-clip="true"
                        onClick={() => {
                          onSelectShot(clip.index);
                          onSeek(clip.start);
                        }}
                        style={{ left: pct(clip.start), width: widthPct(Math.max(clip.duration - 0.08, 0.5)) }}
                        className={`absolute top-[3px] bottom-[3px] flex cursor-pointer items-end overflow-hidden rounded-[5px] border px-2 pb-1 text-left transition-all ${
                          active
                            ? 'z-10 border-neutral-950 bg-neutral-800 text-white ring-1 ring-neutral-950/70 dark:border-white dark:bg-neutral-200 dark:text-neutral-950 dark:ring-white/70'
                            : 'border-neutral-700 bg-neutral-700 text-neutral-100 hover:bg-neutral-800 dark:border-neutral-400 dark:bg-neutral-300 dark:text-neutral-900 dark:hover:bg-neutral-200'
                        }`}
                      >
                        <span className="pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-white/15 dark:bg-black/15" />
                        <span className="truncate text-[10.5px] font-medium leading-none">
                          小礼 · {clip.actionLabel}
                        </span>
                      </button>
                    );
                  })
                : (
                  <button
                    type="button"
                    data-clip="true"
                    onClick={() => onSelectStarter?.(STARTER_DIRECTIONS[1].prompt)}
                    style={{ left: '0%', width: widthPct(STARTER_DIRECTIONS[1].duration) }}
                    className="absolute top-[3px] bottom-[3px] flex cursor-pointer items-end overflow-hidden rounded-[5px] border border-neutral-700 bg-neutral-700 px-2.5 pb-1 text-left text-white transition-colors hover:bg-neutral-800 dark:border-neutral-300 dark:bg-neutral-300 dark:text-neutral-950 dark:hover:bg-neutral-200"
                  >
                    <span className="pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-white/15 dark:bg-black/15" />
                    <span className="truncate text-[10.5px] font-medium leading-none">
                      {STARTER_DIRECTIONS[1].tag} · {STARTER_DIRECTIONS[1].name}
                    </span>
                  </button>
                )}
            </div>

            {/* V3: Subtitle / Direction 3 */}
            <div className="relative flex-1 border-b border-border/60">
              {hasDraft
                ? clips.map(clip => {
                    const active = clip.index === selectedShot;
                    return (
                      <button
                        key={`v3-${clip.index}`}
                        type="button"
                        data-clip="true"
                        onClick={() => {
                          onSelectShot(clip.index);
                          onSeek(clip.start);
                        }}
                        style={{ left: pct(clip.start), width: widthPct(Math.max(clip.duration - 0.08, 0.5)) }}
                        className={`absolute top-[3px] bottom-[3px] flex cursor-pointer items-end overflow-hidden rounded-[5px] border px-2 pb-1 text-left transition-all ${
                          active
                            ? 'z-10 border-neutral-950 bg-neutral-700 text-white ring-1 ring-neutral-950/70 dark:border-white dark:bg-neutral-300 dark:text-neutral-950 dark:ring-white/70'
                            : 'border-neutral-600 bg-neutral-600 text-neutral-50 hover:bg-neutral-700 dark:border-neutral-500 dark:bg-neutral-400 dark:text-neutral-950 dark:hover:bg-neutral-300'
                        }`}
                      >
                        <span className="pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-white/15 dark:bg-black/15" />
                        <span className="truncate text-[10.5px] font-medium leading-none">
                          {clip.shortText}
                        </span>
                      </button>
                    );
                  })
                : (
                  <button
                    type="button"
                    data-clip="true"
                    onClick={() => onSelectStarter?.(STARTER_DIRECTIONS[2].prompt)}
                    style={{ left: '0%', width: widthPct(STARTER_DIRECTIONS[2].duration) }}
                    className="absolute top-[3px] bottom-[3px] flex cursor-pointer items-end overflow-hidden rounded-[5px] border border-neutral-600 bg-neutral-600 px-2.5 pb-1 text-left text-white transition-colors hover:bg-neutral-700 dark:border-neutral-400 dark:bg-neutral-400 dark:text-neutral-950 dark:hover:bg-neutral-300"
                  >
                    <span className="pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-white/15 dark:bg-black/15" />
                    <span className="truncate text-[10.5px] font-medium leading-none">
                      {STARTER_DIRECTIONS[2].tag} · {STARTER_DIRECTIONS[2].name}
                    </span>
                  </button>
                )}
            </div>

            {/* A1: Voiceover clips with waveform */}
            <div className="relative flex-1 border-b border-border/60">
              {hasDraft
                ? clips.map(clip => (
                    <button
                      key={`a1-${clip.index}`}
                      type="button"
                      data-clip="true"
                      onClick={() => {
                        onSelectShot(clip.index);
                        onSeek(clip.start);
                      }}
                      style={{ left: pct(clip.start), width: widthPct(Math.max(clip.duration - 0.08, 0.5)) }}
                      className="absolute top-[3px] bottom-[3px] flex cursor-pointer items-end overflow-hidden rounded-[5px] border border-neutral-300 bg-neutral-200/90 px-2 pb-0.5 text-left transition-colors hover:bg-neutral-300/80 dark:border-neutral-700 dark:bg-neutral-800 dark:hover:bg-neutral-700"
                    >
                      <Waveform seed={clip.index * 17 + clip.text.length} barCount={Math.max(18, Math.round(clip.duration * 12))} />
                      <span className="relative z-[1] truncate text-[10px] font-medium leading-none text-neutral-900 dark:text-neutral-100">
                        {clip.index === 0 ? '开场配音' : clip.index === clips.length - 1 ? '收尾配音' : `第${clip.index + 1}镜配音`}
                      </span>
                    </button>
                  ))
                : STARTER_A1.map((seg, i) => (
                    <div
                      key={i}
                      style={{ left: pct(seg.start), width: widthPct(seg.duration) }}
                      className="pointer-events-none absolute top-[3px] bottom-[3px] flex items-end overflow-hidden rounded-[5px] border border-neutral-300 bg-neutral-200/90 px-2 pb-0.5 dark:border-neutral-700 dark:bg-neutral-800"
                    >
                      <Waveform seed={seg.seed} barCount={36} />
                      <span className="relative z-[1] truncate text-[10px] font-medium leading-none text-neutral-900 dark:text-neutral-100">
                        {seg.label}
                      </span>
                    </div>
                  ))}
            </div>

            {/* A2: BGM with fade envelope */}
            <div className="relative flex-1 border-b border-border/60">
              <div
                style={{
                  left: '0%',
                  width: widthPct(hasDraft ? totalDuration : 7.8),
                }}
                className="pointer-events-none absolute top-[3px] bottom-[3px] flex items-end overflow-hidden rounded-[5px] border border-neutral-300 bg-neutral-200/75 px-2 pb-0.5 dark:border-neutral-700 dark:bg-neutral-800/85"
              >
                <Waveform seed={99} barCount={72} />
                <svg
                  aria-hidden="true"
                  viewBox="0 0 100 28"
                  preserveAspectRatio="none"
                  className="pointer-events-none absolute inset-0 h-full w-full text-neutral-900 dark:text-neutral-100"
                >
                  <polygon points="0,28 12,4 86,4 100,28" fill="currentColor" fillOpacity="0.08" />
                  <polyline points="0,28 12,4 86,4 100,28" fill="none" stroke="currentColor" strokeOpacity="0.28" strokeWidth="1" />
                </svg>
                <span className="relative z-[1] truncate text-[10px] font-medium leading-none text-neutral-900 dark:text-neutral-100">
                  江南轻柔配乐 · -18 dB
                </span>
              </div>
            </div>

            {/* A3: SFX accents */}
            <div className="relative flex-1">
              {(hasDraft ? sfx : STARTER_A3).map((item, i) => (
                <div
                  key={'id' in item ? item.id : i}
                  style={{ left: pct(item.start), width: widthPct(item.duration) }}
                  className="pointer-events-none absolute top-[3px] bottom-[3px] flex items-end overflow-hidden rounded-[5px] border border-neutral-300 bg-neutral-200/70 px-1.5 pb-0.5 dark:border-neutral-700 dark:bg-neutral-800/75"
                >
                  <Waveform seed={131 + i * 19} barCount={16} />
                  <span className="relative z-[1] truncate text-[10px] font-medium leading-none text-neutral-800 dark:text-neutral-200">
                    {item.label}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Playhead Handle & Vertical Line */}
          <div
            style={{ left: playheadLeft }}
            className="pointer-events-none absolute top-0 bottom-0 z-20 -translate-x-1/2"
          >
            <div className="mx-auto h-0 w-0 border-x-[6px] border-t-[9px] border-x-transparent border-t-foreground" />
            <div className="mx-auto h-full w-[1.5px] bg-foreground" />
          </div>
        </div>
      </div>}
    </section>
  );
}
