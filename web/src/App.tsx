import { useCallback, useEffect, useRef, useState } from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';
import { ControlSidebar } from '@/components/ControlSidebar';
import { ReviewStage } from '@/components/ReviewStage';
import { StudioHeader } from '@/components/StudioHeader';
import { StudioOffline } from '@/components/StudioOffline';
import { Alert, AlertAction, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Frame, FramePanel } from '@/components/ui/frame';
import { Skeleton } from '@/components/ui/skeleton';
import {
  fetchCampaignDetail,
  fetchHealth,
  fetchJobStatus,
  fetchOverview,
  startGenerateJob,
  startRecomposeJob,
} from '@/lib/api';
import { isStudioOfflineError, resumableJobId, type StudioLink } from '@/lib/studio-status';
import type { CampaignDetail, OverviewPayload, StudioJob } from '@/types/studio';

function resolveInitialTheme(): 'light' | 'dark' {
  if (typeof window === 'undefined') return 'light';
  const saved = window.localStorage.getItem('quzhou-studio-theme');
  if (saved === 'dark' || saved === 'light') return saved;
  return 'light';
}

function pickDefaultPlatform(detail: CampaignDetail, preferred?: string): string {
  const keys = Object.keys(detail.platforms);
  if (preferred && detail.platforms[preferred]) return preferred;
  return keys.find((key) => Boolean(detail.platforms[key]?.video_url)) || keys[0] || 'douyin';
}

