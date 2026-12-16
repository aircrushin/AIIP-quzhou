import { useEffect, useRef, useState } from 'react';
import type { KeyboardEvent, PointerEvent, RefObject } from 'react';
import { Download, Play, Scissors, Trash2, Undo2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { bounds, splitAt, trim, validCuts } from '@/lib/video-cut';
import type { Span } from '@/lib/video-cut';

interface Props {
  videoRef: RefObject<HTMLVideoElement | null>;
  campaign: string;
  platform: string;
  duration: number;
  token: string;
}

interface Drag {
  before: Span[];
  latest: Span[];
  index: number;
  edge: 0 | 1;
  x: number;
  width: number;
}

function clock(ms: number) {
  const cs = Math.floor(ms / 10);
  return `${String(Math.floor(cs / 6000)).padStart(2, '0')}:${String(Math.floor(cs / 100) % 60).padStart(2, '0')}.${String(cs % 100).padStart(2, '0')}`;
}

export function VideoCut({ videoRef, campaign, platform, duration, token }: Props) {
  const key = `quyouli-video-cut:v1:${campaign}:${platform}:${duration}`;
  const [spans, setSpans] = useState<Span[]>(() => {
    try {
      const saved: unknown = JSON.parse(sessionStorage.getItem(key) ?? 'null');
      if (validCuts(saved, duration)) return saved;
    } catch { /* Storage may be disabled. */ }
    return [[0, duration]];
  });
  const [past, setPast] = useState<Span[][]>([]);
  const [picked, select] = useState(0);
  const [time, setTime] = useState(() => Math.round((videoRef.current?.currentTime ?? 0) * 1000));
  const [playing, setPlaying] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState('');
  const [error, setError] = useState('');
  const track = useRef<HTMLDivElement>(null);
  const drag = useRef<Drag | null>(null);
  const version = useRef(0);
  const active = Math.min(picked, spans.length - 1);
  const kept = spans.reduce((total, [a, b]) => total + b - a, 0);
  const split = splitAt(spans, time);
  const changed = spans.length > 1 || spans[0][0] > 0 || spans[0][1] < duration;

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    const update = () => setTime(Math.round(video.currentTime * 1000));
    video.addEventListener('timeupdate', update);
    video.addEventListener('seeked', update);
    return () => {
      video.removeEventListener('timeupdate', update);
      video.removeEventListener('seeked', update);
      video.pause();
    };
  }, [videoRef]);

  useEffect(() => {
    const video = videoRef.current;
    if (!playing || !video) return;
    let frame = 0;
    const stop = () => setPlaying(false);
    const tick = () => {
      const t = video.currentTime * 1000;
      if (!video.seeking && !spans.some(([a, b]) => t >= a - 1 && t < b)) {
        const next = spans.find(([a]) => a > t);
        if (next) video.currentTime = next[0] / 1000;
        else {
          video.pause();
          video.currentTime = spans.at(-1)![1] / 1000;
          return;
        }
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    video.addEventListener('pause', stop);
    video.addEventListener('ended', stop);
    return () => {
      cancelAnimationFrame(frame);
      video.removeEventListener('pause', stop);
      video.removeEventListener('ended', stop);
    };
  }, [playing, spans, videoRef]);

  function seek(ms: number) {
    const video = videoRef.current;
    if (!video) return;
    video.pause();
    setPlaying(false);
    video.currentTime = ms / 1000;
    setTime(ms);
  }

  function save(next: Span[]) {
    setSpans(next);
    version.current++;
    setResult('');
    setError('');
    try { sessionStorage.setItem(key, JSON.stringify(next)); } catch { /* Keep local state. */ }
  }

  function change(next: Span[], previous = spans) {
    setPast(history => [...history.slice(-39), previous]);
    save(next);
  }

  function startDrag(event: PointerEvent<HTMLButtonElement>, index: number, edge: 0 | 1) {
    if (event.button !== 0 || drag.current || !track.current) return;
    event.stopPropagation();
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { before: spans, latest: spans, index, edge, x: event.clientX, width: track.current.clientWidth };
    select(index);
    seek(spans[index][edge]);
  }

  function moveDrag(event: PointerEvent<HTMLButtonElement>) {
    const d = drag.current;
    if (!d || !event.currentTarget.hasPointerCapture(event.pointerId)) return;
    const target = d.before[d.index][d.edge] + (event.clientX - d.x) / d.width * duration;
    d.latest = trim(d.before, d.index, d.edge, target, duration);
    setSpans(d.latest);
    seek(d.latest[d.index][d.edge]);
  }

  function endDrag(cancelled: boolean) {
    const d = drag.current;
    if (!d) return;
    drag.current = null;
    if (cancelled) setSpans(d.before);
    else if (d.before[d.index][d.edge] !== d.latest[d.index][d.edge]) change(d.latest, d.before);
  }

  function adjust(event: KeyboardEvent, index: number, edge: 0 | 1) {
    const [min, max] = bounds(spans, index, edge, duration);
    const step = event.shiftKey ? 1000 : 40;
    const old = spans[index][edge];
    const targets: Record<string, number | undefined> = { ArrowLeft: old - step, ArrowDown: old - step, ArrowRight: old + step,
      ArrowUp: old + step, Home: min, End: max };
    const target = targets[event.key];
    if (target === undefined) return;
    event.preventDefault();
    const next = trim(spans, index, edge, target, duration);
    if (old !== next[index][edge]) change(next);
    select(index);
    seek(next[index][edge]);
  }

  function preview() {
    const video = videoRef.current;
    if (!video) return;
    if (playing) { video.pause(); return; }
    video.currentTime = spans[0][0] / 1000;
    setPlaying(true);
    void video.play().catch(() => setPlaying(false));
  }

  async function exportMovie(ranges: Span[]) {
    setBusy(true);
    setResult('');
    setError('');
    const revision = version.current;
    try {
      const response = await fetch('/api/video-cut', {
        method: 'POST', headers: { 'Content-Type': 'application/json', ...(token && { 'X-Studio-Token': token }) },
        body: JSON.stringify({ campaign_id: campaign, platform, ranges }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || '剪切导出失败。');
      if (revision === version.current) setResult(data.url);
    } catch (err) {
      setError(err instanceof Error ? err.message : '剪切导出失败，请重试。');
    } finally { setBusy(false); }
  }

  return (
    <section aria-label="视频剪切时间线" className="min-w-0 space-y-3 rounded-lg border p-3 sm:p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold">视频剪切 <span className="ml-1 text-xs font-normal text-muted-foreground">原片不变</span></h3>
        <p className="font-mono text-xs tabular-nums">{clock(time)} / {clock(duration)} <span className="ml-2 text-muted-foreground">保留 {clock(kept)}</span></p>
      </div>
      <input aria-label="视频播放头" aria-valuetext={clock(time)} type="range" min={0} max={duration} step={1}
        value={Math.min(time, duration)} onChange={e => seek(Number(e.target.value))} className="block w-full accent-primary" />
      <div ref={track} className="relative h-11 select-none rounded-md border bg-muted/60"
        onPointerDown={e => {
          const { left, width } = e.currentTarget.getBoundingClientRect();
          seek(Math.round(Math.min(1, Math.max(0, (e.clientX - left) / width)) * duration));
        }}>
        {spans.map(([a, b], i) => (
          <div key={i} className={`absolute inset-y-0 rounded-sm border ${i === active ? 'border-primary bg-primary/20' : 'border-border bg-background'}`}
            style={{ left: `${100 * a / duration}%`, width: `${100 * (b - a) / duration}%`, zIndex: i === active ? 2 : 1 }}>
            <button aria-label={`定位片段 ${i + 1}`} aria-pressed={i === active} type="button"
              className="h-full w-full overflow-hidden font-mono text-xs focus-visible:outline-2"
              onPointerDown={e => e.stopPropagation()} onClick={e => {
                select(i);
                const { left, width } = e.currentTarget.getBoundingClientRect();
                seek(e.detail && width ? a + Math.round((b - a) * Math.min(1, Math.max(0, (e.clientX - left) / width))) : a);
              }}>{i + 1}</button>
            {i === active && ([0, 1] as const).map(edge => {
              const [min, max] = bounds(spans, i, edge, duration);
              const label = edge === 0 ? '裁剪起点' : '裁剪终点';
              return <button key={edge} type="button" role="slider" aria-label={label} title={label}
                aria-valuemin={min} aria-valuemax={max} aria-valuenow={spans[i][edge]} aria-valuetext={clock(spans[i][edge])}
                className={`absolute inset-y-0 flex w-5 touch-none cursor-ew-resize items-center justify-center focus-visible:outline-2 ${edge === 0 ? 'left-0' : 'right-0'}`}
                onPointerDown={e => startDrag(e, i, edge)} onPointerMove={moveDrag}
                onPointerUp={() => endDrag(false)} onLostPointerCapture={() => endDrag(true)} onKeyDown={e => adjust(e, i, edge)}>
                <span aria-hidden="true" className="pointer-events-none h-6 w-1.5 rounded-full bg-primary" />
              </button>;
            })}
          </div>
        ))}
        <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 z-10 w-px bg-foreground"
          style={{ left: `${100 * Math.min(time, duration) / duration}%` }} />
      </div>
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <label className="flex items-center gap-2">选中片段
          <select className="rounded-md border bg-background px-2 py-1.5" value={active}
            onChange={e => { const i = Number(e.target.value); select(i); seek(spans[i][0]); }}>
            {spans.map(([a, b], i) => <option key={i} value={i}>{i + 1} · {clock(a)} 至 {clock(b)}</option>)}
          </select>
        </label>
        <Button variant="outline" size="sm" onClick={preview}><Play className="size-3.5" />{playing ? '暂停预览' : '预览保留片段'}</Button>
        <Button variant="outline" size="sm" disabled={!split} onClick={() => {
          if (!split) return;
          select(split.findIndex(([a]) => a === time));
          seek(time);
          change(split);
        }}><Scissors className="size-3.5" />在播放头分割</Button>
        <Button variant="outline" size="sm" disabled={spans.length === 1} onClick={() => {
          const next = spans.filter((_, i) => i !== active);
          seek(next[Math.min(active, next.length - 1)][0]);
          change(next);
        }}><Trash2 className="size-3.5" />移除选中片段</Button>
        <Button variant="ghost" size="sm" disabled={!past.length} onClick={() => {
          const next = past.at(-1)!;
          seek(next[Math.min(active, next.length - 1)][0]);
          setPast(past.slice(0, -1));
          save(next);
        }}><Undo2 className="size-3.5" />撤销</Button>
      </div>
      <p className="text-xs text-muted-foreground">拖动选中片段的两端裁剪，或用方向键微调（Shift 加快）。先定位播放头，再分割。每段至少 0.2 秒。</p>
      <div className="flex flex-wrap items-center gap-2 border-t pt-3">
        <Button size="sm" disabled={busy || !changed} onClick={() => void exportMovie(spans)}><Download className="size-3.5" />{busy ? '本机导出中…' : '导出剪切版'}</Button>
        <Button size="sm" variant="outline" disabled={busy || spans.length === 1} onClick={() => void exportMovie([spans[active]])}>仅导出选中片段</Button>
        {result && <a role="status" href={result} download className="text-sm font-medium text-primary underline">下载剪切 MP4</a>}
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      </div>
    </section>
  );
}
