import { channels, fields, fieldKeys, keys, type Draft } from './campaign.ts';

const introductions: Record<string, string> = {
  ancient_city_night: '先看城楼，再找巷灯',
  xianla_food_tour: '把烤饼掰开，给同行的人留半只',
  lanke_go_mountain: '从我的棋子簪讲起，把传说和实景分开',
  longyou_kaihua_art: '先找石壁上的凿痕，不急着猜石窟的用途',
};

export function draftReply(next: Draft, previous?: Draft, shortened = false): string {
  if (!previous) {
    const angle = next.topic_id && introductions[next.topic_id];
    return angle
      ? `六端稿写好了。咱们${angle}。可以挑一端细读，哪句不顺口，我再陪你改。`
      : '我先把这个想法写成六端初稿了。挑一端看看，想加哪个实景、改哪句话，都可以接着告诉我。';
  }
  const changed = keys.filter(key => fieldKeys.some(field => next.scripts[key][field] !== previous.scripts[key][field]));
  if (!changed.length) return '这次没有改动，原稿还在。';
  const detail = fieldKeys.filter(field => changed.some(key => next.scripts[key][field] !== previous.scripts[key][field]));
  const names = changed.length === keys.length ? '六端' : changed.map(key => channels[key]).join('、');
  const change = changed.length > 1 && detail.length > 1 ? '有更新' : `的${detail.map(field => fields[field]).join('、')}改好了`;
  return `${names}${change}。${changed.length < keys.length ? '其余平台没动。' : ''}${shortened ? '我按每秒约 4 字缩短了口播，听听结尾顺不顺。' : ''}`;
}
