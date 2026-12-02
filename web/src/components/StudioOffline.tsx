import { ServerOff } from 'lucide-react';
import { Button } from '@/components/ui/button';
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from '@/components/ui/empty';
import { Frame, FramePanel } from '@/components/ui/frame';

interface StudioOfflineProps {
  onRetry: () => void;
}

export function StudioOffline({ onRetry }: StudioOfflineProps) {
  return (
    <Frame>
      <FramePanel className="flex min-h-[480px] items-center justify-center px-6 py-16">
        <Empty>
          <EmptyHeader className="max-w-lg">
            <EmptyMedia variant="icon">
              <ServerOff className="size-5" />
            </EmptyMedia>
            <EmptyTitle aria-live="polite" role="heading" aria-level={1}>
              本机工坊未在线
            </EmptyTitle>
            <EmptyDescription className="text-pretty">
              页面已经打开。生成、预览、历史批次和重混剪仍在你的 Windows
              电脑上完成，需要本机工坊和 Cloudflare Tunnel 同时在线。请开机并运行{' '}
              <code className="whitespace-nowrap font-mono text-foreground">quzhou-ip studio</code>
              （默认 127.0.0.1:8765），确认隧道已连接后再检测一次。
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button onClick={onRetry}>重新检测</Button>
          </EmptyContent>
        </Empty>
      </FramePanel>
    </Frame>
  );
}
