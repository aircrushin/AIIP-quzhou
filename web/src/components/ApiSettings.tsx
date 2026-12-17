import { ChevronDown } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { useEffect, useState } from 'react';
import { fetchCopyProviders, type CopyProvider, type ProviderStatus } from '@/lib/api';
import { SavedProviderSettings } from './SavedProviderSettings';
import { emptyKeys, jobSettings, selectProvider, type Settings } from '@/lib/ai-settings';

interface Props {
  settings: Settings;
  onChange: (settings: Settings) => void;
  engine: string;
  localSettings: boolean;
  savedProviders: ProviderStatus | null;
  providerError: string;
  onSavedProviders: (status: ProviderStatus) => void;
}

function CopySettings({ settings: s, onChange }: Pick<Props, 'settings' | 'onChange'>) {
  const [providers, setProviders] = useState<CopyProvider[]>([]);
  const [query, setQuery] = useState('');
  const [revision, setRevision] = useState(0);
  const [status, setStatus] = useState<'loading' | 'failed' | 'stale' | 'ready'>('loading');
  useEffect(() => {
    let active = true;
    fetchCopyProviders(revision > 0).then(data => {
      if (!active) return;
      setProviders(data.providers);
      setStatus(data.stale ? 'stale' : 'ready');
    }).catch(() => { if (active) setStatus('failed'); });
    return () => { active = false; };
  }, [revision]);

  const selected = providers.find(p => p.id === s.copy_provider);
  const template = s.copy_provider === 'template';
  const changed = selected && s.copy_api && selected.api !== s.copy_api;
  const search = query.trim().toLowerCase();
  const matches = providers.filter(p => `${p.name} ${p.id} ${p.api}`.toLowerCase().includes(search));
  const choose = (id: string) => {
    onChange(selectProvider(s, id, providers.find(p => p.id === id)?.api ?? ''));
    setQuery('');
  };
  return <div className="space-y-3">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <Label className="text-sm" htmlFor="ai-copy_provider">文案服务</Label>
      <div className="flex items-center gap-2 text-xs text-muted-foreground">
        <span role="status">{status === 'loading' ? '加载目录中…' : status === 'failed' ? '目录请求失败'
          : status === 'stale' ? '目录未更新，使用缓存或预设' : `models.dev · ${providers.length} 家服务商`}</span>
        <Button size="sm" variant="outline" type="button" disabled={status === 'loading'}
          onClick={() => { setStatus('loading'); setRevision(v => v + 1); }}>刷新目录</Button>
      </div>
    </div>
    <div className="grid gap-2 sm:grid-cols-2">
      <Input size="sm" type="search" aria-label="搜索服务商" placeholder="搜索名称、ID 或域名"
        value={query} onChange={e => setQuery(e.target.value)} />
      <select id="ai-copy_provider" className="min-w-0 truncate rounded-lg border bg-background px-2 py-1.5 text-sm focus-visible:ring-2 focus-visible:ring-ring"
        value={search ? '' : s.copy_provider} onChange={e => choose(e.target.value)}>
        {search && <option disabled value="">{matches.length ? `选择匹配的服务商（${matches.length}）` : '未匹配，请更换关键词'}</option>}
        {!selected && !template && !search && <option value={s.copy_provider}>{s.copy_provider}</option>}
        <option value="template">内置模板</option>
        {matches.map(p => <option key={p.id} value={p.id}>{p.name} · {p.id}</option>)}
      </select>
    </div>
    {!template && (changed ? <div role="alert" className="text-sm">服务地址已变更。请先核对新地址：{selected.api}
      <Button type="button" variant="outline" size="sm" onClick={() => choose(selected.id)}>切换地址并清空文案密钥</Button>
    </div> : <>
      <div className="space-y-1.5">
        <Label className="text-xs" htmlFor="ai-copy_key">{selected?.name ?? s.copy_provider} API Key</Label>
        <p className="break-all text-xs text-muted-foreground">{selected || s.copy_api ? `密钥发送至 ${selected?.api ?? s.copy_api}` : '请核对所选服务商后再填写密钥。'}
          {selected && !selected.pinned && ' 此地址来自公开目录，请确认可信。'}</p>
        <Input key={s.copy_provider} type="password" size="sm" autoComplete="new-password" id="ai-copy_key"
          placeholder="粘贴所选服务商的密钥" value={s.copy_key}
          onChange={e => onChange({ ...s, copy_key: e.target.value, copy_api: selected?.api ?? s.copy_api })} />
      </div>
      <div className="space-y-1.5">
        <Label className="text-xs" htmlFor="ai-copy_model">文案模型{selected?.models.length ? `（${selected.models.length}）` : ''}</Label>
        <Input size="sm" spellCheck={false} autoComplete="off" id="ai-copy_model" list="copy-models"
          placeholder={selected?.models.length ? '选择或输入对话模型 ID' : '手动输入对话模型 ID'}
          value={s.copy_model} onChange={e => onChange({ ...s, copy_model: e.target.value })} />
        <datalist id="copy-models">{selected?.models.map(m => <option key={m.id} value={m.id}>{m.name} {m.date}</option>)}</datalist>
      </div>
    </>)}
  </div>;
}

