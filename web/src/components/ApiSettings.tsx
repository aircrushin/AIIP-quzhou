import { ChevronDown } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { emptyKeys, jobSettings, type Settings } from '@/lib/ai-settings';

interface Props {
  settings: Settings;
  onChange: (settings: Settings) => void;
  engine: string;
}

export function ApiSettings({ settings: s, onChange, engine }: Props) {
  const missing = Object.values(jobSettings(s, engine)).some(value => !value);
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
                {activeVideo === null ? '当前模式不调用视频 API，可提前填写。' : `要用于生成，请在「策划出片」的「视频服务」选择${kling ? '可灵 Kling' : ' Seedance'}。`}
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
        <p className="text-xs leading-5 text-muted-foreground">只提交本次生成所需的密钥，刷新页面即清空。请仅在可信的本机或 HTTPS 网站填写。</p>
        {s.macLocal ? (
          <p className="text-xs leading-5 text-muted-foreground">
            {s.skip ? '使用内置模板生成文案和封面。' : '使用内置模板、Mac 中文语音（婷婷）和衢有礼动作素材，不做口型同步。'}不调用云端 API。
          </p>
        ) : <>
          {choice('copy_provider', '文案服务', [['openrouter', 'OpenRouter'], ['template', '内置模板']])}
          {s.copy_provider === 'openrouter' && <>
            {field('openrouter_key', 'OpenRouter API Key')}
            {field('copy_model', '文案模型', '支持 JSON 输出的模型 ID')}
          </>}
          {!s.skip && <>
            {choice('region', 'MiniMax 服务区', [['cn', '中国大陆'], ['global', '国际版']])}
            {field('minimax_key', 'MiniMax API Key', engine === 'minimax' ? '配音和视频共用' : '用于配音')}
            {field('speech_model', 'MiniMax 配音模型')}
            {engine === 'minimax' && field('minimax', '海螺视频模型')}
          </>}
        </>}
        {videoSettings}
        {field('token', '工坊生成口令（选填）', '仅在管理员启用时填写')}
        <div className="flex flex-wrap items-center justify-between gap-3">
        <Button type="button" variant="outline" size="sm" onClick={() => onChange({ ...s, ...emptyKeys })}>清空密钥和口令</Button>
        <a href="#create" className="text-sm underline underline-offset-4">返回策划出片</a></div>
      </div>
    </section>
  );
}
