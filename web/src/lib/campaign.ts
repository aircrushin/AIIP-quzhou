export const channels = {
  douyin: '抖音', xiaohongshu: '小红书', shipinhao: '视频号', bilibili: 'B站', wechat_mp: '公众号', weibo: '微博',
};
export type Channel = keyof typeof channels;
export const keys = Object.keys(channels) as Channel[];
export const fields = {
  title: '标题', caption_body: '正文', spoken_script: '口播稿', cover_headline: '封面标题', cover_subheadline: '封面副标题',
};
export type Field = keyof typeof fields;
export type Copy = Record<Field, string>;
export type Source = { topic_id?: string | null; custom_brief?: string | null };
export type Draft = Source & { scripts: Record<Channel, Copy> };
export const limits = { title: 300, caption_body: 12000, spoken_script: 4000, cover_headline: 120, cover_subheadline: 300 };
export const fieldKeys = Object.keys(fields) as Field[];

export function draftProblem(draft: Draft) {
  for (const key of keys) {
    for (const f of fieldKeys) {
      const text = draft.scripts[key]?.[f];
      if (!text?.trim() || text.length > limits[f]) return `请检查${channels[key]}的${fields[f]}（1 至 ${limits[f]} 字）。`;
    }
  }
  return '';
}

export function scopeFor(message: string, active: Channel) {
  // A platform mentioned inside replacement text is not an editing target.
  const prefix = message.split(/改成|换成|设为|改为|替换为|[：:]/)[0];
  if (/全平台|六端|所有平台|六个平台|全部平台/.test(prefix)) return keys;
  const named = keys.filter(key => prefix.toLowerCase().includes(channels[key].toLowerCase()));
  return named.length ? named : [active];
}

export function patch(draft: Draft, targets: Channel[], update: (copy: Copy, key: Channel) => Copy): Draft {
  const scripts = { ...draft.scripts };
  for (const key of targets) scripts[key] = update(scripts[key], key);
  return { ...draft, scripts };
}

export function localChange(draft: Draft, targets: Channel[], message: string) {
  const direct = message.match(/(封面副标题|封面标题|标题|正文|文案|口播稿?|开头)\s*(?:改成|换成|改为|设为|替换为|[：:])\s*[：:]?\s*(.+)$/s);
  if (direct) {
    const [, label, text] = direct;
    return patch(draft, targets, (copy, key) => {
      const field = fieldKeys.find(f => fields[f] === label) ?? (label === '口播' ? 'spoken_script' : 'caption_body');
      if (label !== '开头') return { ...copy, [field]: text.trim() };
      const body = key === 'wechat_mp' || key === 'weibo' ? 'caption_body' : 'spoken_script';
      return { ...copy, [body]: text.trim() + copy[body].replace(/^[^。！？\n]*[。！？\n]?/, '') };
    });
  }
  const shorten = message.match(/(?:控制在|缩短到|压缩到|缩到|限制在)\s*(\d{1,3})\s*秒/);
  if (shorten && Number(shorten[1]) > 0) {
    const length = Number(shorten[1]) * 4;
    return patch(draft, targets, copy => {
      const chars = Array.from(copy.spoken_script);
      if (chars.length <= length) return copy;
      const prefix = chars.slice(0, length - 1).join('');
      const boundary = Math.max(prefix.lastIndexOf('。'), prefix.lastIndexOf('！'), prefix.lastIndexOf('？'), prefix.lastIndexOf('，'));
      return { ...copy, spoken_script: (boundary > length / 2 ? prefix.slice(0, boundary) : prefix) + '。' };
    });
  }
  return null;
}
