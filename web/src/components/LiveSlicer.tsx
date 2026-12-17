import { useEffect, useMemo, useRef, useState } from 'react';
import type { ChangeEvent, MouseEvent } from 'react';
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronUp,
  Clapperboard,
  Copy,
  Download,
  ExternalLink,
  FileText,
  Film,
  Image as ImageIcon,
  Layers,
  Pause,
  Play,
  RefreshCw,
  Scissors,
  Sparkles,
  Subtitles,
  Upload,
  Wand2,
} from 'lucide-react';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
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
import { Checkbox } from '@/components/ui/checkbox';
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty';
import { Frame, FramePanel } from '@/components/ui/frame';
import { Input } from '@/components/ui/input';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Switch } from '@/components/ui/switch';
import { Textarea } from '@/components/ui/textarea';
import {
  DEMO_LIVE_SOURCE_ID,
  analyzeLiveSource,
  buildAnalyzePayload,
  buildSliceCopyText,
  clampSliceRange,
  exportLiveSlices,
  fetchLiveSources,
  formatClockMs,
  pickAutoLoadDemoSourceId,
  scoreTone,
  uploadLiveSource,
  validateSliceSelection,
  type ExportedLiveSlice,
  type LiveAiConfig,
  type LiveAiRerankMode,
  type LiveAnalyzeResult,
  type LiveAspectMode,
  type LiveExportResult,
  type LiveSliceCandidate,
  type LiveSource,
} from '@/lib/live-slicer';

export interface LiveSlicerProps {
  token: string;
  aiSettings?: LiveAiConfig;
  /** OpenRouter key saved on this Mac through the settings page (never sent from the browser). */
  savedOpenrouter?: { configured: boolean; model: string };
  onOpenSettings?: () => void;
  onSelectCampaign?: (campaignId: string) => void;
}

const PLATFORM_LABELS: Record<string, string> = {
  douyin: '抖音',
  xiaohongshu: '小红书',
  shipinhao: '视频号',
};

const TIMELINE_SWATCHES = [
  'bg-[#1C3D3A] dark:bg-emerald-500/80',
  'bg-[#B83B2A] dark:bg-rose-500/80',
  'bg-[#C99A4E] dark:bg-amber-400/85',
  'bg-[#2B635D] dark:bg-teal-400/80',
  'bg-indigo-600/85 dark:bg-indigo-400/80',
  'bg-sky-700/85 dark:bg-sky-400/80',
];

const TARGET_COUNT_OPTIONS = [3, 4, 6];

