import type { Settings } from '@/lib/ai-settings';
import { useMemo, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Film,
  FolderClock,
  Layers,
  Search,
  Sparkles,
} from 'lucide-react';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import {
  Select,
  SelectItem,
  SelectPopup,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Tabs, TabsList, TabsTab, TabsPanel } from '@/components/ui/tabs';
import { Spinner } from '@/components/ui/spinner';
import { Textarea } from '@/components/ui/textarea';
import type { CampaignSummary, StudioJob, TopicItem } from '@/types/studio';

const VIDEO_PLATFORMS = [
  { value: 'douyin', label: '抖音', ratio: '9:16' },
  { value: 'xiaohongshu', label: '小红书', ratio: '3:4' },
  { value: 'shipinhao', label: '视频号', ratio: '9:16' },
  { value: 'bilibili', label: 'B站', ratio: '16:9' },
];

const AVATAR_ENGINES = [
  { value: 'minimax', label: 'MiniMax 海螺' },
  { value: 'kling', label: '可灵 Kling' },
  { value: 'seedance', label: 'Seedance' },
  { value: 'musetalk', label: 'MuseTalk 1.5（本地 GPU）' },
  { value: 'local_preview', label: '快速多动作预览' },
];

const VOICE_PRESETS = [
  { value: 'warm_bestie', label: '温暖闺蜜' },
  { value: 'gentle_senior', label: '温润知性' },
  { value: 'soft_girl', label: '软萌清甜' },
];

const topicArt: Record<string, string> = {
  ancient_city_night: 'shuitingmen_night', xianla_food_tour: 'xianla_braised',
  lanke_go_mountain: 'jianglang_mountain', longyou_kaihua_art: 'longyou_caves',
};

interface CreateProps {
  macos: boolean;
  settings: Settings;
  onSettings: (value: Settings) => void;
  topics: TopicItem[];
  selectedTopic: string;
  onSelectTopic: (topicId: string) => void;
  isCustom: boolean;
  onCustomChange: (custom: boolean) => void;
  customBrief: string;
  onChangeBrief: (value: string) => void;
  videoPlatforms: string[];
  onTogglePlatform: (platform: string) => void;
  avatarProvider: string;
  onChangeAvatarProvider: (value: string) => void;
  voiceId: string;
  onChangeVoiceId: (value: string) => void;
  onGenerate: () => void;
  isJobRunning: boolean;
}

