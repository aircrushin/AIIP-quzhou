import { useState } from 'react';
import {
  AlertTriangle,
  Brain,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Code2,
  Copy,
  FileCode2,
  FileDiff,
  FileJson,
  FolderSearch,
  Link2,
  Loader2,
  ShieldCheck,
  Square,
  Terminal,
  Wrench,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { agentModes, planners, type AgentMode, type AgentTrace, type HarnessEvent, type Planner } from '@/lib/chat';

interface Props {
  provider: Exclude<Planner, 'local'>;
  events: HarnessEvent[];
  trace?: AgentTrace;
  mode?: AgentMode;
  live?: boolean;
  error?: string;
  onStop?: () => void;
  defaultOpen?: boolean;
}

function formatJson(value: unknown): string {
  if (typeof value === 'string') return value;
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function formatUsage(usage: Record<string, unknown> | null | undefined, costUsd?: number | null): string {
  if (!usage && costUsd == null) return '';
  const parts: string[] = [];
  const num = (k: string) => (typeof usage?.[k] === 'number' ? (usage[k] as number) : null);
  const input = num('input_tokens');
  const cached = num('cached_input_tokens') ?? num('cache_read_input_tokens');
  const output = num('output_tokens');
  if (input != null) parts.push(`输入 ${input.toLocaleString()}`);
  if (cached != null && cached > 0) parts.push(`缓存 ${cached.toLocaleString()}`);
  if (output != null) parts.push(`输出 ${output.toLocaleString()}`);
  if (costUsd != null) parts.push(`$${costUsd.toFixed(4)}`);
  return parts.join(' · ');
}

function shortId(id: string): string {
  return id.length > 14 ? `${id.slice(0, 8)}…${id.slice(-4)}` : id;
}

function resolveMode(mode: AgentMode | undefined, trace: AgentTrace | undefined, events: HarnessEvent[]): AgentMode {
  if (trace?.mode) return trace.mode;
  if (mode) return mode;
  const inputEv = events.find(e => e.kind === 'input');
  const rawMode = inputEv?.data && typeof inputEv.data === 'object' ? (inputEv.data as { mode?: unknown }).mode : undefined;
  if (rawMode === 'workspace-ro' || rawMode === 'workspace-write' || rawMode === 'sandbox') return rawMode;
  return 'sandbox';
}

function ModePill({ mode }: { mode: AgentMode }) {
  if (mode === 'workspace-write') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium text-amber-700 dark:text-amber-300">
        <Terminal className="size-3" />
        {agentModes[mode].label}
      </span>
    );
  }
  if (mode === 'workspace-ro') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-blue-500/35 bg-blue-500/10 px-2 py-0.5 text-[11px] font-medium text-blue-700 dark:text-blue-300">
        <FolderSearch className="size-3" />
        {agentModes[mode].label}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full border bg-background px-2 py-0.5 text-[11px] text-muted-foreground">
      <ShieldCheck className="size-3" />
      {agentModes[mode].label}
    </span>
  );
}

function EventBadge({ kind, status }: { kind: HarnessEvent['kind']; status?: HarnessEvent['status'] }) {
  if (status === 'running') return <Loader2 className="size-3.5 shrink-0 animate-spin text-primary" />;
  if (status === 'error') return <AlertTriangle className="size-3.5 shrink-0 text-destructive" />;
  switch (kind) {
    case 'input':
      return <Terminal className="size-3.5 shrink-0 text-muted-foreground" />;
    case 'thinking':
      return <Brain className="size-3.5 shrink-0 text-amber-600 dark:text-amber-400" />;
    case 'tool_use':
    case 'tool_result':
      return <Wrench className="size-3.5 shrink-0 text-blue-600 dark:text-blue-400" />;
    case 'output':
      return <FileJson className="size-3.5 shrink-0 text-emerald-600 dark:text-emerald-400" />;
    case 'usage':
      return <CheckCircle2 className="size-3.5 shrink-0 text-emerald-600 dark:text-emerald-400" />;
    default:
      return <Code2 className="size-3.5 shrink-0 text-muted-foreground" />;
  }
}

