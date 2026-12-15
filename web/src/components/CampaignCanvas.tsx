import { useLayoutEffect, useRef, type ReactNode } from 'react';
import { Alert } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardTitle } from '@/components/ui/card';
import { Tabs, TabsList, TabsPanel, TabsTab } from '@/components/ui/tabs';
import { channels, fields, fieldKeys, keys, type Channel, type Draft, type Field } from '@/lib/campaign';
import { editSpan, type changedFields } from '@/lib/campaign-review';
import type { CampaignPhase, CampaignPreview } from '@/lib/campaign-stream';

export type CampaignRun = {
  message: string;
  targets: Channel[];
  phase: CampaignPhase;
  preview: CampaignPreview;
  latest?: { channel: Channel; field: Field };
  method: 'claude' | 'cloud' | 'local';
  state: 'running' | 'interrupted';
  reason?: string;
};

export type CampaignReview = { before: Draft; after: Draft; changes: ReturnType<typeof changedFields> };
const order: Field[] = ['title', 'spoken_script', 'caption_body', 'cover_headline', 'cover_subheadline'];

function statusText(run: CampaignRun | null, hasDraft: boolean) {
  if (!run) return '文稿可编辑';
  if (run.state === 'interrupted') return hasDraft ? '本轮未保存，原稿仍在' : '本轮未保存';
  if (run.phase === 'checking') return '小礼正在校验稿件';
  if (run.phase === 'preparing') return '小礼收到了简报';
  if (run.method === 'local') return '小礼正在整理本地模板';
  if (run.method === 'cloud') return '正在等待云端文稿';
  return run.latest ? `小礼正在写${channels[run.latest.channel]}` : '小礼正在起笔';
}