export function CreateWorkspace({
  macos,
  settings,
  onSettings,
  topics,
  selectedTopic,
  onSelectTopic,
  isCustom,
  onCustomChange,
  customBrief,
  onChangeBrief,
  videoPlatforms,
  onTogglePlatform,
  avatarProvider,
  onChangeAvatarProvider,
  voiceId,
  onChangeVoiceId,
  onGenerate,
  isJobRunning,
}: CreateProps) {
  const engines = macos ? AVATAR_ENGINES.filter(engine => engine.value !== 'musetalk') : AVATAR_ENGINES;
  const hasBrief = customBrief.trim().length > 0;

  return (
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_355px]">
      <section className="min-w-0 space-y-6 rounded-2xl border bg-background p-5 sm:p-6">
        <h2 className="text-xl font-semibold">今天，小礼带大家去哪儿？</h2>
        <Tabs value={isCustom ? 'custom' : 'preset'} onValueChange={value => onCustomChange(value === 'custom')}>
          <TabsList aria-label="选题方式">
            <TabsTab value="preset">文旅选题</TabsTab>
            <TabsTab value="custom">自定义选题</TabsTab>
          </TabsList>
          <TabsPanel value="preset" className="mt-3 grid grid-cols-2 gap-3">
            {topics.map((topic) => {
              const isSelected = topic.id === selectedTopic;
              const shortTitle = topic.title.split('：')[0] || topic.title;
              return (
                <button
                  key={topic.id}
                  type="button"
                  onClick={() => onSelectTopic(topic.id)}
                  aria-pressed={isSelected}
                className={`group flex min-w-0 cursor-pointer flex-col items-start overflow-hidden rounded-xl border text-left transition-colors ${
                    isSelected
                      ? 'border-primary bg-accent ring-1 ring-primary'
                      : 'border-border bg-background hover:border-foreground/30 hover:bg-accent/35'
                  }`}
                >
                  {topicArt[topic.id] && <img src={`/files/assets/broll/${topicArt[topic.id]}.jpg`} alt="" className="h-28 w-full object-cover sm:h-32" />}
                  <span className="mx-3 mt-3 line-clamp-2 text-sm font-medium">
                    {shortTitle}
                  </span>
                  <span className="mx-3 mt-1 mb-3 line-clamp-1 text-xs text-muted-foreground">
                    {topic.category}
                  </span>
                </button>
              );
            })}
          </TabsPanel>
          <TabsPanel value="custom" className="mt-3 space-y-2">
            <Label htmlFor="custom-brief">想让小礼介绍什么？</Label>
            <Textarea
              id="custom-brief"
              required
              rows={6}
              value={customBrief}
              onChange={event => onChangeBrief(event.target.value)}
              placeholder="例如：周末带孩子去烂柯山，听小礼讲围棋的故事。"
            />
          </TabsPanel>
        </Tabs>
      </section>
      <section className="flex min-w-0 flex-col gap-5 rounded-2xl border bg-background p-5 sm:p-6">
        <h2 className="text-base font-semibold">生成内容</h2>
        <label className="flex items-center gap-2 text-xs font-medium">
          <Checkbox checked={settings.skip} onCheckedChange={skip => onSettings({ ...settings, skip })} />
          仅生成文案和封面
        </label>
        {!settings.skip && <>
        <div className="space-y-2.5">
          <Label className="text-xs font-medium text-foreground">合成视频目标平台</Label>
          <div className="grid grid-cols-2 gap-2">
            {VIDEO_PLATFORMS.map((platform) => {
              const checked = videoPlatforms.includes(platform.value);
              return (
                <label
                  key={platform.value}
                  className={`flex cursor-pointer items-center justify-between rounded-lg border px-3 py-2 text-xs transition-colors ${
                    checked
                      ? 'border-foreground/50 bg-accent/60 text-foreground'
                      : 'border-border bg-background text-muted-foreground hover:bg-accent/30'
                  }`}
                >
                  <span className="flex items-center gap-2">
                    <Checkbox
                      checked={checked}
                      onCheckedChange={() => onTogglePlatform(platform.value)}
                    />
                    <span className="font-medium text-foreground">{platform.label}</span>
                  </span>
                  <span className="font-mono text-[11px] text-muted-foreground">
                    {platform.ratio}
                  </span>
                </label>
              );
            })}
          </div>
        </div>

        <details className="text-sm">
          <summary className="cursor-pointer font-medium">高级设置 · 视频与配音</summary>
          <div className="mt-4 space-y-4">
            {macos && (
              <label className="flex cursor-pointer items-center gap-2 text-sm font-medium">
                <Checkbox checked={settings.macLocal} onCheckedChange={macLocal => onSettings({ ...settings, macLocal })} />
                Mac 本地生成（无需密钥）
              </label>
            )}
            {macos && settings.macLocal && (
              <div className="space-y-1.5">
                <Label htmlFor="mac-engine" className="text-xs font-medium">本机视频引擎</Label>
                <select id="mac-engine" className="h-9 w-full rounded-md border bg-background px-2 text-sm"
                  value={settings.macEngine} onChange={e => onSettings({ ...settings, macEngine: e.target.value })}>
                  <option value="wav2lip">Wav2Lip GAN 调优版</option>
                  <option value="local_preview">快速预览（不同步口型）</option>
                </select>
              </div>
            )}
            <label className="flex items-center gap-2 text-sm">
              <Checkbox checked={settings.speech === 'edge_tts'} onCheckedChange={enabled =>
                onSettings({ ...settings, speech: enabled ? 'edge_tts' : 'default' })} />
              微软 Edge TTS（免密钥）
            </label>
            {settings.speech === 'edge_tts' && <div className="space-y-3 text-xs">
              <label className="grid gap-1.5">微软音色
                <select className="h-8 rounded-md border bg-background px-2" value={settings.edgeVoice}
                  onChange={e => onSettings({ ...settings, edgeVoice: e.target.value })}>
                  <option value="zh-CN-XiaoxiaoNeural">晓晓 · 女声</option>
                  <option value="zh-CN-XiaoyiNeural">晓伊 · 女声</option>
                  <option value="zh-CN-YunxiNeural">云希 · 男声</option>
                  <option value="zh-CN-YunyangNeural">云扬 · 男声</option>
                </select>
              </label>
              {([['edgeRate', '语速', 50, '%'], ['edgePitch', '音调', 20, 'Hz']] as const).map(([key, title, max, unit]) => (
                <label key={key} className="grid gap-1">{title} {Number(settings[key]) > 0 ? '+' : ''}{settings[key]}{unit}
                  <input type="range" className="w-full accent-primary" min={-max} max={max} value={settings[key]}
                    onChange={e => onSettings({ ...settings, [key]: e.target.value })} />
                </label>
              ))}
            </div>}
            {!settings.macLocal && <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
              <div className="space-y-1.5">
                <Label className="text-xs font-medium text-foreground">视频服务</Label>
                <Select
                  items={engines}
                  value={avatarProvider}
                  onValueChange={(value) => {
                    if (value) onChangeAvatarProvider(value);
                  }}
                >
                  <SelectTrigger size="sm">
                    <SelectValue placeholder="选择引擎" />
                  </SelectTrigger>
                  <SelectPopup>
                    {engines.map((engine) => (
                      <SelectItem key={engine.value} value={engine.value}>
                        {engine.label}
                      </SelectItem>
                    ))}
                  </SelectPopup>
                </Select>
              </div>

              {settings.speech !== 'edge_tts' && <div className="space-y-1.5">
                <Label className="text-xs font-medium text-foreground">配音音色</Label>
                <Select
                  items={VOICE_PRESETS}
                  value={voiceId}
                  onValueChange={(value) => {
                    if (value) onChangeVoiceId(value);
                  }}
                >
                  <SelectTrigger size="sm">
                    <SelectValue placeholder="选择音色" />
                  </SelectTrigger>
                  <SelectPopup>
                    {VOICE_PRESETS.map((voice) => (
                      <SelectItem key={voice.value} value={voice.value}>
                        {voice.label}
                      </SelectItem>
                    ))}
                  </SelectPopup>
                </Select>
              </div>}
            </div>}

            <a href="#settings" className="inline-block text-xs text-muted-foreground underline underline-offset-4">配置生成服务</a>
          </div>
        </details>
        {macos && settings.macLocal && settings.macEngine === 'wav2lip' && (
          <p className="text-xs leading-5 text-muted-foreground">本机同步口型，仅供内部评估。公开使用前请确认授权。</p>
        )}
        {settings.speech === 'edge_tts' && <p className="text-xs text-muted-foreground">在线配音，旁白文本将发送给微软。</p>}
        </>}
        {!settings.macLocal && !settings.skip && ['minimax', 'kling', 'seedance'].includes(avatarProvider) && (
          <p className="text-xs leading-5 text-muted-foreground">
            将上传衢有礼立绘，生成 1 段循环镜头，配 {videoPlatforms.length} 条旁白。按服务商标准计费，不含口型同步。
          </p>
        )}
        <Button
          size="lg"
          className="w-full"
          loading={isJobRunning}
          disabled={isJobRunning || (isCustom && !hasBrief)}
          onClick={onGenerate}
        >
          <Sparkles className="size-4" />
          {settings.skip ? '生成文案和封面' : !settings.macLocal ? '一键生成全平台内容与视频'
            : settings.macEngine === 'wav2lip' ? '生成本地口型视频' : '生成本地预览视频'}
        </Button>
      </section>
    </div>
  );
}

