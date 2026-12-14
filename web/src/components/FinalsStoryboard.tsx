import { useEffect, useState } from 'react';
import {
  Camera,
  ChevronLeft,
  ChevronRight,
  Clapperboard,
  Film,
  Headphones,
  Pause,
  Play,
  Sparkles,
  Subtitles,
  UserCheck,
  Video,
} from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import type { ChatState } from '@/lib/chat';
import {
  buildClipSeedFromAct,
  buildClipSeedFromShot,
  filterShots,
  formatTimeRange,
  resolveFinalsShowcase,
  shotWidthPercent,
  type FinalsShowcase,
  type ShotFilter,
} from '@/lib/finals';
import type { Library } from '@/types/studio';

interface FinalsStoryboardProps {
  finals?: FinalsShowcase | null;
  assets?: Library;
  onImportClip?: (seed: ChatState) => void;
}

const ACT_COLORS: Record<number, { bar: string; active: string; badge: string; label: string }> = {
  1: {
    bar: 'bg-[#1C3D3A]/65 hover:bg-[#1C3D3A]',
    active: 'bg-[#1C3D3A] ring-2 ring-[#C99A4E] ring-offset-1 ring-offset-background',
    badge: 'border-[#1C3D3A]/35 bg-[#1C3D3A]/10 text-[#1C3D3A] dark:text-[#9AC4B5]',
    label: '青瓷黛 · 初遇',
  },
  2: {
    bar: 'bg-[#B83B2A]/65 hover:bg-[#B83B2A]',
    active: 'bg-[#B83B2A] ring-2 ring-[#C99A4E] ring-offset-1 ring-offset-background',
    badge: 'border-[#B83B2A]/35 bg-[#B83B2A]/10 text-[#B83B2A] dark:text-[#F09A8C]',
    label: '暖炉火 · 待客',
  },
  3: {
    bar: 'bg-[#C99A4E]/75 hover:bg-[#C99A4E]',
    active: 'bg-[#C99A4E] ring-2 ring-[#1C3D3A] ring-offset-1 ring-offset-background dark:ring-[#F7F3EA]',
    badge: 'border-[#C99A4E]/45 bg-[#C99A4E]/15 text-[#8D6828] dark:text-[#E2B466]',
    label: '烂柯金 · 回礼',
  },
};

const ACTION_LABELS: Record<string, string> = {
  action_zuoyi: '低位作揖迎客',
  action_explain: '温和摊掌讲解',
  action_recommend: '侧手轻引推荐',
  action_idle: '自然呼吸眨眼',
};

