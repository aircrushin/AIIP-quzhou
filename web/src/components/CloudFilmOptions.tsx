import { useState } from 'react';
import type { ChatDraft, CloudFilm } from '@/lib/chat';
import type { ProviderStatus } from '@/lib/api';
import type { Library } from '@/types/studio';

const field = 'mt-1 block w-full rounded-lg border border-input bg-background px-2.5 py-2 text-foreground focus-visible:outline-2 focus-visible:outline-ring';

type Props = {
  draft: ChatDraft;
  assets: Library;
  disabled: boolean;
  savedProviders: ProviderStatus | null;
  selectedCount: number;
  allCount: number;
  onSubmit: (cloud: CloudFilm, all: boolean) => void;
};

export function CloudFilmOptions({ draft, assets, disabled, savedProviders, selectedCount, allCount, onSubmit }: Props) {
  const [speechModel, setSpeechModel] = useState<CloudFilm['speech_model']>('speech-2.8-hd');
  const [videoModel, setVideoModel] = useState<CloudFilm['video_model']>('MiniMax-Hailuo-2.3');
  const [syncModel, setSyncModel] = useState<NonNullable<CloudFilm['sync_model']> | ''>('');
  const [voice, setVoice] = useState('warm_bestie');
  const [speed, setSpeed] = useState(1);
  const [scenes, setScenes] = useState<string[]>([]);
  const ids = [...new Set(draft.shots.map(s => s.scene))];
  const chars = draft.shots.reduce((n, s) => n + s.text.trim().length, 0);
  const selected = ids.filter(id => scenes.includes(id));
  if (ids.includes('quzhou_kaobing')) return <p role="alert">烤饼图库是外地示意图。请先将这条分镜换为衢州实景，再生成云端成片。</p>;
  return (
    <fieldset className="space-y-3 border-t border-border pt-3 leading-5" disabled={disabled}>
      <p className="text-muted-foreground">
        {savedProviders?.minimax ? '使用已保存的 MiniMax 密钥。' : '请先保存 MiniMax 密钥。'}{' '}
        <a href="#settings" className="underline underline-offset-4">API 设置</a>
      </p>
      <label className="block">配音模型<select className={field} value={speechModel}
        onChange={e => setSpeechModel(e.target.value as typeof speechModel)}>
        <option value="speech-2.8-hd">MiniMax Speech 2.8 HD</option>
        <option value="speech-2.8-turbo">MiniMax Speech 2.8 Turbo</option>
      </select></label>
      <div className="grid grid-cols-2 gap-2">
        <label>音色<select className={field} value={voice} onChange={e => setVoice(e.target.value)}>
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
      {selected.length > 0 && <label className="block">景点视频模型<select className={field} value={videoModel}
        onChange={e => setVideoModel(e.target.value as typeof videoModel)}>
        <option value="MiniMax-Hailuo-2.3">海螺 2.3</option>
        <option value="MiniMax-Hailuo-2.3-Fast">海螺 2.3 Fast</option>
      </select></label>}
      <label className="block border-t border-border pt-2">口型模型<select className={field} value={syncModel}
        onChange={e => setSyncModel(e.target.value as typeof syncModel)}>
        <option value="">不生成口型</option>
        <option value="lipsync-2">Sync Lipsync 2</option>
        <option value="lipsync-2-pro">Sync Lipsync 2 Pro</option>
      </select></label>
      {syncModel && <div className="text-muted-foreground">
        <p>整段小礼动作视频和旁白将上传至 Sync，并保存为账户素材。</p>
        {!savedProviders?.sync && <p>请先在 <a href="#settings" className="underline underline-offset-4">API 设置</a> 保存 Sync 密钥。</p>}
      </div>}
      <div aria-live="polite" className="text-muted-foreground">
        <p className="font-medium text-foreground">每平台：配音 {chars} 字 / {draft.shots.length} 次 · 视频 {selected.length} 条 · 口型 {syncModel ? 1 : 0} 次</p>
        <p>所选 {selectedCount} 个平台，全平台 {allCount} 个。每个平台单独生成并计费，失败也可能扣费。</p>
        台词与所选照片将发往 MiniMax。
      </div>
      <div className="grid grid-cols-2 gap-2">
        {[false, true].map(all => (
          <button key={String(all)} type="button" disabled={disabled || (!all && !selectedCount) || !savedProviders?.minimax || (!!syncModel && !savedProviders.sync)}
            className={`w-full cursor-pointer rounded-lg py-2 font-medium disabled:cursor-not-allowed disabled:opacity-45 ${all ? 'border border-input bg-background hover:bg-muted' : 'bg-primary text-primary-foreground hover:bg-primary/90'}`}
            onClick={() => onSubmit({ speech_model: speechModel, video_model: videoModel, voice, speed,
              scenes: selected, confirmed: true, ...(syncModel && { sync_model: syncModel }) }, all)}>
            {all ? '确认付费导出全平台' : `确认付费导出所选（${selectedCount}）`}
          </button>
        ))}
      </div>
    </fieldset>
  );
}
