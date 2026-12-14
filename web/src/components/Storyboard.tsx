import { useEffect, useState } from 'react';
import { Film, LockKeyhole, LockKeyholeOpen, Sparkles } from 'lucide-react';
import { FinalsStoryboard } from '@/components/FinalsStoryboard';
import { QuyouliProfile } from '@/components/QuyouliProfile';
import type { AssetView } from '@/components/StudioHeader';
import { Button } from '@/components/ui/button';
import { Frame, FramePanel } from '@/components/ui/frame';
import { Textarea } from '@/components/ui/textarea';
import type { ChatState } from '@/lib/chat';
import type { FinalsShowcase, RichPersonaDetail } from '@/lib/finals';
import type { Board, BoardCommand, CampaignDetail, Library, PersonaInfo, ShotEdit } from '@/types/studio';

const voices: Record<string, string> = { warm_bestie: '温暖闺蜜', gentle_senior: '温润知性', soft_girl: '软萌清甜' };
const selectStyle = 'block mt-1.5 h-10 w-full min-w-0 rounded-lg border bg-background px-2 text-sm disabled:opacity-70';

export function AssetLibrary({
  view,
  assets,
  persona,
  voice,
  onVoice,
  finals = null,
  richPersona = null,
  onImportClip,
}: {
  view: AssetView;
  assets: Library;
  persona: PersonaInfo;
  voice: string;
  onVoice: (id: string) => void;
  finals?: FinalsShowcase | null;
  richPersona?: RichPersonaDetail | null;
  onImportClip?: (seed: ChatState) => void;
}) {
  const [libraryTab, setLibraryTab] = useState<'profile' | 'finals'>('profile');
  const [sceneCategory, setSceneCategory] = useState('全部');
  const categories = ['全部', ...Array.from(new Set(assets.scenes.map(s => s.category).filter((c): c is string => !!c)))];
  const regions = Array.from(new Set(assets.scenes.map(s => s.region).filter((r): r is string => !!r)));
  const visibleScenes = sceneCategory === '全部' ? assets.scenes : assets.scenes.filter(s => s.category === sceneCategory);
  return <Frame><FramePanel className="space-y-7 p-5 text-sm leading-relaxed sm:p-6">
    {view === 'library' && <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b pb-3">
        <div className="inline-flex flex-wrap items-center gap-2" role="tablist" aria-label="小礼档案视图">
          <Button
            type="button"
            role="tab"
            size="sm"
            aria-selected={libraryTab === 'profile'}
            variant={libraryTab === 'profile' ? 'default' : 'outline'}
            onClick={() => setLibraryTab('profile')}
          >
            <Sparkles className="size-4" />
            IP 形象档案
          </Button>
          <Button
            type="button"
            role="tab"
            size="sm"
            aria-selected={libraryTab === 'finals'}
            variant={libraryTab === 'finals' ? 'default' : 'outline'}
            onClick={() => setLibraryTab('finals')}
          >
            <Film className="size-4" />
            决赛主片《这一手，你先》
          </Button>
        </div>
        <span className="text-xs text-muted-foreground">
          {libraryTab === 'profile' ? '宋韵青瓷美学 · 人设声线与 IP 矩阵' : '60 秒 · 17 镜 · 三幕故事板与一键精剪导入'}
        </span>
      </div>
      {libraryTab === 'profile' ? (
        <QuyouliProfile
          persona={persona}
          assets={assets}
          richPersona={richPersona}
          voice={voice}
          onVoice={onVoice}
          onImportClip={onImportClip}
          onOpenFinals={() => setLibraryTab('finals')}
        />
      ) : (
        <FinalsStoryboard finals={finals} assets={assets} onImportClip={onImportClip} />
      )}
    </div>}
    {view === 'voices' && <section><h3 className="text-base font-semibold">声音试听</h3>
      <p className="my-2 text-muted-foreground">{assets.voice_style}。选择音色只影响新批次。</p>
      {assets.voices.map(v => <div key={v.id} className="flex flex-wrap items-center gap-3 border-b py-3">
        <label className="flex cursor-pointer items-center gap-2"><input type="radio" name="voice" checked={voice === v.id} onChange={() => onVoice(v.id)} />{voices[v.id]}</label>
        <audio controls preload="none" aria-label={`${voices[v.id]}试听`} className="h-9 w-full min-w-0 sm:ml-auto sm:w-72" src={v.url} />
      </div>)}
    </section>}
    {view === 'actions' && <section><h3 className="mb-3 text-base font-semibold">标志动作</h3>
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">{assets.actions.map(a => <figure key={a.id}>
        <video className="aspect-[3/4] w-full rounded-lg object-cover" src={a.url} controls playsInline muted preload="metadata" aria-label={a.label} />
        <figcaption className="mt-1.5">{a.label}</figcaption>
      </figure>)}</div>
    </section>}
    {view === 'scenes' && <section>
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-base font-semibold">衢州实景与美食（{assets.scenes.length} 组）</h3>
        {regions.length > 0 && <p className="text-xs text-muted-foreground">覆盖 {regions.join(' · ')}</p>}
      </div>
      {categories.length > 1 && <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="实景分类筛选">
        {categories.map(cat => {
          const count = cat === '全部' ? assets.scenes.length : assets.scenes.filter(s => s.category === cat).length;
          const active = sceneCategory === cat;
          return <Button key={cat} size="xs" variant={active ? 'default' : 'outline'} aria-pressed={active} onClick={() => setSceneCategory(cat)}>
            {cat} <span className="tabular-nums opacity-75">{count}</span>
          </Button>;
        })}
      </div>}
      <div className="grid grid-cols-2 gap-x-4 gap-y-5 xl:grid-cols-3">{visibleScenes.map(s => <figure key={s.id}>
        <div className="relative overflow-hidden rounded-lg bg-muted">
          <img className="aspect-video w-full object-cover" loading="lazy" src={s.url} alt={s.label} />
          {s.region && <span className="absolute top-2 left-2 rounded-md bg-background/85 px-2 py-0.5 text-[11px] font-medium backdrop-blur-xs">{s.region}</span>}
        </div>
        <figcaption className="mt-2"><div className="font-medium">{s.label}</div><p className="text-xs leading-5 text-muted-foreground">{s.description}</p></figcaption>
      </figure>)}</div>
    </section>}
  </FramePanel></Frame>;
}

