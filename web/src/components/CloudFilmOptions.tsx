import { useState } from 'react';
import type { ChatDraft, CloudFilm } from '@/lib/chat';
import type { Library } from '@/types/studio';

const field = 'mt-1 block w-full rounded-lg border border-input bg-background px-2.5 py-2 text-foreground focus-visible:outline-2 focus-visible:outline-ring';

type Props = {
  draft: ChatDraft;
  assets: Library;
  disabled: boolean;
  onSubmit: (cloud: CloudFilm) => void;
};

export function CloudFilmOptions({ draft, assets, disabled, onSubmit }: Props) {
  const [key, setKey] = useState('');
  const [region, setRegion] = useState<'cn' | 'global'>('cn');
  const [voice, setVoice] = useState('warm_bestie');
  const [speed, setSpeed] = useState(1);
  const [scenes, setScenes] = useState<string[]>([]);
  const [sync, setSync] = useState(false);
  const [syncKey, setSyncKey] = useState('');
  const ids = [...new Set(draft.shots.map(s => s.scene))];
  const chars = draft.shots.reduce((n, s) => n + s.text.trim().length, 0);
  const selected = ids.filter(id => scenes.includes(id));
  if (ids.includes('quzhou_kaobing')) return <p role="alert">烤饼图库是外地示意图。请先将这条分镜换为衢州实景，再生成云端成片。</p>;
  return (
    <fieldset className="space-y-3 border-t border-border pt-3 leading-5" disabled={disabled}>
      <div className="flex items-center justify-between gap-2">
        <label htmlFor="film-key" className="font-medium">MiniMax API Key</label>
        <select aria-label="MiniMax 服务区" className="rounded-md border border-input bg-background p-1" value={region}
          onChange={e => { setKey(''); setRegion(e.target.value as typeof region); }}>
          <option value="cn">中国大陆</option><option value="global">国际版</option>
        </select>
      </div>
      <input id="film-key" type="password" autoComplete="off" className={field} placeholder="关闭导出面板即清空" value={key} onChange={e => setKey(e.target.value)} />
      <div className="grid grid-cols-2 gap-2">
        <label>高清配音<select className={field} value={voice} onChange={e => setVoice(e.target.value)}>
          <option value="warm_bestie">温暖闺蜜</option><option value="gentle_senior">温柔学姐</option>
          <option value="soft_girl">柔和少女</option><option value="wise_women">知性女声</option>
        </select></label>
        <label>语速<select className={field} value={speed} onChange={e => setSpeed(Number(e.target.value))}>
          {[.85, .95, 1, 1.05, 1.15].map(n => <option key={n} value={n}>{n} ×</option>)}
        </select></label>
      </div>
      <fieldset className="space-y-1.5">
        <legend className="font-medium">海螺动态景点 · 选填 {selected.length}/3</legend>
        <p className="text-muted-foreground">每处上传一张照片，生成 6 秒视频。同一景点只计一条，不选则使用原图运镜。</p>
        {ids.map(id => <label key={id} className="flex items-center gap-2">
          <input type="checkbox" checked={selected.includes(id)} disabled={selected.length >= 3 && !selected.includes(id)}
            onChange={e => setScenes(e.target.checked ? [...selected, id] : selected.filter(s => s !== id))} />
          {assets.scenes.find(s => s.id === id)?.label ?? id}
        </label>)}
      </fieldset>
      <label className="flex items-center gap-2 border-t border-border pt-2 font-medium">
        <input type="checkbox" checked={sync} onChange={e => { setSync(e.target.checked); setSyncKey(''); }} />Sync 云端口型 · 另计费
      </label>
      {sync && <div>
        <p className="text-muted-foreground">整段小礼动作视频和旁白将上传至 Sync，并保存为账户素材。</p>
        <input type="password" autoComplete="off" aria-label="Sync API Key" placeholder="Sync API Key" className={field} value={syncKey} onChange={e => setSyncKey(e.target.value)} />
      </div>}
      <div aria-live="polite" className="text-muted-foreground">
        <p className="font-medium text-foreground">配音 {chars} 字 / {draft.shots.length} 次 · 视频 {selected.length} 条 · 口型 {sync ? 1 : 0} 次</p>
        台词与所选照片将发往 MiniMax。按服务商实际用量计费，失败也可能扣费。
      </div>
      <button type="button" disabled={disabled || !key.trim() || (sync && !syncKey.trim())}
        className="w-full cursor-pointer rounded-lg bg-primary py-2 font-medium text-primary-foreground hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-45"
        onClick={() => onSubmit({ minimax_key: key.trim(), region, voice, speed, scenes: selected, confirmed: true,
          ...(sync ? { sync_key: syncKey.trim() } : {}) })}>确认付费生成</button>
    </fieldset>
  );
}
