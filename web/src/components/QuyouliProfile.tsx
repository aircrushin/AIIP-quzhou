import { useState } from 'react';
import { Check, Clapperboard, Copy, Film, Mic, Palette, ShieldCheck, Sparkles, Volume2 } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import type { ChatState } from '@/lib/chat';
import { cityIpCompanions, isCityIpCompanion, type CityIpCompanion } from '@/lib/city-ip-companions';
import { buildQuyouliIntroSeed, resolveRichPersona, type RichPersonaDetail } from '@/lib/finals';
import type { Library, PersonaInfo } from '@/types/studio';

interface QuyouliProfileProps {
  persona: PersonaInfo;
  assets: Library;
  richPersona?: RichPersonaDetail | null;
  voice?: string;
  onVoice?: (id: string) => void;
  onImportClip?: (seed: ChatState) => void;
  onOpenFinals?: () => void;
}

const VOICE_LABELS: Record<string, string> = {
  warm_bestie: '温暖闺蜜',
  gentle_senior: '温润知性',
  soft_girl: '软萌清甜',
};

function splitTrait(raw: string): { head: string; body: string } {
  const idx = raw.indexOf('：');
  if (idx > 0 && idx < 16) {
    return { head: raw.slice(0, idx), body: raw.slice(idx + 1).trim() };
  }
  return { head: '', body: raw };
}

