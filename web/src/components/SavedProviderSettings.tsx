import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { providerSettings, type ProviderStatus, type ProviderUpdate } from '@/lib/api';

type Props = {
  token: string;
  status: ProviderStatus | null;
  error: string;
  onSaved: (status: ProviderStatus) => void;
};

type VolcField = 'volc_access_key' | 'volc_secret_key' | 'volc_sts_token' | 'volc_app_id' | 'rtc_app_id' | 'rtc_app_key' | 'volc_role_url';

const VOLC_FIELDS: { key: VolcField; label: string; placeholder: string; hint?: string }[] = [
  { key: 'volc_access_key', label: '火山 Access Key ID', placeholder: '火山引擎 API 访问密钥的 AK' },
  { key: 'volc_secret_key', label: '火山 Secret Access Key', placeholder: '火山引擎 API 访问密钥的 SK' },
  {
    key: 'volc_sts_token', label: '火山 STS Token（临时密钥必填）', placeholder: '临时 AK/SK 对应的 Security Token',
    hint: '使用临时 Access Key 时必须同时填写 STS Token；永久 AK/SK 可以留空。',
  },
  { key: 'volc_app_id', label: '火山账号 ID（appid）', placeholder: '火山引擎官网右上角的账号 ID' },
  { key: 'rtc_app_id', label: 'ByteRTC AppId', placeholder: 'RTC 控制台创建应用获得的 AppId' },
  { key: 'rtc_app_key', label: 'ByteRTC AppKey', placeholder: 'RTC 应用的 AppKey（用于生成进房 Token）' },
  {
    key: 'volc_role_url', label: '形象图公网 URL', placeholder: 'https://…/quyouli_real_3x4.jpg',
    hint: '把 assets/avatar/quyouli_real_3x4.jpg 上传到可公开访问的图床或服务器，再把直链填这里；图片须为半身正面、简单背景。',
  },
];

