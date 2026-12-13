export const emptyKeys = {
  openrouter_key: '', minimax_key: '', kling_access: '', kling_secret: '', ark_key: '', token: '',
};

export const initialSettings = {
  ...emptyKeys,
  copy_provider: 'openrouter', copy_model: 'openai/gpt-4o-mini',
  region: 'cn', speech_model: 'speech-2.8-hd',
  minimax: 'MiniMax-Hailuo-2.3', kling: 'kling-v2-6', seedance: 'doubao-seedance-1-5-pro-251215',
  skip: false, macLocal: false,
};
export type Settings = typeof initialSettings;

export function jobSettings(s: Settings, engine: string) {
  if (s.macLocal) return { copy_provider: 'template', speech_provider: 'macos_say' };
  const copy = s.copy_provider === 'template' ? { copy_provider: 'template' } : {
    copy_provider: 'openrouter', copy_model: s.copy_model.trim(), openrouter_key: s.openrouter_key.trim(),
  };
  if (s.skip) return copy;
  const speech = { region: s.region, speech_model: s.speech_model.trim(), minimax_key: s.minimax_key.trim() };
  const common = { ...copy, ...speech };
  switch (engine) {
    case 'kling': return { ...common, video_model: s.kling.trim(), kling_access: s.kling_access.trim(), kling_secret: s.kling_secret.trim() };
    case 'seedance': return { ...common, video_model: s.seedance.trim(), ark_key: s.ark_key.trim() };
    case 'minimax': return { ...common, video_model: s.minimax.trim() };
    default: return common;
  }
}
