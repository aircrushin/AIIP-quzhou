import { useState } from 'react';
import { jobSettings, type Settings } from '@/lib/ai-settings';
import { planCampaign, streamCampaign } from '@/lib/api';
import type { CampaignEvent } from '@/lib/campaign-stream';

type Method = 'claude' | 'cloud' | 'local';

export function useCampaignPlanner(settings: Settings, allowClaude: boolean, locked: boolean) {
  const [choice, setChoice] = useState<Method>('claude');
  const cloudReady = settings.copy_provider !== 'template' && !!settings.copy_key.trim() && !!settings.copy_model.trim();
  const method = (choice === 'claude' && !allowClaude) || (choice === 'cloud' && !cloudReady) ? 'local' : choice;
  const selector = allowClaude || cloudReady ? (
    <select aria-label="文案方式" value={method} disabled={locked} onChange={e => setChoice(e.target.value as Method)}>
      {allowClaude && <option value="claude">Claude Code</option>}
      <option value="local">本地模板</option>
      {cloudReady && <option value="cloud">云端 · {settings.copy_provider}</option>}
    </select>
  ) : <a href="#settings" className="hover:underline">本地模板 · 配置文案服务</a>;

  function prepare(request: Omit<Parameters<typeof planCampaign>[0], 'ai'>, names: string) {
    const token = settings.token.trim();
    if (method === 'local') {
      if (request.instruction) throw new Error(allowClaude ? '自由润色请切换到 Claude Code。' : '自由润色请配置文案服务并选择云端。');
      return () => planCampaign({ ...request, ai: { copy_provider: 'template' } }, token);
    }
    const destination = method === 'claude' ? 'Claude Code' : `${settings.copy_provider}（${settings.copy_api || settings.copy_model}）`;
    if (!window.confirm(`将选题、${names}文稿和本次要求发送至 ${destination}，可能消耗额度。确认发送？`)) return null;
    if (method === 'claude') return (emit: (event: CampaignEvent) => void, signal: AbortSignal) => streamCampaign(request, token, emit, signal);
    return () => planCampaign({ ...request, ai: jobSettings({ ...settings, skip: true, macLocal: false }, '') }, token);
  }
  return { selector, prepare, method };
}
