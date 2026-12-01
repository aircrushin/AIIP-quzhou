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
  Wand2,
} from 'lucide-react';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty';
import { Frame, FramePanel } from '@/components/ui/frame';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { ScrollArea } from '@/components/ui/scroll-area';
import {
  Select,
  SelectItem,
  SelectPopup,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Separator } from '@/components/ui/separator';
import { Spinner } from '@/components/ui/spinner';
import { Tabs, TabsList, TabsPanel, TabsTab } from '@/components/ui/tabs';
import { Textarea } from '@/components/ui/textarea';
import type { CampaignSummary, StudioJob, TopicItem } from '@/types/studio';

const VIDEO_PLATFORMS = [
  { value: 'douyin', label: '抖音', ratio: '9:16' },
  { value: 'xiaohongshu', label: '小红书', ratio: '3:4' },
  { value: 'shipinhao', label: '视频号', ratio: '9:16' },
  { value: 'bilibili', label: 'B站', ratio: '16:9' },
];

const AVATAR_ENGINES = [
  { value: 'musetalk', label: 'MuseTalk 1.5（本地 GPU）' },
  { value: 'local_preview', label: '快速多动作预览' },
];

const VOICE_PRESETS = [
  { value: 'warm_bestie', label: '温暖闺蜜 · speech-2.8-hd' },
  { value: 'gentle_senior', label: '温润知性' },
  { value: 'soft_girl', label: '软萌清甜' },
];

interface ControlSidebarProps {
  topics: TopicItem[];
  selectedTopic: string;
  onSelectTopic: (topicId: string) => void;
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
  activeJob: StudioJob | null;
  campaigns: CampaignSummary[];
  activeCampaignId: string | null;
  onSelectCampaign: (campaignId: string) => void;
}

