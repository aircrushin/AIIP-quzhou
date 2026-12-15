import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ArrowUp, Plus, Undo2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { emptyChat, planPayload, type ChatState } from '@/lib/chat';
import { planShots } from '@/lib/api';
import { useCampaignPlanner } from './useCampaignPlanner';
import { CampaignLiveDraft, type CampaignRun } from './CampaignLiveDraft';
import { XiaoliByline, XiaoliWelcome } from './XiaoliWelcome';
import { draftReply } from '@/lib/xiaoli-reply';
import type { Settings } from '@/lib/ai-settings';
import { channels, draftProblem, fieldKeys, fields, keys, limits, localChange, patch, scopeFor, type Channel, type Draft, type Field } from '@/lib/campaign';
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
  const controller = useRef<AbortController | null>(null);
  const [delivery, setDelivery] = useState(false);
  const [showEditor, setShowEditor] = useState(false);
  const editing = useRef(false);
  const log = useRef<HTMLDivElement>(null);
  const active = page?.active ?? 'douyin';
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

  function checkpoint() {
    if (page) setUndo(prev => [...prev.slice(-19), page]);
  }
  function revert() {
    const previous = undo.at(-1);
    if (!previous) return;
    setPage(previous);
    setUndo(undo.slice(0, -1));
    setRun(null); setError(''); setDelivery(false); setInput('');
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
    const task = new AbortController();
    controller.current = task;
    setPending(true);
    if (request) setRun({ message, targets, method: planner.method, phase: 'writing', preview: {}, state: 'running' });
    try {
      const next = local ?? await request?.(event => {
        if (task.signal.aborted) return;
        setRun(prev => {
          if (!prev) return prev;
          if (event.type === 'phase') return { ...prev, phase: event.phase };
          if (!targets.includes(event.channel)) return prev;
          return { ...prev, preview: { ...prev.preview, [event.channel]: event.fields } };
        });
      }, task.signal);
      task.signal.throwIfAborted();
      if (!next) throw new Error('未收到完整文稿，请重试。');
      const issue = draftProblem(next);
      if (issue) throw new Error(issue);
      const shortened = !!local && targets.some(key =>
        next.scripts[key].spoken_script.length < (draft?.scripts[key].spoken_script.length ?? 0))
        && /(?:控制在|缩短到|压缩到|缩到|限制在)\s*\d+\s*秒/.test(message);
      const reply = draftReply(next, draft, shortened);
      if (!draft || keys.some(key => fieldKeys.some(field => next.scripts[key][field] !== draft.scripts[key][field]))) checkpoint();
      setPage({ draft: next, active: targets.includes(active) ? active : targets[0], turns: [...(page?.turns ?? []).slice(-19), { message, reply }] });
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
      <span>{fields[field]}{field === 'spoken_script' && <span className="ml-2 text-xs font-normal text-muted-foreground">约 {Math.ceil(copy.spoken_script.length / 4)} 秒</span>}</span>
      <textarea aria-label={fields[field]} rows={rows} disabled={locked} value={copy[field]} maxLength={limits[field]}
        className="w-full resize-y rounded-lg border bg-background px-3 py-2.5 text-[15px] leading-7 font-normal focus-visible:outline-primary"
        onBlur={() => { editing.current = false; }} onChange={e => {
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
  const live = run && <CampaignLiveDraft run={run} portrait={portrait}
    onStop={() => controller.current?.abort()} onDismiss={() => setRun(null)} />;
  if ((!page || !draft || !copy) && run) return <section className="mx-auto max-w-3xl space-y-4">
    {live}
    {run.state === 'interrupted' && <>{composer}{feedback}</>}
  </section>;
  if (!page || !draft || !copy) return <XiaoliWelcome portrait={portrait} choices={overview.topics}
    disabled={locked} onChoose={topic => void send(topic)}>
    {composer}
    {feedback}
    {canClip && <a href="#clip" className="inline-flex text-sm text-muted-foreground underline-offset-4 hover:underline">已有单片稿？进入分镜精剪</a>}
  </XiaoliWelcome>;

  return <section className="space-y-4">
    <div className="flex flex-wrap items-center gap-2">
      <Button variant="ghost" size="sm" disabled={locked} onClick={() => {
        if (!window.confirm('开始新主题会清空当前六端草稿，已生成的作品不受影响。继续吗？')) return;
        setPage(null); setUndo([]); setInput(''); setDelivery(false); setRun(null); setError('');
      }}><Plus />新建</Button>
      <Button size="sm" variant="ghost" disabled={!undo.length || locked} onClick={revert}><Undo2 />撤回</Button>
      <Button size="sm" variant="outline" className="lg:hidden" onClick={() => { setShowEditor(!showEditor); setDelivery(false); }}>{showEditor ? '对话' : '画布'}</Button>
      <Button size="sm" className="ml-auto" disabled={locked || !!problem} onClick={() => { setDelivery(!delivery); setShowEditor(true); }}>{delivery ? '返回编辑' : '生成作品'}</Button>
    </div>
    {problem && <p role="alert" className="text-sm text-destructive">{problem}</p>}
    <div className="grid items-start gap-5 lg:grid-cols-[minmax(280px,35%)_minmax(0,1fr)]">
      <aside aria-label="与小礼对话" className={`${showEditor ? 'hidden lg:flex' : 'flex'} min-w-0 flex-col gap-4 lg:sticky lg:top-20 lg:h-[calc(100dvh-11rem)]`}>
        <XiaoliByline portrait={portrait} />
        <div ref={log} role="log" aria-label="创作对话记录" className="max-h-[45dvh] flex-1 space-y-5 overflow-auto text-sm leading-6 break-words lg:max-h-none">
          {page.turns.map(({ message, reply }, i) => <div key={i} className="space-y-3"><p className="ml-auto w-fit max-w-[92%] rounded-xl bg-accent px-3 py-2 whitespace-pre-wrap"><span className="sr-only">你：</span>{message}</p><p className="max-w-[34em] whitespace-pre-wrap"><span className="sr-only">小礼：</span>{reply}</p></div>)}
        </div>
        {pending && !run && <p role="status" className="text-sm text-muted-foreground">正在处理当前请求…</p>}
        {feedback}
        <p className="text-sm leading-5 text-muted-foreground">不点名时只改{channels[active]}。要一起改，可以说「六端」。</p>
        {composer}
      </aside>
      <div className={`${run || showEditor ? '' : 'hidden lg:block'} min-w-0 space-y-4`}>
        {live}
        {run?.state === 'running' ? null : delivery ? options(draft) : <div className="space-y-5 rounded-xl border bg-background p-4 sm:p-6">
          <nav aria-label="六端文稿" className="flex flex-wrap gap-x-4 gap-y-2 border-b">
            {keys.map(key => <button key={key} disabled={pending} aria-pressed={key === active} onClick={() => setPage({ ...page, active: key })}
              className="cursor-pointer border-b-2 border-transparent pb-2 text-sm text-muted-foreground hover:text-foreground aria-pressed:border-primary aria-pressed:font-semibold aria-pressed:text-primary">{channels[key]}</button>)}
          </nav>
          {editor('title', 1)}
          {video && editor('spoken_script', 5)}
          {editor('caption_body', video ? 6 : 13)}
          <div className="grid gap-4 sm:grid-cols-2">{editor('cover_headline', 2)}{editor('cover_subheadline', 2)}</div>
          {showEditor && error && <div className="lg:hidden">{feedback}</div>}
          {video && canClip && <button className="cursor-pointer text-sm underline" disabled={locked || !!problem} onClick={() => void openClip()}>用当前口播创建单片分镜</button>}
        </div>}
      </div>
    </div>
  </section>;
}
