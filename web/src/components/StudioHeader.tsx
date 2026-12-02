import { Film, Moon, Sparkles, Sun } from 'lucide-react';
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Separator } from '@/components/ui/separator';
import type { StudioLink } from '@/lib/studio-status';
import type { OverviewPayload } from '@/types/studio';

interface StudioHeaderProps {
  overview: OverviewPayload | null;
  studioLink: StudioLink;
  showcaseActive: boolean;
  onToggleShowcase: () => void;
  theme: 'light' | 'dark';
  onToggleTheme: () => void;
}

export function StudioHeader({
  overview,
  studioLink,
  showcaseActive,
  onToggleShowcase,
  theme,
  onToggleTheme,
}: StudioHeaderProps) {
  const linkLabel =
    studioLink === 'online' ? '本机工坊在线' : studioLink === 'offline' ? '本机工坊未在线' : '正在检测本机工坊';
  const linkVariant = studioLink === 'online' ? 'success' : studioLink === 'offline' ? 'warning' : 'outline';
  const linkDot =
    studioLink === 'online' ? 'bg-success' : studioLink === 'offline' ? 'bg-warning' : 'bg-muted-foreground';
  const persona = overview?.persona;
  const caps = overview?.capabilities;

  return (
    <header className="sticky top-0 z-30 border-b bg-background/85 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-[1560px] items-center justify-between gap-4 px-5 sm:px-8">
        <div className="flex min-w-0 items-center gap-3.5">
          <Avatar className="size-10 border border-border shadow-xs">
            {persona?.portrait_url ? (
              <AvatarImage
                src={persona.portrait_url}
                alt={persona.name || '衢有礼'}
                className="object-cover object-top"
              />
            ) : null}
            <AvatarFallback className="bg-muted font-medium text-foreground text-xs">
              {persona?.name?.slice(0, 2) || '有礼'}
            </AvatarFallback>
          </Avatar>

          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h1 className="truncate font-heading font-semibold text-base tracking-tight text-foreground">
                {persona?.name ? `「${persona.name}」内容工坊` : '「衢有礼」内容工坊'}
              </h1>
              <Badge variant="secondary" size="sm" className="hidden sm:inline-flex">
                {persona?.brand_slogan || '南孔圣地 · 衢州有礼'}
              </Badge>
            </div>
            <p className="truncate text-muted-foreground text-xs">
              AI 文旅数字人多动作编排 · 本地口型驱动 · 实景 B-Roll 与国风配乐
            </p>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2.5">
          <Badge variant={linkVariant} size="lg" className="gap-1.5 font-normal" role="status">
            <span className={`size-1.5 rounded-full ${linkDot}`} />
            {linkLabel}
          </Badge>
          {caps ? (
            <div className="hidden items-center gap-1.5 xl:flex">
              <Badge variant="outline" size="lg" className="gap-1.5 font-normal">
                <span
                  className={`size-1.5 rounded-full ${
                    caps.musetalk_ready ? 'bg-success' : 'bg-warning'
                  }`}
                />
                MuseTalk 1.5 {caps.musetalk_ready ? 'GPU 就绪' : '待部署'}
              </Badge>
              <Badge variant="outline" size="lg" className="font-normal">
                {caps.action_count} 动作库
              </Badge>
              <Badge variant="outline" size="lg" className="font-normal">
                {caps.broll_count} 实景画卡
              </Badge>
              {caps.audio_design_enabled ? (
                <Badge variant="outline" size="lg" className="font-normal">
                  国风闪避配乐
                </Badge>
              ) : null}
              <Badge variant="success" size="lg" className="font-normal">
                <Sparkles className="size-3" />
                边际成本 ¥0
              </Badge>
            </div>
          ) : null}

          {caps?.showcase_url ? (
            <>
              <Separator orientation="vertical" className="hidden h-5 xl:block" />
              <Button
                variant={showcaseActive ? 'default' : 'outline'}
                size="sm"
                onClick={onToggleShowcase}
              >
                <Film className="size-3.5" />
                {showcaseActive ? '退出路演样片' : '60s 路演样片'}
              </Button>
            </>
          ) : null}

          <Button
            variant="ghost"
            size="icon-sm"
            onClick={onToggleTheme}
            aria-label={theme === 'dark' ? '切换浅色外观' : '切换深色外观'}
            title={theme === 'dark' ? '切换浅色外观' : '切换深色外观'}
          >
            {theme === 'dark' ? <Sun className="size-4" /> : <Moon className="size-4" />}
          </Button>
        </div>
      </div>
    </header>
  );
}
