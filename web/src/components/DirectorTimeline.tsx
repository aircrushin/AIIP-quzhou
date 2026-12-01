import { Camera, Clapperboard, Image as ImageIcon, Play } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Frame, FrameDescription, FrameHeader, FramePanel, FrameTitle } from '@/components/ui/frame';
import { Separator } from '@/components/ui/separator';
import type { ActionPlan, DirectorPlan } from '@/types/studio';

interface DirectorTimelineProps {
  actionPlan: ActionPlan | null;
  directorPlan: DirectorPlan | null;
  currentTime: number;
  duration: number;
  hasVideo: boolean;
  onSeek: (sec: number) => void;
}

function formatTime(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return '00:00.0';
  const mins = Math.floor(sec / 60);
  const rem = sec % 60;
  return `${String(mins).padStart(2, '0')}:${rem.toFixed(1).padStart(4, '0')}`;
}

function getActionTone(actionId: string, isCurrent: boolean): string {
  if (isCurrent) {
    return 'border-foreground bg-foreground text-background shadow-xs';
  }
  if (actionId.includes('zuoyi')) {
    return 'border-amber-500/30 bg-amber-500/8 text-amber-800 hover:bg-amber-500/15 dark:text-amber-300';
  }
  if (actionId.includes('recommend')) {
    return 'border-emerald-500/30 bg-emerald-500/8 text-emerald-800 hover:bg-emerald-500/15 dark:text-emerald-300';
  }
  if (actionId.includes('explain')) {
    return 'border-blue-500/30 bg-blue-500/8 text-blue-800 hover:bg-blue-500/15 dark:text-blue-300';
  }
  return 'border-border bg-muted/60 text-foreground hover:bg-accent';
}

export function DirectorTimeline({
  actionPlan,
  directorPlan,
  currentTime,
  duration,
  hasVideo,
  onSeek,
}: DirectorTimelineProps) {
  const actionBeats = actionPlan?.beats ?? [];
  const brollInserts = directorPlan?.broll_inserts ?? [];
  const cameraBeats = directorPlan?.camera_beats ?? [];

  return (
    <Frame>
      <FrameHeader className="flex-row items-center justify-between gap-4 py-3.5">
        <div>
          <FrameTitle>多轨导演编排时间轴</FrameTitle>
          <FrameDescription className="text-xs">
            点击任意节拍节点，画面自动定位并播放
          </FrameDescription>
        </div>
        {hasVideo ? (
          <Badge variant="outline" size="lg" className="font-mono tabular-nums">
            <Play className="size-3" />
            {formatTime(currentTime)} / {formatTime(duration)}
          </Badge>
        ) : null}
      </FrameHeader>

      <FramePanel className="space-y-4 p-5">
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 font-medium text-foreground text-xs">
              <Clapperboard className="size-3.5 text-muted-foreground" />
              动作编排轨
            </span>
            <span className="text-muted-foreground text-[11px]">
              同图首尾帧多动作无缝拼接
            </span>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {actionBeats.length > 0 ? (
              actionBeats.map((beat, index) => {
                const nextStart = actionBeats[index + 1]?.start_sec ?? duration;
                const isCurrent =
                  hasVideo && currentTime >= beat.start_sec && currentTime < nextStart;
                return (
                  <button
                    key={`${beat.action_id}-${beat.start_sec}-${index}`}
                    type="button"
                    disabled={!hasVideo}
                    onClick={() => onSeek(beat.start_sec)}
                    className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition-all disabled:cursor-not-allowed disabled:opacity-50 ${getActionTone(
                      beat.action_id,
                      isCurrent,
                    )}`}
                  >
                    <span>{beat.label}</span>
                    <span className="font-mono text-[11px] opacity-75">
                      {beat.start_sec.toFixed(1)}s
                    </span>
                  </button>
                );
              })
            ) : (
              <span className="text-muted-foreground text-xs">该批次未启用多动作编排轨</span>
            )}
          </div>
        </div>

        <Separator />

        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 font-medium text-foreground text-xs">
              <ImageIcon className="size-3.5 text-muted-foreground" />
              文旅实景 B-Roll 轨
            </span>
            <span className="text-muted-foreground text-[11px]">
              字幕关键词卡点切入 · 玉磬轻提示音
            </span>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {brollInserts.length > 0 ? (
              brollInserts.map((item, index) => {
                const isCurrent =
                  hasVideo && currentTime >= item.start_sec && currentTime <= item.end_sec;
                return (
                  <button
                    key={`${item.title}-${item.start_sec}-${index}`}
                    type="button"
                    disabled={!hasVideo}
                    onClick={() => onSeek(item.start_sec)}
                    className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition-all disabled:cursor-not-allowed disabled:opacity-50 ${
                      isCurrent
                        ? 'border-foreground bg-foreground text-background shadow-xs'
                        : 'border-border bg-secondary/70 text-foreground hover:border-foreground/35 hover:bg-accent'
                    }`}
                  >
                    <span>{item.title}</span>
                    <span className="font-mono text-[11px] opacity-75">
                      {item.start_sec.toFixed(1)}–{item.end_sec.toFixed(1)}s
                    </span>
                  </button>
                );
              })
            ) : (
              <span className="text-muted-foreground text-xs">当前平台无实景画卡</span>
            )}
          </div>
        </div>

        <Separator />

        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 font-medium text-foreground text-xs">
              <Camera className="size-3.5 text-muted-foreground" />
              动态景别轨
            </span>
            <span className="text-muted-foreground text-[11px]">
              中景缓推 / 微近景 / 呼吸拉远
            </span>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {cameraBeats.length > 0 ? (
              cameraBeats.map((beat, index) => {
                const nextStart = cameraBeats[index + 1]?.start_sec ?? duration;
                const isCurrent =
                  hasVideo && currentTime >= beat.start_sec && currentTime < nextStart;
                return (
                  <button
                    key={`${beat.shot_type}-${beat.start_sec}-${index}`}
                    type="button"
                    disabled={!hasVideo}
                    onClick={() => onSeek(beat.start_sec)}
                    className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition-all disabled:cursor-not-allowed disabled:opacity-50 ${
                      isCurrent
                        ? 'border-foreground bg-foreground text-background shadow-xs'
                        : 'border-border bg-background text-muted-foreground hover:border-foreground/35 hover:text-foreground'
                    }`}
                  >
                    <span>{beat.shot_type}</span>
                    <span className="font-mono text-[11px] opacity-75">
                      {beat.start_sec.toFixed(1)}s
                    </span>
                  </button>
                );
              })
            ) : (
              <span className="text-muted-foreground text-xs">固定机位</span>
            )}
          </div>
        </div>
      </FramePanel>
    </Frame>
  );
}