export function QuyouliProfile({
  persona,
  assets,
  richPersona,
  voice,
  onVoice,
  onImportClip,
  onOpenFinals,
}: QuyouliProfileProps) {
  const detail = resolveRichPersona(richPersona, persona, assets);
  const [portraitMode, setPortraitMode] = useState<'real' | 'illustrated'>('real');
  const [copiedKey, setCopiedKey] = useState<string>('');
  const [showSpecs, setShowSpecs] = useState(false);
  const [selectedCompanion, setSelectedCompanion] = useState<CityIpCompanion | null>(null);
  const companion = selectedCompanion ? cityIpCompanions[selectedCompanion] : null;

  const hasIllustrated = Boolean(detail.illustrated_portrait_url && detail.illustrated_portrait_url !== detail.portrait_url);
  const activePortrait =
    portraitMode === 'illustrated' && hasIllustrated ? detail.illustrated_portrait_url : detail.portrait_url;

  const copyText = (key: string, text: string) => {
    if (navigator.clipboard?.writeText) {
      void navigator.clipboard.writeText(text);
    }
    setCopiedKey(key);
    window.setTimeout(() => setCopiedKey(prev => (prev === key ? '' : prev)), 1500);
  };

  const handleIntroClip = () => {
    if (!onImportClip) return;
    const validScenes = assets.scenes.map(s => s.id);
    const validActions = assets.actions.map(a => a.id);
    onImportClip(buildQuyouliIntroSeed(detail, validScenes, validActions));
  };

  const activeVoiceTrack = assets.voices.find(v => v.id === voice) ?? assets.voices[0];

  const primaryDossier = (
    <div id="city-ip-dossier" className="space-y-6">
      {/* Hero Dossier Card */}
      <section className="relative overflow-hidden rounded-2xl border border-[#1C3D3A]/20 bg-gradient-to-br from-[#1C3D3A]/[0.07] via-background to-[#C99A4E]/[0.08] p-5 sm:p-6 dark:border-[#C99A4E]/25 dark:from-[#1C3D3A]/35 dark:via-background dark:to-[#C99A4E]/10">
        <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
          {/* Portrait column */}
          <div className="flex flex-col gap-3">
            <div className="relative overflow-hidden rounded-xl border border-[#C99A4E]/30 bg-muted shadow-sm">
              {activePortrait ? (
                <img
                  src={activePortrait}
                  alt={`${detail.name} 标准立绘`}
                  className="aspect-[3/4] w-full object-cover object-top"
                />
              ) : (
                <div className="flex aspect-[3/4] items-center justify-center text-muted-foreground">暂无立绘</div>
              )}
              {/* Song-dynasty vermilion seal badge */}
              <div
                aria-hidden="true"
                className="absolute top-3 right-3 flex flex-col items-center rounded border border-[#F7F3EA]/70 bg-[#B83B2A] px-1.5 py-2 text-[11px] leading-tight font-semibold tracking-widest text-[#F7F3EA] shadow-sm"
              >
                <span>衢</span>
                <span>有</span>
                <span>礼</span>
              </div>
              <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-[#1C3D3A]/90 via-[#1C3D3A]/45 to-transparent px-3 pt-8 pb-3 text-[#F7F3EA]">
                <div className="text-[11px] tracking-wider opacity-85">{detail.brand_slogan}</div>
                <div className="mt-0.5 text-sm font-semibold">{detail.nickname}</div>
              </div>
            </div>

            {hasIllustrated && (
              <div className="grid grid-cols-2 gap-1.5 rounded-lg bg-muted/80 p-1">
                <button
                  type="button"
                  onClick={() => setPortraitMode('real')}
                  className={`rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
                    portraitMode === 'real'
                      ? 'bg-background text-foreground shadow-xs'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  写实母版
                </button>
                <button
                  type="button"
                  onClick={() => setPortraitMode('illustrated')}
                  className={`rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
                    portraitMode === 'illustrated'
                      ? 'bg-background text-foreground shadow-xs'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  概念立绘
                </button>
              </div>
            )}
          </div>

          {/* Narrative */}
          <div className="flex flex-col justify-center gap-5">
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <Badge className="border-[#1C3D3A]/30 bg-[#1C3D3A] text-[#F7F3EA] dark:bg-[#1C3D3A]">
                  {detail.brand_slogan}
                </Badge>
                <Badge variant="outline" className="border-[#C99A4E]/50 text-[#8D6828] dark:text-[#E2B466]">
                  {detail.english_name}
                </Badge>
                <span className="text-xs text-muted-foreground">24 岁 · 新中式青年数字文旅推荐官</span>
              </div>

              <div>
                <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
                  {detail.name}
                  <span className="ml-2.5 text-base font-normal text-muted-foreground">· {detail.role}</span>
                </h2>
                <p className="mt-2.5 max-w-3xl text-sm leading-6 text-foreground/85">{detail.positioning}</p>
              </div>

              {/* Action buttons */}
              {(onImportClip || onOpenFinals) && (
                <div className="flex flex-wrap gap-2 pt-1">
                  {onOpenFinals && (
                    <Button
                      size="sm"
                      className="bg-[#1C3D3A] text-[#F7F3EA] hover:bg-[#1C3D3A]/90 dark:bg-[#2A5954] dark:hover:bg-[#2A5954]/90"
                      onClick={onOpenFinals}
                    >
                      <Film className="size-4" />
                      进入决赛主片《这一手，你先》
                    </Button>
                  )}
                  {onImportClip && (
                    <Button size="sm" variant="outline" onClick={handleIntroClip}>
                      <Clapperboard className="size-4" />
                      一键开拍 15 秒形象名片
                    </Button>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* Song-dynasty Palette + Visual Signature Elements */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="rounded-xl border bg-background p-4 sm:p-5">
          <div className="mb-3.5 flex items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-sm font-semibold">
              <Palette className="size-4 text-[#1C3D3A] dark:text-[#7BB8A8]" />
              宋韵青瓷美学色卡
            </h3>
            <span className="text-xs text-muted-foreground">点击色卡复制色值</span>
          </div>
          <div className="grid grid-cols-2 gap-3">
            {detail.appearance.palette.map(swatch => {
              const key = `swatch-${swatch.key}`;
              const copied = copiedKey === key;
              return (
                <button
                  key={swatch.key}
                  type="button"
                  onClick={() => copyText(key, swatch.hex)}
                  className="group flex flex-col overflow-hidden rounded-lg border text-left transition-all hover:border-[#C99A4E]/60 hover:shadow-xs"
                >
                  <div
                    className="flex h-16 items-end justify-between p-2.5"
                    style={{ backgroundColor: swatch.hex }}
                  >
                    <span
                      className={`rounded px-1.5 py-0.5 font-mono text-[11px] font-medium ${
                        swatch.key === 'paper'
                          ? 'bg-[#1C3D3A]/10 text-[#1C3D3A]'
                          : 'bg-black/25 text-[#F7F3EA]'
                      }`}
                    >
                      {swatch.hex}
                    </span>
                    <span
                      className={`rounded p-1 opacity-80 transition-opacity group-hover:opacity-100 ${
                        swatch.key === 'paper' ? 'text-[#1C3D3A]' : 'text-[#F7F3EA]'
                      }`}
                    >
                      {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
                    </span>
                  </div>
                  <div className="p-2.5">
                    <div className="text-xs font-semibold">{swatch.name}</div>
                    <p className="mt-0.5 text-[11px] leading-4 text-muted-foreground">{swatch.usage}</p>
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        <section className="rounded-xl border bg-background p-4 sm:p-5">
          <div className="mb-3.5 flex items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-sm font-semibold">
              <Sparkles className="size-4 text-[#C99A4E]" />
              四大标志性文化符号
            </h3>
            <span className="text-xs text-muted-foreground">宋韵 × 南孔 × 烂柯</span>
          </div>
          <div className="space-y-2.5">
            {detail.appearance.signature_elements.map((item, idx) => (
              <div
                key={item}
                className="flex items-start gap-3 rounded-lg border border-border/70 bg-muted/25 px-3 py-2.5"
              >
                <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-[#1C3D3A]/12 font-mono text-[11px] font-semibold text-[#1C3D3A] dark:bg-[#C99A4E]/20 dark:text-[#E2B466]">
                  0{idx + 1}
                </span>
                <p className="text-xs leading-5 text-foreground/90 sm:text-sm sm:leading-6">{item}</p>
              </div>
            ))}
          </div>
          {detail.appearance.style && (
            <p className="mt-3 text-xs leading-5 text-muted-foreground">美术定位：{detail.appearance.style}</p>
          )}
        </section>
      </div>

      {/* Personality & Catchphrases */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="rounded-xl border bg-background p-4 sm:p-5">
          <h3 className="mb-3.5 text-sm font-semibold">性格脉络与表达方式</h3>
          <div className="space-y-3">
            {detail.personality.traits.map(raw => {
              const { head, body } = splitTrait(raw);
              return (
                <div key={raw} className="rounded-lg border border-border/60 bg-muted/20 p-3">
                  {head && <div className="text-xs font-semibold text-[#1C3D3A] dark:text-[#9AC4B5]">{head}</div>}
                  <p className="mt-0.5 text-xs leading-5 text-foreground/85">{body}</p>
                </div>
              );
            })}
          </div>
        </section>

        <section className="flex flex-col justify-between gap-4 rounded-xl border bg-background p-4 sm:p-5">
          <div className="space-y-4">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-semibold">标志性口头禅 · 开场与收尾</h3>
              <span className="text-xs text-muted-foreground">点击即可复制台词</span>
            </div>

            <div className="space-y-2">
              <div className="text-[11px] font-medium tracking-wide text-[#1C3D3A] dark:text-[#9AC4B5]">
                开场作揖礼
              </div>
              <div className="space-y-1.5">
                {detail.personality.catchphrases.opening.map((line, i) => {
                  const key = `open-${i}`;
                  return (
                    <button
                      key={line}
                      type="button"
                      onClick={() => copyText(key, line)}
                      className="flex w-full items-center justify-between gap-2 rounded-lg border border-border/70 bg-muted/25 px-3 py-2 text-left text-xs leading-5 transition-colors hover:border-[#1C3D3A]/45"
                    >
                      <span>「{line}」</span>
                      <span className="shrink-0 text-muted-foreground">
                        {copiedKey === key ? <Check className="size-3.5 text-emerald-600" /> : <Copy className="size-3.5" />}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="space-y-2">
              <div className="text-[11px] font-medium tracking-wide text-[#B83B2A] dark:text-[#E59283]">
                结尾留客语
              </div>
              <div className="space-y-1.5">
                {detail.personality.catchphrases.closing.map((line, i) => {
                  const key = `close-${i}`;
                  return (
                    <button
                      key={line}
                      type="button"
                      onClick={() => copyText(key, line)}
                      className="flex w-full items-center justify-between gap-2 rounded-lg border border-border/70 bg-muted/25 px-3 py-2 text-left text-xs leading-5 transition-colors hover:border-[#B83B2A]/45"
                    >
                      <span>「{line}」</span>
                      <span className="shrink-0 text-muted-foreground">
                        {copiedKey === key ? <Check className="size-3.5 text-emerald-600" /> : <Copy className="size-3.5" />}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        </section>
      </div>

      {/* Voice Identity & Sample Script */}
      <section className="rounded-xl border bg-background p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-sm font-semibold">
            <Mic className="size-4 text-[#1C3D3A] dark:text-[#7BB8A8]" />
            声纹气质与朗读范本
          </h3>
          {assets.voices.length > 0 && onVoice && (
            <div className="flex flex-wrap gap-1.5">
              {assets.voices.map(v => (
                <Button
                  key={v.id}
                  size="xs"
                  variant={voice === v.id ? 'default' : 'outline'}
                  onClick={() => onVoice(v.id)}
                >
                  {VOICE_LABELS[v.id] || v.id}
                </Button>
              ))}
            </div>
          )}
        </div>
        <p className="mt-2 text-xs leading-5 text-muted-foreground">{detail.voice.style}</p>

        <div className="mt-3 grid gap-4 lg:grid-cols-[1fr_280px]">
          <blockquote className="rounded-xl border border-[#C99A4E]/35 bg-[#F7F3EA]/70 p-3.5 text-xs leading-6 text-[#1C3D3A] sm:text-sm dark:border-[#C99A4E]/25 dark:bg-[#1C3D3A]/20 dark:text-[#F7F3EA]/90">
            “{detail.voice.sample_script}”
          </blockquote>
          {activeVoiceTrack && (
            <div className="flex flex-col justify-center rounded-xl border bg-muted/30 p-3">
              <div className="mb-1.5 flex items-center gap-1.5 text-xs font-medium">
                <Volume2 className="size-3.5 text-[#1C3D3A] dark:text-[#9AC4B5]" />
                当前试听：{VOICE_LABELS[activeVoiceTrack.id] || activeVoiceTrack.id}
              </div>
              <audio className="h-9 w-full" controls preload="none" src={activeVoiceTrack.url} />
            </div>
          )}
        </div>
      </section>

      {/* Compliance Guardrails & Avatar Spec (collapsible secondary detail so IP stays front-and-center) */}
      <section className="rounded-xl border border-border/80 bg-muted/20 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-semibold">
            <ShieldCheck className="size-4 text-[#1C3D3A] dark:text-[#9AC4B5]" />
            文旅合规护栏与数字人母版规范
            <span className="font-normal text-muted-foreground">（{detail.compliance_guardrails.length} 项护栏）</span>
          </div>
          <Button size="xs" variant="outline" onClick={() => setShowSpecs(prev => !prev)}>
            {showSpecs ? '收起详情' : '展开护栏与母版提示词'}
          </Button>
        </div>

        {showSpecs && (
          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <div className="space-y-2">
              <div className="text-xs font-medium text-muted-foreground">内容合规守则</div>
              <ul className="list-disc space-y-1.5 pl-4 text-xs leading-5 text-foreground/85">
                {detail.compliance_guardrails.map(rule => (
                  <li key={rule}>{rule}</li>
                ))}
              </ul>
            </div>
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-muted-foreground">形象母版规范 & 生图提示词</span>
                {detail.appearance.avatar_video_spec.image_prompt_cn && (
                  <Button
                    size="xs"
                    variant="outline"
                    onClick={() => copyText('prompt', detail.appearance.avatar_video_spec.image_prompt_cn)}
                  >
                    {copiedKey === 'prompt' ? <Check className="size-3" /> : <Copy className="size-3" />}
                    {copiedKey === 'prompt' ? '已复制' : '复制提示词'}
                  </Button>
                )}
              </div>
              <div className="space-y-1 rounded-lg border bg-background p-3 text-xs leading-5">
                <div>
                  <span className="text-muted-foreground">目标画幅：</span>
                  {detail.appearance.avatar_video_spec.target_resolution}
                </div>
                <div>
                  <span className="text-muted-foreground">母版要求：</span>
                  {detail.appearance.avatar_video_spec.base_footage_requirement}
                </div>
                {detail.appearance.avatar_video_spec.image_prompt_cn && (
                  <p className="mt-2 rounded bg-muted/50 p-2 text-[11px] leading-5 text-muted-foreground">
                    {detail.appearance.avatar_video_spec.image_prompt_cn}
                  </p>
                )}
              </div>
            </div>
          </div>
        )}
      </section>
    </div>
  );

  return (
    <div className="space-y-6">
      <div className="space-y-2" role="group" aria-labelledby="city-ip-matrix-label">
        <h2 id="city-ip-matrix-label" className="text-xs font-medium tracking-wide text-muted-foreground">
          衢州城市 IP 互补矩阵
        </h2>
        <div className="grid grid-cols-3 gap-1.5 sm:gap-2.5">
          {detail.ip_matrix.map(member => {
            const companionName = isCityIpCompanion(member.name) ? member.name : null;
            const selectable = member.current || companionName !== null;
            const selected = member.current ? selectedCompanion === null : companionName !== null && companionName === selectedCompanion;
            const summary = (
              <>
                <span className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex items-center gap-1 text-xs font-semibold sm:text-sm">
                    {selected && <Check aria-hidden="true" className="size-3 shrink-0" />}
                    {member.name}
                  </span>
                  {member.current && <Badge className="hidden sm:inline-flex" variant="outline">决赛主角</Badge>}
                </span>
                <span className="mt-1 hidden text-xs leading-5 text-muted-foreground sm:block">{member.role}</span>
              </>
            );
            const card = `rounded-xl border px-1.5 py-3 text-left transition-colors sm:px-3 ${selected
              ? 'border-primary/60 bg-primary/10'
              : 'border-border bg-background'}`;
            return selectable ? (
              <button
                key={member.name}
                type="button"
                aria-pressed={selected}
                aria-controls="city-ip-dossier"
                onClick={() => setSelectedCompanion(member.current ? null : companionName)}
                className={`${card} cursor-pointer hover:border-primary/60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring`}
              >
                {summary}
              </button>
            ) : <div key={member.name} className={card}>{summary}</div>;
          })}
        </div>
      </div>

      {companion && selectedCompanion ? (
        <section id="city-ip-dossier" aria-labelledby="city-ip-name" className="grid gap-5 rounded-2xl border bg-muted/25 p-5 sm:grid-cols-[minmax(0,220px)_1fr] sm:p-6">
          <figure className="mx-auto w-full max-w-[220px]">
            <img className="aspect-[3/4] w-full rounded-xl border object-cover" src={companion.portrait} alt={companion.alt} width={360} height={480} />
            <figcaption className="mt-2 text-center text-xs text-muted-foreground">工坊概念立绘，非官方素材</figcaption>
          </figure>
          <div className="min-w-0 self-center">
            <Badge variant="outline">城市 IP 伙伴</Badge>
            <h2 id="city-ip-name" className="mt-2 text-2xl font-semibold tracking-tight sm:text-3xl">{selectedCompanion}</h2>
            <p className="mt-2 max-w-xl text-sm leading-6 text-muted-foreground">{companion.positioning}</p>
            <dl className="mt-4 max-w-xl divide-y border-y text-sm leading-6">
              {[
                ['角色性格', companion.traits],
                ['形象识别', companion.visual],
                ['适用场景', companion.scenes],
              ].map(([label, value]) => (
                <div key={label} className="grid grid-cols-[auto_1fr] gap-3 py-2">
                  <dt className="font-medium">{label}</dt>
                  <dd className="text-muted-foreground">{value}</dd>
                </div>
              ))}
            </dl>
            <blockquote className="mt-4 text-sm leading-6">「{companion.greeting}」</blockquote>
          </div>
        </section>
      ) : (
        primaryDossier
      )}
    </div>
  );
}