export function ApiSettings({ settings: s, onChange, engine, localSettings, savedProviders, providerError, onSavedProviders }: Props) {
  const missing = Object.entries(jobSettings(s, engine)).some(([key, value]) =>
    !value && !(key === 'minimax_key' && localSettings && savedProviders?.minimax));
  const field = (name: Exclude<keyof Settings, 'skip' | 'macLocal'>, label: string, placeholder = '') => {
    const secret = name in emptyKeys;
    return (
      <div className="space-y-1.5" key={name}>
        <Label htmlFor={`ai-${name}`} className="text-xs">{label}</Label>
        <Input id={`ai-${name}`} type={secret ? 'password' : 'text'} size="sm"
          autoComplete={secret ? 'new-password' : 'off'} spellCheck={false}
          placeholder={placeholder || (secret ? '粘贴密钥' : '输入模型 ID')}
          value={s[name]} onChange={e => onChange({ ...s, [name]: e.target.value })} />
      </div>
    );
  };
  const choice = (name: 'copy_provider' | 'region', label: string, options: string[][]) => (
    <div className="flex items-center justify-between gap-2">
      <Label className="text-xs" htmlFor={`ai-${name}`}>{label}</Label>
      <select id={`ai-${name}`} className="rounded-lg border bg-background px-2 py-1.5 text-xs focus-visible:ring-2 focus-visible:ring-ring"
        value={s[name]} onChange={e => onChange({ ...s, [name]: e.target.value })}>
        {options.map(([id, text]) => <option key={id} value={id}>{text}</option>)}
      </select>
    </div>
  );
  const activeVideo = s.macLocal || s.skip ? null : engine;
  const videoSettings = (
    <div className="divide-y rounded-lg border px-3">
      {(['kling', 'seedance'] as const).map(provider => {
        const active = activeVideo === provider;
        const kling = provider === 'kling';
        return (
          <details key={provider} open={active} className="group">
            <summary className="flex cursor-pointer list-none items-center gap-2 py-3 text-xs font-medium [&::-webkit-details-marker]:hidden">
              {kling ? '可灵 Kling' : 'Seedance · 火山方舟'}
              <span className="ml-auto text-muted-foreground">{active ? '当前使用' : '配置'}</span>
              <ChevronDown className="size-4 group-open:rotate-180" />
            </summary>
            <div className="space-y-3 pb-3">
              {kling ? <>
                {field('kling_access', '可灵 Access Key')}
                {field('kling_secret', '可灵 Secret Key')}
                {field('kling', '可灵视频模型')}
              </> : <>
                {field('ark_key', '火山方舟 API Key')}
                {field('seedance', 'Seedance 模型或接入点 ID')}
              </>}
              {!active && <p className="text-xs leading-5 text-muted-foreground">
                {activeVideo === null ? '当前模式不调用视频 API，可提前填写。' : `要用于生成，请在「六端策划」的「视频服务」选择${kling ? '可灵 Kling' : ' Seedance'}。`}
              </p>}
            </div>
          </details>
        );
      })}
    </div>
  );
  return (
    <section className="mx-auto max-w-3xl space-y-5 rounded-2xl border bg-background p-5 sm:p-7">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">生成服务</h2>
        <span className="text-xs text-muted-foreground">{s.macLocal ? '本地模式' : missing ? '待填写' : '已填写，未验证'}</span>
      </div>
      <div className="space-y-4">
        <p className="text-xs leading-5 text-muted-foreground">云端媒体密钥可保存到本机。其他密钥和工坊口令仅在当前页面使用，刷新即清空。请仅在可信的本机或 HTTPS 网站填写。</p>
        {field('token', '工坊生成口令（选填）', '仅在管理员启用时填写')}
        {localSettings && <SavedProviderSettings token={s.token.trim()} status={savedProviders} error={providerError} onSaved={onSavedProviders} />}
        {s.macLocal && (
          <p className="text-xs leading-5 text-muted-foreground">
            使用内置模板生成文案和封面。{!s.skip && <>
              {s.speech === 'edge_tts' ? '旁白发送给微软在线配音。' : '使用 Mac 中文语音（婷婷）。'}
              {s.macEngine === 'wav2lip' ? '本机使用 Wav2Lip GAN 调优版同步口型。' : '快速预览保留原片嘴形。'}
            </>}
          </p>
        )}
        {s.macLocal && <p className="text-xs leading-5 text-muted-foreground">
          AI 直播切片工坊的「AI 复评」会调用这里的 OpenRouter 文案服务；不填写时切片仍按本地规则打分，完全离线。
        </p>}
        <CopySettings settings={s} onChange={onChange} />
        {!s.macLocal && !s.skip && <>
          {!localSettings && (s.speech !== 'edge_tts' || engine === 'minimax') && <>
          {choice('region', 'MiniMax 服务区', [['cn', '中国大陆'], ['global', '国际版']])}
          {field('minimax_key', 'MiniMax API Key', engine === 'minimax' ? (s.speech === 'edge_tts' ? '用于视频' : '配音和视频共用') : '用于配音')}
          </>}
          {s.speech === 'edge_tts' ? <p className="text-xs">微软在线配音无需密钥，在六端策划中调整音色。</p> : field('speech_model', 'MiniMax 配音模型')}
          {engine === 'minimax' && field('minimax', '海螺视频模型')}
        </>}
        {videoSettings}
        <div className="flex flex-wrap items-center justify-between gap-3">
        <Button type="button" variant="outline" size="sm" onClick={() => onChange({ ...s, ...emptyKeys })}>清空临时密钥和口令</Button>
        <a href="#create" className="text-sm underline underline-offset-4">返回六端策划</a></div>
      </div>
    </section>
  );
}