export function JobStatus({ activeJob }: { activeJob: StudioJob }) {
  return (
    <Alert
      variant={
        activeJob.status === 'failed'
          ? 'error'
          : activeJob.status === 'completed'
            ? 'success'
            : 'info'
      }
    >
      {activeJob.status === 'running' ? (
        <Spinner className="size-4" />
      ) : activeJob.status === 'completed' ? (
        <CheckCircle2 className="size-4" />
      ) : (
        <AlertCircle className="size-4" />
      )}
      <AlertTitle className="flex items-center justify-between text-xs">
        <span>
          {activeJob.status === 'running'
            ? '任务执行中'
            : activeJob.status === 'completed'
              ? '任务已完成'
              : '任务执行失败'}
        </span>
        {typeof activeJob.elapsed_sec === 'number' ? (
          <span className="font-mono text-[11px] text-muted-foreground">
            {activeJob.elapsed_sec.toFixed(1)}s
          </span>
        ) : null}
      </AlertTitle>
      <AlertDescription className="text-xs">
        {activeJob.note}
        {activeJob.error ? `：${activeJob.error}` : ''}
      </AlertDescription>
    </Alert>
  );
}

interface HistoryProps {
  campaigns: CampaignSummary[];
  activeCampaignId: string | null;
  onDeleted: (id: string) => void;
  onSelectCampaign: (campaignId: string) => void;
}

