import type { ReactNode } from 'react';
import type { TopicItem } from '@/types/studio';

const topics: Record<string, { title: string; detail: string; image: string }> = {
  ancient_city_night: { title: '水亭门夜游', detail: '先看城楼，还是先找巷灯？', image: 'shuitingmen_night' },
  xianla_food_tour: { title: '马站底寻味', detail: '分一只烤饼，给怕辣的人留一口。', image: 'quzhou_kaobing' },
  lanke_go_mountain: { title: '烂柯山与江郎山', detail: '从小礼的棋子簪讲起。', image: 'lanke_weiqi' },
  longyou_kaihua_art: { title: '龙游石窟与开化根雕', detail: '先看看石室墙上的凿痕。', image: 'longyou_caves' },
};

export function XiaoliWelcome({ portrait, choices, disabled, onChoose, children }: {
  portrait: string; choices: TopicItem[]; disabled: boolean; onChoose: (topic: TopicItem) => void; children: ReactNode;
}) {
  return <section aria-labelledby="xiaoli-welcome" className="mx-auto max-w-3xl space-y-6 py-4 sm:py-10">
    <div className="space-y-3 text-center">
      {portrait && <img src={portrait} alt="小礼" width={96} height={96}
        className="mx-auto size-24 rounded-full object-cover object-top" />}
      <p className="text-sm text-muted-foreground">见面有礼，我是小礼。</p>
      <h2 id="xiaoli-welcome" className="text-xl font-semibold sm:text-2xl">今天想带大家去衢州哪里逛逛？</h2>
    </div>
    {children}
    {choices.length > 0 && <div className="space-y-3">
      <h3 className="text-sm font-medium">不妨从一个实景聊起</h3>
      <ul className="grid grid-cols-2 gap-x-3 gap-y-4 sm:grid-cols-4">
        {choices.map(topic => {
          const story = topics[topic.id];
          return <li key={topic.id} className="min-w-0">
            <button type="button" disabled={disabled} onClick={() => onChoose(topic)}
              className="group grid w-full cursor-pointer gap-1.5 rounded-lg text-left focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ring disabled:cursor-not-allowed disabled:opacity-60">
              {story && <img src={`/files/assets/broll/${story.image}.jpg`} alt="" width={320} height={180} className="aspect-video w-full rounded-lg object-cover" />}
              <span className="text-sm font-semibold group-hover:underline">{story?.title ?? topic.title}</span>
              {story && <span className="text-sm leading-5 text-muted-foreground">{story.detail}</span>}
            </button>
          </li>;
        })}
      </ul>
    </div>}
  </section>;
}

export function XiaoliByline({ portrait }: { portrait: string }) {
  return <div className="flex items-center gap-3 border-b pb-3">
    {portrait && <img src={portrait} alt="" width={40} height={40} className="size-10 rounded-full object-cover object-[center_20%]" />}
    <div><p className="font-semibold">小礼</p><p className="text-sm text-muted-foreground">和你一起改六端稿</p></div>
  </div>;
}