function InputCard({ event }: { event: HarnessEvent }) {
  const payload = (event.data && typeof event.data === 'object' ? event.data : {}) as {
    command?: string[];
    prompt?: string;
    schema?: unknown;
    workspace?: string;
    resumed_session_id?: string;
  };
  return (
    <details className="rounded-lg border bg-background/80 p-2.5 text-xs">
      <summary className="flex cursor-pointer items-center gap-2 font-medium">
        <EventBadge kind={event.kind} status={event.status} />
        <span className="min-w-0 flex-1 truncate">{event.title}</span>
        <span className="text-[11px] text-muted-foreground tabular-nums">{event.ts.toFixed(1)}s</span>
      </summary>
      <div className="mt-2 space-y-2 border-t pt-2">
        {(payload.workspace || payload.resumed_session_id) && (
          <div className="flex flex-wrap gap-2 text-[11px] text-muted-foreground">
            {payload.workspace && <span>工作区：{payload.workspace}</span>}
            {payload.resumed_session_id && (
              <span className="font-mono">续接会话：{payload.resumed_session_id}</span>
            )}
          </div>
        )}
        {Array.isArray(payload.command) && (
          <div>
            <div className="mb-1 text-[11px] font-medium text-muted-foreground">CLI 命令</div>
            <pre className="max-h-24 overflow-auto rounded bg-muted p-2 font-mono text-[11px] leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]">
              {payload.command.join(' ')}
            </pre>
          </div>
        )}
        {payload.prompt && (
          <div>
            <div className="mb-1 text-[11px] font-medium text-muted-foreground">完整提示词（stdin）</div>
            <pre className="max-h-40 overflow-auto rounded bg-muted p-2 font-sans text-xs leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]">
              {payload.prompt}
            </pre>
          </div>
        )}
        {payload.schema !== undefined && (
          <details>
            <summary className="cursor-pointer text-[11px] text-muted-foreground">JSON Schema 约束</summary>
            <pre className="mt-1 max-h-36 overflow-auto rounded bg-muted p-2 font-mono text-[11px] leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]">
              {formatJson(payload.schema)}
            </pre>
          </details>
        )}
      </div>
    </details>
  );
}