export function LiveSlicer({ token, aiSettings, savedOpenrouter, onOpenSettings, onSelectCampaign }: LiveSlicerProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const mountedRef = useRef(true);
  const analyzingRef = useRef(false);
  const autoLoadedRef = useRef(false);

  const [sources, setSources] = useState<LiveSource[]>([]);
  const [loadingSources, setLoadingSources] = useState(true);
  const [selectedSourceId, setSelectedSourceId] = useState<string>(DEMO_LIVE_SOURCE_ID);
  const [targetCount, setTargetCount] = useState<number>(4);
  const [aiRerank, setAiRerank] = useState<LiveAiRerankMode>('rules');
  const hasFormKey = Boolean(aiSettings?.copy_key.trim() && aiSettings.copy_provider === 'openrouter');
  const aiReady = hasFormKey || Boolean(savedOpenrouter?.configured);
  const aiModelLabel = hasFormKey
    ? aiSettings?.copy_model || 'OpenRouter 默认（z-ai/glm-5.3-flash）'
    : savedOpenrouter?.model || 'OpenRouter 默认（z-ai/glm-5.3-flash）';

  const [analyzing, setAnalyzing] = useState(false);
  const [analysis, setAnalysis] = useState<LiveAnalyzeResult | null>(null);
  const [editableSlices, setEditableSlices] = useState<LiveSliceCandidate[]>([]);
  const [selectedIds, setSelectedIds] = useState<Record<string, boolean>>({});

  // 播放器与片段试看状态
  const [currentTimeMs, setCurrentTimeMs] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [activeSliceId, setActiveSliceId] = useState<string | null>(null);
  const [segmentLockId, setSegmentLockId] = useState<string | null>(null);

  // 上传折叠面板状态
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadTitle, setUploadTitle] = useState('');
  const [uploadSrtText, setUploadSrtText] = useState('');
  const [uploading, setUploading] = useState(false);

  // 导出选项与结果
  const [aspectMode, setAspectMode] = useState<LiveAspectMode>('9:16');
  const [burnTitleBar, setBurnTitleBar] = useState(true);
  const [burnSubtitles, setBurnSubtitles] = useState(true);
  const [generateCover, setGenerateCover] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [exportResult, setExportResult] = useState<LiveExportResult | null>(null);
  const [playingExportId, setPlayingExportId] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const [error, setError] = useState('');
  const [statusNote, setStatusNote] = useState('');

  const loadSources = async (): Promise<LiveSource[] | null> => {
    setLoadingSources(true);
    try {
      const list = await fetchLiveSources();
      if (!mountedRef.current) return null;
      setSources(list);
      if (list.length > 0 && !list.some((item) => item.source_id === selectedSourceId)) {
        setSelectedSourceId(list[0].source_id);
      }
      return list;
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : '加载片源列表失败。');
      }
      return null;
    } finally {
      if (mountedRef.current) {
        setLoadingSources(false);
      }
    }
  };

  const selectedSource = useMemo(
    () => sources.find((s) => s.source_id === selectedSourceId) ?? analysis?.source ?? null,
    [sources, selectedSourceId, analysis],
  );

  const activeSlice = useMemo(
    () => editableSlices.find((item) => item.slice_id === activeSliceId) ?? null,
    [editableSlices, activeSliceId],
  );

  const segmentLockSlice = useMemo(
    () => editableSlices.find((item) => item.slice_id === segmentLockId) ?? null,
    [editableSlices, segmentLockId],
  );

  const checkedSlices = useMemo(
    () => editableSlices.filter((item) => selectedIds[item.slice_id]),
    [editableSlices, selectedIds],
  );

  const durationMs = analysis?.duration_ms ?? selectedSource?.duration_ms ?? 0;

  const activeCue = useMemo(() => {
    if (!analysis?.cues?.length) return null;
    return (
      analysis.cues.find(
        (cue) => currentTimeMs >= cue.start_ms && currentTimeMs <= cue.end_ms + 120,
      ) ?? null
    );
  }, [analysis, currentTimeMs]);

  const validation = useMemo(
    () => validateSliceSelection(checkedSlices, durationMs),
    [checkedSlices, durationMs],
  );

  const runAnalyze = async (sourceId: string, count: number = targetCount) => {
    if (analyzingRef.current) return;
    analyzingRef.current = true;
    setError('');
    const useAi = aiRerank === 'model' && aiReady;
    setStatusNote(
      sourceId === DEMO_LIVE_SOURCE_ID
        ? useAi
          ? '正在准备演示回放，并用 OpenRouter 大模型复评高光（首次自动合成约需 5 秒）…'
          : '正在准备演示回放并执行 AI 文旅高光分析（首次自动合成约需 5 秒）…'
        : useAi
          ? '正在解析字幕，并用 OpenRouter 大模型复评高光切片…'
          : '正在解析字幕与画面节奏，挖掘高光切片…',
    );
    setAnalyzing(true);
    setExportResult(null);
    setPlayingExportId(null);
    setSegmentLockId(null);
    setActiveSliceId(null);

    try {
      const result = await analyzeLiveSource(
        buildAnalyzePayload(sourceId, count, aiRerank, hasFormKey ? aiSettings : undefined),
        token,
      );
      if (!mountedRef.current) return;
      setSelectedSourceId(sourceId);
      setAnalysis(result);
      setEditableSlices(result.slices);
      const initialChecked: Record<string, boolean> = {};
      for (const item of result.slices) {
        initialChecked[item.slice_id] = true;
      }
      setSelectedIds(initialChecked);
      if (result.slices[0]) {
        setActiveSliceId(result.slices[0].slice_id);
      }
      setSources((prev) => {
        const exists = prev.some((s) => s.source_id === result.source.source_id);
        if (!exists) return [result.source, ...prev];
        return prev.map((s) => (s.source_id === result.source.source_id ? result.source : s));
      });
      const ai = result.ai_rerank;
      const aiNote =
        ai?.status === 'model'
          ? `大模型（${ai.model}）已复评 ${ai.scored} 个候选窗口`
          : useAi
            ? `大模型复评未生效，已用本地规则：${ai?.error || '未知原因'}`
            : '';
      setStatusNote(
        `分析完成：识别 ${result.slices.length} 条高光切片${result.has_subtitles ? `（基于 ${result.subtitle_count} 条字幕）` : '（音频停顿智能切分）'}${aiNote ? `，${aiNote}` : ''}。`,
      );
      if (useAi && ai?.status !== 'model') {
        setError(`AI 高光复评已回退为本地规则：${ai?.error || '未知原因'}`);
      }
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : 'AI 高光分析失败，请重试。');
        setStatusNote('');
      }
    } finally {
      analyzingRef.current = false;
      if (mountedRef.current) {
        setAnalyzing(false);
      }
    }
  };

  useEffect(() => {
    mountedRef.current = true;
    if (!autoLoadedRef.current) {
      autoLoadedRef.current = true;
      void (async () => {
        const list = await loadSources();
        if (!mountedRef.current || !list) return;
        const demoId = pickAutoLoadDemoSourceId(list);
        if (demoId) {
          await runAnalyze(demoId, targetCount);
        }
      })();
    }
    return () => {
      mountedRef.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleUploadSrtFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    setUploadSrtText(text);
  };

  const handleUploadSubmit = async () => {
    if (!uploadFile || uploading) return;
    setUploading(true);
    setError('');
    setStatusNote('正在上传视频并提取画面与字幕信息…');
    try {
      const created = await uploadLiveSource(uploadFile, uploadSrtText, uploadTitle, token);
      setSources((prev) => [created, ...prev.filter((s) => s.source_id !== created.source_id)]);
      setSelectedSourceId(created.source_id);
      setUploadOpen(false);
      setUploadFile(null);
      setUploadTitle('');
      setUploadSrtText('');
      setUploading(false);
      await runAnalyze(created.source_id, targetCount);
    } catch (err) {
      setError(err instanceof Error ? err.message : '视频上传失败，请检查文件格式与大小。');
      setStatusNote('');
      setUploading(false);
    }
  };

  const playSlicePreview = (slice: LiveSliceCandidate) => {
    const video = videoRef.current;
    setActiveSliceId(slice.slice_id);
    setSegmentLockId(slice.slice_id);
    if (!video) return;
    video.currentTime = slice.start_ms / 1000;
    setCurrentTimeMs(slice.start_ms);
    void video.play().catch(() => {
      // 浏览器阻止自动播放时保留已定位的帧
    });
  };

  const handleFullPlaybackToggle = () => {
    const video = videoRef.current;
    if (!video) return;
    setSegmentLockId(null);
    if (video.paused) {
      void video.play().catch(() => {});
    } else {
      video.pause();
    }
  };

  const handleVideoTimeUpdate = () => {
    const video = videoRef.current;
    if (!video) return;
    const ms = Math.round(video.currentTime * 1000);
    setCurrentTimeMs(ms);
    if (segmentLockSlice && ms >= segmentLockSlice.end_ms) {
      video.pause();
      video.currentTime = segmentLockSlice.end_ms / 1000;
      setIsPlaying(false);
      setSegmentLockId(null);
    }
  };

  const handleTimelineSeek = (event: MouseEvent<HTMLDivElement>) => {
    if (!durationMs || !videoRef.current) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / Math.max(1, rect.width)));
    const targetMs = Math.round(ratio * durationMs);
    setSegmentLockId(null);
    videoRef.current.currentTime = targetMs / 1000;
    setCurrentTimeMs(targetMs);
  };

  const updateSliceField = (
    sliceId: string,
    updater: (prev: LiveSliceCandidate) => LiveSliceCandidate,
  ) => {
    setEditableSlices((prev) =>
      prev.map((item) => (item.slice_id === sliceId ? updater(item) : item)),
    );
  };

  const nudgeSliceEdge = (sliceId: string, edge: 'start' | 'end', deltaMs: number) => {
    updateSliceField(sliceId, (item) => {
      const nextStart = edge === 'start' ? item.start_ms + deltaMs : item.start_ms;
      const nextEnd = edge === 'end' ? item.end_ms + deltaMs : item.end_ms;
      const [clampedStart, clampedEnd] = clampSliceRange(nextStart, nextEnd, durationMs);
      return {
        ...item,
        start_ms: clampedStart,
        end_ms: clampedEnd,
        duration_sec: Number(((clampedEnd - clampedStart) / 1000).toFixed(2)),
        cover_time_ms: clampedStart + Math.round((clampedEnd - clampedStart) * 0.42),
      };
    });
  };

  const toggleAllSelection = (checked: boolean) => {
    const next: Record<string, boolean> = {};
    for (const item of editableSlices) {
      next[item.slice_id] = checked;
    }
    setSelectedIds(next);
  };

  const handleBatchExport = async () => {
    if (exporting || !analysis) return;
    if (!validation.valid) {
      setError(validation.error || '请检查切片参数。');
      return;
    }
    setError('');
    setExporting(true);
    setPlayingExportId(null);
    setStatusNote(
      `正在批量渲染 ${checkedSlices.length} 条引流切片（${aspectMode === '9:16' ? '9:16 竖屏虚化构图' : '保持原画幅'}）…`,
    );

    try {
      const result = await exportLiveSlices(
        {
          source_id: analysis.source.source_id,
          aspect_mode: aspectMode,
          burn_title_bar: burnTitleBar,
          burn_subtitles: burnSubtitles,
          generate_cover: generateCover,
          show_disclosure: burnSubtitles,
          slices: checkedSlices.map((item) => ({
            slice_id: item.slice_id,
            start_ms: item.start_ms,
            end_ms: item.end_ms,
            hook_title: item.hook_title.trim(),
            category: item.category,
            hashtags: item.hashtags,
            copy_caption: item.copy_caption,
            cover_time_ms: item.cover_time_ms,
          })),
        },
        token,
      );
      setExportResult(result);
      setStatusNote(`批量导出完成：共生成 ${result.total_exported} 条成品引流切片与配套封面。`);
    } catch (err) {
      setError(err instanceof Error ? err.message : '批量导出切片失败，请稍后重试。');
      setStatusNote('');
    } finally {
      setExporting(false);
    }
  };

  const handleCopyCaption = async (slice: ExportedLiveSlice) => {
    const text = buildSliceCopyText(slice);
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(slice.slice_id);
      window.setTimeout(() => {
        setCopiedId((prev) => (prev === slice.slice_id ? null : prev));
      }, 2000);
    } catch {
      setError('剪贴板写入失败，请手动选中复制。');
    }
  };

  const demoSource = sources.find((s) => s.source_id === DEMO_LIVE_SOURCE_ID);
  const videoUrl = analysis?.source.video_url || selectedSource?.video_url || '';
  const playheadPct = durationMs > 0 ? Math.min(100, (currentTimeMs / durationMs) * 100) : 0;

  return (
    <section className="space-y-6" aria-label="AI 直播切片工坊">
      {/* 1. 顶部片源选择栏 */}
      <Frame>
        <FramePanel className="space-y-4">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <Scissors className="size-4 text-[#B83B2A] dark:text-amber-400" />
                <h2 className="text-lg font-semibold tracking-tight">AI 直播切片工坊</h2>
              </div>
              <p className="text-sm text-muted-foreground">
                导入文旅直播回放或已有成片，自动识别水亭门、鲜辣美食、南孔围棋等高光瞬间，一键批量导出 9:16 国风引流切片与封面。
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                loading={analyzing && selectedSourceId === DEMO_LIVE_SOURCE_ID}
                disabled={analyzing || uploading || (demoSource != null && !demoSource.available)}
                className="bg-[#1C3D3A] text-[#F7F3EA] hover:bg-[#15312E] dark:bg-emerald-600 dark:text-white dark:hover:bg-emerald-500"
                onClick={() => void runAnalyze(DEMO_LIVE_SOURCE_ID, targetCount)}
              >
                <Sparkles className="size-4" />
                一键体验：小礼水亭门夜游直播回放（演示样片）
              </Button>

              <Button
                size="sm"
                variant="outline"
                onClick={() => setUploadOpen((prev) => !prev)}
              >
                <Upload className="size-4" />
                上传本地回放
                {uploadOpen ? <ChevronUp className="size-3.5" /> : <ChevronDown className="size-3.5" />}
              </Button>
            </div>
          </div>

          <div className="flex flex-col gap-3 border-t pt-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-1 flex-wrap items-center gap-2">
              <label htmlFor="live-source-select" className="text-xs font-medium text-muted-foreground">
                当前片源
              </label>
              <select
                id="live-source-select"
                value={selectedSourceId}
                disabled={loadingSources || analyzing}
                onChange={(e) => setSelectedSourceId(e.target.value)}
                className="h-8.5 min-w-[260px] flex-1 rounded-lg border bg-background px-3 text-sm text-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring sm:max-w-md"
              >
                {sources.map((src) => (
                  <option key={src.source_id} value={src.source_id} disabled={!src.available}>
                    {src.title}
                    {src.duration_ms > 0 ? ` · ${Math.round(src.duration_ms / 1000)}s` : ''}
                    {!src.available ? '（素材缺失）' : ''}
                  </option>
                ))}
              </select>

              <div className="flex items-center gap-1 rounded-lg border bg-muted/40 p-0.5">
                <span className="px-2 text-xs text-muted-foreground">切片数</span>
                {TARGET_COUNT_OPTIONS.map((count) => (
                  <button
                    key={count}
                    type="button"
                    onClick={() => setTargetCount(count)}
                    className={`rounded-md px-2 py-1 text-xs font-medium transition-colors ${
                      targetCount === count
                        ? 'bg-background text-foreground shadow-xs'
                        : 'text-muted-foreground hover:text-foreground'
                    }`}
                  >
                    {count}条
                  </button>
                ))}
              </div>

              <div className="flex items-center gap-1 rounded-lg border bg-muted/40 p-0.5">
                <span className="px-2 text-xs text-muted-foreground">高光评分</span>
                <button
                  type="button"
                  title="仅用本地关键词规则打分，完全离线"
                  onClick={() => setAiRerank('rules')}
                  className={`rounded-md px-2 py-1 text-xs font-medium transition-colors ${
                    aiRerank === 'rules'
                      ? 'bg-background text-foreground shadow-xs'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  本地规则
                </button>
                <button
                  type="button"
                  disabled={!aiReady}
                  title={
                    aiReady
                      ? `用 OpenRouter（${aiModelLabel}）复评候选窗口`
                      : '请先在设置页填写并保存 OpenRouter 密钥'
                  }
                  onClick={() => setAiRerank('model')}
                  className={`flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-45 ${
                    aiRerank === 'model'
                      ? 'bg-background text-foreground shadow-xs'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  <Sparkles className="size-3" />
                  AI 复评
                </button>
              </div>

              {aiRerank === 'model' ? (
                <span className="text-[11px] text-muted-foreground">
                  模型：{aiModelLabel}{!hasFormKey ? ' · 使用本机已保存密钥' : ''}
                </span>
              ) : null}
              {!aiReady && onOpenSettings ? (
                <button
                  type="button"
                  onClick={onOpenSettings}
                  className="text-[11px] text-primary underline-offset-2 hover:underline"
                >
                  配置 OpenRouter 密钥
                </button>
              ) : null}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {selectedSource?.campaign_id && onSelectCampaign ? (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => onSelectCampaign(selectedSource.campaign_id!)}
                >
                  <ExternalLink className="size-3.5" />
                  查看原作品
                </Button>
              ) : null}

              <Button
                size="sm"
                variant="outline"
                disabled={loadingSources || analyzing}
                onClick={() => void loadSources()}
              >
                <RefreshCw className={`size-3.5 ${loadingSources ? 'animate-spin' : ''}`} />
                刷新片源
              </Button>

              <Button
                size="sm"
                variant="secondary"
                loading={analyzing}
                disabled={!selectedSourceId || analyzing || uploading}
                onClick={() => void runAnalyze(selectedSourceId, targetCount)}
              >
                <Wand2 className="size-3.5" />
                AI 挖掘高光
              </Button>
            </div>
          </div>

          {/* 本地上传折叠面板 */}
          {uploadOpen ? (
            <div className="space-y-3 rounded-xl border border-dashed bg-muted/25 p-4">
              <div className="grid gap-3 md:grid-cols-2">
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-foreground">
                    选择直播回放视频（MP4 / MOV / M4V，上限 200MB）
                  </label>
                  <input
                    type="file"
                    accept=".mp4,.mov,.m4v,video/mp4,video/quicktime"
                    onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
                    className="block w-full rounded-lg border bg-background px-3 py-1.5 text-sm file:mr-3 file:rounded-md file:border-0 file:bg-muted file:px-2.5 file:py-1 file:text-xs file:font-medium"
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-foreground">回放标题（可选）</label>
                  <Input
                    size="sm"
                    placeholder="如：烂柯山周末实景带逛回放"
                    value={uploadTitle}
                    onChange={(e) => setUploadTitle(e.target.value)}
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-medium text-foreground">
                    配套 SRT 字幕（可选，留空将自动读取视频内嵌字幕或按音频停顿切分）
                  </label>
                  <label className="cursor-pointer text-xs font-medium text-primary underline">
                    导入 .srt 文件
                    <input
                      type="file"
                      accept=".srt,text/plain"
                      className="sr-only"
                      onChange={(e) => void handleUploadSrtFile(e)}
                    />
                  </label>
                </div>
                <Textarea
                  size="sm"
                  rows={3}
                  placeholder="可粘贴标准 SRT 字幕内容…"
                  value={uploadSrtText}
                  onChange={(e) => setUploadSrtText(e.target.value)}
                />
              </div>

              <div className="flex items-center justify-end gap-2">
                <Button size="sm" variant="ghost" onClick={() => setUploadOpen(false)}>
                  取消
                </Button>
                <Button
                  size="sm"
                  loading={uploading}
                  disabled={!uploadFile || uploading}
                  onClick={() => void handleUploadSubmit()}
                >
                  <Upload className="size-3.5" />
                  上传并立即分析
                </Button>
              </div>
            </div>
          ) : null}

          {error ? (
            <Alert variant="error">
              <AlertCircle className="size-4" />
              <AlertTitle>操作提示</AlertTitle>
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : null}

          {statusNote && !error ? (
            <p role="status" className="text-xs font-medium text-muted-foreground">
              {statusNote}
            </p>
          ) : null}
        </FramePanel>
      </Frame>

      {/* 2. 主工作区：左预览 + 右高光切片队列 */}
      {!analysis ? (
        <Frame>
          <FramePanel className="py-12">
            <Empty>
              <EmptyHeader>
                <EmptyMedia variant="icon">
                  <Clapperboard className="size-5" />
                </EmptyMedia>
                <EmptyTitle>
                  {loadingSources || analyzing ? '正在自动加载演示样片…' : '尚未加载直播高光分析'}
                </EmptyTitle>
                <EmptyDescription>
                  {loadingSources || analyzing
                    ? '正在准备「小礼水亭门夜游直播回放」演示样片并挖掘高光切片，请稍候…'
                    : '点击上方「一键体验：小礼水亭门夜游直播回放（演示样片）」即可 10 秒内体验完整 AI 切片挖掘、区间微调与 9:16 竖屏批量导出流程。'}
                </EmptyDescription>
              </EmptyHeader>
              <Button
                size="sm"
                className="bg-[#1C3D3A] text-[#F7F3EA] hover:bg-[#15312E] dark:bg-emerald-600 dark:text-white"
                loading={loadingSources || analyzing}
                disabled={loadingSources || analyzing}
                onClick={() => void runAnalyze(selectedSourceId || DEMO_LIVE_SOURCE_ID, targetCount)}
              >
                <Sparkles className="size-4" />
                {loadingSources || analyzing ? '正在加载演示样片…' : '立即开始 AI 切片分析'}
              </Button>
            </Empty>
          </FramePanel>
        </Frame>
      ) : (
        <div className="grid gap-6 xl:grid-cols-12">
          {/* 左侧：播放器 + 可视化高光时间轴 + 实时字幕 */}
          <div className="min-w-0 space-y-4 xl:col-span-7">
            <Card className="overflow-hidden">
              <CardHeader className="pb-3">
                <CardTitle className="flex min-w-0 items-center gap-2 text-base">
                  <Film className="size-4 shrink-0 text-[#1C3D3A] dark:text-emerald-400" />
                  <span className="truncate">{analysis.source.title}</span>
                </CardTitle>
                <CardDescription>
                  片长 {formatClockMs(durationMs)} · {analysis.source.width}×{analysis.source.height}
                  {analysis.has_subtitles ? ` · ${analysis.subtitle_count} 条时间轴字幕` : ' · 音频停顿智能识别'}
                </CardDescription>
                <CardAction>
                  <Button size="xs" variant="outline" onClick={handleFullPlaybackToggle}>
                    {isPlaying ? <Pause className="size-3.5" /> : <Play className="size-3.5" />}
                    {isPlaying ? '暂停' : '完整回放'}
                  </Button>
                </CardAction>
              </CardHeader>

              <CardPanel className="space-y-4 pt-0">
                <div className="relative overflow-hidden rounded-xl border bg-slate-950">
                  {videoUrl ? (
                    <video
                      ref={videoRef}
                      key={videoUrl}
                      src={videoUrl}
                      poster={analysis.source.poster_url || undefined}
                      controls
                      playsInline
                      className="mx-auto max-h-[380px] w-full bg-black object-contain"
                      onTimeUpdate={handleVideoTimeUpdate}
                      onPlay={() => setIsPlaying(true)}
                      onPause={() => setIsPlaying(false)}
                    />
                  ) : (
                    <div className="flex h-60 items-center justify-center text-sm text-muted-foreground">
                      暂无可预览的视频流
                    </div>
                  )}

                  {segmentLockSlice ? (
                    <div className="pointer-events-none absolute top-3 left-3 flex items-center gap-2 rounded-full bg-[#1C3D3A]/90 px-3 py-1 text-xs font-medium text-[#F7F3EA] shadow-sm">
                      <span className="size-2 rounded-full bg-[#B83B2A]" />
                      试看切片：{segmentLockSlice.hook_title}（{formatClockMs(segmentLockSlice.start_ms)} - {formatClockMs(segmentLockSlice.end_ms)}）
                    </div>
                  ) : null}
                </div>

                {/* 可视化高光分布时间轴 */}
                <div className="space-y-2">
                  <div className="flex items-center justify-between text-xs text-muted-foreground">
                    <span className="font-medium text-foreground">
                      AI 高光分布时间轴（点击彩色高光块即可直接试看该切片）
                    </span>
                    <span className="font-mono tabular-nums">
                      {formatClockMs(currentTimeMs)} / {formatClockMs(durationMs)}
                    </span>
                  </div>

                  <div
                    role="slider"
                    aria-label="直播高光分布时间轴"
                    aria-valuemin={0}
                    aria-valuemax={durationMs}
                    aria-valuenow={currentTimeMs}
                    tabIndex={0}
                    onClick={handleTimelineSeek}
                    className="relative h-12 cursor-pointer overflow-hidden rounded-lg border bg-muted/60"
                  >
                    {/* 高光色块 */}
                    {editableSlices.map((slice, idx) => {
                      const leftPct = durationMs > 0 ? (slice.start_ms / durationMs) * 100 : 0;
                      const widthPct =
                        durationMs > 0 ? Math.max(2, ((slice.end_ms - slice.start_ms) / durationMs) * 100) : 0;
                      const isActive = activeSliceId === slice.slice_id;
                      const isChecked = Boolean(selectedIds[slice.slice_id]);
                      const swatch = TIMELINE_SWATCHES[idx % TIMELINE_SWATCHES.length];
                      return (
                        <button
                          key={slice.slice_id}
                          type="button"
                          title={`${slice.hook_title}（${slice.score} 分 · ${formatClockMs(slice.start_ms)} - ${formatClockMs(slice.end_ms)}）`}
                          onClick={(e) => {
                            e.stopPropagation();
                            playSlicePreview(slice);
                          }}
                          style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                          className={`absolute top-1.5 bottom-1.5 flex items-center justify-center overflow-hidden rounded-md px-1.5 text-[11px] font-medium text-white transition-all ${swatch} ${
                            isActive ? 'ring-2 ring-[#C99A4E] ring-offset-1 ring-offset-background' : ''
                          } ${isChecked ? 'opacity-95' : 'opacity-40'}`}
                        >
                          <span className="truncate">
                            #{idx + 1} {slice.category}
                          </span>
                        </button>
                      );
                    })}

                    {/* 当前播放指示线 */}
                    <div
                      style={{ left: `${playheadPct}%` }}
                      className="pointer-events-none absolute top-0 bottom-0 w-0.5 bg-[#B83B2A] shadow-xs dark:bg-amber-300"
                    />
                  </div>
                </div>

                {/* 实时同步字幕条 */}
                <div className="flex items-start gap-2.5 rounded-xl border bg-muted/35 px-3.5 py-2.5">
                  <Subtitles className="mt-0.5 size-4 shrink-0 text-[#1C3D3A] dark:text-emerald-400" />
                  <div className="min-w-0 flex-1 space-y-0.5">
                    <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                      <span>实时同步口播字幕</span>
                      {activeCue ? (
                        <span className="font-mono tabular-nums">
                          {formatClockMs(activeCue.start_ms)} - {formatClockMs(activeCue.end_ms)}
                        </span>
                      ) : null}
                    </div>
                    <p className="text-sm font-medium text-foreground">
                      {activeCue
                        ? activeCue.text
                        : activeSlice
                          ? `已选中：${activeSlice.hook_title}（点击色块或卡片「试看此段」播放）`
                          : '播放视频即可同步查看当前口播字幕与高光区间。'}
                    </p>
                  </div>
                </div>
              </CardPanel>
            </Card>

            {/* 3. 导出参数条与一键批量导出 */}
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Layers className="size-4 text-[#C99A4E]" />
                  批量引流切片导出配置
                </CardTitle>
                <CardDescription>
                  保留原片无损，自动输出 MP4 成品、国风封面 PNG 与平移后的 SRT 字幕
                </CardDescription>
              </CardHeader>

              <CardPanel className="space-y-4 pt-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-medium text-muted-foreground">输出画幅</span>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="xs"
                      variant={aspectMode === '9:16' ? 'default' : 'outline'}
                      onClick={() => setAspectMode('9:16')}
                    >
                      9:16 竖屏引流（智能虚化背景）
                    </Button>
                    <Button
                      size="xs"
                      variant={aspectMode === 'keep' ? 'default' : 'outline'}
                      onClick={() => setAspectMode('keep')}
                    >
                      保持原画幅
                    </Button>
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-3">
                  <label className="flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs">
                    <span className="font-medium">顶部国风标题条</span>
                    <Switch checked={burnTitleBar} onCheckedChange={setBurnTitleBar} />
                  </label>
                  <label className="flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs">
                    <span className="font-medium">字幕与合规水印</span>
                    <Switch checked={burnSubtitles} onCheckedChange={setBurnSubtitles} />
                  </label>
                  <label className="flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs">
                    <span className="font-medium">同步生成切片封面</span>
                    <Switch checked={generateCover} onCheckedChange={setGenerateCover} />
                  </label>
                </div>

                {!validation.valid && editableSlices.length > 0 ? (
                  <p role="alert" className="text-xs text-destructive">
                    {validation.error}
                  </p>
                ) : null}

                <div className="flex flex-wrap items-center justify-between gap-3 border-t pt-3">
                  <p className="text-xs text-muted-foreground">
                    已勾选 <strong className="text-foreground">{checkedSlices.length}</strong> / {editableSlices.length} 条切片
                    {exportResult ? ` · 最近批次：${exportResult.batch_id}` : ''}
                  </p>
                  <Button
                    size="sm"
                    loading={exporting}
                    disabled={exporting || !validation.valid}
                    className="bg-[#B83B2A] text-[#F7F3EA] hover:bg-[#9D3021] dark:bg-rose-600 dark:text-white dark:hover:bg-rose-500"
                    onClick={() => void handleBatchExport()}
                  >
                    <Scissors className="size-4" />
                    批量导出已选切片 ({checkedSlices.length} 条)
                  </Button>
                </div>
              </CardPanel>
            </Card>
          </div>

          {/* 右侧：AI 高光切片队列 */}
          <div className="min-w-0 xl:col-span-5">
            <Card className="h-full overflow-hidden">
              <CardHeader className="pb-3">
                <CardTitle className="text-base">
                  高光切片队列（{editableSlices.length}）
                </CardTitle>
                <CardDescription>可实时修改标题条与起止点，勾选后一键批量生成</CardDescription>
                <CardAction>
                  <div className="flex items-center gap-1">
                    <Button size="xs" variant="ghost" onClick={() => toggleAllSelection(true)}>
                      全选
                    </Button>
                    <Button size="xs" variant="ghost" onClick={() => toggleAllSelection(false)}>
                      清空
                    </Button>
                  </div>
                </CardAction>
              </CardHeader>

              <CardPanel className="pt-0">
                <ScrollArea className="h-[640px] pr-2">
                  <div className="space-y-3">
                    {editableSlices.map((slice, idx) => {
                      const tone = scoreTone(slice.score);
                      const checked = Boolean(selectedIds[slice.slice_id]);
                      const isActive = activeSliceId === slice.slice_id;
                      return (
                        <div
                          key={slice.slice_id}
                          className={`space-y-3 rounded-xl border p-3.5 transition-colors ${
                            isActive
                              ? 'border-[#C99A4E] bg-muted/40'
                              : 'border-border bg-card hover:bg-muted/20'
                          }`}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                              <Checkbox
                                checked={checked}
                                aria-label={`选择切片 ${slice.slice_id}`}
                                onCheckedChange={(val) =>
                                  setSelectedIds((prev) => ({ ...prev, [slice.slice_id]: Boolean(val) }))
                                }
                              />
                              <span className="font-mono text-xs font-semibold text-muted-foreground">
                                #{String(idx + 1).padStart(2, '0')}
                              </span>
                              <Badge variant={tone.variant}>
                                {slice.score} 分 · {slice.category}
                              </Badge>
                              {slice.ai_score != null ? (
                                <Badge variant="outline" title="OpenRouter 大模型复评分，最终分 = 模型分×0.65 + 规则分×0.35">
                                  AI {slice.ai_score}
                                  {slice.rule_score != null ? ` / 规则 ${slice.rule_score}` : ''}
                                </Badge>
                              ) : null}
                              <Badge variant="outline">
                                {PLATFORM_LABELS[slice.suggested_platform] || slice.suggested_platform}
                              </Badge>
                            </div>

                            <Button
                              size="xs"
                              className="shrink-0"
                              variant={isActive && segmentLockId === slice.slice_id ? 'default' : 'outline'}
                              onClick={() => playSlicePreview(slice)}
                            >
                              <Play className="size-3" />
                              试看此段
                            </Button>
                          </div>

                          {/* 可实时编辑顶部标题条 */}
                          <div className="space-y-1">
                            <label className="text-[11px] font-medium text-muted-foreground">
                              顶部国风标题条（将烧录至切片画面）
                            </label>
                            <Input
                              size="sm"
                              maxLength={32}
                              value={slice.hook_title}
                              onChange={(e) =>
                                updateSliceField(slice.slice_id, (prev) => ({
                                  ...prev,
                                  hook_title: e.target.value,
                                }))
                              }
                            />
                          </div>

                          {/* 起止点微调 */}
                          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-muted/45 px-2.5 py-1.5 text-xs">
                            <div className="flex items-center gap-1">
                              <span className="text-muted-foreground">起点</span>
                              <button
                                type="button"
                                className="rounded border bg-background px-1.5 py-0.5 text-[11px] hover:bg-muted"
                                onClick={() => nudgeSliceEdge(slice.slice_id, 'start', -1000)}
                              >
                                -1s
                              </button>
                              <span className="font-mono font-medium tabular-nums">
                                {formatClockMs(slice.start_ms)}
                              </span>
                              <button
                                type="button"
                                className="rounded border bg-background px-1.5 py-0.5 text-[11px] hover:bg-muted"
                                onClick={() => nudgeSliceEdge(slice.slice_id, 'start', 1000)}
                              >
                                +1s
                              </button>
                            </div>

                            <div className="flex items-center gap-1">
                              <span className="text-muted-foreground">终点</span>
                              <button
                                type="button"
                                className="rounded border bg-background px-1.5 py-0.5 text-[11px] hover:bg-muted"
                                onClick={() => nudgeSliceEdge(slice.slice_id, 'end', -1000)}
                              >
                                -1s
                              </button>
                              <span className="font-mono font-medium tabular-nums">
                                {formatClockMs(slice.end_ms)}
                              </span>
                              <button
                                type="button"
                                className="rounded border bg-background px-1.5 py-0.5 text-[11px] hover:bg-muted"
                                onClick={() => nudgeSliceEdge(slice.slice_id, 'end', 1000)}
                              >
                                +1s
                              </button>
                            </div>

                            <span className="font-mono text-[11px] font-semibold text-[#1C3D3A] dark:text-emerald-400">
                              {slice.duration_sec.toFixed(1)}s
                            </span>
                          </div>

                          {/* 推荐理由 + 字幕摘要 */}
                          <div className="space-y-1 text-xs">
                            <p className="text-muted-foreground">
                              <strong className="font-medium text-foreground">
                                {slice.ai_score != null ? '大模型推荐理由：' : 'AI 推荐理由：'}
                              </strong>
                              {slice.reason}
                            </p>
                            <p className="line-clamp-2 rounded-md bg-muted/30 px-2 py-1 text-[11px] text-muted-foreground">
                              「{slice.subtitle_preview}」
                            </p>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </ScrollArea>
              </CardPanel>
            </Card>
          </div>
        </div>
      )}

      {/* 4. 成品切片墙（导出完成后呈现） */}
      {exportResult ? (
        <Frame>
          <FramePanel className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="space-y-0.5">
                <h3 className="flex items-center gap-2 text-base font-semibold">
                  <Sparkles className="size-4 text-[#C99A4E]" />
                  成品切片墙（共 {exportResult.total_exported} 条）
                </h3>
                <p className="text-xs text-muted-foreground">
                  导出目录：<code className="rounded bg-muted px-1.5 py-0.5">{exportResult.export_dir_rel}</code> · 点击封面即可在线播放成品 MP4
                </p>
              </div>
              <Badge variant="success">批次 {exportResult.batch_id}</Badge>
            </div>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {exportResult.slices.map((item) => {
                const isInlinePlaying = playingExportId === item.slice_id;
                const isCopied = copiedId === item.slice_id;
                const isPortrait = item.resolution.startsWith('1080x1920');
                return (
                  <Card key={item.slice_id} className="overflow-hidden">
                    <div
                      className={`relative w-full overflow-hidden bg-slate-950 ${
                        isPortrait ? 'aspect-[9/16] max-h-[360px]' : 'aspect-video'
                      }`}
                    >
                      {isInlinePlaying || !item.cover_url ? (
                        <video
                          src={item.video_url}
                          controls
                          autoPlay={isInlinePlaying}
                          playsInline
                          className="h-full w-full object-contain"
                        />
                      ) : (
                        <button
                          type="button"
                          onClick={() => setPlayingExportId(item.slice_id)}
                          className="group relative block h-full w-full text-left"
                        >
                          <img
                            src={item.cover_url}
                            alt={item.hook_title}
                            className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.02]"
                          />
                          <div className="absolute inset-0 flex items-center justify-center bg-black/25 transition-colors group-hover:bg-black/35">
                            <span className="flex size-12 items-center justify-center rounded-full bg-[#1C3D3A]/90 text-[#F7F3EA] shadow-lg ring-2 ring-[#C99A4E]/80">
                              <Play className="ml-0.5 size-5" />
                            </span>
                          </div>
                        </button>
                      )}
                    </div>

                    <CardPanel className="space-y-3 p-3.5">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge variant="secondary">{item.category}</Badge>
                          <Badge variant="outline">{item.duration_sec.toFixed(1)}s</Badge>
                          <span className="font-mono text-[11px] text-muted-foreground">
                            {item.resolution}
                          </span>
                        </div>
                        <p className="line-clamp-2 text-sm font-semibold text-foreground">
                          {item.hook_title}
                        </p>
                      </div>

                      <div className="flex flex-wrap gap-1.5">
                        <a
                          href={item.video_url}
                          download={`${item.slice_id}.mp4`}
                          className="inline-flex items-center gap-1 rounded-md border px-2 py-1 text-xs font-medium hover:bg-muted"
                        >
                          <Download className="size-3" />
                          MP4
                        </a>
                        {item.cover_url ? (
                          <a
                            href={item.cover_url}
                            download={`${item.slice_id}_cover.png`}
                            className="inline-flex items-center gap-1 rounded-md border px-2 py-1 text-xs font-medium hover:bg-muted"
                          >
                            <ImageIcon className="size-3" />
                            封面
                          </a>
                        ) : null}
                        {item.srt_url ? (
                          <a
                            href={item.srt_url}
                            download={`${item.slice_id}.srt`}
                            className="inline-flex items-center gap-1 rounded-md border px-2 py-1 text-xs font-medium hover:bg-muted"
                          >
                            <FileText className="size-3" />
                            SRT
                          </a>
                        ) : null}
                      </div>

                      <Button
                        size="xs"
                        variant="outline"
                        className="w-full"
                        onClick={() => void handleCopyCaption(item)}
                      >
                        {isCopied ? <Check className="size-3.5 text-emerald-600" /> : <Copy className="size-3.5" />}
                        {isCopied ? '已复制发布文案' : '一键复制抖音/小红书文案'}
                      </Button>
                    </CardPanel>
                  </Card>
                );
              })}
            </div>
          </FramePanel>
        </Frame>
      ) : null}
    </section>
  );
}