export function CampaignHistory({ campaigns, activeCampaignId, onSelectCampaign, onDeleted }: HistoryProps) {
  const [deleting, setDeleting] = useState<string | null>(null);
  async function remove(id: string, title: string) {
    if (!window.confirm(`删除「${title}」？\n${id}\n作品及其所有平台文件将移至本地回收目录。`)) return;
    setDeleting(id);
    try {
      const response = await fetch(`/api/campaigns/${encodeURIComponent(id)}`, { method: 'DELETE' });
      const result = await response.json();
      if (!response.ok || !result.deleted) throw new Error(result.error || '删除失败');
      onDeleted(id);
    } catch (error) {
      window.alert(error instanceof Error ? error.message : '删除失败，请重试');
    } finally {
      setDeleting(null);
    }
  }
  const [query, setQuery] = useState('');

  const filteredCampaigns = useMemo(() => {
    const keyword = query.trim().toLowerCase();
    if (!keyword) return campaigns;
    return campaigns.filter(
      (item) =>
        item.topic_title.toLowerCase().includes(keyword) ||
        item.campaign_id.toLowerCase().includes(keyword),
    );
  }, [campaigns, query]);

  return (
    <section className="space-y-5 rounded-2xl border bg-background p-5 sm:p-6">
      <div className="relative">
        <Search className="pointer-events-none absolute top-1/2 left-3 z-10 size-3.5 -translate-y-1/2 text-muted-foreground" />
        <Input
          size="sm"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          aria-label="搜索作品" placeholder="搜索主题或作品编号"
          className="ps-8"
        />
      </div>

      {filteredCampaigns.length === 0 ? (
        <Empty className="py-10 md:py-10">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <FolderClock className="size-4" />
            </EmptyMedia>
            <EmptyTitle className="text-sm">暂无匹配作品</EmptyTitle>
            <EmptyDescription className="text-xs">
              清空搜索条件，或到「与小礼创作」生成新作品。
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          {filteredCampaigns.map((campaign) => {
            const isActive = campaign.campaign_id === activeCampaignId;
            return (
              <div key={campaign.campaign_id} className="relative min-w-0">
              <button
                disabled={deleting === campaign.campaign_id}
                type="button"
                onClick={() => onSelectCampaign(campaign.campaign_id)}
                className={`flex h-full w-full flex-col gap-1.5 rounded-xl border p-3 pr-16 text-left transition-all ${
                  isActive
                    ? 'border-foreground/75 bg-accent/70 shadow-xs'
                    : 'border-transparent bg-muted/40 hover:border-border hover:bg-accent/40'
                }`}
              >
                <div className="line-clamp-1 font-medium text-foreground text-sm">
                  {campaign.topic_title}
                </div>
                <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
                  <span className="inline-flex items-center gap-1 font-mono break-all">
                    <Clock className="size-3" />
                    {campaign.campaign_id}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                  <Badge variant="outline" size="sm" className="font-normal">
                    <Film className="size-2.5" />
                    视频 {campaign.video_platforms.length} 端
                  </Badge>
                  {campaign.has_actions ? (
                    <Badge variant="info" size="sm" className="font-normal">
                      <Layers className="size-2.5" />
                      多动作编排
                    </Badge>
                  ) : null}
                </div>
              </button>
              <button type="button" disabled={!!deleting}
                aria-label={`删除作品 ${campaign.topic_title} ${campaign.campaign_id}`}
                className="absolute right-1 top-1 rounded-lg p-2 text-sm text-destructive hover:bg-destructive/10 disabled:opacity-50"
                onClick={() => remove(campaign.campaign_id, campaign.topic_title)}>
                {deleting === campaign.campaign_id ? '删除中' : '删除'}
              </button>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
