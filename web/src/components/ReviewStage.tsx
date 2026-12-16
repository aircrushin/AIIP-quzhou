import { useEffect, useRef, useState } from 'react';
import {
  ArrowLeft,
  CalendarClock,
  Check,
  Copy,
  ExternalLink,
  FileText,
  Film,
  Image as ImageIcon,
  Layers,
  Monitor,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import { VideoCut } from '@/components/VideoCut';
import { DirectorTimeline } from '@/components/DirectorTimeline';
import { XhsCarouselCard } from '@/components/XhsCarouselCard';
import { extractCarouselData } from '@/lib/xhs-carousel';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardAction,
  CardDescription,
  CardHeader,
  CardPanel,
  CardTitle,
} from '@/components/ui/card';
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty';
import { Frame, FramePanel } from '@/components/ui/frame';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Tabs, TabsList, TabsTab } from '@/components/ui/tabs';
import type { CampaignDetail } from '@/types/studio';

interface ReviewStageProps {
  campaign: CampaignDetail | null;
  activePlatform: string;
  onSelectPlatform: (platform: string) => void;
  showcaseActive: boolean;
  showcaseUrl: string;
  onExitShowcase: () => void;
  onRecompose: (redriveAvatar: boolean) => void;
  isJobRunning: boolean;
  token: string;
}