export function FinalsStoryboard({ finals, assets, onImportClip }: FinalsStoryboardProps) {
  const showcase = resolveFinalsShowcase(finals);
  const [selectedNo, setSelectedNo] = useState<string>(showcase.shots[0]?.number ?? '01');
  const [filter, setFilter] = useState<ShotFilter>('all');
  const [previewMedia, setPreviewMedia] = useState<'scene' | 'action'>('scene');
  const [autoTour, setAutoTour] = useState(false);

  const selectedIndex = Math.max(
    0,
    showcase.shots.findIndex(shot => shot.number === selectedNo),
  );
  const activeShot = showcase.shots[selectedIndex] ?? showcase.shots[0];
  const visibleShots = filterShots(showcase.shots, filter);

  useEffect(() => {
    if (!autoTour || showcase.shots.length === 0) return;
    const timer = window.setInterval(() => {
      setSelectedNo(prev => {
        const idx = showcase.shots.findIndex(s => s.number === prev);
        const next = showcase.shots[(idx + 1) % showcase.shots.length];
        return next?.number ?? '01';
      });
    }, 3200);
    return () => window.clearInterval(timer);
  }, [autoTour, showcase.shots]);

  const validScenes = assets?.scenes.map(s => s.id);
  const validActions = assets?.actions.map(a => a.id);

  const selectShot = (shotNo: string) => {
    setSelectedNo(shotNo);
    const target = showcase.shots.find(s => s.number === shotNo);
    if (target && !target.on_camera_quyouli) {
      setPreviewMedia('scene');
    }
  };

  const stepShot = (delta: number) => {
    if (!showcase.shots.length) return;
    const nextIdx = (selectedIndex + delta + showcase.shots.length) % showcase.shots.length;
    selectShot(showcase.shots[nextIdx].number);
  };

  const sceneThumb = (shotSceneId: string, directUrl: string) => {
    if (directUrl) return directUrl;
    return assets?.scenes.find(s => s.id === shotSceneId)?.url ?? '';
  };

  const actionClip = (shotActionId: string, directUrl: string) => {
    if (directUrl) return directUrl;
    return assets?.actions.find(a => a.id === shotActionId)?.url ?? '';
  };

  const activeSceneUrl = activeShot ? sceneThumb(activeShot.recommended_scene, activeShot.scene_url) : '';
  const activeActionUrl = activeShot ? actionClip(activeShot.recommended_action, activeShot.action_url) : '';
  const activeActColor = activeShot ? ACT_COLORS[activeShot.act_number] ?? ACT_COLORS[1] : ACT_COLORS[1];

  const filterButtons: { id: ShotFilter; label: string; count: number }[] = [
    { id: 'all', label: '全部镜次', count: showcase.shots.length },
    { id: 'act_1', label: '第一幕', count: showcase.shots.filter(s => s.act_number === 1).length },
    { id: 'act_2', label: '第二幕', count: showcase.shots.filter(s => s.act_number === 2).length },
    { id: 'act_3', label: '第三幕', count: showcase.shots.filter(s => s.act_number === 3).length },
    { id: 'on_camera', label: '小礼出镜', count: showcase.shots.filter(s => s.on_camera_quyouli).length },
    { id: 'key_moments', label: '高光名场面', count: showcase.shots.filter(s => Boolean(s.key_moment)).length },
  ];

  return (
    <div className="space-y-6">
      {/* Film Header Banner */}
      <section className="relative overflow-hidden rounded-2xl border border-[#1C3D3A]/20 bg-gradient-to-br from-[#1C3D3A]/[0.08] via-background to-[#B83B2A]/[0.06] p-5 sm:p-6 dark:border-[#C99A4E]/25 dark:from-[#1C3D3A]/35 dark:via-background dark:to-[#B83B2A]/15">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-3xl space-y-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge className="bg-[#1C3D3A] text-[#F7F3EA]">决赛主片分镜</Badge>
              <Badge variant="outline" className="border-[#C99A4E]/50 text-[#8D6828] dark:text-[#E2B466]">
                {showcase.specs.duration_sec}s · {showcase.specs.shot_count} 镜
              </Badge>
              <Badge variant="outline">
                {showcase.specs.aspect_ratio} · {showcase.specs.resolution} · {showcase.specs.fps} fps
              </Badge>
            </div>
            <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
              {showcase.title}
              <span className="ml-2.5 text-sm font-normal text-muted-foreground">{showcase.subtitle}</span>
            </h2>
            <blockquote className="border-l-2 border-[#B83B2A] pl-3 text-sm font-medium leading-6 text-foreground">
              {showcase.logline}
            </blockquote>
            {showcase.director_note && (
              <p className="text-xs leading-6 text-muted-foreground sm:text-sm">{showcase.director_note}</p>
            )}
            {showcase.characters && (
              <p className="text-xs text-muted-foreground">
                <span className="font-medium text-foreground/80">人物设定：</span>
                {showcase.characters}
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant={autoTour ? 'default' : 'outline'}
              onClick={() => setAutoTour(prev => !prev)}
            >
              {autoTour ? <Pause className="size-4" /> : <Play className="size-4" />}
              {autoTour ? '暂停导览' : '自动分镜导览'}
            </Button>
            {onImportClip && (
              <Button
                size="sm"
                className="bg-[#1C3D3A] text-[#F7F3EA] hover:bg-[#1C3D3A]/90 dark:bg-[#2A5954]"
                onClick={() => onImportClip(buildClipSeedFromAct(showcase, 0, validScenes, validActions))}
              >
                <Clapperboard className="size-4" />
                导入全片精华 6 镜到精剪
              </Button>
            )}
          </div>
        </div>

        {showcase.assets.showcase_video_url && (
          <div className="mt-4 overflow-hidden rounded-xl border bg-black/90">
            <video
              className="aspect-video max-h-72 w-full object-contain"
              controls
              preload="metadata"
              src={showcase.assets.showcase_video_url}
            />
          </div>
        )}
      </section>

      {/* Interactive 60s 3-Act Rhythm Timeline */}
      <section className="rounded-xl border bg-background p-4 sm:p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Film className="size-4 text-[#1C3D3A] dark:text-[#9AC4B5]" />
            60 秒三幕情绪与剪辑节奏轴
          </div>
          <div className="flex flex-wrap items-center gap-3 text-[11px] text-muted-foreground">
            {showcase.acts.map(act => (
              <span key={act.id} className="inline-flex items-center gap-1.5">
                <span
                  className={`inline-block size-2.5 rounded-xs ${
                    act.act_number === 1
                      ? 'bg-[#1C3D3A]'
                      : act.act_number === 2
                        ? 'bg-[#B83B2A]'
                        : 'bg-[#C99A4E]'
                  }`}
                />
                {act.short_title} ({act.time_range}s)
              </span>
            ))}
          </div>
        </div>

        {/* Act headers aligned proportionally */}
        <div className="mb-1.5 flex gap-1">
          {showcase.acts.map(act => (
            <div
              key={act.id}
              style={{ width: `${(act.duration_sec / showcase.specs.duration_sec) * 100}%` }}
              className="flex items-center justify-between truncate rounded-md bg-muted/50 px-2 py-1 text-[11px] font-medium"
            >
              <span className="truncate">{act.title}</span>
              <span className="ml-1 hidden tabular-nums text-muted-foreground sm:inline">{act.duration_sec}s</span>
            </div>
          ))}
        </div>

        {/* 17 proportional shot bars */}
        <div className="flex h-11 items-stretch gap-0.5 rounded-lg bg-muted/40 p-1" role="tablist" aria-label="决赛主片 17 镜时间轴">
          {showcase.shots.map(shot => {
            const isSelected = activeShot?.number === shot.number;
            const colors = ACT_COLORS[shot.act_number] ?? ACT_COLORS[1];
            const widthPct = shotWidthPercent(shot, showcase.specs.duration_sec);
            return (
              <button
                key={shot.number}
                type="button"
                role="tab"
                aria-selected={isSelected}
                title={`第 ${shot.number} 镜 · ${shot.time_range}s · ${shot.framing}`}
                style={{ width: `${widthPct}%` }}
                onClick={() => {
                  setAutoTour(false);
                  selectShot(shot.number);
                }}
                className={`relative flex min-w-[20px] flex-col items-center justify-center rounded-sm text-[10px] font-mono font-semibold text-[#F7F3EA] transition-all ${
                  isSelected ? colors.active : colors.bar
                }`}
              >
                <span>{shot.number}</span>
                {shot.on_camera_quyouli && (
                  <span
                    aria-label="小礼出镜"
                    className="mt-0.5 size-1.5 rounded-full bg-[#F7F3EA]"
                  />
                )}
              </button>
            );
          })}
        </div>

        <div className="mt-2 flex items-center justify-between text-[11px] font-mono text-muted-foreground">
          <span>00.00s · 水亭门初遇</span>
          <span>18.00s · 烤饼摊暖火</span>
          <span>35.60s · 握拳硬切一年后</span>
          <span className="font-semibold text-[#B83B2A] dark:text-[#E59283]">56.00s · 唯一落子 · 60.00s</span>
        </div>
      </section>

      {/* Active Shot Director's Monitor */}
      {activeShot && (
        <section className="rounded-2xl border bg-background p-4 shadow-xs sm:p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b pb-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-md bg-[#1C3D3A] px-2.5 py-1 font-mono text-xs font-semibold text-[#F7F3EA]">
                镜 {activeShot.number}
              </span>
              <span className="font-mono text-xs font-medium text-muted-foreground">
                {formatTimeRange(activeShot.start_sec, activeShot.end_sec)}（{activeShot.duration_sec}s）
              </span>
              <Badge variant="outline" className={activeActColor.badge}>
                {activeShot.act_title}
              </Badge>
              {activeShot.on_camera_quyouli && (
                <Badge className="bg-[#B83B2A]/15 text-[#B83B2A] dark:text-[#F09A8C]">
                  <UserCheck className="size-3" />
                  小礼出镜
                </Badge>
              )}
              {activeShot.key_moment && (
                <Badge variant="outline" className="border-[#C99A4E]/60 text-[#8D6828] dark:text-[#E2B466]">
                  <Sparkles className="size-3" />
                  {activeShot.key_moment}
                </Badge>
              )}
            </div>

            <div className="flex items-center gap-1.5">
              <Button size="xs" variant="outline" onClick={() => { setAutoTour(false); stepShot(-1); }} aria-label="上一镜">
                <ChevronLeft className="size-3.5" />
                上一镜
              </Button>
              <Button size="xs" variant="outline" onClick={() => { setAutoTour(false); stepShot(1); }} aria-label="下一镜">
                下一镜
                <ChevronRight className="size-3.5" />
              </Button>
            </div>
          </div>

          <div className="grid gap-5 lg:grid-cols-[minmax(280px,42%)_1fr]">
            {/* Visual Reference / Action Clip Monitor */}
            <div className="space-y-2.5">
              <div className="relative overflow-hidden rounded-xl border bg-muted">
                {previewMedia === 'action' && activeActionUrl ? (
                  <video
                    key={activeActionUrl}
                    className="aspect-video w-full bg-[#111] object-contain"
                    controls
                    autoPlay
                    loop
                    muted
                    playsInline
                    src={activeActionUrl}
                  />
                ) : activeSceneUrl ? (
                  <img
                    src={activeSceneUrl}
                    alt={`第 ${activeShot.number} 镜参考实景`}
                    className="aspect-video w-full object-cover"
                  />
                ) : (
                  <div className="flex aspect-video items-center justify-center text-xs text-muted-foreground">
                    暂无实景参考图
                  </div>
                )}

                <div className="pointer-events-none absolute top-2.5 left-2.5 flex items-center gap-1.5">
                  <span className="rounded bg-black/70 px-2 py-0.5 font-mono text-[11px] text-white backdrop-blur-xs">
                    {activeShot.time_range}s
                  </span>
                  {activeShot.framing && (
                    <span className="rounded bg-[#1C3D3A]/85 px-2 py-0.5 text-[11px] text-[#F7F3EA] backdrop-blur-xs">
                      {activeShot.framing}
                    </span>
                  )}
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-1.5">
                  <Button
                    size="xs"
                    variant={previewMedia === 'scene' ? 'default' : 'outline'}
                    onClick={() => setPreviewMedia('scene')}
                  >
                    <Camera className="size-3" />
                    实景参考
                  </Button>
                  {activeActionUrl && (
                    <Button
                      size="xs"
                      variant={previewMedia === 'action' ? 'default' : 'outline'}
                      onClick={() => setPreviewMedia('action')}
                    >
                      <Video className="size-3" />
                      动作底片 · {ACTION_LABELS[activeShot.recommended_action] || activeShot.recommended_action}
                    </Button>
                  )}
                </div>
              </div>
            </div>

            {/* Shot Breakdown Details */}
            <div className="flex flex-col justify-between gap-4">
              <div className="space-y-3.5">
                <div>
                  <div className="mb-1 text-xs font-semibold text-muted-foreground">画面与调度</div>
                  <p className="text-sm leading-6 text-foreground">{activeShot.visual}</p>
                </div>

                <div>
                  <div className="mb-1.5 text-xs font-semibold text-muted-foreground">对白剧本</div>
                  {activeShot.lines.length > 0 ? (
                    <div className="space-y-2">
                      {activeShot.lines.map((line, i) => {
                        const isQuyouli = line.speaker === '礼';
                        return (
                          <div
                            key={`${activeShot.number}-line-${i}`}
                            className={`flex items-start gap-2.5 rounded-lg border px-3 py-2 text-sm ${
                              isQuyouli
                                ? 'border-[#1C3D3A]/30 bg-[#1C3D3A]/[0.06] dark:bg-[#1C3D3A]/30'
                                : 'border-border bg-muted/35'
                            }`}
                          >
                            <span
                              className={`mt-0.5 shrink-0 rounded px-1.5 py-0.5 text-[11px] font-semibold ${
                                isQuyouli
                                  ? 'bg-[#1C3D3A] text-[#F7F3EA]'
                                  : 'bg-[#C99A4E]/25 text-[#8D6828] dark:text-[#E2B466]'
                              }`}
                            >
                              {isQuyouli ? '小礼' : '游客'}
                            </span>
                            <div className="leading-6">
                              {line.stage_note && (
                                <span className="mr-1.5 text-xs text-muted-foreground">（{line.stage_note}）</span>
                              )}
                              <span className="font-medium">「{line.text}」</span>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="rounded-lg border border-dashed px-3 py-2 text-xs text-muted-foreground">
                      静默留白 · 本镜无对白，以画面调度与环境音效叙事
                    </div>
                  )}
                </div>

                <div className="rounded-lg border border-border/70 bg-muted/25 p-3">
                  <div className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-[#1C3D3A] dark:text-[#9AC4B5]">
                    <Headphones className="size-3.5" />
                    声音与剪点
                  </div>
                  <p className="text-xs leading-5 text-foreground/85">{activeShot.audio_and_cut}</p>
                </div>

                {activeShot.subtitles.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
                      <Subtitles className="size-3.5" />
                      配套 SRT 字幕时间稿
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {activeShot.subtitles.map(sub => (
                        <span
                          key={sub.index}
                          className="inline-flex items-center gap-1.5 rounded-md border bg-muted/40 px-2 py-1 text-[11px]"
                        >
                          <span className="font-mono text-muted-foreground">
                            #{sub.index} {sub.start_tc.slice(3)}
                          </span>
                          <span>{sub.text}</span>
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {onImportClip && (
                <div className="flex flex-wrap items-center gap-2 border-t pt-3">
                  <Button
                    size="xs"
                    className="bg-[#1C3D3A] text-[#F7F3EA] hover:bg-[#1C3D3A]/90 dark:bg-[#2A5954]"
                    onClick={() => onImportClip(buildClipSeedFromShot(activeShot, showcase, validScenes, validActions))}
                  >
                    <Clapperboard className="size-3.5" />
                    导入第 {activeShot.number} 镜到单片精剪
                  </Button>
                  <Button
                    size="xs"
                    variant="outline"
                    onClick={() =>
                      onImportClip(buildClipSeedFromAct(showcase, activeShot.act_number, validScenes, validActions))
                    }
                  >
                    导入整幕（{activeShot.act_title}）到精剪
                  </Button>
                </div>
              )}
            </div>
          </div>
        </section>
      )}

      {/* Filterable 17-Shot Storyboard Cards */}
      <section className="space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1.5">
            {filterButtons.map(btn => (
              <Button
                key={btn.id}
                size="xs"
                variant={filter === btn.id ? 'default' : 'outline'}
                aria-pressed={filter === btn.id}
                onClick={() => setFilter(btn.id)}
              >
                {btn.label}
                <span className="tabular-nums opacity-75">{btn.count}</span>
              </Button>
            ))}
          </div>

          {onImportClip && (filter === 'act_1' || filter === 'act_2' || filter === 'act_3') && (
            <Button
              size="xs"
              variant="outline"
              onClick={() =>
                onImportClip(
                  buildClipSeedFromAct(
                    showcase,
                    Number(filter.replace('act_', '')),
                    validScenes,
                    validActions,
                  ),
                )
              }
            >
              <Clapperboard className="size-3.5" />
              导入本幕到精剪
            </Button>
          )}
        </div>

        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {visibleShots.map(shot => {
            const isSelected = activeShot?.number === shot.number;
            const actStyle = ACT_COLORS[shot.act_number] ?? ACT_COLORS[1];
            const thumb = sceneThumb(shot.recommended_scene, shot.scene_url);
            return (
              <button
                key={shot.number}
                type="button"
                onClick={() => {
                  setAutoTour(false);
                  selectShot(shot.number);
                }}
                className={`group flex flex-col overflow-hidden rounded-xl border text-left transition-all ${
                  isSelected
                    ? 'border-[#1C3D3A] bg-[#1C3D3A]/[0.05] shadow-sm ring-1 ring-[#1C3D3A]/30 dark:border-[#C99A4E] dark:bg-[#1C3D3A]/25'
                    : 'border-border/80 bg-background hover:border-[#C99A4E]/60'
                }`}
              >
                <div className="relative h-28 w-full overflow-hidden bg-muted">
                  {thumb && (
                    <img
                      src={thumb}
                      alt={`镜 ${shot.number}`}
                      loading="lazy"
                      className="size-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                    />
                  )}
                  <div className="absolute inset-0 bg-gradient-to-t from-black/75 via-black/20 to-transparent" />
                  <div className="absolute top-2 left-2 flex items-center gap-1.5">
                    <span className="rounded bg-black/75 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-white">
                      {shot.number}
                    </span>
                    <span className="rounded bg-black/60 px-1.5 py-0.5 font-mono text-[10px] text-white/90">
                      {shot.time_range}s
                    </span>
                  </div>
                  {shot.on_camera_quyouli && (
                    <span className="absolute top-2 right-2 rounded bg-[#B83B2A] px-1.5 py-0.5 text-[10px] font-medium text-[#F7F3EA]">
                      小礼出镜
                    </span>
                  )}
                  <div className="absolute right-2.5 bottom-2 left-2.5 flex items-center justify-between gap-2 text-white">
                    <span className="truncate text-xs font-semibold">{shot.framing || `第 ${shot.number} 镜`}</span>
                    {shot.key_moment && (
                      <span className="shrink-0 rounded bg-[#C99A4E]/90 px-1.5 py-0.5 text-[10px] font-medium text-[#1C3D3A]">
                        {shot.key_moment}
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex flex-1 flex-col justify-between gap-2 p-3">
                  <p className="line-clamp-2 text-xs leading-5 text-foreground/85">{shot.visual}</p>
                  <div className="space-y-1.5">
                    {shot.lines.length > 0 ? (
                      <p className="line-clamp-2 rounded bg-muted/50 px-2 py-1 text-[11px] leading-4 font-medium text-foreground">
                        {shot.lines.map(l => `${l.speaker === '礼' ? '礼' : '客'}：「${l.text}」`).join(' ')}
                      </p>
                    ) : (
                      <p className="rounded bg-muted/35 px-2 py-1 text-[11px] text-muted-foreground">
                        无对白 · 声音与动作叙事
                      </p>
                    )}
                    <div className="flex items-center justify-between text-[10px] text-muted-foreground">
                      <span className={`rounded border px-1.5 py-0.5 ${actStyle.badge}`}>{actStyle.label}</span>
                      <span className="tabular-nums">{shot.duration_sec}s</span>
                    </div>
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* On-set Production Sheet & Recording Tips */}
      {showcase.production_notes.length > 0 && (
        <section className="rounded-xl border bg-muted/20 p-4 sm:p-5">
          <h3 className="mb-3 text-sm font-semibold">现场拍摄单与录音提示</h3>
          <div className="grid gap-3 md:grid-cols-2">
            {showcase.production_notes.map(note => (
              <div key={note.title} className="rounded-lg border bg-background p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[#1C3D3A] dark:text-[#9AC4B5]">{note.title}</span>
                  {note.shot_refs.length > 0 && (
                    <div className="flex flex-wrap gap-1">
                      {note.shot_refs.map(ref => (
                        <button
                          key={`${note.title}-${ref}`}
                          type="button"
                          onClick={() => {
                            setAutoTour(false);
                            selectShot(ref);
                          }}
                          className="rounded border border-border/80 bg-muted/50 px-1.5 py-0.5 font-mono text-[10px] transition-colors hover:border-[#1C3D3A] hover:bg-[#1C3D3A] hover:text-[#F7F3EA]"
                        >
                          {ref}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
                <p className="mt-1.5 text-xs leading-5 text-muted-foreground">{note.detail}</p>
              </div>
            ))}
          </div>

          {showcase.recording_note && (
            <div className="mt-3 rounded-lg border border-[#C99A4E]/40 bg-[#F7F3EA]/65 p-3 text-xs leading-5 text-[#1C3D3A] dark:border-[#C99A4E]/25 dark:bg-[#1C3D3A]/20 dark:text-[#F7F3EA]/90">
              <span className="font-semibold">录音提示：</span>
              {showcase.recording_note}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