function CommandToolBody({ command, exitCode, output }: { command: string; exitCode?: unknown; output?: string }) {
  const hasCode = typeof exitCode === 'number';
  const failed = hasCode && exitCode !== 0;
  return (
    <div className="mt-1.5 space-y-1.5">
      <div className="flex items-center justify-between gap-2 rounded bg-neutral-900 px-2 py-1 font-mono text-[11px] text-neutral-100">
        <code className="min-w-0 flex-1 break-all">$ {command}</code>
        {hasCode && (
          <span
            className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-medium ${
              failed ? 'bg-red-500/20 text-red-300' : 'bg-emerald-500/20 text-emerald-300'
            }`}
          >
            exit {exitCode}
          </span>
        )}
      </div>
      {output && (
        <pre className="max-h-48 overflow-auto rounded bg-muted/80 p-2 font-mono text-[11px] leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]">
          {output}
        </pre>
      )}
    </div>
  );
}

function ToolUseCard({ event, dataObj }: { event: HarnessEvent; dataObj: Record<string, unknown> }) {
  const toolName = typeof dataObj.name === 'string' ? dataObj.name : '';
  const codexTool = typeof dataObj.tool === 'string' ? dataObj.tool : '';
  const inputObj = dataObj.input && typeof dataObj.input === 'object' ? (dataObj.input as Record<string, unknown>) : null;

  // Codex command_execution or Claude Bash
  if (codexTool === 'command_execution' || (toolName === 'Bash' && inputObj && typeof inputObj.command === 'string')) {
    const cmd = codexTool === 'command_execution' ? String(dataObj.command ?? '') : String(inputObj?.command ?? '');
    const desc = inputObj && typeof inputObj.description === 'string' ? inputObj.description : '';
    return (
      <div className="mt-1">
        {desc && <div className="text-[11px] text-muted-foreground">{desc}</div>}
        <CommandToolBody command={cmd} exitCode={dataObj.exit_code} output={event.text} />
      </div>
    );
  }

  // Codex file_change
  if (codexTool === 'file_change' && Array.isArray(dataObj.changes)) {
    const changes = dataObj.changes as { path?: string; kind?: string }[];
    return (
      <div className="mt-1.5 space-y-1">
        {changes.map((ch, idx) => (
          <div key={idx} className="flex items-center gap-1.5 rounded bg-muted/70 px-2 py-1 font-mono text-[11px]">
            <FileDiff className="size-3 shrink-0 text-blue-600 dark:text-blue-400" />
            <span className="min-w-0 flex-1 truncate">{ch.path ?? '(unknown)'}</span>
            {ch.kind && (
              <span className="shrink-0 rounded border bg-background px-1.5 py-0.5 text-[10px] text-muted-foreground">
                {ch.kind}
              </span>
            )}
          </div>
        ))}
      </div>
    );
  }

  // Claude Edit diff preview
  if (toolName === 'Edit' && inputObj && typeof inputObj.file_path === 'string') {
    const oldStr = typeof inputObj.old_string === 'string' ? inputObj.old_string : '';
    const newStr = typeof inputObj.new_string === 'string' ? inputObj.new_string : '';
    return (
      <div className="mt-1.5 space-y-1.5">
        <div className="flex items-center gap-1.5 font-mono text-[11px] text-foreground">
          <FileDiff className="size-3 shrink-0 text-amber-600 dark:text-amber-400" />
          <span className="truncate">{inputObj.file_path}</span>
        </div>
        {oldStr && (
          <pre className="max-h-28 overflow-auto rounded border border-red-500/20 bg-red-500/8 p-1.5 font-mono text-[10.5px] leading-4 whitespace-pre-wrap text-red-700 dark:text-red-300 [overflow-wrap:anywhere]">
            - {oldStr}
          </pre>
        )}
        {newStr && (
          <pre className="max-h-28 overflow-auto rounded border border-emerald-500/20 bg-emerald-500/8 p-1.5 font-mono text-[10.5px] leading-4 whitespace-pre-wrap text-emerald-700 dark:text-emerald-300 [overflow-wrap:anywhere]">
            + {newStr}
          </pre>
        )}
      </div>
    );
  }

  // Claude Write preview
  if (toolName === 'Write' && inputObj && typeof inputObj.file_path === 'string') {
    const content = typeof inputObj.content === 'string' ? inputObj.content : '';
    return (
      <div className="mt-1.5 space-y-1">
        <div className="flex items-center gap-1.5 font-mono text-[11px] text-foreground">
          <FileCode2 className="size-3 shrink-0 text-emerald-600 dark:text-emerald-400" />
          <span className="truncate">{inputObj.file_path}</span>
        </div>
        {content && (
          <pre className="max-h-32 overflow-auto rounded bg-muted/70 p-2 font-mono text-[10.5px] leading-4 whitespace-pre-wrap [overflow-wrap:anywhere]">
            {content}
          </pre>
        )}
      </div>
    );
  }

  // Claude Read / Glob / Grep compact header
  if ((toolName === 'Read' || toolName === 'Glob' || toolName === 'Grep') && inputObj) {
    const target = String(inputObj.file_path ?? inputObj.pattern ?? inputObj.path ?? '');
    return (
      <div className="mt-1 space-y-1">
        {target && (
          <div className="flex items-center gap-1.5 rounded bg-muted/70 px-2 py-1 font-mono text-[11px] text-foreground">
            <FileCode2 className="size-3 shrink-0 text-muted-foreground" />
            <span className="min-w-0 flex-1 truncate">{target}</span>
          </div>
        )}
        <details>
          <summary className="cursor-pointer text-[10.5px] text-muted-foreground">查看参数</summary>
          <pre className="mt-1 max-h-36 overflow-auto rounded bg-muted/70 p-2 font-mono text-[11px] leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]">
            {formatJson(inputObj)}
          </pre>
        </details>
      </div>
    );
  }

  return (
    <>
      {event.text && (
        <pre className="mt-1.5 max-h-48 overflow-auto rounded bg-muted/70 p-2 font-sans text-xs leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]">
          {event.text}
        </pre>
      )}
      <pre className="mt-1.5 max-h-48 overflow-auto rounded bg-muted/70 p-2 font-mono text-[11px] leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]">
        {formatJson(event.data)}
      </pre>
    </>
  );
}

function EventRow({ event }: { event: HarnessEvent }) {
  if (event.kind === 'input') return <InputCard event={event} />;

  const tone =
    event.status === 'error'
      ? 'border-destructive/40 bg-destructive/5'
      : event.kind === 'thinking'
        ? 'border-amber-500/25 bg-amber-500/5'
        : event.kind === 'tool_use' || event.kind === 'tool_result'
          ? 'border-blue-500/25 bg-blue-500/5'
          : event.kind === 'output'
            ? 'border-emerald-500/25 bg-emerald-500/5'
            : 'bg-background/80';

  const dataObj = event.data && typeof event.data === 'object' ? (event.data as Record<string, unknown>) : null;

  if (event.kind === 'tool_use' && dataObj) {
    return (
      <div className={`min-w-0 rounded-lg border p-2.5 text-xs ${tone}`}>
        <div className="flex items-center gap-2">
          <EventBadge kind={event.kind} status={event.status} />
          <span className="min-w-0 flex-1 truncate font-medium">{event.title}</span>
          <span className="shrink-0 text-[11px] text-muted-foreground tabular-nums">{event.ts.toFixed(1)}s</span>
        </div>
        <ToolUseCard event={event} dataObj={dataObj} />
      </div>
    );
  }

  if (event.kind === 'tool_result') {
    const isLong = (event.text?.length ?? 0) > 220;
    return (
      <div className={`min-w-0 rounded-lg border p-2.5 text-xs ${tone}`}>
        <div className="flex items-center gap-2">
          <EventBadge kind={event.kind} status={event.status} />
          <span className="min-w-0 flex-1 truncate font-medium">{event.title}</span>
          <span className="shrink-0 text-[11px] text-muted-foreground tabular-nums">{event.ts.toFixed(1)}s</span>
        </div>
        {event.text &&
          (isLong && event.status !== 'error' ? (
            <details className="mt-1.5">
              <summary className="cursor-pointer text-[11px] text-muted-foreground">
                展开返回内容（{event.text.length} 字符）
              </summary>
              <pre className="mt-1 max-h-56 overflow-auto rounded bg-muted/70 p-2 font-mono text-[11px] leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]">
                {event.text}
              </pre>
            </details>
          ) : (
            <pre className="mt-1.5 max-h-48 overflow-auto rounded bg-muted/70 p-2 font-mono text-[11px] leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]">
              {event.text}
            </pre>
          ))}
      </div>
    );
  }

  const showData =
    event.data !== undefined &&
    event.kind !== 'usage' &&
    !(event.kind === 'session' && dataObj && Object.keys(dataObj).length === 0);

  return (
    <div className={`min-w-0 rounded-lg border p-2.5 text-xs ${tone}`}>
      <div className="flex items-center gap-2">
        <EventBadge kind={event.kind} status={event.status} />
        <span className="min-w-0 flex-1 truncate font-medium">{event.title}</span>
        <span className="shrink-0 text-[11px] text-muted-foreground tabular-nums">{event.ts.toFixed(1)}s</span>
      </div>
      {event.text && (
        <pre className="mt-1.5 max-h-48 overflow-auto rounded bg-muted/70 p-2 font-sans text-xs leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]">
          {event.text}
        </pre>
      )}
      {showData && (
        <pre className="mt-1.5 max-h-48 overflow-auto rounded bg-muted/70 p-2 font-mono text-[11px] leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]">
          {formatJson(event.data)}
        </pre>
      )}
      {event.kind === 'usage' && dataObj && (
        <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-muted-foreground">
          {typeof dataObj.duration_ms === 'number' && <span>耗时 {(dataObj.duration_ms / 1000).toFixed(2)}s</span>}
          {typeof dataObj.num_turns === 'number' && <span>轮次 {dataObj.num_turns}</span>}
          {formatUsage(
            (dataObj.usage as Record<string, unknown> | undefined) ?? undefined,
            typeof dataObj.total_cost_usd === 'number' ? dataObj.total_cost_usd : null,
          ) && (
            <span>
              {formatUsage(
                (dataObj.usage as Record<string, unknown> | undefined) ?? undefined,
                typeof dataObj.total_cost_usd === 'number' ? dataObj.total_cost_usd : null,
              )}
            </span>
          )}
        </div>
      )}
    </div>
  );
}

export function AgentTracePanel({
  provider,
  events,
  trace,
  mode,
  live = false,
  error,
  onStop,
  defaultOpen = false,
}: Props) {
  const [open, setOpen] = useState(live || defaultOpen);
  const [tab, setTab] = useState<'timeline' | 'raw'>('timeline');
  const [copiedSession, setCopiedSession] = useState(false);
  const expanded = live || open;

  const activeMode = resolveMode(mode, trace, events);
  const thinkingCount = events.filter(e => e.kind === 'thinking').length;
  const toolCount = events.filter(e => e.kind === 'tool_use').length;
  const rawFrames = events.filter(e => e.raw !== undefined);
  const model =
    trace?.model ??
    (events.find(
      e =>
        (e.kind === 'session' || e.kind === 'input') &&
        e.data &&
        typeof e.data === 'object' &&
        typeof (e.data as { model?: unknown }).model === 'string',
    )?.data as { model?: string } | undefined)?.model;
  const sessionId = trace?.session_id ?? null;
  const resumed = Boolean(trace?.resumed_session_id);
  const durationLabel = trace
    ? `${(trace.duration_ms / 1000).toFixed(1)}s`
    : events.length
      ? `${events[events.length - 1].ts.toFixed(1)}s`
      : '';
  const usageLabel = formatUsage(trace?.usage, trace?.cost_usd);

  const summaryParts = [
    model,
    trace?.workspace ? `目录 ${trace.workspace}` : '',
    thinkingCount ? `思考 ${thinkingCount}` : '',
    toolCount ? `工具 ${toolCount}` : '',
    durationLabel,
    usageLabel,
  ].filter(Boolean);

  function copySessionId() {
    if (!sessionId) return;
    navigator.clipboard?.writeText(sessionId).catch(() => {});
    setCopiedSession(true);
    window.setTimeout(() => setCopiedSession(false), 1500);
  }

  return (
    <div
      aria-label={`${planners[provider]} 原生执行追踪`}
      className="min-w-0 max-w-full rounded-xl border bg-muted/40 text-xs"
    >
      <div className="flex flex-wrap items-center gap-2 px-3 py-2">
        {live ? (
          <div className="flex min-w-0 flex-1 items-center gap-2">
            <Loader2 className="size-3.5 shrink-0 animate-spin text-primary" />
            <span className="font-medium">{planners[provider]} 正在运行…</span>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setOpen(v => !v)}
            aria-expanded={expanded}
            className="flex min-w-0 flex-1 cursor-pointer items-center gap-1.5 text-left font-medium hover:text-foreground"
          >
            {expanded ? <ChevronDown className="size-3.5 shrink-0" /> : <ChevronRight className="size-3.5 shrink-0" />}
            {error ? (
              <AlertTriangle className="size-3.5 shrink-0 text-destructive" />
            ) : (
              <CheckCircle2 className="size-3.5 shrink-0 text-emerald-600 dark:text-emerald-400" />
            )}
            <span className="truncate">执行追踪 · {planners[provider]}</span>
          </button>
        )}
        <ModePill mode={activeMode} />
        {live && onStop && (
          <Button type="button" size="xs" variant="outline" onClick={onStop}>
            <Square className="size-3" />
            停止
          </Button>
        )}
      </div>

      {(summaryParts.length > 0 || (sessionId && activeMode !== 'sandbox')) && (
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 px-3 pb-2 text-[11px] text-muted-foreground [overflow-wrap:anywhere]">
          {summaryParts.length > 0 && <span>{summaryParts.join(' · ')}</span>}
          {sessionId && activeMode !== 'sandbox' && (
            <button
              type="button"
              onClick={copySessionId}
              title={`点击复制完整会话 ID：${sessionId}`}
              className="inline-flex cursor-pointer items-center gap-1 rounded border bg-background px-1.5 py-0.5 font-mono text-[10px] text-foreground/80 hover:border-foreground/40"
            >
              <Link2 className="size-2.5" />
              <span>{resumed ? '续接' : '会话'} {shortId(sessionId)}</span>
              {copiedSession ? <Check className="size-2.5 text-emerald-600" /> : <Copy className="size-2.5 opacity-60" />}
            </button>
          )}
        </div>
      )}

      {expanded && (
        <div className="min-w-0 space-y-2 border-t px-3 py-2.5">
          {rawFrames.length > 0 && (
            <div className="flex items-center gap-1.5">
              <Button
                type="button"
                size="xs"
                variant={tab === 'timeline' ? 'secondary' : 'ghost'}
                onClick={() => setTab('timeline')}
              >
                结构化时间线 ({events.length})
              </Button>
              <Button
                type="button"
                size="xs"
                variant={tab === 'raw' ? 'secondary' : 'ghost'}
                onClick={() => setTab('raw')}
              >
                原始协议 ({rawFrames.length})
              </Button>
            </div>
          )}

          {tab === 'timeline' ? (
            <div className="max-h-80 space-y-2 overflow-y-auto pr-0.5">
              {events.length === 0 ? (
                <p className="py-2 text-muted-foreground">已启动本机 CLI，等待事件流…</p>
              ) : (
                events.map(ev => <EventRow key={ev.id} event={ev} />)
              )}
            </div>
          ) : (
            <pre className="max-h-80 overflow-auto rounded-lg border bg-background/80 p-2.5 font-mono text-[11px] leading-5 whitespace-pre-wrap [overflow-wrap:anywhere]">
              {rawFrames.map(ev => `[${ev.ts.toFixed(2)}s] ${formatJson(ev.raw)}`).join('\n\n')}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}