export function ControlSidebar({
  topics,
  selectedTopic,
  onSelectTopic,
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
  activeJob,
  campaigns,
  activeCampaignId,
  onSelectCampaign,
}: ControlSidebarProps) {
  const [sidebarTab, setSidebarTab] = useState<string>('create');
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

  const hasBrief = customBrief.trim().length > 0;

  return (
    <aside className="flex flex-col gap-4">
      <Tabs value={sidebarTab} onValueChange={setSidebarTab} className="gap-3">
        <TabsList className="w-full">
          <TabsTab value="create" className="flex-1 gap-1.5">
            <Wand2 className="size-3.5" />
            策划出片
          </TabsTab>
          <TabsTab value="history" className="flex-1 gap-1.5">
            <FolderClock className="size-3.5" />
            历史批次
            <Badge variant="secondary" size="sm" className="ms-0.5 tabular-nums">
              {campaigns.length}
            </Badge>
          </TabsTab>
        </TabsList>

        <TabsPanel value="create">
          <Frame>
            <FramePanel className="flex flex-col gap-5 p-5">
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <Label className="text-foreground text-xs font-medium uppercase tracking-wider">
                    内置文旅选题
                  </Label>
                  {hasBrief ? (
                    <span className="text-muted-foreground text-xs">已优先使用自定义简报</span>
                  ) : null}
                </div>
                <div className="grid grid-cols-2 gap-2">
                  {topics.map((topic) => {
                    const isSelected = !hasBrief && topic.id === selectedTopic;
                    const shortTitle = topic.title.split('：')[0] || topic.title;
                    return (
                      <button
                        key={topic.id}
                        type="button"
                        onClick={() => {
                          onSelectTopic(topic.id);
                          if (hasBrief) onChangeBrief('');
                        }}
                        className={`group flex flex-col items-start rounded-xl border p-3 text-left transition-all ${
                          isSelected
                            ? 'border-foreground/80 bg-accent/70 shadow-xs'
                            : 'border-border bg-background hover:border-foreground/30 hover:bg-accent/35'
                        }`}
                      >
                        <span className="line-clamp-1 font-medium text-foreground text-xs">
                          {shortTitle}
                        </span>
                        <span className="mt-1 line-clamp-1 text-muted-foreground text-[11px]">
                          {topic.category}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <Separator />

              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <Label htmlFor="custom-brief" className="text-xs font-medium text-foreground">
                    自定义热点简报
                  </Label>
                  <span className="text-muted-foreground text-[11px]">选填 · 覆盖内置选题</span>
                </div>
                <Textarea
                  id="custom-brief"
                  size="sm"
                  value={customBrief}
                  onChange={(event) => onChangeBrief(event.target.value)}
                  placeholder="例如：五一坐高铁来衢州逛水亭门夜景，再吃鲜辣鸭头配冰镇双柚汁"
                />
              </div>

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

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
                <div className="space-y-1.5">
                  <Label className="text-xs font-medium text-foreground">驱动引擎</Label>
                  <Select
                    items={AVATAR_ENGINES}
                    value={avatarProvider}
                    onValueChange={(value) => {
                      if (value) onChangeAvatarProvider(value);
                    }}
                  >
                    <SelectTrigger size="sm">
                      <SelectValue placeholder="选择引擎" />
                    </SelectTrigger>
                    <SelectPopup>
                      {AVATAR_ENGINES.map((engine) => (
                        <SelectItem key={engine.value} value={engine.value}>
                          {engine.label}
                        </SelectItem>
                      ))}
                    </SelectPopup>
                  </Select>
                </div>

                <div className="space-y-1.5">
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
                </div>
              </div>

              <Button
                size="lg"
                className="w-full"
                loading={isJobRunning}
                disabled={isJobRunning}
                onClick={onGenerate}
              >
                <Sparkles className="size-4" />
                一键生成全平台内容与视频
              </Button>

              {activeJob ? (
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
                    {activeJob.error ? ` — ${activeJob.error}` : ''}
                  </AlertDescription>
                </Alert>
              ) : null}
            </FramePanel>
          </Frame>
        </TabsPanel>

        <TabsPanel value="history">
          <Frame>
            <FramePanel className="flex flex-col gap-3 p-4">
              <div className="relative">
                <Search className="pointer-events-none absolute top-1/2 left-3 z-10 size-3.5 -translate-y-1/2 text-muted-foreground" />
                <Input
                  size="sm"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="搜索主题或批次 ID..."
                  className="ps-8"
                />
              </div>

              {filteredCampaigns.length === 0 ? (
                <Empty className="py-10 md:py-10">
                  <EmptyHeader>
                    <EmptyMedia variant="icon">
                      <FolderClock className="size-4" />
                    </EmptyMedia>
                    <EmptyTitle className="text-sm">暂无匹配批次</EmptyTitle>
                    <EmptyDescription className="text-xs">
                      可切换至「策划出片」生成新批次，或清空筛选条件。
                    </EmptyDescription>
                  </EmptyHeader>
                </Empty>
              ) : (
                <ScrollArea className="h-[540px]" scrollFade>
                  <div className="flex flex-col gap-1.5 pe-2">
                    {filteredCampaigns.map((campaign) => {
                      const isActive = campaign.campaign_id === activeCampaignId;
                      return (
                        <button
                          key={campaign.campaign_id}
                          type="button"
                          onClick={() => onSelectCampaign(campaign.campaign_id)}
                          className={`flex flex-col gap-1.5 rounded-xl border p-3 text-left transition-all ${
                            isActive
                              ? 'border-foreground/75 bg-accent/70 shadow-xs'
                              : 'border-transparent bg-muted/40 hover:border-border hover:bg-accent/40'
                          }`}
                        >
                          <div className="line-clamp-1 font-medium text-foreground text-sm">
                            {campaign.topic_title}
                          </div>
                          <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
                            <span className="inline-flex items-center gap-1 font-mono">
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
                      );
                    })}
                  </div>
                </ScrollArea>
              )}
            </FramePanel>
          </Frame>
        </TabsPanel>
      </Tabs>
    </aside>
  );
}
