import { ArrowLeft, ArrowRight, Clapperboard, Plus, Sparkles, Trash2 } from 'lucide-react';
import { type ChatDraft } from '@/lib/chat';
import {
  platformAspectClass,
  STARTER_DIRECTIONS,
  type TimelineClip,
} from '@/lib/timeline';
import type { Library, ShotEdit } from '@/types/studio';

interface Props {
  draft: ChatDraft | null;
  clips: TimelineClip[];
  assets: Library;
  portrait: string;
  platform: string;
  selectedShot: number;
  activePlayShot: number;
  playing: boolean;
  playhead: number;
  inspectorOpen: boolean;
  disabled: boolean;
  issue: string;
  fromBoard: ChatDraft | null;
  onSelectShot: (index: number) => void;
  onSeek: (sec: number) => void;
  onChangeDraft: (draft: ChatDraft) => void;
  onCheckpoint: () => void;
  onPickStarter: (prompt: string) => void;
  onImportBoard: () => void;
  onToggleInspector: (open: boolean) => void;
}

const inputCls =
  'w-full min-w-0 rounded-lg border border-input bg-background px-2.5 py-2 text-[13px] text-foreground outline-none transition-colors focus:border-foreground focus:ring-2 focus:ring-foreground/10 disabled:opacity-60';

