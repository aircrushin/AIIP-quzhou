import { useRef, useState } from 'react';
import { ArrowLeft, Film, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Dialog, DialogDescription, DialogHeader, DialogPanel, DialogPopup, DialogTitle } from '@/components/ui/dialog';
import { VideoCut } from '@/components/VideoCut';
import { fetchCampaignDetail } from '@/lib/api';
import { platforms } from '@/lib/chat';
import type { CampaignSummary } from '@/types/studio';

interface Props {
  campaigns: CampaignSummary[];
  token: string;
}

interface Picked {
  campaign: string;
  title: string;
  platform: string;
  url: string;
  cover: string;
}

const label = (key: string) => platforms[key] ?? key;

export function WorksVideoImport({ campaigns, token }: Props) {
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState<Picked | null>(null);
  const [loading, setLoading] = useState('');
  const [error, setError] = useState('');
  const [duration, setDuration] = useState(0);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const request = useRef(0);
  const works = campaigns.filter(item => item.video_platforms.length > 0);

  function reset() {
    request.current++;
    setPicked(null);
    setLoading('');
    setError('');
    setDuration(0);
  }

  async function choose(item: CampaignSummary, platform: string) {
    const ticket = ++request.current;
    setLoading(`${item.campaign_id}:${platform}`);
    setError('');
    try {
      const detail = await fetchCampaignDetail(item.campaign_id);
      if (ticket !== request.current) return;
      const asset = detail.platforms[platform];
      if (!asset?.video_url) throw new Error('这条作品在该平台没有可剪的成片。');
      setDuration(0);
      setPicked({ campaign: item.campaign_id, title: item.topic_title, platform, url: asset.video_url, cover: asset.cover_url });
    } catch (e) {
      if (ticket === request.current) setError(e instanceof Error ? e.message : '读取作品失败，请重试。');
    } finally {
      if (ticket === request.current) setLoading('');
    }
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label="从我的作品导入视频"
        title="从我的作品导入已生成的视频，裁剪与分割"
        className="flex h-7.5 cursor-pointer items-center gap-1 rounded-md px-1.5 text-[12px] font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
      >
        <Film className="size-[15px]" strokeWidth={1.75} />
        <span className="hidden lg:inline">导入作品视频</span>
      </button>
      <Dialog open={open} onOpenChange={next => { setOpen(next); if (!next) reset(); }}>
        <DialogPopup className="max-w-3xl">
          <DialogHeader>
            <DialogTitle>{picked ? picked.title : '从我的作品导入视频'}</DialogTitle>
            <DialogDescription>
              {picked ? `${label(picked.platform)} · 原片不变，剪切结果另存为新文件。` : '选一条已经生成的视频，在这里裁剪与分割。'}
            </DialogDescription>
          </DialogHeader>
          <DialogPanel>
            {picked ? (
              <div className="space-y-3">
                <Button variant="ghost" size="sm" onClick={reset}><ArrowLeft />重新选择</Button>
                <div className="flex h-[34vh] items-center justify-center overflow-hidden rounded-xl border bg-neutral-950">
                  <video
                    ref={videoRef}
                    key={picked.url}
                    src={picked.url}
                    poster={picked.cover || undefined}
                    controls
                    playsInline
                    preload="metadata"
                    onLoadedMetadata={event => setDuration(event.currentTarget.duration || 0)}
                    className="max-h-full max-w-full bg-black object-contain"
                  />
                </div>
                {Number.isFinite(duration) && duration >= 0.2 ? (
                  <VideoCut key={`${picked.url}:${duration}`} videoRef={videoRef}
                    campaign={picked.campaign} platform={picked.platform} token={token}
                    duration={Math.round(duration * 1000)} />
                ) : <p role="status" className="text-sm text-muted-foreground">需要加载至少 0.2 秒的可播放视频。</p>}
              </div>
            ) : works.length === 0 ? (
              <p className="py-8 text-center text-sm text-muted-foreground">
                还没有带视频的作品。先到「与小礼创作」生成作品，再回来精剪。
              </p>
            ) : (
              <div className="space-y-2">
                {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
                <ul className="space-y-2">
                  {works.map(item => (
                    <li key={item.campaign_id} className="rounded-xl border p-3">
                      <p className="line-clamp-1 text-sm font-medium">{item.topic_title}</p>
                      <p className="mb-2 font-mono text-[11px] text-muted-foreground">{item.campaign_id}</p>
                      <div className="flex flex-wrap gap-2">
                        {item.video_platforms.map(platform => {
                          const key = `${item.campaign_id}:${platform}`;
                          return (
                            <Button key={platform} variant="outline" size="xs" disabled={!!loading} onClick={() => void choose(item, platform)}>
                              {loading === key ? <Loader2 className="animate-spin" /> : <Film />}
                              {label(platform)}
                            </Button>
                          );
                        })}
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </DialogPanel>
        </DialogPopup>
      </Dialog>
    </>
  );
}
