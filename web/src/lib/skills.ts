export const skills = {
  auto: { label: '智能选择', hint: '按这条消息匹配技能', example: '告诉小礼你的想法，输入 / 选技能，@ 引用素材' },
  strategy: { label: '文旅营销策划', hint: '游客定位、选题和排期', example: '为水亭门夜游策划一周亲子活动' },
  social: { label: '全媒体内容创作', hint: '平台文案、图文和口播建议', example: '把衢州烤饼写成一篇小红书笔记' },
  experiment: { label: '营销实验复盘', hint: 'A/B 测试设计和数据分析', example: '为水亭门短片设计两种开场，比较三秒留存' },
  storyboard: { label: '分镜编导', hint: '生成或修改右侧拍摄稿', example: '拍三镜水亭门，最后一镜换成烤饼' },
};
export type Skill = keyof typeof skills;
export const skillIds = Object.keys(skills) as Skill[];

// Only interpret a leading slash. Preserve URLs, A/B and regular @ mentions.
export function skillInput(text: string) {
  const match = text.match(/^[/／](?:quzhou-)?([^\s]*)(\s[\s\S]*)?$/i);
  if (!match) return null;
  const query = match[1].toLowerCase().replace(/^quzhou-/, '');
  const options = skillIds.filter(id => id.startsWith(query) || skills[id].label.toLowerCase().includes(query));
  if (!match[2]) return { options, command: null };
  const id = options.find(key => key === query || skills[key].label === query);
  return id ? { options, command: { id, message: match[2].trimStart() } } : null;
}