interface Props {
  assets: Library;
  campaign: CampaignDetail;
  platform: string;
  onPlatform: (key: string) => void;
  busy: boolean;
  run: (request: BoardCommand) => void;
}

export function Storyboard(props: Props) {
  const { platform, onPlatform, campaign, busy } = props;
  const board = campaign.platforms[platform]?.board;
  return <Frame><FramePanel className="min-w-0 space-y-5 p-4 text-sm sm:p-6">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 className="text-lg font-semibold">{campaign.topic_title}</h2>
      <select aria-label="分镜平台" className="h-9 rounded-lg border bg-background px-2" disabled={busy} value={platform} onChange={e => onPlatform(e.target.value)}>
        {Object.entries(campaign.platforms).map(([id, asset]) => <option key={id} value={id}>{asset.script.platform_label}</option>)}
      </select>
    </div>
    {board ? <ShotStrip key={`${campaign.campaign_id}:${platform}`} {...props} board={board} /> :
      <p>此平台暂无可用分镜。请选择有口播稿的视频平台，并确认本地动作和场景素材已就绪。</p>}
  </FramePanel></Frame>;
}

function ShotStrip(props: Props & { board: Board }) {
  const { board, assets, campaign, platform, busy, run } = props;
  const [index, setIndex] = useState(0);
  const [editing, setEditing] = useState(false);
  const { shots, revision } = board;
  const ready = shots.filter(s => s.clip).length;
  const silent = shots.filter(s => s.mode === 'preview').length;
  const base = `/files/output/${encodeURIComponent(campaign.campaign_id)}/media/${platform}/storyboard/`;
  return <>
    <div className="flex gap-3 overflow-x-auto px-1 py-2" aria-label="镜头列表">
      {shots.map((shot, i) => {
        const scene = assets.scenes.find(s => s.id === shot.scene);
        return <button type="button" key={i} disabled={busy} aria-pressed={i === index} onClick={() => {
          if (index === i || (editing && !window.confirm('放弃本镜未保存的修改？'))) return;
          setEditing(false);
          setIndex(i);
        }}
          className="w-32 shrink-0 cursor-pointer rounded-lg p-1.5 text-left hover:bg-accent aria-pressed:ring-2 aria-pressed:ring-primary">
          <img className="aspect-video w-full rounded-md object-cover" loading="lazy" alt={scene?.label} src={scene?.url} />
          <span className="mt-2 flex items-center gap-1 text-xs tabular-nums">{String(i+1).padStart(2,'0')} · {shot.clip ? shot.mode === 'speech' ? '已配音' : '静音' : '待生成'}{shot.locked && <LockKeyhole aria-label="已锁定" className="ml-auto size-3" />}</span>
          <span className="mt-1 block truncate text-xs text-muted-foreground">{shot.text}</span>
        </button>;
      })}
    </div>
    <ShotEditor key={`${revision}:${index}`} {...props} index={index} base={base} onDirty={setEditing} />
    <div className="space-y-3 border-t pt-5">
      <p>分镜版 · 已生成 {ready}/{shots.length} 镜，含 {silent} 镜静音</p>
      <p className="text-xs leading-5 text-muted-foreground">合片只拼接已生成的镜头，不覆盖原片。未生成的锁定镜头须先解锁。</p>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="outline" disabled={busy || editing || !shots.some(s => !s.clip && !s.locked)} onClick={() => run({ operation: 'fill', index, revision })}>补齐缺镜 · 静音</Button>
        <Button disabled={busy || editing || ready !== shots.length} onClick={() => run({ operation: 'join', index, revision })}>合成分镜版</Button>
        {board.movie && <a className="underline underline-offset-4" href={base + board.movie} download={`${campaign.topic_title}-分镜版.mp4`}>下载 MP4</a>}
      </div>
      {board.movie && <video controls className="max-h-96 w-full rounded-lg bg-muted" src={base + board.movie} aria-label="分镜版成片" />}
    </div>
  </>;
}

