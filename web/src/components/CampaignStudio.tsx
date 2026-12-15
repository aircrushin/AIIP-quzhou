import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ArrowUp, FileText, MessagesSquare, Plus, Undo2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { emptyChat, planPayload, type ChatState } from '@/lib/chat';
import { planShots } from '@/lib/api';
import { useCampaignPlanner } from './useCampaignPlanner';
import { CampaignCanvas, mostRecentField, type CampaignReview, type CampaignRun } from './CampaignCanvas';
import { changedFields } from '@/lib/campaign-review';
import type { CampaignPreview } from '@/lib/campaign-stream';
import { XiaoliByline, XiaoliWelcome } from './XiaoliWelcome';
import { draftReply } from '@/lib/xiaoli-reply';
import type { Settings } from '@/lib/ai-settings';
import { channels, draftProblem, fields, keys, limits, localChange, patch, scopeFor, type Channel, type Draft, type Field } from '@/lib/campaign';
import type { OverviewPayload, TopicItem } from '@/types/studio';

const storage = 'quyouli-six-v1';
type Turn = { message: string; reply: string };
type Snapshot = { draft: Draft; active: Channel; turns: Turn[] };
function restore(): Snapshot | null {
  try {
    const saved = JSON.parse(sessionStorage.getItem(storage) ?? 'null');
    if (saved && keys.includes(saved.active) && Array.isArray(saved.turns) && keys.every(k => saved.draft.scripts[k])) return saved;
  } catch { /* A new draft is always available without storage. */ }
  return null;
}