export function ReviewStage({
  campaign,
  activePlatform,
  onSelectPlatform,
  showcaseActive,
  showcaseUrl,
  onExitShowcase,
  onRecompose,
  isJobRunning,
  token,
}: ReviewStageProps) {
  const [cutting, setCutting] = useState(false);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [copied, setCopied] = useState(false);

  const platformKeys = campaign ? Object.keys(campaign.platforms) : [];
  const currentAsset = campaign ? campaign.platforms[activePlatform] : undefined;

  useEffect(() => {
    setCurrentTime(0);
    setDuration(0);
    setCopied(false);
  }, [campaign?.campaign_id, activePlatform, showcaseActive]);

  const handleSeek = (sec: number) => {
    const video = videoRef.current;
    if (!video || !Number.isFinite(sec)) return;
    video.currentTime = Math.max(0, sec);
    void video.play().catch(() => {});
  };

  const handleCopy = async () => {
    if (!currentAsset?.script.caption_body) return;
    try {
      await navigator.clipboard.writeText(currentAsset.script.caption_body);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  };

  if (showcaseActive && showcaseUrl) {
    return (
      <section className="flex flex-col gap-5">
        <Frame>
          <FramePanel className="flex flex-col gap-4 p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <Badge variant="info" size="sm">
                    路演样片
                  </Badge>
                  <h2 className="font-heading font-semibold text-lg tracking-tight text-foreground">
                    「衢有礼」60 秒参赛路演样片
                  </h2>
                </div>
                <p className="mt-0.5 text-muted-foreground text-xs">
                  全景展示多动作无缝编排、本地 GPU 口型驱动、衢州实景 B-Roll 与国风配乐混剪效果
                </p>
              </div>
              <Button variant="outline" size="sm" onClick={onExitShowcase}>
                <ArrowLeft className="size-3.5" />
                返回作品列表
              </Button>
            </div>

            <div className="overflow-hidden rounded-xl border bg-neutral-950">
              <video
                key={showcaseUrl}
                src={showcaseUrl}
                controls
                autoPlay
                playsInline
                className="mx-auto max-h-[620px] w-full bg-black"
              />
            </div>
          </FramePanel>
        </Frame>
      </section>
    );
  }

  if (!campaign || !currentAsset) {
    return (
      <Frame>
        <FramePanel className="flex min-h-[480px] items-center justify-center">
          <Empty>
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <Film className="size-5" />
              </EmptyMedia>
              <EmptyTitle>尚未选择作品</EmptyTitle>
              <EmptyDescription>
                请在「我的作品」中选择一条作品，或到「与小礼创作」生成新内容。
              </EmptyDescription>
            </EmptyHeader>
          </Empty>
        </FramePanel>
      </Frame>
    );
  }

  const script = currentAsset.script;
  const hasVideo = Boolean(currentAsset.video_url);
  const carouselData = extractCarouselData(currentAsset);
  const showXhsCarousel = activePlatform === 'xiaohongshu' || carouselData.slides.length > 0;

  return (
    <section className="flex min-w-0 flex-col gap-5">
      <Frame>
        <FramePanel className="flex flex-col gap-5 p-5 sm:p-6">
          <div className="flex flex-col gap-4 border-b pb-5 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0 space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="font-heading font-semibold text-xl tracking-tight text-foreground">
                  {campaign.topic_title || campaign.campaign_id}
                </h2>
              </div>
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <span className="font-mono">{campaign.campaign_id}</span>
                <span>·</span>
                <span>{campaign.brand_slogan}</span>
                {campaign.created_at ? (
                  <>
                    <span>·</span>
                    <span>{campaign.created_at}</span>
                  </>
                ) : null}
              </div>
              {campaign.render_note && <p className="text-sm text-muted-foreground">{campaign.render_note}</p>}
            </div>

            <div className="flex shrink-0 flex-wrap items-center gap-2">
              {hasVideo && <Button size="sm" aria-expanded={cutting} onClick={() => setCutting(!cutting)}>
                {cutting ? '收起剪切' : '裁剪与分割'}
              </Button>}
              {hasVideo && <a href={currentAsset.video_url} download={`${campaign.campaign_id}_${activePlatform}.mp4`}
                className="rounded-lg border px-3 py-2 text-sm font-medium hover:bg-muted focus-visible:outline-2">下载视频</a>}
              {campaign.topic_id !== 'chat' && <>
              <Button
                variant="outline"
                size="sm"
                disabled={isJobRunning}
                onClick={() => onRecompose(false)}
              >
                <Sparkles className="size-3.5" />
                重新剪辑（不消耗额度）
              </Button>
              <Button
                variant="ghost"
                size="sm"
                disabled={isJobRunning}
                onClick={() => onRecompose(true)}
              >
                <RefreshCw className="size-3.5" />
                重驱动多动作
              </Button>
              </>}
            </div>
          </div>

          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <Tabs
              value={activePlatform}
              onValueChange={(value) => {
                if (typeof value === 'string') onSelectPlatform(value);
              }}
              className="min-w-0 overflow-x-auto overflow-y-hidden"
            >
              <TabsList variant="underline" className="w-max">
                {platformKeys.map((key) => {
                  const item = campaign.platforms[key];
                  const itemHasVideo = Boolean(item.video_url);
                  return (
                    <TabsTab key={key} value={key} className="gap-1.5 px-3">
                      {itemHasVideo ? (
                        <Film className="size-3.5 text-foreground/80" />
                      ) : (
                        <FileText className="size-3.5 text-muted-foreground" />
                      )}
                      <span>{item.script.platform_label}</span>
                      <span className="font-mono text-[11px] text-muted-foreground">
                        {item.script.aspect_ratio}
                      </span>
                    </TabsTab>
                  );
                })}
              </TabsList>
            </Tabs>

            <div className="flex flex-wrap items-center gap-1.5">
              <Badge variant="outline" size="sm" className="font-mono font-normal">
                <Monitor className="size-3" />
                {script.resolution}
              </Badge>
              {script.scheduled_time && <Badge variant="outline" size="sm" className="font-normal">
                <CalendarClock className="size-3" />
                建议 {script.scheduled_time}
              </Badge>}
              {currentAsset.action_plan?.beats?.length ? (
                <Badge variant="info" size="sm" className="font-normal">
                  <Layers className="size-3" />
                  {currentAsset.action_plan.beats.length} 动作节拍
                </Badge>
              ) : null}
              {currentAsset.director_plan?.broll_inserts?.length ? (
                <Badge variant="secondary" size="sm" className="font-normal">
                  <ImageIcon className="size-3" />
                  {currentAsset.director_plan.broll_inserts.length} 实景画卡
                </Badge>
              ) : null}
            </div>
          </div>

          <div className={cutting && hasVideo ? 'flex min-w-0 flex-col gap-3' : 'grid grid-cols-1 gap-5 xl:grid-cols-[minmax(300px,420px)_minmax(0,1fr)]'}>
            <div className={`flex ${cutting && hasVideo ? 'h-[38vh]' : 'h-[clamp(380px,65vh,540px)]'} items-center justify-center overflow-hidden rounded-xl border bg-neutral-950`}>
              {hasVideo ? (
                <video
                  ref={videoRef}
                  key={currentAsset.video_url}
                  src={currentAsset.video_url}
                  poster={currentAsset.cover_url || undefined}
                  controls
                  playsInline
                  preload="metadata"
                  onTimeUpdate={(event) => setCurrentTime(event.currentTarget.currentTime)}
                  onLoadedMetadata={(event) => setDuration(event.currentTarget.duration || 0)}
                  className="max-h-full max-w-full object-contain bg-black"
                />
              ) : (
                <Empty className="py-12 text-neutral-300 md:py-12">
                  <EmptyHeader>
                    <EmptyMedia variant="icon">
                      <FileText className="size-4" />
                    </EmptyMedia>
                    <EmptyTitle className="text-base text-neutral-100">
                      当前渠道为图文发布
                    </EmptyTitle>
                    <EmptyDescription className="text-xs text-neutral-400">
                      {script.platform_label} 渠道未配置视频成片，可直接复用右侧封面与发布文案。
                    </EmptyDescription>
                  </EmptyHeader>
                </Empty>
              )}
            </div>

            {cutting && hasVideo && (Number.isFinite(duration) && duration >= 0.2 ? (
              <VideoCut key={`${currentAsset.video_url}:${duration}`} videoRef={videoRef}
                campaign={campaign.campaign_id} platform={activePlatform} token={token}
                duration={Math.round(duration * 1000)} />
            ) : <p role="status">需要加载至少 0.2 秒的可播放视频。</p>)}
            <div className={cutting && hasVideo ? 'hidden' : 'flex min-w-0 flex-col gap-4'}>
              <Card className="flex-1">
                <CardHeader className="pb-3">
                  <CardTitle className="text-base leading-snug">{script.title}</CardTitle>
                  <CardDescription className="text-xs">
                    {script.platform_label} 专属发布文案 · 可一键复制
                  </CardDescription>
                  <CardAction>
                    <Button variant="outline" size="xs" onClick={handleCopy}>
                      {copied ? (
                        <>
                          <Check className="size-3 text-success" />
                          已复制
                        </>
                      ) : (
                        <>
                          <Copy className="size-3" />
                          复制文案
                        </>
                      )}
                    </Button>
                  </CardAction>
                </CardHeader>
                <CardPanel>
                  <ScrollArea className="h-[220px]" scrollFade>
                    <pre className="whitespace-pre-wrap break-words pe-3 font-sans text-sm leading-relaxed text-foreground/90">
                      {script.caption_body}
                    </pre>
                  </ScrollArea>
                </CardPanel>
              </Card>

              {currentAsset.cover_url ? (
                <Card>
                  <CardHeader className="py-4">
                    <CardTitle className="text-sm">平台封面预览</CardTitle>
                    <CardDescription className="text-xs">
                      {script.aspect_ratio} · {script.resolution}
                    </CardDescription>
                    <CardAction>
                      <Button
                        variant="ghost"
                        size="xs"
                        render={
                          <a
                            href={currentAsset.cover_url}
                            target="_blank"
                            rel="noreferrer"
                          />
                        }
                      >
                        <ExternalLink className="size-3" />
                        原图
                      </Button>
                    </CardAction>
                  </CardHeader>
                  <CardPanel className="pt-0 pb-4">
                    <div className="overflow-hidden rounded-lg border bg-muted/50 p-2">
                      <img
                        src={currentAsset.cover_url}
                        alt={`${script.platform_label} 封面`}
                        className="mx-auto max-h-[190px] w-full object-contain"
                      />
                    </div>
                  </CardPanel>
                </Card>
              ) : null}
            </div>
          </div>
          {showXhsCarousel && !(cutting && hasVideo) ? (
            <XhsCarouselCard
              campaignId={campaign.campaign_id}
              asset={currentAsset}
              token={token}
              disabled={isJobRunning}
            />
          ) : null}
        </FramePanel>
      </Frame>

      <details className="space-y-3">
        <summary className="cursor-pointer text-sm font-medium">查看多轨时间线</summary>
        <DirectorTimeline
          actionPlan={currentAsset.action_plan}
          directorPlan={currentAsset.director_plan}
          currentTime={currentTime}
          duration={duration}
          hasVideo={hasVideo}
          onSeek={handleSeek}
        />
      </details>
    </section>
  );
}
