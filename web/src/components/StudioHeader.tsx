import { Aperture, AudioLines, Clapperboard, Film, FolderClock, GalleryHorizontalEnd, Images, Moon, PersonStanding, Settings2, Sun, UserRound, X } from 'lucide-react';
import { Sidebar, SidebarTrigger, useSidebar } from '@/components/ui/sidebar';
import { Button } from '@/components/ui/button';
import type { StudioLink } from '@/lib/studio-status';
import type { OverviewPayload } from '@/types/studio';

const pages = {
  create: { label: '策划出片', icon: Aperture },
  board: { label: '分镜工坊', icon: Clapperboard },
  review: { label: '作品审阅', icon: GalleryHorizontalEnd },
  history: { label: '历史批次', icon: FolderClock },
  showcase: { label: '路演样片', icon: Film },
  library: { label: '小礼档案', icon: UserRound },
  voices: { label: '声音试听', icon: AudioLines },
  actions: { label: '动作素材', icon: PersonStanding },
  scenes: { label: '衢州实景', icon: Images },
  settings: { label: 'API 设置', icon: Settings2 },
};
export type StudioView = keyof typeof pages;
export type AssetView = 'library' | 'voices' | 'actions' | 'scenes';

export function currentView(): StudioView {
  const key = window.location.hash.slice(1);
  return Object.prototype.hasOwnProperty.call(pages, key) ? key as StudioView : 'create';
}

interface Props {
  overview: OverviewPayload | null;
  studioLink: StudioLink;
  view: StudioView;
  theme: 'light' | 'dark';
  onToggleTheme: () => void;
}

export function StudioSidebar({ overview, view }: Pick<Props, 'overview' | 'view'>) {
  const { isMobile, setOpenMobile, open } = useSidebar();
  const compact = !isMobile && !open;
  const persona = overview?.persona;
  const close = () => setOpenMobile(false);
  const navItem = (id: StudioView) => {
    const { label, icon: Icon } = pages[id];
    return (
      <a key={id} href={`#${id}`} onClick={close} aria-current={view === id ? 'page' : undefined}
        title={label} aria-label={label} className={`flex h-10 shrink-0 items-center gap-3 rounded-lg text-sm transition-colors hover:bg-sidebar-accent focus-visible:outline-2 aria-[current=page]:bg-sidebar-primary aria-[current=page]:font-semibold aria-[current=page]:text-sidebar-primary-foreground ${compact ? 'justify-center' : 'px-3'}`}>
        <Icon className="size-[18px] shrink-0" strokeWidth={1.7} />
        {!compact && <><span>{label}</span>{id === 'history' && <span className="ml-auto text-xs tabular-nums opacity-75">{overview?.campaigns.length}</span>}</>}
      </a>
    );
  };
  return (
    <Sidebar collapsible="icon">
      <div className="flex h-full min-h-0 flex-col bg-sidebar text-foreground">
        <div className={`flex h-20 shrink-0 items-center gap-3 ${compact ? 'justify-center' : 'px-5'}`}>
          {persona?.portrait_url ? <img src={persona.portrait_url} alt="小礼" className="size-10 rounded-full object-cover object-top ring-1 ring-sidebar-border" /> : <Aperture />}
          {!compact && <div><div className="font-semibold tracking-wide">衢有礼内容工坊</div>
            <div className="mt-0.5 text-xs opacity-70">{persona?.brand_slogan || '南孔圣地·衢州有礼'}</div></div>}
          {isMobile && <button type="button" className="ml-auto p-2" onClick={close} aria-label="关闭导航"><X className="size-4" /></button>}
        </div>
        <nav aria-label="工坊导航" className={`flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto pb-4 ${compact ? 'px-2' : 'px-3'}`}>
          {!compact && <p className="px-3 pt-4 pb-2 text-xs tracking-wider opacity-65">创作工作台</p>}
          {navItem('create')}
          {overview?.library && navItem('board')}
          {navItem('review')}
          {navItem('history')}
          {overview?.capabilities.showcase_url && navItem('showcase')}
          {overview?.library && <>
            <div className="mx-3 my-3 border-t border-sidebar-border" />
            {!compact && <p className="px-3 pb-2 text-xs tracking-wider opacity-65">小礼资产库</p>}
            {navItem('library')}{navItem('voices')}{navItem('actions')}{navItem('scenes')}
          </>}
        </nav>
        <div className={`shrink-0 border-t border-sidebar-border py-3 ${compact ? 'px-2' : 'px-3'}`}>{navItem('settings')}</div>
      </div>
    </Sidebar>
  );
}

export function WorkspaceBar({ studioLink, theme, onToggleTheme, view }: Omit<Props, 'overview'>) {
  const { isMobile, open } = useSidebar();
  const toggleLabel = theme === 'dark' ? '切换浅色外观' : '切换深色外观';
  return (
    <header className="sticky top-0 z-20 flex h-15 items-center gap-3 border-b bg-background px-4 sm:px-6">
      <SidebarTrigger aria-label={isMobile || !open ? '展开导航' : '收起导航'} title="切换导航 (⌘/Ctrl+B)" />
      <h1 className="border-s ps-3 text-base font-semibold">{pages[view].label}</h1>
      <span role="status" className="ml-auto flex items-center gap-2 text-xs text-muted-foreground">
        <span className={`size-2 rounded-full ${studioLink === 'online' ? 'bg-success' : 'bg-muted-foreground'}`} />
        {studioLink === 'online' ? '本机工坊在线' : studioLink === 'offline' ? '工坊离线' : '正在连接'}
      </span>
      <Button variant="ghost" size="icon-sm" onClick={onToggleTheme} aria-label={toggleLabel} title={toggleLabel}>
        {theme === 'dark' ? <Sun /> : <Moon />}
      </Button>
    </header>
  );
}