export function CampaignStudio({ overview, settings, busy, options, onClip }: {
  onClip: (state: ChatState) => void; overview: OverviewPayload; settings: Settings; busy: boolean; options: (draft: Draft) => ReactNode;
}) {
  const [page, setPage] = useState(restore);
  const [undo, setUndo] = useState<Snapshot[]>([]);
  const [input, setInput] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [run, setRun] = useState<CampaignRun | null>(null);
  const [review, setReview] = useState<CampaignReview | null>(null);
  const [comparing, setComparing] = useState(false);
  const [pinned, setPinned] = useState<Channel | null>(null);
  const pinnedRef = useRef<Channel | null>(null);
  const controller = useRef<AbortController | null>(null);
  const [delivery, setDelivery] = useState(false);
  const [showEditor, setShowEditor] = useState(false);
  const editing = useRef(false);
  const log = useRef<HTMLDivElement>(null);
  const active = page?.active ?? 'douyin';
  const documentChannel = run ? pinned ?? run.latest?.channel ?? (run.targets.includes(active) ? active : run.targets[0]) : active;
  const draft = page?.draft;
  const copy = draft?.scripts[active];
  const video = active !== 'weibo' && active !== 'wechat_mp';
  const canClip = overview.capabilities.local_chat && overview.library;
  const locked = pending || busy;
  const planner = useCampaignPlanner(settings, !!overview.capabilities.local_chat, locked);
  const problem = draft && draftProblem(draft);
  useEffect(() => () => controller.current?.abort(), []);
  useEffect(() => {
    try {
      if (page) sessionStorage.setItem(storage, JSON.stringify(page));
      else sessionStorage.removeItem(storage);
    } catch { /* Session storage may be unavailable. */ }
  }, [page]);
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [page?.turns, pending, showEditor]);

  function pin(channel: Channel | null) {
    pinnedRef.current = channel;
    setPinned(channel);
  }
  function selectChannel(channel: Channel) {
    if (run) pin(channel);
    else if (page) setPage({ ...page, active: channel });
  }
  function checkpoint() {
    if (page) setUndo(prev => [...prev.slice(-19), page]);
  }
  function revert() {
    const previous = undo.at(-1);
    if (!previous) return;
    setPage(previous);
    setUndo(undo.slice(0, -1));
    setRun(null); setReview(null); setComparing(false); setError(''); setDelivery(false); setInput('');
  }
  async function send(topic?: TopicItem) {
    const message = topic?.title ?? input.trim();
    if (!message || locked || controller.current) return;
    if (page && /^(撤回|撤销|恢复上一版|还是上一版好)[。！]?$/.test(message)) {
      if (undo.length) revert(); else setError('还没有可以撤回的修改。');
      return;
    }
    const targets = draft ? scopeFor(message, active) : keys;
    const names = targets.length === keys.length ? '六端' : targets.map(key => channels[key]).join('、');
    const local = draft && localChange(draft, targets, message);
    let request: ReturnType<typeof planner.prepare> = null;
    setError('');
    try {
      if (!local) request = planner.prepare({
        draft: draft ?? (topic ? { topic_id: topic.id } : { custom_brief: message }), targets,
        instruction: draft ? message : '',
      }, names);
    } catch (e) {
      setError(e instanceof Error ? e.message : '暂时无法起稿，请重试。');
      return;
    }
    if (!local && !request) return;
    setRun(null);
    pin(null); setComparing(false); setDelivery(false); setShowEditor(true);
    const task = new AbortController();
    controller.current = task;
    setPending(true);
    if (request) setRun({ message, targets, method: planner.method, phase: planner.method === 'claude' ? 'preparing' : 'writing', preview: {}, state: 'running' });
    const received: CampaignPreview = {};
    let latest: Channel | undefined;
    try {
      const next = local ?? await request?.(event => {
        if (task.signal.aborted) return;
        if (event.type === 'phase') {
          setRun(prev => prev && { ...prev, phase: event.phase });
          return;
        }
        if (!targets.includes(event.channel)) return;
        const field = mostRecentField(event.fields, received[event.channel]);
        received[event.channel] = event.fields;
        if (field) latest = event.channel;
        setRun(prev => prev && { ...prev, preview: { ...prev.preview, [event.channel]: event.fields },
          latest: field ? { channel: event.channel, field } : prev.latest });
      }, task.signal);
      task.signal.throwIfAborted();
      if (!next) throw new Error('未收到完整文稿，请重试。');
      const issue = draftProblem(next);
      if (issue) throw new Error(issue);
      const shortened = !!local && targets.some(key =>
        next.scripts[key].spoken_script.length < (draft?.scripts[key].spoken_script.length ?? 0))
        && /(?:控制在|缩短到|压缩到|缩到|限制在)\s*\d+\s*秒/.test(message);
      const reply = draftReply(next, draft, shortened);
      const changes = changedFields(draft, next);
      if (Object.keys(changes).length) checkpoint();
      setReview(draft ? { before: draft, after: next, changes } : null);
      setPage({ draft: next, active: pinnedRef.current ?? latest ?? (targets.includes(active) ? active : targets[0]),
        turns: [...(page?.turns ?? []).slice(-19), { message, reply }] });
      setRun(null); setInput(''); setDelivery(false); setShowEditor(true);
    } catch (e) {
      const reason = task.signal.aborted ? '已停止，本轮片段没有保存。' : e instanceof Error ? e.message : '暂时无法起稿，请重试。';
      if (request) setRun(prev => prev && { ...prev, state: 'interrupted', reason });
      else setError(reason);
    } finally {
      controller.current = null;
      setPending(false);
    }
  }
  async function openClip() {
    if (!copy || locked || !window.confirm('将当前口播逐字拆成分镜，新建单片精剪稿。精剪独立导出，不会改动六端稿。继续吗？')) return;
    setPending(true); setError('');
    try {
      if (copy.spoken_script.length > 997) throw new Error('口播过长，请先缩短到 8 镜以内。');
      const request = planPayload({ ...emptyChat, platform: active, input: `逐字：${copy.spoken_script}` }, 'local');
      const result = await planShots(request, settings.token.trim());
      if (!result.draft) throw new Error(result.reply);
      onClip({ ...emptyChat, platform: active, draft: { ...result.draft, title: copy.title.trim().slice(0, 30) } });
    } catch (e) { setError(e instanceof Error ? e.message : '无法导入分镜'); }
    finally { setPending(false); }
  }
  function editor(field: Field, rows: number) {
    if (!page || !copy) return null;
    return <label className="grid gap-2 text-sm font-medium">
      <span>{fields[field]}{review?.changes[active]?.includes(field) && <span className="ml-2 text-xs font-medium text-[var(--canvas-ink)]">本轮有改动</span>}{field === 'spoken_script' && <span className="ml-2 text-xs font-normal text-muted-foreground">约 {Math.ceil(copy.spoken_script.length / 4)} 秒</span>}</span>
      <textarea aria-label={fields[field]} rows={rows} disabled={locked} value={copy[field]} maxLength={limits[field]}
        className="w-full resize-y rounded-lg border bg-background px-3 py-2.5 text-[15px] leading-7 font-normal focus-visible:outline-primary"
        onBlur={() => { editing.current = false; }} onChange={e => {
          setReview(null);
          if (!editing.current) { checkpoint(); editing.current = true; }
          const value = e.target.value;
          setPage({ ...page, draft: patch(page.draft, [active], old => ({ ...old, [field]: value })) });
          setError('');
        }} />
    </label>;
  }
  const portrait = overview.persona.portrait_url;
  const composer = <div className="rounded-2xl border bg-background p-3 shadow-xs focus-within:border-primary/70 sm:p-4">
    <textarea aria-label="给小礼的消息" maxLength={1000} rows={page ? 2 : 3} disabled={locked} value={input}
      placeholder={page ? '例如：小红书标题改成：分你半块烤饼' : '例如：带家人夜游水亭门，哪一处值得停下来看看？'}
      className="w-full resize-none bg-transparent text-base leading-7 outline-none" onChange={e => setInput(e.target.value)}
      onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing && e.keyCode !== 229) { e.preventDefault(); void send(); } }} />
    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
      {planner.selector}
      <Button size="sm" loading={pending} disabled={!input.trim() || locked} onClick={() => void send()}>{page ? '发送' : '和小礼起稿'}<ArrowUp /></Button>
    </div>
  </div>;
  const feedback = error && <p className="text-sm leading-6 text-destructive" role="alert">{error}</p>;
  if (!page && !run) return <XiaoliWelcome portrait={portrait} choices={overview.topics}
    disabled={locked} onChoose={topic => void send(topic)}>
    {composer}
    {feedback}
    {canClip && <a href="#clip" className="inline-flex text-sm text-muted-foreground underline-offset-4 hover:underline">已有单片稿？进入分镜精剪</a>}
  </XiaoliWelcome>;

  return <section className="campaign-workspace space-y-4">
    <div className="flex flex-wrap items-center gap-2">
      {page && <>
        <Button variant="ghost" size="sm" disabled={locked} onClick={() => {
          if (!window.confirm('开始新主题会清空当前六端草稿，已生成的作品不受影响。继续吗？')) return;
          setPage(null); setUndo([]); setInput(''); setDelivery(false); setRun(null); setReview(null); setComparing(false); setError('');
        }}><Plus />新建</Button>
        <Button size="sm" variant="ghost" disabled={!undo.length || locked} onClick={revert}><Undo2 />撤回</Button>
      </>}
      <div className="inline-flex gap-1 lg:hidden" aria-label="创作工作区视图">
        <Button size="sm" variant={!showEditor ? 'secondary' : 'ghost'} aria-pressed={!showEditor} onClick={() => setShowEditor(false)}><MessagesSquare />对话</Button>
        <Button size="sm" variant={showEditor ? 'secondary' : 'ghost'} aria-pressed={showEditor} onClick={() => setShowEditor(true)}><FileText />画布</Button>
      </div>
      {page && <Button size="sm" className="ml-auto" disabled={locked || !!problem} onClick={() => { setRun(null); setDelivery(!delivery); setShowEditor(true); }}>{delivery ? '返回画布' : '生成作品'}</Button>}
    </div>
    {problem && <p role="alert" className="text-sm text-destructive">{problem}</p>}
    <div className="grid items-start gap-5 lg:grid-cols-[minmax(260px,31%)_minmax(0,1fr)]">
      <aside aria-label="与小礼对话" className={`${showEditor ? 'hidden lg:flex' : 'flex'} min-w-0 flex-col gap-4 lg:sticky lg:top-20 lg:h-[calc(100dvh-11rem)]`}>
        <XiaoliByline portrait={portrait} />
        <div ref={log} role="log" aria-label="创作对话记录" className="max-h-[48dvh] flex-1 space-y-5 overflow-auto text-sm leading-6 break-words lg:max-h-none">
          {page?.turns.map(({ message, reply }, i) => <div key={i} className="space-y-3"><p className="ml-auto w-fit max-w-[92%] rounded-xl bg-accent px-3 py-2 whitespace-pre-wrap"><span className="sr-only">你：</span>{message}</p><p className="max-w-[34em] whitespace-pre-wrap"><span className="sr-only">小礼：</span>{reply}</p></div>)}
          {run && <div className="space-y-3"><p className="ml-auto w-fit max-w-[92%] rounded-xl bg-accent px-3 py-2 whitespace-pre-wrap"><span className="sr-only">你：</span>{run.message}</p>
            <p className="max-w-[34em] text-muted-foreground">{run.state === 'running' ? '我在画布上写，收到的文稿片段会直接显示。' : '这轮没有保存，你可以重试。'}</p>
            {run.state === 'interrupted' && !page && <Button size="sm" variant="outline" onClick={() => { setRun(null); setInput(run.message); }}>返回起稿</Button>}
          </div>}
        </div>
        {pending && !run && <p role="status" className="text-sm text-muted-foreground">正在处理当前请求…</p>}
        {feedback}
        {draft && <p className="text-sm leading-5 text-muted-foreground">不点名时只改{channels[active]}。要一起改，可以说「六端」。</p>}
        {composer}
      </aside>
      <div className={`${showEditor ? '' : 'hidden lg:block'} min-w-0`}>
        {delivery && draft ? options(draft) : <CampaignCanvas run={run} active={documentChannel} draft={draft} review={review} comparing={comparing} following={pinned === null}
          onSelect={selectChannel} onCompare={() => setComparing(prev => !prev)} onFollow={() => pin(pinned === null ? documentChannel : null)}
          onStop={() => controller.current?.abort()} onDismiss={() => { setRun(null); if (!page && run) setInput(run.message); }}>
          <div className="canvas-editor-entry space-y-5">
            {editor('title', 1)}
            {video && editor('spoken_script', 5)}
            {editor('caption_body', video ? 6 : 13)}
            <div className="grid gap-4 sm:grid-cols-2">{editor('cover_headline', 2)}{editor('cover_subheadline', 2)}</div>
            {showEditor && error && <div className="lg:hidden">{feedback}</div>}
            {video && canClip && <button className="cursor-pointer text-sm underline" disabled={locked || !!problem} onClick={() => void openClip()}>用当前口播创建单片分镜</button>}
          </div>
        </CampaignCanvas>}
      </div>
    </div>
  </section>;
}