export default function App() {
  const [theme, setTheme] = useState<'light' | 'dark'>(resolveInitialTheme);
  const [overview, setOverview] = useState<OverviewPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [studioLink, setStudioLink] = useState<StudioLink>('checking');

  const [selectedTopic, setSelectedTopic] = useState('ancient_city_night');
  const [customBrief, setCustomBrief] = useState('');
  const [videoPlatforms, setVideoPlatforms] = useState<string[]>(['douyin']);
  const [avatarProvider, setAvatarProvider] = useState('musetalk');
  const [voiceId, setVoiceId] = useState('warm_bestie');

  const [activeCampaign, setActiveCampaign] = useState<CampaignDetail | null>(null);
  const [activePlatform, setActivePlatform] = useState('douyin');
  const [showcaseActive, setShowcaseActive] = useState(false);

  const [activeJob, setActiveJob] = useState<StudioJob | null>(null);
  const activeJobRef = useRef<StudioJob | null>(null);
  const resumeAfterReconnectRef = useRef(false);
  const pollTimerRef = useRef<number | null>(null);
  activeJobRef.current = activeJob;

  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle('dark', theme === 'dark');
    window.localStorage.setItem('quzhou-studio-theme', theme);
  }, [theme]);

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  useEffect(() => stopPolling, [stopPolling]);

  const loadCampaign = useCallback(async (campaignId: string, preferredPlatform?: string) => {
    const detail = await fetchCampaignDetail(campaignId);
    setActiveCampaign(detail);
    setActivePlatform((prev) => pickDefaultPlatform(detail, preferredPlatform || prev));
    setShowcaseActive(false);
  }, []);

  const markStudioOffline = useCallback(() => {
    stopPolling();
    setStudioLink('offline');
    setOverview(null);
    setActiveCampaign(null);
    setLoadError(null);
  }, [stopPolling]);

  const loadStudio = useCallback(
    async (preferredCampaignId?: string) => {
      try {
        setLoadError(null);
        await fetchHealth();
        setStudioLink('online');
        const ov = await fetchOverview();
        setOverview(ov);
        if (ov.topics.length > 0 && !ov.topics.some((topic) => topic.id === selectedTopic)) {
          setSelectedTopic(ov.topics[0].id);
        }
        const targetCampaignId =
          preferredCampaignId ||
          ov.campaigns.find((item) => item.has_actions && item.video_platforms.length > 0)
            ?.campaign_id ||
          ov.campaigns[0]?.campaign_id;
        if (targetCampaignId) {
          await loadCampaign(targetCampaignId);
        } else {
          setActiveCampaign(null);
        }
      } catch (error) {
        if (isStudioOfflineError(error)) {
          markStudioOffline();
        } else {
          setLoadError(error instanceof Error ? error.message : '加载工坊数据失败');
        }
      } finally {
        setLoading(false);
      }
    },
    [loadCampaign, markStudioOffline, selectedTopic],
  );

  useEffect(() => {
    void loadStudio();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const pollJob = useCallback(
    (jobId: string) => {
      stopPolling();
      const tick = async () => {
        try {
          const job = await fetchJobStatus(jobId);
          setActiveJob(job);
          if (job.status === 'completed') {
            stopPolling();
            await loadStudio(job.result?.campaign_id);
            return;
          }
          if (job.status === 'failed') {
            stopPolling();
            return;
          }
          pollTimerRef.current = window.setTimeout(tick, 2200);
        } catch (error) {
          stopPolling();
          if (isStudioOfflineError(error)) {
            markStudioOffline();
            return;
          }
          setActiveJob((prev) =>
            prev
              ? {
                  ...prev,
                  status: 'failed',
                  note: '查询任务状态失败',
                  error: error instanceof Error ? error.message : '网络异常',
                }
              : null,
          );
        }
      };
      void tick();
    },
    [loadStudio, markStudioOffline, stopPolling],
  );

  useEffect(() => {
    if (studioLink === 'offline') resumeAfterReconnectRef.current = true;
  }, [studioLink]);

  useEffect(() => {
    if (studioLink !== 'online' || loading || !resumeAfterReconnectRef.current) return;
    resumeAfterReconnectRef.current = false;
    const jobId = resumableJobId(activeJobRef.current);
    if (jobId) pollJob(jobId);
  }, [studioLink, loading, pollJob]);

  const handleTogglePlatform = (platform: string) => {
    setVideoPlatforms((prev) => {
      if (prev.includes(platform)) {
        return prev.length > 1 ? prev.filter((item) => item !== platform) : prev;
      }
      return [...prev, platform];
    });
  };

  const handleGenerate = async () => {
    if (studioLink !== 'online') return;
    try {
      const brief = customBrief.trim();
      const job = await startGenerateJob({
        topic_id: brief ? null : selectedTopic,
        custom_brief: brief || null,
        video_platforms: videoPlatforms.length > 0 ? videoPlatforms : ['douyin'],
        avatar_provider: avatarProvider,
        voice_id: voiceId,
        cinematic_edit: true,
      });
      setActiveJob(job);
      pollJob(job.job_id);
    } catch (error) {
      if (isStudioOfflineError(error)) {
        markStudioOffline();
        return;
      }
      setActiveJob({
        job_id: 'error',
        kind: 'generate',
        status: 'failed',
        created_at: Date.now() / 1000,
        note: '启动生成任务失败',
        result: null,
        error: error instanceof Error ? error.message : '未知错误',
      });
    }
  };

  const handleRecompose = async (redriveAvatar: boolean) => {
    if (!activeCampaign) return;
    try {
      const job = await startRecomposeJob({
        campaign_id: activeCampaign.campaign_id,
        redrive_avatar: redriveAvatar,
      });
      setActiveJob(job);
      pollJob(job.job_id);
    } catch (error) {
      if (isStudioOfflineError(error)) {
        markStudioOffline();
        return;
      }
      setActiveJob({
        job_id: 'error',
        kind: 'recompose',
        status: 'failed',
        created_at: Date.now() / 1000,
        note: '启动混剪任务失败',
        result: null,
        error: error instanceof Error ? error.message : '未知错误',
      });
    }
  };

  const isJobRunning = activeJob?.status === 'running';

  return (
    <div className="min-h-screen bg-background text-foreground">
      <StudioHeader
        overview={overview}
        studioLink={studioLink}
        showcaseActive={showcaseActive}
        onToggleShowcase={() => setShowcaseActive((prev) => !prev)}
        theme={theme}
        onToggleTheme={() => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
      />

      <main className="mx-auto max-w-[1560px] px-5 py-6 sm:px-8 sm:py-8">
        {loadError ? (
          <Alert variant="error" className="mb-6">
            <AlertCircle className="size-4" />
            <AlertTitle>无法连接到内容工坊后端</AlertTitle>
            <AlertDescription>{loadError}</AlertDescription>
            <AlertAction>
              <Button variant="outline" size="xs" onClick={() => void loadStudio()}>
                <RefreshCw className="size-3" />
                重试
              </Button>
            </AlertAction>
          </Alert>
        ) : null}

        {loading ? (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-[380px_minmax(0,1fr)]">
            <Frame>
              <FramePanel className="space-y-4">
                <Skeleton className="h-8 w-full" />
                <div className="grid grid-cols-2 gap-2">
                  <Skeleton className="h-16 w-full rounded-xl" />
                  <Skeleton className="h-16 w-full rounded-xl" />
                  <Skeleton className="h-16 w-full rounded-xl" />
                  <Skeleton className="h-16 w-full rounded-xl" />
                </div>
                <Skeleton className="h-20 w-full rounded-lg" />
                <Skeleton className="h-10 w-full rounded-lg" />
              </FramePanel>
            </Frame>
            <Frame>
              <FramePanel className="space-y-5">
                <Skeleton className="h-8 w-1/3" />
                <Skeleton className="h-9 w-2/3" />
                <div className="grid grid-cols-1 gap-5 xl:grid-cols-[380px_1fr]">
                  <Skeleton className="h-[440px] w-full rounded-xl" />
                  <div className="space-y-4">
                    <Skeleton className="h-[260px] w-full rounded-xl" />
                    <Skeleton className="h-[160px] w-full rounded-xl" />
                  </div>
                </div>
              </FramePanel>
            </Frame>
          </div>
        ) : studioLink === 'offline' ? (
          <StudioOffline
            onRetry={() => {
              setStudioLink('checking');
              setLoading(true);
              void loadStudio();
            }}
          />
        ) : (
          <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[380px_minmax(0,1fr)]">
            <ControlSidebar
              topics={overview?.topics ?? []}
              selectedTopic={selectedTopic}
              onSelectTopic={setSelectedTopic}
              customBrief={customBrief}
              onChangeBrief={setCustomBrief}
              videoPlatforms={videoPlatforms}
              onTogglePlatform={handleTogglePlatform}
              avatarProvider={avatarProvider}
              onChangeAvatarProvider={setAvatarProvider}
              voiceId={voiceId}
              onChangeVoiceId={setVoiceId}
              onGenerate={handleGenerate}
              isJobRunning={isJobRunning}
              activeJob={activeJob}
              campaigns={overview?.campaigns ?? []}
              activeCampaignId={activeCampaign?.campaign_id ?? null}
              onSelectCampaign={(campaignId) => {
                void loadCampaign(campaignId).catch((error: unknown) => {
                  if (isStudioOfflineError(error)) {
                    markStudioOffline();
                    return;
                  }
                  setLoadError(error instanceof Error ? error.message : '加载工坊数据失败');
                });
              }}
            />

            <ReviewStage
              campaign={activeCampaign}
              activePlatform={activePlatform}
              onSelectPlatform={setActivePlatform}
              showcaseActive={showcaseActive}
              showcaseUrl={overview?.capabilities.showcase_url ?? ''}
              onExitShowcase={() => setShowcaseActive(false)}
              onRecompose={handleRecompose}
              isJobRunning={isJobRunning}
            />
          </div>
        )}
      </main>
    </div>
  );
}
