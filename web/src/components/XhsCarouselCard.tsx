import { useEffect, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  Images,
  Package,
  RefreshCw,
  Sparkles,
  X,
} from 'lucide-react';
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
import { generateXhsCarousel } from '@/lib/api';
import {
  clampSlideIndex,
  extractCarouselData,
  slideDownloadName,
  withCacheBust,
  type CarouselSlide,
} from '@/lib/xhs-carousel';
import type { PlatformAsset } from '@/types/studio';

interface XhsCarouselCardProps {
  campaignId: string;
  asset: PlatformAsset;
  token: string;
  disabled?: boolean;
}

export function XhsCarouselCard({ campaignId, asset, token, disabled = false }: XhsCarouselCardProps) {
  const initial = extractCarouselData(asset);
  const [slides, setSlides] = useState<CarouselSlide[]>(initial.slides);
  const [zipUrl, setZipUrl] = useState<string>(initial.zipUrl);
  const [activeIndex, setActiveIndex] = useState(0);
  const [version, setVersion] = useState(0);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState('');
  const [lightboxOpen, setLightboxOpen] = useState(false);

  useEffect(() => {
    const next = extractCarouselData(asset);
    setSlides(next.slides);
    setZipUrl(next.zipUrl);
    setActiveIndex(0);
    setVersion(0);
    setError('');
    setLightboxOpen(false);
  }, [campaignId, asset]);

  useEffect(() => {
    if (!lightboxOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setLightboxOpen(false);
      } else if (event.key === 'ArrowLeft') {
        setActiveIndex((prev) => clampSlideIndex(prev - 1, slides.length));
      } else if (event.key === 'ArrowRight') {
        setActiveIndex((prev) => clampSlideIndex(prev + 1, slides.length));
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [lightboxOpen, slides.length]);

  const currentSlide = slides[activeIndex] ?? slides[0];
  const busy = generating || disabled;

  const handleGenerate = async () => {
    if (busy) return;
    setGenerating(true);
    setError('');
    try {
      const result = await generateXhsCarousel(campaignId, token);
      setSlides(result.slides);
      setZipUrl(result.zip_url);
      setActiveIndex(0);
      setVersion(Date.now());
    } catch (err) {
      setError(err instanceof Error ? err.message : '小红书套图生成失败，请稍后重试。');
    } finally {
      setGenerating(false);
    }
  };

  return (
    <Card className="border-[#1C3D3A]/15 bg-gradient-to-br from-[#F7F3EA]/60 via-background to-[#1C3D3A]/[0.03] dark:border-[#C99A4E]/20 dark:from-[#1C3D3A]/15 dark:via-background">
      <CardHeader className="gap-3 pb-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle className="flex items-center gap-2 text-base">
              <Images className="size-4 text-[#B83B2A]" />
              小红书 3:4 种草图文套图
            </CardTitle>
            <Badge variant="secondary" size="sm" className="font-mono font-normal">
              {slides.length > 0 ? `${slides.length} 张 · 1080×1440` : '5 图手账攻略'}
            </Badge>
          </div>
          <CardDescription className="text-xs">
            实景主图封面 · 必逛动线手账 · 出片机位 · 鲜辣辣度指南 · 行前合规清单（零额度本地合成）
          </CardDescription>
        </div>
        <CardAction className="flex flex-wrap items-center gap-2">
          <Button
            variant={slides.length > 0 ? 'outline' : 'default'}
            size="xs"
            disabled={busy}
            onClick={() => void handleGenerate()}
          >
            {generating ? (
              <RefreshCw className="size-3.5 animate-spin" />
            ) : (
              <Sparkles className="size-3.5" />
            )}
            {generating ? '正在绘制 5 图…' : slides.length > 0 ? '重绘套图（0 额度）' : '一键生成 5 图（0 额度）'}
          </Button>
          {zipUrl && slides.length > 0 ? (
            <Button
              variant="default"
              size="xs"
              render={<a href={zipUrl} download={`${campaignId}_xiaohongshu_carousel.zip`} />}
            >
              <Package className="size-3.5" />
              打包下载 ZIP
            </Button>
          ) : null}
        </CardAction>
      </CardHeader>

      <CardPanel className="space-y-4 pt-0">
        {error ? (
          <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2 text-xs text-destructive">
            {error}
          </p>
        ) : null}

        {slides.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed bg-muted/30 px-4 py-8 text-center">
            <p className="text-sm font-medium text-foreground">该批次尚未生成小红书多图种草套图</p>
            <p className="max-w-md text-xs leading-relaxed text-muted-foreground">
              点击右上角按钮即可直接复用当前批次文案与衢州 24 组授权实景图，本地合成 5 张 3:4 高清小红书滑页图文，无需消耗 API 额度。
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(240px,330px)_minmax(0,1fr)]">
            <div className="flex flex-col gap-2.5">
              <div className="group relative overflow-hidden rounded-xl border bg-muted/60 shadow-xs">
                <button
                  type="button"
                  onClick={() => setLightboxOpen(true)}
                  aria-label={`放大查看第 ${currentSlide.index} 图：${currentSlide.label}`}
                  className="block w-full cursor-zoom-in focus-visible:outline-2"
                >
                  <img
                    src={withCacheBust(currentSlide.url, version)}
                    alt={`${currentSlide.label} · ${currentSlide.title}`}
                    className="aspect-[3/4] w-full object-cover"
                  />
                </button>
                {slides.length > 1 ? (
                  <>
                    <button
                      type="button"
                      aria-label="上一张图文"
                      onClick={() => setActiveIndex((prev) => clampSlideIndex(prev - 1, slides.length))}
                      className="absolute top-1/2 left-2 -translate-y-1/2 rounded-full bg-black/55 p-1.5 text-white backdrop-blur-xs transition hover:bg-black/75 focus-visible:outline-2"
                    >
                      <ChevronLeft className="size-4" />
                    </button>
                    <button
                      type="button"
                      aria-label="下一张图文"
                      onClick={() => setActiveIndex((prev) => clampSlideIndex(prev + 1, slides.length))}
                      className="absolute top-1/2 right-2 -translate-y-1/2 rounded-full bg-black/55 p-1.5 text-white backdrop-blur-xs transition hover:bg-black/75 focus-visible:outline-2"
                    >
                      <ChevronRight className="size-4" />
                    </button>
                  </>
                ) : null}
                <div className="pointer-events-none absolute right-2.5 bottom-2.5 rounded-full bg-black/65 px-2.5 py-0.5 font-mono text-[11px] text-white">
                  {String(activeIndex + 1).padStart(2, '0')} / {String(slides.length).padStart(2, '0')}
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0 text-xs">
                  <span className="font-semibold text-foreground">{currentSlide.label}</span>
                  {currentSlide.title ? (
                    <span className="ml-1.5 text-muted-foreground">· {currentSlide.title}</span>
                  ) : null}
                </div>
                <div className="flex items-center gap-1.5">
                  <Button
                    variant="outline"
                    size="xs"
                    render={
                      <a
                        href={withCacheBust(currentSlide.url, version)}
                        download={slideDownloadName(campaignId, currentSlide)}
                      />
                    }
                  >
                    <Download className="size-3" />
                    下载此图
                  </Button>
                  <Button
                    variant="ghost"
                    size="xs"
                    render={
                      <a
                        href={withCacheBust(currentSlide.url, version)}
                        target="_blank"
                        rel="noreferrer"
                      />
                    }
                  >
                    <ExternalLink className="size-3" />
                    原图
                  </Button>
                </div>
              </div>
            </div>

            <div className="flex flex-col justify-between gap-4">
              <div className="grid grid-cols-3 gap-2.5 sm:grid-cols-5 lg:grid-cols-3 xl:grid-cols-5">
                {slides.map((slide, idx) => {
                  const active = idx === activeIndex;
                  return (
                    <button
                      key={slide.filename}
                      type="button"
                      onClick={() => setActiveIndex(idx)}
                      aria-pressed={active}
                      aria-label={`切换到第 ${slide.index} 图：${slide.label}`}
                      className={`group flex flex-col overflow-hidden rounded-lg border text-left transition focus-visible:outline-2 ${
                        active
                          ? 'border-[#1C3D3A] ring-2 ring-[#1C3D3A]/35 dark:border-[#C99A4E] dark:ring-[#C99A4E]/40'
                          : 'border-border/80 opacity-80 hover:opacity-100'
                      }`}
                    >
                      <div className="relative aspect-[3/4] w-full overflow-hidden bg-muted">
                        <img
                          src={withCacheBust(slide.url, version)}
                          alt={slide.label}
                          className="size-full object-cover transition duration-200 group-hover:scale-[1.03]"
                        />
                        <span className="absolute top-1.5 left-1.5 rounded bg-black/65 px-1.5 py-0.5 font-mono text-[10px] text-white">
                          P{slide.index}
                        </span>
                      </div>
                      <div className="truncate bg-background px-2 py-1.5 text-[11px] font-medium text-foreground">
                        {slide.label}
                      </div>
                    </button>
                  );
                })}
              </div>

              <div className="rounded-xl border bg-background/80 p-3.5 text-xs leading-relaxed text-muted-foreground">
                <div className="mb-1 font-medium text-foreground">小红书发帖建议</div>
                <p>
                  直接下载 ZIP 包即可拿到按顺序编号的 5 张 3:4 高清种草图与配套 Markdown 文案：P1 实景+小礼人设封面吸睛，P2–P4 用动线手账、出片机位与辣度指南拉高收藏率，P5 附「全球免费游衢州」合规提示与评论区互动钩子。
                </p>
              </div>
            </div>
          </div>
        )}
      </CardPanel>

      {lightboxOpen && currentSlide ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={`${currentSlide.label} 原图预览`}
          onClick={() => setLightboxOpen(false)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-xs"
        >
          <div
            onClick={(event) => event.stopPropagation()}
            className="relative flex max-h-[92vh] max-w-[92vw] flex-col items-center gap-3"
          >
            <button
              type="button"
              aria-label="关闭大图预览"
              onClick={() => setLightboxOpen(false)}
              className="absolute -top-2 -right-2 z-10 rounded-full bg-black/80 p-2 text-white hover:bg-black focus-visible:outline-2"
            >
              <X className="size-4" />
            </button>
            <img
              src={withCacheBust(currentSlide.url, version)}
              alt={`${currentSlide.label} · ${currentSlide.title}`}
              className="max-h-[82vh] max-w-full rounded-xl object-contain shadow-2xl"
            />
            <div className="flex items-center gap-3 rounded-full bg-black/70 px-4 py-1.5 text-xs text-white">
              <button
                type="button"
                aria-label="上一张"
                onClick={() => setActiveIndex((prev) => clampSlideIndex(prev - 1, slides.length))}
                className="hover:text-[#E8C988]"
              >
                <ChevronLeft className="size-4" />
              </button>
              <span>
                {String(activeIndex + 1).padStart(2, '0')} / {String(slides.length).padStart(2, '0')} · {currentSlide.label}
              </span>
              <button
                type="button"
                aria-label="下一张"
                onClick={() => setActiveIndex((prev) => clampSlideIndex(prev + 1, slides.length))}
                className="hover:text-[#E8C988]"
              >
                <ChevronRight className="size-4" />
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </Card>
  );
}