export function CampaignCanvas({ run, active, draft, review, comparing, following, onSelect, onCompare, onFollow, onStop, onDismiss, children }: {
  run: CampaignRun | null; active: Channel; draft?: Draft; review: CampaignReview | null; comparing: boolean; following: boolean;
  onSelect: (channel: Channel) => void; onCompare: () => void; onFollow: () => void; onStop: () => void; onDismiss: () => void; children?: ReactNode;
}) {
  const pane = useRef<HTMLDivElement>(null);
  const caret = useRef<HTMLSpanElement>(null);
  const touchY = useRef<number | null>(null);
  const copy = run?.preview[active];
  const outsideRun = !!run && !run.targets.includes(active);
  const priorCopy = outsideRun ? draft?.scripts[active] : undefined;
  const visibleCopy = copy ?? priorCopy;
  const running = run?.state === 'running';
  const liveField = running && run.phase === 'writing' && run.latest?.channel === active ? run.latest.field : undefined;
  const targets = draft ? keys : run?.targets ?? keys;
  const edited = review?.changes[active] ?? [];
  const canCompare = !!review && Object.keys(review.changes).length > 0;
  const newestText = liveField ? copy?.[liveField] : undefined;
  const tabStrip = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const strip = tabStrip.current;
    const tab = strip?.querySelector('[aria-selected="true"]');
    if (!strip || !tab) return;
    const box = strip.getBoundingClientRect();
    const selected = tab.getBoundingClientRect();
    if (selected.right > box.right) strip.scrollLeft += selected.right - box.right;
    else if (selected.left < box.left) strip.scrollLeft += selected.left - box.left;
  }, [active]);

  useLayoutEffect(() => {
    if (pane.current) pane.current.scrollTop = 0;
  }, [active, comparing, Boolean(run)]);
  useLayoutEffect(() => {
    if (!following || !liveField || !pane.current || !caret.current) return;
    const box = pane.current.getBoundingClientRect();
    const line = caret.current.getBoundingClientRect();
    if (line.bottom > box.bottom - 28) pane.current.scrollTop += line.bottom - box.bottom + 44;
    else if (line.top < box.top) pane.current.scrollTop -= box.top - line.top + 28;
  }, [newestText, liveField, following]);

  return <Card render={<section />} className="min-w-0 shadow-none before:hidden" aria-label="六端创作画布">
    <header className="flex min-h-16 flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3 sm:px-6">
      <CardTitle render={<h2 />} className="text-base">{channels[active]}文稿</CardTitle>
      {running && run.method === 'claude' && <Button size="sm" variant="outline" onClick={onStop}>停止</Button>}
      {run?.state === 'interrupted' && <Button size="sm" variant="ghost" onClick={onDismiss}>关闭预览</Button>}
      {!run && canCompare && <Button size="sm" variant={comparing ? 'secondary' : 'outline'} aria-pressed={comparing} onClick={onCompare}>{comparing ? '返回编辑' : '查看本轮改动'}</Button>}
    </header>
    <Tabs value={active} onValueChange={value => {
      if (targets.includes(value as Channel)) onSelect(value as Channel);
    }} className="min-w-0 gap-0">
      <div ref={tabStrip} className="overflow-x-auto border-b px-3 sm:px-5">
        <TabsList variant="underline" size="sm" aria-label="六端文稿">
          {targets.map(channel => {
            const received = !!run?.preview[channel];
            const writing = running && run.phase === 'writing' && run.latest?.channel === channel;
            const count = review?.changes[channel]?.length ?? 0;
            return <TabsTab key={channel} value={channel} onClick={() => { if (running && active === channel) onSelect(channel); }}>
              {channels[channel]}
              {writing || received ? <span className="text-xs font-normal text-muted-foreground">{writing ? '撰写中' : '有片段'}</span>
                : !run && count > 0 ? <Badge variant="secondary" size="sm" aria-label={`${count} 处改动`}>{count}</Badge> : null}
            </TabsTab>;
          })}
        </TabsList>
      </div>
      {(run || comparing) && <div className="flex min-h-11 flex-wrap items-center justify-between gap-x-4 gap-y-1 border-b px-4 py-1.5 text-xs text-muted-foreground sm:px-6">
        <span role="status">{outsideRun ? '不在本轮范围，显示原稿' : run ? statusText(run, !!draft) : edited.length ? `${edited.length} 个字段有改动` : '当前平台没有改动'}</span>
        {running && <Button size="sm" variant="ghost" aria-pressed={following} onClick={onFollow}>{following ? '暂停跟随' : '回到实时'}</Button>}
      </div>}
      <TabsPanel value={active} tabIndex={-1}>
        <div ref={pane} className="min-h-48 max-h-[57dvh] overflow-auto px-4 py-5 outline-offset-[-2px] focus-visible:outline-2 focus-visible:outline-ring sm:max-h-[61dvh] sm:px-6 sm:py-6 [scrollbar-gutter:stable]" aria-label={`${channels[active]}稿纸`} tabIndex={run || comparing ? 0 : undefined}
          onWheel={event => { if (running && following && event.deltaY < 0 && event.currentTarget.scrollTop > 0) onSelect(active); }}
          onTouchStart={event => { touchY.current = event.touches[0]?.clientY ?? null; }}
          onTouchMove={event => {
            if (running && following && touchY.current !== null && (event.touches[0]?.clientY ?? 0) > touchY.current + 10 && event.currentTarget.scrollTop > 0) onSelect(active);
          }}
          onKeyDown={event => { if (running && following && ['ArrowUp', 'PageUp', 'Home'].includes(event.key)) onSelect(active); }}>
          <div key={active} className="space-y-5">
            {run ? visibleCopy ? order.map(field => visibleCopy[field] && <section className="max-w-[65ch] space-y-1 wrap-anywhere" key={field}>
              <h3 className="text-xs font-medium text-muted-foreground">{fields[field]}</h3>
              <p className={field === 'title' ? 'text-lg leading-relaxed font-semibold whitespace-pre-wrap' : 'text-sm leading-7 whitespace-pre-wrap'}>{visibleCopy[field]}{field === liveField && <span className="ml-0.5 inline-block h-[0.95em] w-0.5 translate-y-[0.11em] bg-foreground motion-safe:animate-caret-blink" aria-hidden="true" ref={caret} />}</p>
            </section>) : <p className="py-5 text-sm text-muted-foreground">{running ? `等待${channels[active]}文稿` : '本轮没有收到这个平台的片段'}</p>
              : comparing && review ? edited.length ? order.filter(field => edited.includes(field)).map(field => {
                const before = review.before.scripts[active][field];
                const after = review.after.scripts[active][field];
                const { prefix, removed, added, suffix } = editSpan(before, after);
                return <section className="max-w-[65ch] space-y-2 wrap-anywhere not-first:border-t not-first:pt-4" key={field}>
                  <h3 className="text-sm font-medium">{fields[field]}</h3>
                  <p className="grid grid-cols-[2rem_minmax(0,1fr)] gap-2 text-sm leading-7 whitespace-pre-wrap"><span className="text-xs leading-7 text-muted-foreground">原稿</span><span>{prefix}{removed && <del className="text-muted-foreground">{removed}</del>}{suffix}</span></p>
                  <p className="grid grid-cols-[2rem_minmax(0,1fr)] gap-2 text-sm leading-7 whitespace-pre-wrap"><span className="text-xs leading-7 text-muted-foreground">本轮</span><span>{prefix}{added && <ins className="rounded-sm bg-muted font-medium underline-offset-2">{added}</ins>}{suffix}</span></p>
                </section>;
              }) : <p className="py-5 text-sm text-muted-foreground">这个平台没有改动。切换到带数字的平台查看。</p> : children}
          </div>
        </div>
      </TabsPanel>
    </Tabs>
    {run && <footer className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-t px-4 py-3 text-xs text-muted-foreground sm:px-6"><span>{Object.keys(run.preview).length} / {run.targets.length} 端收到文稿片段</span><span>{running ? '仅预览，校验通过才入稿' : '片段未保存'}</span></footer>}
    {run?.reason && <Alert className="mx-4 mb-4 w-auto wrap-anywhere sm:mx-6">{run.reason}</Alert>}
  </Card>;
}

export function mostRecentField(copy: Partial<Record<Field, string>>, previous?: Partial<Record<Field, string>>) {
  return Object.keys(copy).filter((field): field is Field => fieldKeys.includes(field as Field))
    .findLast(field => copy[field] !== previous?.[field]);
}