function ShotEditor({ assets, board, index, busy, run, base, onDirty }: Props & { board: Board; index: number; base: string; onDirty: (value: boolean) => void }) {
  const shot = board.shots[index];
  const [edit, setEdit] = useState<ShotEdit>({ text: shot.text, action: shot.action, scene: shot.scene });
  const dirty = edit.text !== shot.text || edit.scene !== shot.scene || edit.action !== shot.action;
  useEffect(() => onDirty(dirty), [dirty, onDirty]);
  const disabled = busy || shot.locked;
  const submit = (operation: BoardCommand['operation']) => run({ operation, revision: board.revision, index, edit });
  const scene = assets.scenes.find(s => s.id === edit.scene);
  const action = assets.actions.find(a => a.id === edit.action);
  return <div className="grid min-w-0 gap-5 lg:grid-cols-[minmax(220px,44%)_minmax(0,1fr)]">
    {shot.clip && !dirty ? <video controls playsInline className="h-80 w-full rounded-xl bg-muted" src={base + shot.clip} aria-label="本镜成片" /> :
      <div className="relative h-80 overflow-hidden rounded-xl bg-muted">
        <img className="h-full w-full object-cover" src={scene?.url} alt={scene?.label} />
        <video controls muted playsInline className="absolute right-3 bottom-3 w-32 rounded-md border-2 border-background" src={action?.url} aria-label="动作素材预览" />
        <span className="absolute top-3 left-3 rounded bg-background px-2 py-1 text-xs">素材预览</span>
      </div>}
    <div className="min-w-0 space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold">第 {index + 1} 镜 · {voices[board.voice]}</h3>
        <Button variant="outline" disabled={busy || dirty} onClick={() => submit(shot.locked ? 'unlock' : 'lock')}>
          {shot.locked ? <><LockKeyholeOpen />解锁</> : <><LockKeyhole />锁定</>}
        </Button>
      </div>
      <label className="block">小礼台词 <span className="float-right text-xs text-muted-foreground">{edit.text.length}/60</span>
        <Textarea className="mt-1.5" rows={3} disabled={disabled} value={edit.text} maxLength={60} onChange={e => setEdit({ ...edit, text: e.target.value })} />
      </label>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {(['action','scene'] as const).map(field => <label key={field} className="min-w-0">{field === 'scene' ? '场景' : '动作'}
          <select className={selectStyle} disabled={disabled} value={edit[field]} onChange={e => setEdit({ ...edit, [field]: e.target.value })}>
            {(field === 'scene' ? assets.scenes : assets.actions).map(a => <option value={a.id} key={a.id}>{a.label}</option>)}
          </select></label>)}
      </div>
      <div className="flex flex-wrap gap-2">
        <Button disabled={disabled || !edit.text.trim()} onClick={() => submit('preview')}>{shot.clip ? '重生成本镜' : '生成本镜'} · 静音</Button>
        <Button variant="outline" disabled={disabled || !edit.text.trim()} onClick={() => submit('speech')}>本镜配音 · 付费</Button>
        {dirty && <><Button variant="outline" disabled={disabled || !edit.text.trim()} onClick={() => submit('save')}>保存草稿</Button>
          <Button variant="ghost" disabled={busy} onClick={() => setEdit({ text: shot.text, scene: shot.scene, action: shot.action })}>撤销</Button></>}
      </div>
      <p className="text-xs leading-5 text-muted-foreground">{dirty && '修改尚未保存，保存草稿后需重新生成本镜。'}本地实景与动作混剪，不对口型。配音会将本镜台词发送至 MiniMax，按量计费。</p>
    </div>
  </div>;
}