export function ChatCanvas({
  draft,
  clips,
  assets,
  portrait,
  platform,
  selectedShot,
  activePlayShot,
  playing,
  playhead,
  inspectorOpen,
  disabled,
  issue,
  fromBoard,
  onSelectShot,
  onSeek,
  onChangeDraft,
  onCheckpoint,
  onPickStarter,
  onImportBoard,
  onToggleInspector,
}: Props) {
  const aspectClass = platformAspectClass(platform);
  const isWideRatio = platform === 'bilibili';

  function updateShot(index: number, patch: Partial<ShotEdit>) {
    if (!draft) return;
    onChangeDraft({
      ...draft,
      shots: draft.shots.map((s, i) => (i === index ? { ...s, ...patch } : s)),
    });
  }

  function moveShot(index: number, delta: number) {
    if (!draft) return;
    onCheckpoint();
    const next = draft.shots.slice();
    const [removed] = next.splice(index, 1);
    if (delta !== 0) {
      const target = Math.max(0, Math.min(next.length, index + delta));
      next.splice(target, 0, removed);
      onSelectShot(target);
    } else {
      onSelectShot(Math.max(0, Math.min(next.length - 1, index)));
    }
    onChangeDraft({ ...draft, shots: next });
  }

  function addShot() {
    if (!draft || draft.shots.length >= 8) return;
    onCheckpoint();
    const base = draft.shots[draft.shots.length - 1];
    const nextShots = [...draft.shots, { ...base, text: '' }];
    onChangeDraft({ ...draft, shots: nextShots });
    onSelectShot(nextShots.length - 1);
    onToggleInspector(true);
  }

  // Empty / Ideation State: 3 vertical 9:16 direction cards
  if (!draft) {
    return (
      <div className="relative flex min-h-0 flex-1 flex-col items-center justify-center overflow-hidden bg-neutral-50 px-5 py-4 dark:bg-neutral-950/60">
        <div className="grid h-full max-h-[450px] w-full max-w-[820px] grid-cols-1 items-center gap-4 sm:grid-cols-3 lg:gap-5">
          {STARTER_DIRECTIONS.map((dir, i) => {
            const scene = assets.scenes.find(s => s.id === dir.sceneId) ?? assets.scenes[i];
            return (
              <button
                key={dir.id}
                type="button"
                disabled={disabled}
                onClick={() => onPickStarter(dir.prompt)}
                className="group relative mx-auto flex h-full max-h-[410px] w-full max-w-[244px] cursor-pointer flex-col overflow-hidden rounded-[14px] border border-border bg-neutral-900 text-left shadow-sm transition-all duration-200 hover:-translate-y-1 hover:border-foreground/50 hover:shadow-lg disabled:opacity-60"
              >
                {scene && (
                  <img
                    src={scene.url}
                    alt={scene.label}
                    className="absolute inset-0 h-full w-full object-cover opacity-90 transition-transform duration-500 group-hover:scale-[1.03]"
                  />
                )}
                <div className="absolute inset-0 bg-gradient-to-t from-black/88 via-black/25 to-black/15" />

                <div className="relative z-10 flex items-center justify-between p-3">
                  <span className="rounded-full border border-white/15 bg-black/55 px-2.5 py-0.5 text-[11px] font-medium text-white backdrop-blur-sm">
                    {dir.tag}
                  </span>
                  {portrait && (
                    <img
                      src={portrait}
                      alt="小礼"
                      className="size-7 rounded-full border border-white/60 object-cover object-top shadow-sm"
                    />
                  )}
                </div>

                <div className="relative z-10 mt-auto space-y-1.5 p-3.5 text-white">
                  <div className="text-[15px] font-semibold tracking-tight drop-shadow-sm">
                    {dir.name}
                  </div>
                  <p className="line-clamp-3 text-[11.5px] leading-relaxed text-white/80">
                    {dir.subtitle}
                  </p>
                  <div className="inline-flex items-center gap-1 pt-1 text-[11px] font-medium text-white/95 opacity-85 transition-opacity group-hover:opacity-100">
                    <Sparkles className="size-3" />
                    <span>以此方向起稿</span>
                  </div>
                </div>
              </button>
            );
          })}
        </div>

        {fromBoard && (
          <div className="mt-3.5 shrink-0">
            <button
              type="button"
              disabled={disabled}
              onClick={onImportBoard}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-border bg-background px-3.5 py-1.5 text-xs font-medium text-foreground shadow-xs transition-colors hover:border-foreground/40 hover:bg-muted disabled:opacity-50"
            >
              <Clapperboard className="size-3.5" />
              <span>沿用现有分镜：{fromBoard.title}</span>
            </button>
          </div>
        )}
      </div>
    );
  }

  const safeSelected = Math.max(0, Math.min(draft.shots.length - 1, selectedShot));
  const currentClip = clips[playing ? activePlayShot : safeSelected] ?? clips[0];
  const editClip = clips[safeSelected] ?? clips[0];
  const editShot = draft.shots[safeSelected];

  // Stage + Shot Inspector Split Mode
  if (inspectorOpen && editShot && currentClip) {
    const progressInShot = playing
      ? Math.max(0, Math.min(1, (playhead - currentClip.start) / Math.max(currentClip.duration, 0.1)))
      : 0;

    return (
      <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto bg-neutral-50 p-4 sm:p-5 lg:flex-row lg:items-center lg:justify-center lg:gap-5 dark:bg-neutral-950/60">
        {/* Active Preview Frame */}
        <div className="flex min-h-0 flex-1 items-center justify-center">
          <div
            className={`relative overflow-hidden rounded-[14px] border border-border bg-neutral-900 shadow-md ${
              isWideRatio
                ? 'aspect-[16/9] w-full max-w-[500px]'
                : `${aspectClass} h-full max-h-[400px] w-auto min-w-[200px]`
            }`}
          >
            {currentClip.sceneUrl && (
              <img
                src={currentClip.sceneUrl}
                alt={currentClip.sceneLabel}
                className="h-full w-full object-cover"
              />
            )}
            <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-black/25" />

            <div className="absolute top-3 right-3 left-3 flex items-center justify-between gap-2">
              <span className="truncate rounded-full border border-white/15 bg-black/55 px-2.5 py-0.5 text-[11px] font-medium text-white backdrop-blur-sm">
                第 {currentClip.index + 1} 镜 · {currentClip.sceneLabel}
              </span>
              <span className="shrink-0 rounded-full bg-white/90 px-2 py-0.5 text-[10.5px] font-medium text-neutral-950">
                {currentClip.actionLabel}
              </span>
            </div>

            {portrait && (
              <div className="absolute right-3 bottom-16 flex items-center gap-1.5 rounded-full border border-white/30 bg-black/55 p-1 pr-2.5 backdrop-blur-sm">
                <img src={portrait} alt="小礼" className="size-7 rounded-full object-cover object-top" />
                <span className="text-[10.5px] font-medium text-white/95">小礼出镜</span>
              </div>
            )}

            <div className="absolute right-3 bottom-3 left-3">
              <div className="rounded-lg bg-black/65 px-3 py-2 text-center text-[13px] leading-snug font-medium text-white backdrop-blur-sm">
                {currentClip.text || '（待补充本镜台词）'}
              </div>
              {playing && (
                <div className="mt-2 h-1 overflow-hidden rounded-full bg-white/25">
                  <div
                    className="h-full bg-white transition-[width] duration-75"
                    style={{ width: `${progressInShot * 100}%` }}
                  />
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Shot Inspector Card */}
        <fieldset
          disabled={disabled}
          className="flex w-full shrink-0 flex-col gap-3 rounded-2xl border border-border bg-card p-4 shadow-xs lg:max-h-[400px] lg:w-[320px] lg:overflow-y-auto"
        >
          <div className="flex items-center justify-between border-b border-border pb-2.5">
            <div>
              <div className="text-[13.5px] font-semibold text-foreground">
                第 {safeSelected + 1} 镜 · 参数微调
              </div>
              <div className="text-[11px] text-muted-foreground">
                共 {draft.shots.length} 镜 · 约 {editClip.duration.toFixed(1)} 秒
              </div>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                aria-label={`上移第 ${safeSelected + 1} 镜`}
                disabled={safeSelected === 0}
                onClick={() => moveShot(safeSelected, -1)}
                className="flex size-7 cursor-pointer items-center justify-center rounded-md border border-border text-muted-foreground hover:bg-muted hover:text-foreground disabled:opacity-35"
              >
                <ArrowLeft className="size-3.5" />
              </button>
              <button
                type="button"
                aria-label={`下移第 ${safeSelected + 1} 镜`}
                disabled={safeSelected === draft.shots.length - 1}
                onClick={() => moveShot(safeSelected, 1)}
                className="flex size-7 cursor-pointer items-center justify-center rounded-md border border-border text-muted-foreground hover:bg-muted hover:text-foreground disabled:opacity-35"
              >
                <ArrowRight className="size-3.5" />
              </button>
              <button
                type="button"
                aria-label={`删除第 ${safeSelected + 1} 镜`}
                disabled={draft.shots.length === 1}
                onClick={() => moveShot(safeSelected, 0)}
                className="flex size-7 cursor-pointer items-center justify-center rounded-md border border-border text-muted-foreground hover:border-destructive/30 hover:bg-destructive/10 hover:text-destructive-foreground disabled:opacity-35"
              >
                <Trash2 className="size-3.5" />
              </button>
            </div>
          </div>

          {/* Shot Switcher Pills */}
          <div className="flex flex-wrap gap-1.5">
            {draft.shots.map((_, i) => (
              <button
                key={i}
                type="button"
                onClick={() => {
                  onSelectShot(i);
                  if (clips[i]) onSeek(clips[i].start);
                }}
                className={`cursor-pointer rounded-full px-2.5 py-0.5 text-[11px] font-medium transition-colors ${
                  i === safeSelected
                    ? 'bg-primary text-primary-foreground'
                    : 'bg-muted text-muted-foreground hover:text-foreground'
                }`}
              >
                镜 {i + 1}
              </button>
            ))}
            {draft.shots.length < 8 && (
              <button
                type="button"
                onClick={addShot}
                className="inline-flex cursor-pointer items-center gap-0.5 rounded-full border border-dashed border-border px-2 py-0.5 text-[11px] text-muted-foreground hover:border-foreground hover:text-foreground"
              >
                <Plus className="size-3" />
                加一镜
              </button>
            )}
          </div>

          <label className="block space-y-1">
            <span className="flex items-center justify-between text-[11.5px] font-medium text-muted-foreground">
              <span>本镜台词</span>
              <span className="font-mono tabular-nums">{editShot.text.length}/60</span>
            </span>
            <textarea
              aria-label={`第 ${safeSelected + 1} 镜台词`}
              rows={3}
              maxLength={60}
              value={editShot.text}
              onFocus={onCheckpoint}
              onChange={e => updateShot(safeSelected, { text: e.target.value.replace(/[\n\r]+/g, '') })}
              placeholder="输入 1 到 60 字口播台词…"
              className={`${inputCls} resize-none leading-relaxed`}
            />
          </label>

          <div className="grid grid-cols-2 gap-2.5">
            <label className="block space-y-1">
              <span className="text-[11.5px] font-medium text-muted-foreground">衢州实景</span>
              <select
                aria-label={`第 ${safeSelected + 1} 镜实景`}
                value={editShot.scene}
                onChange={e => {
                  onCheckpoint();
                  updateShot(safeSelected, { scene: e.target.value });
                }}
                className={`${inputCls} truncate`}
              >
                {assets.scenes.map(s => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="block space-y-1">
              <span className="text-[11.5px] font-medium text-muted-foreground">小礼动作</span>
              <select
                aria-label={`第 ${safeSelected + 1} 镜动作`}
                value={editShot.action}
                onChange={e => {
                  onCheckpoint();
                  updateShot(safeSelected, { action: e.target.value });
                }}
                className={`${inputCls} truncate`}
              >
                {assets.actions.map(a => (
                  <option key={a.id} value={a.id}>
                    {a.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {issue && (
            <p role="alert" className="rounded-lg border border-destructive/20 bg-destructive/10 px-2.5 py-1.5 text-[12px] text-destructive-foreground">
              {issue}
            </p>
          )}
        </fieldset>
      </div>
    );
  }

  // Default Multi-Card Storyboard Stage
  return (
    <div className="relative flex min-h-0 flex-1 flex-col items-center justify-center overflow-hidden bg-neutral-50 px-5 py-4 dark:bg-neutral-950/60">
      <div className="flex h-full max-h-[430px] w-full items-center gap-4 overflow-x-auto px-2 py-2">
        <div className="mx-auto flex h-full items-center gap-4 lg:gap-5">
          {clips.map(clip => {
            const isActive = playing ? clip.index === activePlayShot : clip.index === safeSelected;
            const progress =
              playing && clip.index === activePlayShot
                ? Math.max(0, Math.min(1, (playhead - clip.start) / Math.max(clip.duration, 0.1)))
                : 0;

            return (
              <div
                key={clip.index}
                role="button"
                tabIndex={0}
                onClick={() => {
                  onSelectShot(clip.index);
                  onSeek(clip.start);
                }}
                onDoubleClick={() => {
                  onSelectShot(clip.index);
                  onToggleInspector(true);
                }}
                onKeyDown={e => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    onSelectShot(clip.index);
                    onSeek(clip.start);
                  }
                }}
                className={`group relative flex h-full max-h-[395px] shrink-0 cursor-pointer flex-col overflow-hidden rounded-[14px] border bg-neutral-900 transition-all duration-200 ${
                  isWideRatio ? 'aspect-[16/9] w-[300px] sm:w-[350px]' : `${aspectClass} w-[184px] sm:w-[208px] xl:w-[224px]`
                } ${
                  isActive
                    ? 'border-foreground shadow-lg ring-2 ring-foreground'
                    : 'border-border shadow-xs hover:-translate-y-0.5 hover:border-foreground/40'
                }`}
              >
                {clip.sceneUrl && (
                  <img
                    src={clip.sceneUrl}
                    alt={clip.sceneLabel}
                    className="absolute inset-0 h-full w-full object-cover"
                  />
                )}
                <div className="absolute inset-0 bg-gradient-to-t from-black/82 via-black/10 to-black/28" />

                {/* Top Metadata Bar */}
                <div className="relative z-10 flex items-center justify-between gap-2 p-2.5">
                  <span className="truncate rounded-full border border-white/15 bg-black/55 px-2 py-0.5 text-[10.5px] font-medium text-white backdrop-blur-sm">
                    0{clip.index + 1} · {clip.sceneLabel}
                  </span>
                  <button
                    type="button"
                    onClick={e => {
                      e.stopPropagation();
                      onSelectShot(clip.index);
                      onToggleInspector(true);
                    }}
                    className="cursor-pointer rounded-full bg-white/90 px-2 py-0.5 text-[10.5px] font-medium text-neutral-950 opacity-0 shadow-xs transition-opacity group-hover:opacity-100 focus-visible:opacity-100"
                  >
                    微调
                  </button>
                </div>

                {/* Avatar Badge + Action */}
                {portrait && (
                  <div className="relative z-10 mt-auto flex justify-end px-2.5 pb-1.5">
                    <span className="inline-flex items-center gap-1 rounded-full border border-white/30 bg-black/50 p-0.5 pr-2 text-[10px] text-white/95 backdrop-blur-sm">
                      <img src={portrait} alt="小礼" className="size-5 rounded-full object-cover object-top" />
                      {clip.actionLabel}
                    </span>
                  </div>
                )}

                {/* Subtitle Card */}
                <div className="relative z-10 px-2.5 pb-2.5">
                  <div className="rounded-lg bg-black/65 px-2.5 py-2 text-[12px] leading-snug font-medium text-white backdrop-blur-sm">
                    {clip.text || '（双击补充本镜台词）'}
                  </div>
                  {playing && clip.index === activePlayShot && (
                    <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-white/25">
                      <div
                        className="h-full bg-white transition-[width] duration-75"
                        style={{ width: `${progress * 100}%` }}
                      />
                    </div>
                  )}
                </div>
              </div>
            );
          })}

          {draft.shots.length < 8 && (
            <button
              type="button"
              disabled={disabled}
              onClick={addShot}
              className={`flex h-full max-h-[395px] shrink-0 cursor-pointer flex-col items-center justify-center gap-2 rounded-[14px] border border-dashed border-border bg-background/60 text-muted-foreground transition-colors hover:border-foreground/50 hover:bg-background hover:text-foreground disabled:opacity-50 ${
                isWideRatio ? 'aspect-[16/9] w-[180px]' : 'w-[116px] sm:w-[132px]'
              }`}
            >
              <Plus className="size-5" />
              <span className="text-xs font-medium">添加一镜</span>
            </button>
          )}
        </div>
      </div>

      {issue && (
        <p role="alert" className="mt-1 rounded-full border border-destructive/20 bg-destructive/10 px-3 py-1 text-xs font-medium text-destructive-foreground">
          {issue}
        </p>
      )}
    </div>
  );
}
