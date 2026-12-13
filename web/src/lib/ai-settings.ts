export const emptyKeys = {
  copy_key: '', minimax_key: '', kling_access: '', kling_secret: '', ark_key: '', token: '',
};

export const initialSettings = {
  ...emptyKeys,
  copy_provider: 'openrouter', copy_model: '', copy_api: '',
  region: 'cn', speech_model: 'speech-2.8-hd',
  minimax: 'MiniMax-Hailuo-2.3', kling: 'kling-v2-6', seedance: 'doubao-seedance-1-5-pro-251215',
  speech: 'default', edgeVoice: 'zh-CN-XiaoxiaoNeural', edgeRate: '4', edgePitch: '0',
  skip: false, macLocal: false, macEngine: 'wav2lip',
};
export type Settings = typeof initialSettings;

export function selectProvider(s: Settings, id: string, api: string): Settings {
  return { ...s, copy_provider: id, copy_api: api, copy_model: '', copy_key: '' };
}

export function jobSettings(s: Settings, engine: string) {
  const edge = { speech_provider: 'edge_tts', edge_rate: s.edgeRate, edge_pitch: s.edgePitch };
  if (s.macLocal && s.speech === 'edge_tts' && !s.skip) return { copy_provider: 'template', ...edge };
  if (s.macLocal) return { copy_provider: 'template', speech_provider: 'macos_say' };
  const copy = s.copy_provider === 'template' ? { copy_provider: 'template' } : {
    copy_provider: s.copy_provider, copy_model: s.copy_model.trim(), copy_key: s.copy_key.trim(),
    ...(s.copy_api ? { copy_api: s.copy_api } : {}),
  };
  if (s.skip) return copy;
  const speech = s.speech === 'edge_tts' ? {
    ...edge, ...(engine === 'minimax' ? { region: s.region, minimax_key: s.minimax_key.trim() } : {}),
  } : { region: s.region, speech_model: s.speech_model.trim(), minimax_key: s.minimax_key.trim() };
  const common = { ...copy, ...speech };
  switch (engine) {
    case 'kling': return { ...common, video_model: s.kling.trim(), kling_access: s.kling_access.trim(), kling_secret: s.kling_secret.trim() };
    case 'seedance': return { ...common, video_model: s.seedance.trim(), ark_key: s.ark_key.trim() };
    case 'minimax': return { ...common, video_model: s.minimax.trim() };
    default: return common;
  }
}
