import { ChatStudio } from '@/components/ChatStudio';
import { CampaignStudio } from '@/components/CampaignStudio';
import type { Draft } from '@/lib/campaign';
import { CHAT_JOB, type ChatState, type ChatRender } from '@/lib/chat';
import { initialSettings, jobSettings } from '@/lib/ai-settings';
import { Activity, useCallback, useEffect, useRef, useState } from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';
import { CampaignHistory, GenerationOptions, JobStatus } from '@/components/ControlSidebar';
import { AssetLibrary, Storyboard } from '@/components/Storyboard';
import { FinalsStoryboard } from '@/components/FinalsStoryboard';
import { VolcLiveStage } from '@/components/VolcLiveStage';
import { LiveSlicer } from '@/components/LiveSlicer';
import { ReviewStage } from '@/components/ReviewStage';
import { SidebarProvider } from '@/components/ui/sidebar';
import { ApiSettings } from '@/components/ApiSettings';
import { AssetTabs, StudioSidebar, WorkspaceBar, currentView, isAssetView } from '@/components/StudioHeader';
import { StudioOffline } from '@/components/StudioOffline';
import { Alert, AlertAction, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import {
  fetchCampaignDetail,
  fetchHealth,
  fetchJobStatus,
  fetchOverview,
  providerSettings,
  renderChat,
  type ProviderStatus,
  startBoardJob,
  startGenerateJob,
  startRecomposeJob,
} from '@/lib/api';
import { isStudioOfflineError, resumableJobId, type StudioLink } from '@/lib/studio-status';
import type { BoardCommand, CampaignDetail, OverviewPayload, StudioJob } from '@/types/studio';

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
  const [clip, setClip] = useState<{ id: number; state?: ChatState }>({ id: 0 });
  const [videoPlatforms, setVideoPlatforms] = useState<string[]>(['douyin']);
  const [avatarProvider, setAvatarProvider] = useState('minimax');
  const [settings, setSettings] = useState(initialSettings);
  const [savedProviders, setSavedProviders] = useState<ProviderStatus | null>(null);
  const [providerError, setProviderError] = useState('');
  const localSettings = overview?.capabilities.local_chat === true;
  const studioToken = settings.token.trim();
  useEffect(() => {
    let active = true;
    setSavedProviders(null);
    setProviderError('');
    if (localSettings) providerSettings(studioToken).then(status => {
      if (active) setSavedProviders(status);
    }).catch((error: Error) => { if (active) setProviderError(error.message); });
    return () => { active = false; };
  }, [localSettings, studioToken]);
  const initializedEngine = useRef(false);
  const [submitting, setSubmitting] = useState(false);
  const [voiceId, setVoiceId] = useState('warm_bestie');

  const [activeCampaign, setActiveCampaign] = useState<CampaignDetail | null>(null);
  const [activePlatform, setActivePlatform] = useState('douyin');
  const [view, setView] = useState(currentView);
  useEffect(() => {
    const sync = () => {
      setView(currentView());
      window.scrollTo(0, 0);
    };
    window.addEventListener('hashchange', sync);
    return () => window.removeEventListener('hashchange', sync);
  }, []);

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
        if (!initializedEngine.current) {
          initializedEngine.current = true;
          if (ov.capabilities.macos) {
            setSettings(prev => ({ ...prev, macLocal: true, macEngine: ov.capabilities.macos_provider ?? 'wav2lip' }));
          }
        }
        setOverview(ov);
        if (!window.location.hash && ov.capabilities.local_chat && ov.library) {
          window.location.replace('#chat');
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
    [loadCampaign, markStudioOffline],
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
          if (job.kind === 'chat' && job.status !== 'running') sessionStorage.removeItem(CHAT_JOB);
          if (job.status === 'completed') {
            stopPolling();
            if (job.kind === 'board' && job.result?.campaign_id) {
              await loadCampaign(job.result.campaign_id, job.result.platform);
            } else {
              await loadStudio(job.result?.campaign_id);
              if (['create', 'chat'].includes(currentView()) || (job.kind === 'chat' && currentView() === 'clip')) {
                window.location.hash = 'review';
              }
            }
            return;
          }
          if (job.status === 'failed') {
            stopPolling();
            if (job.kind === 'chat' && job.result?.campaign_id) await loadStudio(job.result.campaign_id);
            return;
          }
          pollTimerRef.current = window.setTimeout(tick, 2200);
        } catch (error) {
          stopPolling();
          if (isStudioOfflineError(error)) {
            markStudioOffline();
            return;
          }
          const lostChat = sessionStorage.getItem(CHAT_JOB) === jobId;
          if (lostChat) sessionStorage.removeItem(CHAT_JOB);
          setActiveJob((prev) =>
            prev
              ? {
                  ...prev,
                  status: 'failed',
                  note: lostChat ? '无法恢复出片任务，请先查看历史批次，草稿仍可继续编辑' : '查询任务状态失败',
                  error: error instanceof Error ? error.message : '网络异常',
                }
              : null,
          );
        }
      };
      void tick();
    },
    [loadCampaign, loadStudio, markStudioOffline, stopPolling],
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

  useEffect(() => {
    if (!overview?.capabilities.local_chat || activeJobRef.current) return;
    const id = sessionStorage.getItem(CHAT_JOB);
    if (!id || !/^[0-9a-f]{10}$/.test(id)) return;
    setActiveJob({ job_id: id, kind: 'chat', status: 'running', created_at: Date.now() / 1000,
      note: '正在恢复本机出片任务…', result: null, error: null });
    pollJob(id);
  }, [overview, pollJob]);

  const handleChatRender = async (payload: ChatRender) => {
    if (submitting || activeJobRef.current?.status === 'running') return;
    setSubmitting(true);
    try {
      const job = await renderChat(payload, settings.token.trim());
      setActiveJob(job);
      sessionStorage.setItem(CHAT_JOB, job.job_id);
      pollJob(job.job_id);
    } catch (error) {
      setActiveJob({ job_id: 'error', kind: 'chat', status: 'failed', created_at: Date.now() / 1000,
        note: '对话出片未启动', result: null, error: error instanceof Error ? error.message : '请稍后再试' });
    } finally { setSubmitting(false); }
  };

  const handleTogglePlatform = (platform: string) => {
    setVideoPlatforms((prev) => {
      if (prev.includes(platform)) {
        return prev.length > 1 ? prev.filter((item) => item !== platform) : prev;
      }
      return [...prev, platform];
    });
  };

  const handleGenerate = async (draft: Draft) => {
    if (studioLink !== 'online') return;
    try {
      setSubmitting(true);
      const job = await startGenerateJob({
        draft,
        topic_id: draft.topic_id ?? null,
        custom_brief: draft.custom_brief ?? null,
        video_platforms: videoPlatforms.length > 0 ? videoPlatforms : ['douyin'],
        avatar_provider: settings.macLocal ? settings.macEngine : avatarProvider,
        skip_video: settings.skip,
        ai: jobSettings({ ...settings, copy_provider: 'template' }, avatarProvider),
        voice_id: settings.speech === 'edge_tts' ? settings.edgeVoice : settings.macLocal ? 'Tingting' : voiceId,
        cinematic_edit: true,
      }, settings.token.trim());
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
    } finally {
      setSubmitting(false);
    }
  };

  const handleRecompose = async (redriveAvatar: boolean) => {
    if (!activeCampaign) return;
    try {
      const job = await startRecomposeJob({
        campaign_id: activeCampaign.campaign_id,
        redrive_avatar: redriveAvatar,
      }, settings.token.trim());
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

  const handleBoard = async (command: BoardCommand) => {
    if (!activeCampaign) return;
    setSubmitting(true);
    try {
      const { minimax_key, speech_model, region } = settings;
      const job = await startBoardJob({
        ...command, campaign_id: activeCampaign.campaign_id, platform: activePlatform,
        ai: command.operation === 'speech' ? { minimax_key, speech_model, region } : undefined,
      }, settings.token.trim());
      setActiveJob(job);
      pollJob(job.job_id);
    } catch (error) {
      if (isStudioOfflineError(error)) return markStudioOffline();
      setActiveJob({ job_id: 'error', kind: 'board', status: 'failed', created_at: Date.now() / 1000,
        note: '分镜任务启动失败', result: null, error: error instanceof Error ? error.message : '未知错误' });
    } finally {
      setSubmitting(false);
    }
  };

  const isJobRunning = submitting || activeJob?.status === 'running';

  const openCampaign = async (id: string) => {
    try {
      await loadCampaign(id);
      window.location.hash = 'review';
    } catch (error) {
      if (isStudioOfflineError(error)) return markStudioOffline();
      setLoadError(error instanceof Error ? error.message : '加载工坊数据失败');
    }
  };

  const isChatWorkspace =
    view === 'clip' && !loading && studioLink === 'online' && Boolean(overview?.capabilities.local_chat && overview.library);

  return (
    <SidebarProvider className="bg-muted/40 text-foreground" style={{ '--sidebar-width': '14.5rem', '--sidebar-width-icon': '4rem' } as React.CSSProperties}>
      <StudioSidebar view={view} overview={overview} />
      <div className={isChatWorkspace ? 'flex h-dvh min-w-0 flex-1 flex-col overflow-hidden bg-background' : 'min-w-0 flex-1'}>
        <WorkspaceBar overview={overview} view={view} studioLink={studioLink} theme={theme}
          onToggleTheme={() => setTheme(prev => prev === 'dark' ? 'light' : 'dark')} />
        {overview?.capabilities.local_chat && overview.library && (
          <Activity mode={isChatWorkspace ? 'visible' : 'hidden'}>
            <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
              <ChatStudio key={clip.id} initialClip={clip.state}
                assets={overview.library}
                portrait={overview.persona.portrait_url}
                personaName={overview.persona.name}
                token={settings.token.trim()}
                previewSupported={overview.capabilities.chat_preview === true}
                streamSupported={overview.capabilities.chat_stream === true}
                workspaceSupported={overview.capabilities.chat_workspace === true}
                historySupported={overview.capabilities.chat_history === true}
                workspaceName={overview.capabilities.workspace_name ?? ''}
                macos={!!overview.capabilities.macos}
                busy={isJobRunning}
                activeJob={activeJob}
                campaign={activeCampaign}
                campaigns={overview.campaigns}
                activePlatform={activePlatform}
                savedProviders={savedProviders}
                onRender={handleChatRender}
              />
            </div>
          </Activity>
        )}
        <main className={isChatWorkspace ? 'hidden' : 'mx-auto max-w-[1440px] space-y-5 p-4 sm:p-6 xl:p-8'}>
          {loadError && <Alert variant="error">
            <AlertCircle className="size-4" />
            <AlertTitle>工坊数据加载失败</AlertTitle>
            <AlertDescription>{loadError}</AlertDescription>
            <AlertAction><Button variant="outline" size="xs" onClick={() => void loadStudio()}><RefreshCw />重试</Button></AlertAction>
          </Alert>}
          {loading ? <Skeleton className="h-96 w-full rounded-xl" /> : studioLink === 'offline' ? (
            <StudioOffline onRetry={() => { setStudioLink('checking'); setLoading(true); void loadStudio(); }} />
          ) : overview && <>
            {activeJob && <JobStatus activeJob={activeJob} />}
            {view === 'clip' && !isChatWorkspace && <p>单片精剪仅在本机工坊开放。<a href="#chat" className="underline">返回六端稿</a></p>}
            <Activity mode={view === 'chat' || view === 'create' ? 'visible' : 'hidden'}>
              <CampaignStudio overview={overview} settings={settings} busy={isJobRunning}
                onClip={seed => { setClip(prev => ({ id: prev.id + 1, state: seed })); window.location.hash = 'clip'; }}
                options={draft => <GenerationOptions
                videoPlatforms={videoPlatforms} onTogglePlatform={handleTogglePlatform}
              macos={!!overview.capabilities.macos} settings={settings} onSettings={setSettings}
              avatarProvider={avatarProvider} onChangeAvatarProvider={setAvatarProvider}
              voiceId={voiceId} onChangeVoiceId={setVoiceId}
                onGenerate={() => void handleGenerate(draft)} isJobRunning={isJobRunning}
              />} />
            </Activity>
            {view === 'volc' && (
              <VolcLiveStage
                token={settings.token.trim()}
                portraitUrl={overview.persona.portrait_url}
                keySaved={Boolean(savedProviders?.volc)}
                aiSettings={{
                  copy_provider: settings.copy_provider,
                  copy_key: settings.copy_key,
                  copy_model: settings.copy_model,
                  copy_api: settings.copy_api,
                }}
                onOpenSettings={() => { window.location.hash = 'settings'; }}
              />
            )}
            {view === 'live' && (
              <LiveSlicer
                token={settings.token.trim()}
                aiSettings={{
                  copy_provider: settings.copy_provider,
                  copy_api: settings.copy_api,
                  copy_model: settings.copy_model,
                  copy_key: settings.copy_key,
                }}
                savedOpenrouter={{
                  configured: savedProviders?.openrouter === true,
                  model: savedProviders?.openrouter_model ?? '',
                }}
                onOpenSettings={() => { window.location.hash = 'settings'; }}
                onSelectCampaign={openCampaign}
              />
            )}
            {view === 'history' && (overview.finals || overview.capabilities.showcase_url) && (
              <div className="flex flex-wrap items-center gap-4 text-sm">
                {overview.finals && <a href="#finals" className="font-medium text-primary hover:underline">查看决赛主片《这一手，你先》</a>}
                {overview.capabilities.showcase_url && <a href="#showcase" className="font-medium text-primary hover:underline">播放精选作品 · 衢有礼路演样片（60 秒）</a>}
              </div>
            )}
            {(view === 'review' || view === 'board') && (
              <nav aria-label="作品操作" className="flex items-center gap-4 text-sm">
                <a href="#history" className="text-muted-foreground hover:underline">返回作品列表</a>
                {view === 'board' && activeCampaign && <a href="#review" className="hover:underline">查看作品</a>}
                {view === 'review' && overview.library && activeCampaign && Object.values(activeCampaign.platforms).some(asset => asset.board) && (
                  <a href="#board" className="font-medium text-primary hover:underline">编辑分镜</a>
                )}
              </nav>
            )}
            {view === 'history' && <CampaignHistory campaigns={overview.campaigns}
              activeCampaignId={activeCampaign?.campaign_id ?? null} onSelectCampaign={openCampaign}
              onDeleted={(id) => {
                setOverview(prev => prev && { ...prev, campaigns: prev.campaigns.filter(c => c.campaign_id !== id) });
                setActiveCampaign(prev => prev?.campaign_id === id ? null : prev);
              }} />}
            {view === 'settings' && <ApiSettings settings={settings} onChange={setSettings} engine={avatarProvider}
              localSettings={localSettings} savedProviders={savedProviders} providerError={providerError}
              onSavedProviders={setSavedProviders} />}
            {isAssetView(view) && (
              <AssetTabs view={view}>
                {overview.library ? <AssetLibrary view={view} assets={overview.library}
                  persona={overview.persona} voice={voiceId} onVoice={setVoiceId}
                  richPersona={overview.rich_persona}
                  onImportClip={seed => { setClip(prev => ({ id: prev.id + 1, state: seed })); window.location.hash = 'clip'; }} /> : (
                  <p className="py-12 text-center text-sm">当前工坊暂无对应素材。
                    <a className="ml-2 underline" href="#create">去六端策划</a></p>
                )}
              </AssetTabs>
            )}
            {view === 'finals' && overview.library && (
              <>
                <nav aria-label="决赛主片操作" className="flex items-center gap-4 text-sm">
                  <a href="#history" className="text-muted-foreground hover:underline">返回作品列表</a>
                </nav>
                <FinalsStoryboard
                  finals={overview.finals}
                  assets={overview.library}
                  onImportClip={seed => { setClip(prev => ({ id: prev.id + 1, state: seed })); window.location.hash = 'clip'; }}
                />
              </>
            )}
            {overview.library && activeCampaign && (
              <Activity mode={view === 'board' ? 'visible' : 'hidden'}>
                <Storyboard assets={overview.library} campaign={activeCampaign} platform={activePlatform}
                  onPlatform={setActivePlatform} run={handleBoard} busy={isJobRunning} />
              </Activity>
            )}
            {((view === 'board' && (!overview.library || !activeCampaign))
              || (view === 'showcase' && !overview.capabilities.showcase_url)
              || (view === 'finals' && !overview.library)) && (
              <p className="py-12 text-center text-sm">{view === 'board' && !activeCampaign ? '请先生成作品，再编辑分镜。' : view === 'finals' ? '当前工坊暂无决赛主片素材。' : '当前工坊暂无对应素材。'}
                <a className="ml-2 underline" href="#create">去六端策划</a></p>
            )}
            {(view === 'review' || (view === 'showcase' && overview.capabilities.showcase_url)) && <ReviewStage
              campaign={activeCampaign} activePlatform={activePlatform} onSelectPlatform={setActivePlatform}
              showcaseActive={view === 'showcase'} showcaseUrl={overview.capabilities.showcase_url}
              onExitShowcase={() => { window.location.hash = 'history'; }}
              onRecompose={handleRecompose} isJobRunning={isJobRunning} token={settings.token.trim()}
            />}
          </>}
        </main>
      </div>
    </SidebarProvider>
  );
}
