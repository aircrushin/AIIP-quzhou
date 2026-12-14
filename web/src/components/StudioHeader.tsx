import { Aperture, GalleryHorizontalEnd, Library, MessageCircle, Moon, Settings2, Sun, X } from 'lucide-react';
import { Tabs, TabsList, TabsPanel, TabsTab } from '@/components/ui/tabs';
import type { ReactNode } from 'react';
import { Sidebar, SidebarTrigger, useSidebar } from '@/components/ui/sidebar';
import { Button } from '@/components/ui/button';
import type { StudioLink } from '@/lib/studio-status';
import type { OverviewPayload } from '@/types/studio';

const pages = {
  create: { label: '与小礼创作', icon: MessageCircle },
  history: { label: '我的作品', icon: GalleryHorizontalEnd },
  library: { label: 'IP 资产', icon: Library },
  settings: { label: '设置', icon: Settings2 },
};
// Keep existing hash links, but group their titles and navigation by task.
const subpages = { chat: 'create', review: 'history', board: 'history', showcase: 'history' } as const;
const assetTabs = {
  library: '小礼档案',
  voices: '声音试听',
  actions: '动作库',
  scenes: '衢州实景',
};
export type AssetView = keyof typeof assetTabs;
export type StudioView = keyof typeof pages | keyof typeof subpages | AssetView;

function sectionFor(view: StudioView): keyof typeof pages {
  if (isAssetView(view)) return 'library';
  return view === 'create' || view === 'history' || view === 'settings' ? view : subpages[view];
}

export function isAssetView(view: string): view is AssetView {
  return Object.prototype.hasOwnProperty.call(assetTabs, view);
}

export function currentView(): StudioView {
  const key = window.location.hash.slice(1);
  return isAssetView(key) || Object.prototype.hasOwnProperty.call(subpages, key) || Object.prototype.hasOwnProperty.call(pages, key) ? key as StudioView : 'create';
}

export function AssetTabs({ view, children }: { view: AssetView; children: ReactNode }) {
  return (
    <Tabs value={view} onValueChange={value => { window.location.hash = value; }} className="gap-5">
      <div className="overflow-x-auto border-b">
        <TabsList aria-label="资产分类" variant="underline" className="w-max min-w-full sm:min-w-0">
          {Object.entries(assetTabs).map(([id, label]) => (
            <TabsTab key={id} value={id} className="px-2 text-sm sm:px-4">{label}</TabsTab>
          ))}
        </TabsList>
      </div>
      <TabsPanel key={view} value={view}>{children}</TabsPanel>
    </Tabs>
  );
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
  const page = sectionFor(view);
  const navItem = (id: keyof typeof pages) => {
    const { label, icon: Icon } = pages[id];
    const target = id === 'create' && overview?.capabilities.local_chat && overview.library ? 'chat' : id;
    return (
      <a key={id} href={`#${target}`} onClick={close} aria-current={page === id ? 'page' : undefined}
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
          {navItem('create')}
          {navItem('history')}
          {navItem('library')}
        </nav>
        <div className={`shrink-0 border-t border-sidebar-border py-3 ${compact ? 'px-2' : 'px-3'}`}>{navItem('settings')}</div>
      </div>
    </Sidebar>
  );
}

export function WorkspaceBar({ studioLink, theme, onToggleTheme, view, overview }: Props) {
  const { isMobile, open } = useSidebar();
  const toggleLabel = theme === 'dark' ? '切换浅色外观' : '切换深色外观';
  return (
    <header className="sticky top-0 z-20 flex h-15 shrink-0 items-center gap-2 sm:gap-3 border-b bg-background px-4 sm:px-6">
      <SidebarTrigger aria-label={isMobile || !open ? '展开导航' : '收起导航'} title="切换导航 (⌘/Ctrl+B)" />
      <h1 className={`shrink-0 border-s ps-3 text-base font-semibold ${sectionFor(view) === 'create' && overview?.capabilities.local_chat && overview.library ? 'max-md:sr-only' : ''}`}>{pages[sectionFor(view)].label}</h1>
      {(view === 'chat' || view === 'create') && overview?.capabilities.local_chat && overview.library && (
        <nav aria-label="创作方式" className="flex shrink-0 rounded-lg bg-muted p-1 text-xs sm:ms-3 sm:text-sm">
          {([['chat', '对话创作'], ['create', '六端策划']] as const).map(([id, label]) => (
            <a key={id} href={`#${id}`} aria-current={view === id ? 'page' : undefined}
              className="rounded-md px-2 py-1.5 text-muted-foreground hover:text-foreground aria-[current=page]:bg-background aria-[current=page]:font-medium aria-[current=page]:text-foreground sm:px-3">
              {label}
            </a>
          ))}
        </nav>
      )}
      <span role="status" className="ml-auto flex items-center gap-2 whitespace-nowrap text-xs text-muted-foreground">
        <span className={`size-2 rounded-full ${studioLink === 'online' ? 'bg-success' : 'bg-muted-foreground'}`} />
        <span className="max-md:sr-only">{studioLink === 'online' ? '本机工坊在线' : studioLink === 'offline' ? '工坊离线' : '正在连接'}</span>
      </span>
      <Button variant="ghost" size="icon-sm" onClick={onToggleTheme} aria-label={toggleLabel} title={toggleLabel}>
        {theme === 'dark' ? <Sun /> : <Moon />}
      </Button>
    </header>
  );
}
