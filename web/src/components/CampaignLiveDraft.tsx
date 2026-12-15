import { useEffect, useRef, useState } from 'react';
import { Check, CircleAlert, PenLine, Square, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { channels, fields, fieldKeys, type Channel } from '@/lib/campaign';
import type { CampaignPhase, CampaignPreview } from '@/lib/campaign-stream';

export type CampaignRun = {
  message: string;
  targets: Channel[];
  phase: CampaignPhase;
  preview: CampaignPreview;
  method: 'claude' | 'cloud' | 'local';
  state: 'running' | 'interrupted';
  reason?: string;
};

function statusText(run: CampaignRun, hasCopy: boolean) {
  if (run.state === 'interrupted') return '这轮没有更新文稿';
  if (run.phase === 'checking') return '小礼正在核对稿件格式';
  if (run.phase === 'preparing') return '小礼收到了你的简报';
  if (run.method === 'local') return '小礼正在整理本地模板';
  if (run.method === 'cloud') return '小礼正在等待云端文稿';
  return hasCopy ? '小礼正在写' : '小礼正在起笔';
}

export function CampaignLiveDraft({ run, portrait, onStop, onDismiss }: {
  run: CampaignRun; portrait: string; onStop: () => void; onDismiss: () => void;
}) {
  // Follow the latest arriving channel until the user chooses what to read.
  const [pinned, setPinned] = useState<Channel | null>(null);
  const written = Object.keys(run.preview) as Channel[];
  const active = pinned ?? written.at(-1) ?? run.targets[0];
  const copy = run.preview[active];
  const running = run.state === 'running';
  const writing = running && run.phase === 'writing';
  const latestField = Object.keys(copy ?? {}).at(-1);
  const textPane = useRef<HTMLDivElement>(null);
  const heading = useRef<HTMLDivElement>(null);
  const title = statusText(run, written.length > 0);

  useEffect(() => { heading.current?.scrollIntoView({ block: 'nearest' }); }, []);
  useEffect(() => {
    if (!pinned && textPane.current) textPane.current.scrollTop = 0;
  }, [active, pinned]);

  return <section aria-label="本轮创作进度" className="overflow-hidden rounded-2xl border bg-background shadow-xs [--ink:oklch(0.42_0.074_170)] [--wash:oklch(0.97_0.014_170)] dark:[--ink:oklch(0.83_0.09_170)] dark:[--wash:oklch(0.24_0.026_170)]">
    <div ref={heading} className="flex items-center gap-3 border-b bg-[var(--wash)] px-4 py-4 sm:px-6">
      {portrait ? <img src={portrait} width={44} height={44} alt="" className="size-11 shrink-0 rounded-full object-cover object-top" />
        : <PenLine aria-hidden="true" className="size-6 shrink-0 text-[var(--ink)]" />}
      <div className="min-w-0 flex-1">
        <p className="text-xs font-medium text-[var(--ink)]">衢有礼 · 创作现场</p>
        <p role="status" className="mt-0.5 text-base font-semibold">{title}</p>
      </div>
      {running && run.method === 'claude' && <Button size="sm" variant="outline" onClick={onStop}><Square className="size-3" />停止</Button>}
      {!running && <Button size="sm" variant="ghost" onClick={onDismiss}><X />关闭</Button>}
    </div>
    <div className="border-b px-4 py-3 sm:px-6">
      <p className="line-clamp-2 break-words text-sm leading-6 text-muted-foreground"><span className="mr-2 font-medium text-foreground">你的简报</span>{run.message}</p>
    </div>
    <div className="px-4 pt-4 sm:px-6">
      <nav aria-label="本轮涉及的平台" className="flex flex-wrap gap-2">
        {run.targets.map(channel => <button type="button" key={channel} aria-pressed={active === channel}
          onClick={() => setPinned(channel)} className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-transparent px-2.5 py-1.5 text-sm text-muted-foreground outline-offset-2 hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring aria-pressed:border-[var(--ink)] aria-pressed:bg-[var(--wash)] aria-pressed:font-semibold aria-pressed:text-[var(--ink)]">
          {run.preview[channel] ? <Check aria-label="已收到片段" className="size-3 text-[var(--ink)]" /> : <span aria-hidden="true" className="size-1.5 rounded-full bg-current opacity-40" />}{channels[channel]}
        </button>)}
        {pinned && running && <button type="button" onClick={() => setPinned(null)} className="cursor-pointer rounded-md px-2 text-xs text-[var(--ink)] underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-ring">跟随进度</button>}
      </nav>
      <div ref={textPane} className="min-h-28 max-h-[46dvh] overflow-auto pr-1 pb-5 pt-4" tabIndex={copy ? 0 : undefined} aria-label={`${channels[active]}草稿预览`}>
        {!copy ? <div className="space-y-3">
          <p className="text-sm text-muted-foreground">{running ? `${channels[active]}的文稿还没到，写出的内容会直接显示在这里。` : '本轮没有收到这个平台的文稿。'}</p>
          {running && <div aria-hidden="true" className="space-y-2 motion-safe:animate-pulse"><div className="h-2 w-2/5 rounded-full bg-muted" /><div className="h-2 w-3/5 rounded-full bg-muted" /></div>}
        </div> : <div className="max-w-[65ch] space-y-4 break-words">
          {fieldKeys.map(field => copy[field] && <div key={field}>
            <p className="mb-1 text-xs font-medium text-[var(--ink)]">{fields[field]}</p>
            <p className={`whitespace-pre-wrap ${field === 'title' ? 'text-lg font-semibold leading-7' : 'text-sm leading-relaxed'}`}>
              {copy[field]}{writing && active === written.at(-1) && field === latestField && <span aria-hidden="true" className="ml-0.5 inline-block h-[1em] w-0.5 translate-y-0.5 bg-[var(--ink)] motion-safe:animate-pulse" />}
            </p>
          </div>)}
        </div>}
      </div>
    </div>
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-t px-4 py-3 text-xs text-muted-foreground sm:px-6">
      <span>{written.length} / {run.targets.length} 端已收到文稿片段</span>
      <span>预览 · {run.state === 'interrupted' ? '未保存' : '校验通过后进入编辑器'}</span>
    </div>
    {run.reason && <p role="alert" className="flex gap-2 border-t px-4 py-3 text-sm text-destructive sm:px-6"><CircleAlert className="mt-0.5 size-4 shrink-0" />{run.reason}</p>}
  </section>;
}