export function SavedProviderSettings({ token, status, error, onSaved }: Props) {
  const [regionEdit, setRegionEdit] = useState<ProviderStatus['region']>();
  const [minimax, setMinimax] = useState('');
  const [sync, setSync] = useState('');
  const [openrouter, setOpenrouter] = useState('');
  const [openrouterModel, setOpenrouterModel] = useState<string | null>(null);
  const [volc, setVolc] = useState<Record<VolcField, string>>({
    volc_access_key: '', volc_secret_key: '', volc_sts_token: '', volc_app_id: '',
    rtc_app_id: '', rtc_app_key: '', volc_role_url: '',
  });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [saveError, setSaveError] = useState('');
  const region = regionEdit ?? status?.region ?? 'cn';
  const regionChanged = !!status && region !== status.region;
  const requiresNewKey = regionChanged && status.minimax && !minimax.trim();
  const volcDirty = VOLC_FIELDS.some(({ key }) => volc[key].trim());
  const volcAnySaved = VOLC_FIELDS.some(({ key }) => status?.[key]);
  const model = openrouterModel ?? status?.openrouter_model ?? '';
  const openrouterDirty = openrouter.trim() !== '' || (!!status && model !== status.openrouter_model);

  async function save(update: ProviderUpdate) {
    setBusy(true);
    setMessage('');
    setSaveError('');
    try {
      onSaved(await providerSettings(token, update));
      if ('minimax_key' in update) setMinimax('');
      if ('sync_key' in update) setSync('');
      if ('openrouter_key' in update) setOpenrouter('');
      setOpenrouterModel(null);
      const clearedVolc = VOLC_FIELDS.filter(({ key }) => key in update);
      if (clearedVolc.length > 0) {
        setVolc((prev) => {
          const next = { ...prev };
          for (const { key } of clearedVolc) next[key] = '';
          return next;
        });
      }
      if ('region' in update) setRegionEdit(undefined);
      setMessage('已更新本机 API 设置。');
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : '未能保存 API 设置。');
    } finally {
      setBusy(false);
    }
  }

  return <form className="space-y-3 border-y py-4" onSubmit={e => {
    e.preventDefault();
    if (!status || busy || requiresNewKey || (!minimax.trim() && !sync.trim() && !volcDirty && !regionChanged && !openrouterDirty)) return;
    const volcUpdate: ProviderUpdate = {};
    for (const { key } of VOLC_FIELDS) {
      const value = volc[key].trim();
      if (value) volcUpdate[key] = value;
    }
    void save({ ...(regionChanged && { region }),
      ...(minimax.trim() && { minimax_key: minimax.trim() }), ...(sync.trim() && { sync_key: sync.trim() }),
      ...(openrouter.trim() && { openrouter_key: openrouter.trim() }),
      ...(openrouterDirty && { openrouter_model: model.trim() }),
      ...volcUpdate });
  }}>
    <h3 className="text-sm font-semibold">云端媒体 API</h3>
    <p className="text-xs leading-5 text-muted-foreground">密钥保存在此电脑的当前用户下，刷新或重启后仍可用。MiniMax 配音和海螺视频共用一个 Key，Sync 口型按需配置；火山实时数字人（FlowAct-R1）需要 AK/SK、账号 ID、ByteRTC AppId/AppKey 与形象图公网 URL，临时 AK/SK 还需要 STS Token。</p>
    {error && !status && <p role="alert" className="text-xs text-foreground">{error}</p>}
    <fieldset disabled={!status || busy} className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <Label className="text-xs" htmlFor="saved-minimax-region">MiniMax 服务区</Label>
        <select id="saved-minimax-region" value={region} className="rounded-lg border bg-background px-2 py-1.5 text-xs"
          onChange={e => { setRegionEdit(e.target.value as typeof region); setMinimax(''); }}>
          <option value="cn">中国大陆</option><option value="global">国际版</option>
        </select>
      </div>
      <div className="space-y-1.5">
        <div className="flex items-center justify-between gap-2">
          <Label className="text-xs" htmlFor="saved-minimax-key">MiniMax API Key</Label>
          <span className="text-xs text-muted-foreground">{status?.minimax ? '已保存' : '未配置'}</span>
        </div>
        <Input id="saved-minimax-key" type="password" size="sm" autoComplete="new-password" maxLength={2048}
          value={minimax} onChange={e => setMinimax(e.target.value)} placeholder={status?.minimax ? '留空保留；填写可替换' : '粘贴 MiniMax 密钥'} />
        {requiresNewKey && <p className="text-xs text-muted-foreground">切换服务区时请填写对应的新密钥，或先清除旧密钥。</p>}
        {status?.minimax && <Button type="button" size="sm" variant="ghost"
          onClick={() => void save({ minimax_key: null })}>清除 MiniMax 密钥</Button>}
      </div>
      <div className="space-y-1.5">
        <div className="flex items-center justify-between gap-2">
          <Label className="text-xs" htmlFor="saved-sync-key">Sync API Key（选填）</Label>
          <span className="text-xs text-muted-foreground">{status?.sync ? '已保存' : '未配置'}</span>
        </div>
        <Input id="saved-sync-key" type="password" size="sm" autoComplete="new-password" maxLength={2048}
          value={sync} onChange={e => setSync(e.target.value)} placeholder={status?.sync ? '留空保留；填写可替换' : '粘贴 Sync 密钥'} />
        {status?.sync && <Button type="button" size="sm" variant="ghost"
          onClick={() => void save({ sync_key: null })}>清除 Sync 密钥</Button>}
      </div>
      <div className="space-y-1.5 border-t pt-3">
        <div className="flex items-center justify-between gap-2">
          <Label className="text-xs" htmlFor="saved-openrouter-key">OpenRouter API Key</Label>
          <span className="text-xs text-muted-foreground">{status?.openrouter ? '已保存' : '未配置'}</span>
        </div>
        <p className="text-[11px] leading-4 text-muted-foreground">用于 AI 直播切片的「AI 复评」，也可作为文案服务的云端密钥。保存后刷新页面仍可用。</p>
        <Input id="saved-openrouter-key" type="password" size="sm" autoComplete="new-password" maxLength={2048}
          value={openrouter} onChange={e => setOpenrouter(e.target.value)}
          placeholder={status?.openrouter ? '留空保留；填写可替换' : '粘贴 OpenRouter 密钥（sk-or-v1-…）'} />
        <div className="flex items-center justify-between gap-2 pt-1">
          <Label className="text-xs" htmlFor="saved-openrouter-model">模型 ID（选填）</Label>
          <span className="text-xs text-muted-foreground">留空用 z-ai/glm-5.3-flash</span>
        </div>
        <Input id="saved-openrouter-model" size="sm" autoComplete="off" spellCheck={false} maxLength={128}
          value={model} onChange={e => setOpenrouterModel(e.target.value)} placeholder="z-ai/glm-5.3-flash" />
        {status?.openrouter && <Button type="button" size="sm" variant="ghost"
          onClick={() => void save({ openrouter_key: null })}>清除 OpenRouter 密钥</Button>}
      </div>
      {VOLC_FIELDS.map(({ key, label, placeholder, hint }) => (
        <div className="space-y-1.5" key={key}>
          <div className="flex items-center justify-between gap-2">
            <Label className="text-xs" htmlFor={`saved-${key}`}>{label}</Label>
            <span className="text-xs text-muted-foreground">{status?.[key] ? '已保存' : '未配置'}</span>
          </div>
          <Input id={`saved-${key}`} type={key === 'volc_role_url' ? 'url' : 'password'} size="sm" autoComplete="new-password" maxLength={2048}
            value={volc[key]} onChange={e => setVolc(prev => ({ ...prev, [key]: e.target.value }))}
            placeholder={status?.[key] ? '留空保留；填写可替换' : placeholder} />
          {hint && <p className="text-[11px] leading-4 text-muted-foreground">{hint}</p>}
        </div>
      ))}
      {volcAnySaved && <Button type="button" size="sm" variant="ghost"
        onClick={() => void save({
          volc_access_key: null, volc_secret_key: null, volc_sts_token: null, volc_app_id: null,
          rtc_app_id: null, rtc_app_key: null, volc_role_url: null,
        })}>清除火山数字人配置</Button>}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" size="sm" disabled={requiresNewKey || (!minimax.trim() && !sync.trim() && !volcDirty && !regionChanged && !openrouterDirty)}>
          {busy ? '保存中…' : '保存到本机'}
        </Button>
        {!status && !error && <p role="status" className="text-xs text-muted-foreground">正在读取设置…</p>}
        {message && <p role="status" className="text-xs text-muted-foreground">{message}</p>}
        {saveError && <p role="alert" className="text-xs text-foreground">{saveError}</p>}
      </div>
    </fieldset>
  </form>;
}
