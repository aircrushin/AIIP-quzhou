import { useLayoutEffect, useRef, type ReactNode } from 'react';
import { ArrowDownToLine, Check, CircleAlert, FilePenLine, GitCompareArrows, PenLine, Square, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { channels, fields, fieldKeys, keys, type Channel, type Draft, type Field } from '@/lib/campaign';
import { editSpan, type changedFields } from '@/lib/campaign-review';
import type { CampaignPhase, CampaignPreview } from '@/lib/campaign-stream';
import './campaign-canvas.css';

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
const phases = [{ key: 'preparing', label: '接收简报' }, { key: 'writing', label: '撰写文稿' }, { key: 'checking', label: '校验稿件' }] as const;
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
  const phaseIndex = phases.findIndex(phase => phase.key === run?.phase);
  const targets = draft ? keys : run?.targets ?? keys;
  const edited = review?.changes[active] ?? [];
  const canCompare = !!review && Object.keys(review.changes).length > 0;
  const newestText = liveField ? copy?.[liveField] : undefined;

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

  return <section className="campaign-canvas" aria-label="六端创作画布">
    <header className="canvas-header">
      <div className="canvas-ident"><FilePenLine aria-hidden="true" /><div><p>衢有礼 · 创作画布</p><h2>{channels[active]}文稿</h2></div></div>
      <div className="canvas-tools">
        {running && run.method === 'claude' && <Button size="sm" variant="outline" onClick={onStop}><Square />停止</Button>}
        {run?.state === 'interrupted' && <Button size="sm" variant="ghost" onClick={onDismiss}><X />关闭预览</Button>}
        {!run && canCompare && <Button size="sm" variant={comparing ? 'secondary' : 'ghost'} aria-pressed={comparing} onClick={onCompare}><GitCompareArrows />{comparing ? '返回编辑' : '查看本轮改动'}</Button>}
      </div>
    </header>
    <nav className="canvas-platforms" aria-label="六端文稿">
      {targets.map((channel, index) => {
        const received = !!run?.preview[channel];
        const writing = running && run.phase === 'writing' && run.latest?.channel === channel;
        const count = review?.changes[channel]?.length ?? 0;
        return <button type="button" key={channel} className="canvas-platform" aria-pressed={active === channel}
          onClick={() => onSelect(channel)}>
          <span className="canvas-platform-inner"><span className="canvas-platform-index" aria-hidden="true">0{index + 1}</span>{channels[channel]}</span>
          {writing ? <PenLine className="canvas-platform-indicator" aria-label="正在写" />
            : received ? <Check className="canvas-platform-indicator canvas-arrival" aria-label="已收到片段" />
            : !run && count > 0 ? <span className="canvas-change-count" aria-label={`${count} 处改动`}>{count}</span> : null}
        </button>;
      })}
    </nav>
    <div className="canvas-meta">
      <div role="status" className="canvas-status">
        <span className="canvas-status-dot" data-live={running ? 'true' : undefined} aria-hidden="true" />
        {outsideRun ? '不在本轮范围，显示原稿' : statusText(run, !!draft)}
      </div>
      {running && <button type="button" className="canvas-follow" aria-pressed={following} onClick={onFollow}><ArrowDownToLine aria-hidden="true" />{following ? '自动跟随已开启' : '回到实时'}</button>}
      {!run && comparing && <span className="canvas-review-meta">{edited.length ? `${edited.length} 个字段有改动` : '当前平台没有改动'}</span>}
    </div>
    {running && <ol className="canvas-phases" aria-label="本轮进度">
      {phases.map((phase, index) => <li key={phase.key} data-state={index < phaseIndex ? 'done' : index === phaseIndex ? 'active' : undefined}
        aria-current={index === phaseIndex ? 'step' : undefined}><span aria-hidden="true">{index < phaseIndex ? <Check /> : index + 1}</span>{phase.label}</li>)}
    </ol>}
    <div ref={pane} className="canvas-scroll" aria-label={`${channels[active]}稿纸`} tabIndex={run || comparing ? 0 : undefined}
      onWheel={event => { if (running && following && event.deltaY < 0 && event.currentTarget.scrollTop > 0) onSelect(active); }}
      onTouchStart={event => { touchY.current = event.touches[0]?.clientY ?? null; }}
      onTouchMove={event => {
        if (running && following && touchY.current !== null && (event.touches[0]?.clientY ?? 0) > touchY.current + 10 && event.currentTarget.scrollTop > 0) onSelect(active);
      }}
      onKeyDown={event => { if (running && following && ['ArrowUp', 'PageUp', 'Home'].includes(event.key)) onSelect(active); }}>
      <div className="canvas-paper" key={active}>
        {run ? visibleCopy ? order.map(field => visibleCopy[field] && <section className="canvas-live-field" key={field}>
          <h3>{fields[field]}</h3>
          <p data-title={field === 'title' ? 'true' : undefined}>{visibleCopy[field]}{field === liveField && <span className="canvas-caret" aria-hidden="true" ref={caret} />}</p>
        </section>) : <div className="canvas-blank">
          <span className="canvas-blank-icon"><PenLine aria-hidden="true" /></span>
          <p>{running ? `${channels[active]}的文字还没到` : '本轮没有收到这个平台的片段'}</p>
          {running && <span>{run.method === 'claude' ? '收到第一句就显示，无需等整篇。' : '稿件返回后会在这里打开。'}</span>}
        </div> : comparing && review ? edited.length ? order.filter(field => edited.includes(field)).map(field => {
          const before = review.before.scripts[active][field];
          const after = review.after.scripts[active][field];
          const { prefix, removed, added, suffix } = editSpan(before, after);
          return <section className="canvas-diff" key={field}>
            <h3>{fields[field]}</h3>
            <p><span className="canvas-diff-label">原稿</span><span>{prefix}{removed && <del>{removed}</del>}{suffix}</span></p>
            <p><span className="canvas-diff-label">本轮</span><span>{prefix}{added && <ins>{added}</ins>}{suffix}</span></p>
          </section>;
        }) : <div className="canvas-blank"><span className="canvas-blank-icon"><Check aria-hidden="true" /></span><p>这个平台没改动</p><span>切到带数字的平台，查看改动。</span></div> : children}
      </div>
    </div>
    {run && <footer className="canvas-footer"><span>{Object.keys(run.preview).length} / {run.targets.length} 端收到文稿片段</span><span>{running ? '仅预览，校验通过才入稿' : '片段未保存'}</span></footer>}
    {run?.reason && <p className="canvas-error" role="alert"><CircleAlert aria-hidden="true" />{run.reason}</p>}
  </section>;
}

export function mostRecentField(copy: Partial<Record<Field, string>>, previous?: Partial<Record<Field, string>>) {
  return Object.keys(copy).filter((field): field is Field => fieldKeys.includes(field as Field))
    .findLast(field => copy[field] !== previous?.[field]);
}
