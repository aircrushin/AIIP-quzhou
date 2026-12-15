import grandpaPortrait from '@/assets/nankong-grandpa.svg';
import deerPortrait from '@/assets/happy-deer.svg';

export const cityIpCompanions = {
  '南孔爷爷': {
    portrait: grandpaPortrait,
    alt: '白发长须、身穿黛绿儒衫、拱手行礼的南孔爷爷',
    positioning: '用长辈讲故事的方式，把衢州孔氏南宗的故事与日常礼仪讲给游客听。',
    traits: '温厚、从容，说典故时先从一件身边的小事讲起。',
    visual: '白发长须、黛绿交领儒衫，拱手迎客。',
    scenes: '孔氏南宗家庙导览、南孔礼仪科普、亲子研学故事。',
    greeting: '来，先行一礼，再听我讲一个衢州的故事。',
  },
  '快乐小鹿': {
    portrait: deerPortrait,
    alt: '长着圆钝鹿角、戴青绿铃铛领巾的快乐小鹿',
    positioning: '把游园和逛城变成一场寻宝游戏，邀请小朋友和家长一起发现衢州。',
    traits: '活泼、好奇，喜欢边走边找线索，用简单的小任务邀请大家参与。',
    visual: '圆钝鹿角、奶油色梅花斑和青绿铃铛领巾。',
    scenes: '亲子游园、自然观察、景区集章与节庆互动。',
    greeting: '跟上我的小脚印，看看下一站能找到什么！',
  },
} as const;

export type CityIpCompanion = keyof typeof cityIpCompanions;

export function isCityIpCompanion(name: string): name is CityIpCompanion {
  return Object.hasOwn(cityIpCompanions, name);
}
