import type { Library, PersonaInfo, ShotEdit } from '../types/studio.ts';
import { emptyChat, type ChatState } from './chat.ts';

export interface FinalsSubtitle {
  index: number;
  start_sec: number;
  end_sec: number;
  duration_sec: number;
  start_tc: string;
  end_tc: string;
  text: string;
}

export interface FinalsDialogueLine {
  speaker: string;
  stage_note: string;
  text: string;
}

export interface FinalsShot {
  number: string;
  index: number;
  act_number: number;
  act_id: string;
  act_title: string;
  start_sec: number;
  end_sec: number;
  duration_sec: number;
  time_range: string;
  framing: string;
  visual: string;
  dialogue: string;
  lines: FinalsDialogueLine[];
  speakers: string[];
  audio_and_cut: string;
  subtitles: FinalsSubtitle[];
  recommended_action: string;
  recommended_scene: string;
  scene_url: string;
  action_url: string;
  on_camera_quyouli: boolean;
  key_moment: string;
}

export interface FinalsAct {
  act_number: number;
  id: string;
  title: string;
  short_title: string;
  start_sec: number;
  end_sec: number;
  duration_sec: number;
  time_range: string;
  shot_numbers: string[];
}

export interface FinalsProductionNote {
  title: string;
  shot_refs: string[];
  detail: string;
}

export interface FinalsSpecs {
  duration_sec: number;
  shot_count: number;
  act_count: number;
  subtitle_count: number;
  aspect_ratio: string;
  resolution: string;
  fps: number;
  raw_spec: string;
}

export interface FinalsAssets {
  portrait_url: string;
  showcase_video_url: string;
  action_urls: Record<string, string>;
  scene_urls: Record<string, string>;
}

export interface FinalsShowcase {
  title: string;
  subtitle: string;
  specs: FinalsSpecs;
  characters: string;
  logline: string;
  director_note: string;
  reading_note: string;
  recording_note: string;
  acts: FinalsAct[];
  shots: FinalsShot[];
  production_notes: FinalsProductionNote[];
  subtitles: FinalsSubtitle[];
  assets: FinalsAssets;
  source_files: {
    script: string;
    subtitles: string;
  };
}

export interface PaletteSwatch {
  key: string;
  name: string;
  hex: string;
  usage: string;
}

export interface IpMatrixMember {
  name: string;
  role: string;
  current: boolean;
}

export interface RichPersonaDetail {
  ip_id: string;
  brand_slogan: string;
  name: string;
  english_name: string;
  nickname: string;
  role: string;
  positioning: string;
  portrait_url: string;
  illustrated_portrait_url: string;
  appearance: {
    style: string;
    palette: PaletteSwatch[];
    signature_elements: string[];
    avatar_video_spec: {
      target_resolution: string;
      base_footage_requirement: string;
      image_prompt_cn: string;
    };
  };
  voice: {
    style: string;
    default_provider: string;
    edge_tts_voice: string;
    edge_tts_rate: string;
    edge_tts_pitch: string;
    sample_script: string;
    recommended_engines: string[];
  };
  personality: {
    traits: string[];
    catchphrases: {
      opening: string[];
      closing: string[];
    };
  };
  compliance_guardrails: string[];
  ip_matrix: IpMatrixMember[];
}

export type ShotFilter = 'all' | 'act_1' | 'act_2' | 'act_3' | 'on_camera' | 'key_moments';

export const FALLBACK_RICH_PERSONA: RichPersonaDetail = {
  ip_id: 'quzhou-nan-kong-quliyou',
  brand_slogan: '南孔圣地·衢州有礼',
  name: '衢有礼',
  english_name: 'QuYouli',
  nickname: '小礼 / 有礼官',
  role: '衢州文旅 AI 数字人首席礼遇官',
  positioning:
    '立足「南孔圣地·衢州有礼」城市品牌，与既有吉祥物「南孔爷爷」「快乐小鹿」形成互补：南孔爷爷代表厚重儒风，快乐小鹿代表萌趣吉祥，而「衢有礼」定位为 24 岁新中式青年数字文旅推荐官，兼具温润礼仪感与爱吃爱逛的烟火气，专门承接短视频口播、图文种草、直播带逛与智能导览。',
  portrait_url: '/files/assets/avatar/quyouli_real.png',
  illustrated_portrait_url: '/files/assets/avatar/quyouli_portrait.png',
  appearance: {
    style: '新中式国潮写实 / 2.5D 轻国风青年女性（可同步衍生男版「衢子衿」作双主播）',
    palette: [
      { key: 'primary', name: '南孔青瓷黛', hex: '#1C3D3A', usage: '宋韵青瓷立领轻衫主色 · 沉静儒雅' },
      { key: 'accent', name: '有礼朱砂红', hex: '#B83B2A', usage: '有礼朱砂印章点缀 · 鲜辣烟火气' },
      { key: 'gold', name: '烂柯流金', hex: '#C99A4E', usage: '袖口古城云纹与烂柯金线 · 历史温润感' },
      { key: 'paper', name: '宣纸暖白', hex: '#F7F3EA', usage: '宣纸底色与留白呼吸 · 东方书卷气' },
    ],
    signature_elements: [
      '改良宋韵青瓷色立领马面/轻衫，袖口暗绣水亭门古城云纹',
      '发间一枚围棋黑白子造型玉簪（呼应烂柯山围棋圣地）',
      '腰间挂饰常山胡柚/鹿鸣纹香囊',
      '开场与结尾标志性手势：行「作揖礼」',
    ],
    avatar_video_spec: {
      target_resolution: '1080x1920 (竖屏) / 1920x1080 (横屏)',
      base_footage_requirement: '15-60秒正面半身无遮挡微动态母版视频（供 Duix-Avatar / MuseTalk / LiveTalking 驱动）',
      image_prompt_cn:
        '24岁中国新中式文旅推荐官女性，温润亲切微笑，身穿青瓷黛色宋韵改良汉服轻衫，袖口有水亭门暗纹，发间插一枚黑白围棋子玉簪，背景为傍晚柔光下的衢州水亭门古城灯火与虚化廊桥，正面半身构图，适合数字人口型驱动，面部光线均匀无遮挡，电影级人像摄影，8K高清。',
    },
  },
  voice: {
    style: '温润清亮、亲切自然，讲文化时沉静克制，聊鲜辣美食时有活力和烟火气',
    default_provider: 'edge_tts',
    edge_tts_voice: 'zh-CN-XiaoxiaoNeural',
    edge_tts_rate: '+4%',
    edge_tts_pitch: '+0Hz',
    sample_script:
      '各位贵客安好，作揖有礼啦！我是衢州文旅推荐官衢有礼。白天带你看水亭门古墙、烂柯山石梁，晚上去吃一锅鲜辣入味的衢州鸭头，再配一瓶冰镇双柚汁，这才是南孔圣地的正确打开方式！',
    recommended_engines: [
      'Duix-Avatar 内置 Fish Speech (18180端口，10-30秒真人干声即可克隆)',
      'CosyVoice 2 / GPT-SoVITS（适合定制「带一点衢州亲切语调的普通话」品牌专属声纹）',
    ],
  },
  personality: {
    traits: [
      '有礼而不拘谨：开场一句「作揖有礼啦」或「各位贵客安好」，迅速拉近距离',
      '懂文脉更懂玩法：把南孔、烂柯典故讲成 15 秒能听懂的故事，立刻落地到怎么逛、怎么拍、怎么吃',
      '鲜辣烟火气：提到三头一掌、衢州烤饼、双柚汁、龙游发糕会眼睛放光，给出真实辣度提示',
      '真诚省心攻略派：主动提示「全球免费游衢州」等惠民政策需以当年官方公告为准，不夸大不误导',
    ],
    catchphrases: {
      opening: [
        '作揖有礼啦！我是衢州文旅推荐官衢有礼。',
        '各位贵客安好！来南孔圣地，小礼先给你作个揖。',
        '江浙沪周末别再人挤人了！小礼带你解锁宝藏小城衢州。',
      ],
      closing: [
        '南孔圣地，衢州有礼，我在衢州等你来打卡！',
        '收藏这条攻略，评论区告诉我你最想先吃鸭头还是先逛古城！',
        '行作揖礼，迎天下客，记得关注小礼，带你花小钱玩透衢州！',
      ],
    },
  },
  compliance_guardrails: [
    '涉及「全球免费游衢州」等免费开放时段与景区名单，必须提示「具体开放日期与预约规则以衢州文旅官方最新公告为准」。',
    '不虚构票价、交通班次或未经核实的优惠额度；所有历史典故需基于公认史实与地方志。',
    '推荐鲜辣美食时标注辣度友好提示（微辣/中辣/特辣，可配双柚汁或水晶糕解辣）。',
    '数字人生成内容建议在平台合规位置标注「AI数字人辅助生成」，符合网信办及各平台AIGC标识规范。',
  ],
  ip_matrix: [
    { name: '南孔爷爷', role: '厚重儒风 · 城市文化图腾', current: false },
    { name: '快乐小鹿', role: '萌趣吉祥 · 亲和文旅吉祥物', current: false },
    { name: '衢有礼', role: '24 岁新中式青年数字礼遇官 · 口播 / 种草 / 导览', current: true },
  ],
};

function makeFallbackShot(
  number: string,
  index: number,
  actNumber: number,
  actTitle: string,
  startSec: number,
  endSec: number,
  framing: string,
  visual: string,
  dialogue: string,
  lines: FinalsDialogueLine[],
  audioAndCut: string,
  recommendedScene: string,
  recommendedAction: string,
  onCamera: boolean,
  keyMoment = '',
): FinalsShot {
  const sceneFile: Record<string, string> = {
    shuitingmen_gate: '/files/assets/broll/shuitingmen_gate.jpg',
    shuitingmen_lanterns: '/files/assets/broll/shuitingmen_night.jpg',
    lanke_mountain: '/files/assets/broll/lanke_weiqi.jpg',
    quzhou_kaobing: '/files/assets/broll/quzhou_kaobing.jpg',
  };
  return {
    number,
    index,
    act_number: actNumber,
    act_id: `act_${actNumber}`,
    act_title: actTitle,
    start_sec: startSec,
    end_sec: endSec,
    duration_sec: Math.round((endSec - startSec) * 100) / 100,
    time_range: `${String(startSec.toFixed(2)).padStart(5, '0')}–${String(endSec.toFixed(2)).padStart(5, '0')}`,
    framing,
    visual,
    dialogue,
    lines,
    speakers: Array.from(new Set(lines.map(item => item.speaker))),
    audio_and_cut: audioAndCut,
    subtitles: [],
    recommended_action: recommendedAction,
    recommended_scene: recommendedScene,
    scene_url: sceneFile[recommendedScene] ?? '',
    action_url: `/files/assets/avatar/actions/${recommendedAction}_25fps.mp4`,
    on_camera_quyouli: onCamera,
    key_moment: keyMoment,
  };
}

export const FALLBACK_FINALS_SHOWCASE: FinalsShowcase = {
  title: '《这一手，你先》',
  subtitle: '衢有礼 · 决赛主片分镜',
  specs: {
    duration_sec: 60,
    shot_count: 17,
    act_count: 3,
    subtitle_count: 19,
    aspect_ratio: '16:9',
    resolution: '1920 × 1080',
    fps: 25,
    raw_spec: '60 秒 · 17 镜 · 16:9 横屏 · 1920 × 1080 · 25 fps',
  },
  characters: '衢有礼（小礼）和一位赶车的游客（镜头就是游客的眼睛，只露手、只闻声）。',
  logline: '一年前，小礼记住了这位过客吃烤饼的口味。一年后，她发现，对方也记住了她的。',
  director_note: '开场问的是千年，故事只过了一年。小礼出场时郑重作揖，重逢时却抢着替对方点单。两次都是她的见面礼。',
  reading_note: '时间为从片头起算的秒数，右端是下一镜的第一帧。全片按硬切计时，声音可以先于画面进入。客＝游客，礼＝小礼，只有引号里的字需要录音。',
  recording_note: '小礼第一声像招呼陌生人，第二年直接接话，像认出了老朋友。游客的声音离麦更近。录完先听 21.80—28.00 与 41.60—47.00 两段，确认两个人真的交换了语气。',
  acts: [
    { act_number: 1, id: 'act_1', title: '第一幕｜一盘没下成的棋', short_title: '一盘没下成的棋', start_sec: 0, end_sec: 18, duration_sec: 18, time_range: '00.00–18.00', shot_numbers: ['01', '02', '03', '04'] },
    { act_number: 2, id: 'act_2', title: '第二幕｜小礼的待客之道', short_title: '小礼的待客之道', start_sec: 18, end_sec: 35.6, duration_sec: 17.6, time_range: '18.00–35.60', shot_numbers: ['05', '06', '07', '08', '09'] },
    { act_number: 3, id: 'act_3', title: '第三幕｜一年后，回礼', short_title: '一年后，回礼', start_sec: 35.6, end_sec: 60, duration_sec: 24.4, time_range: '35.60–60.00', shot_numbers: ['10', '11', '12', '13', '14', '15', '16', '17'] },
  ],
  shots: [
    makeFallbackShot('01', 1, 1, '第一幕｜一盘没下成的棋', 0, 4, '近景，游客视角', '近景，游客视角。水亭门街边的木桌，一方空棋盘。青黛袖口从对面入画，推来一只盛着黑子的棋罐。沿罐口向上抬镜，城楼在远处。左上小字「衢州 · 水亭门」。', '客（半信半疑）：「听说在衢州，看盘棋就过了一千年？」', [{ speaker: '客', stage_note: '半信半疑', text: '听说在衢州，看盘棋就过了一千年？' }], '先听见街声和棋子在罐里轻碰。此处没有落子声。罐中黑子切到小礼发间的棋子簪。', 'shuitingmen_gate', 'action_idle', false),
    makeFallbackShot('02', 2, 1, '第一幕｜一盘没下成的棋', 4, 9.16, '正面中景', '正面中景。小礼笑着作揖，抬眼看向镜头。「衢有礼」三字随她自报姓名出现。保留完整手势和发簪。', '礼：「那是烂柯山的传说。」（抬眼）「我叫衢有礼。来一局？」', [{ speaker: '礼', stage_note: '', text: '那是烂柯山的传说。' }, { speaker: '礼', stage_note: '抬眼', text: '我叫衢有礼。来一局？' }], '作揖时起三颗轻轻的古筝拨音。最后三个字像在邀朋友坐下。', 'lanke_mountain', 'action_zuoyi', true, '作揖自报家门'),
    makeFallbackShot('03', 3, 1, '第一幕｜一盘没下成的棋', 9.16, 13.48, '俯拍', '俯拍。游客的手伸进棋罐，刚拈起一颗黑子，手机振动。手停住，改把黑子放回罐里，伸向行李箱拉杆。', '客：「糟了，我得赶车了。」', [{ speaker: '客', stage_note: '', text: '糟了，我得赶车了。' }], '手机短振两下，音乐跟着断。手持镜头随起身略微升高，别拍具体车次。', 'shuitingmen_gate', 'action_idle', false),
    makeFallbackShot('04', 4, 1, '第一幕｜一盘没下成的棋', 13.48, 18, '近景', '近景。小礼叫住游客。镜头停步，回头看她。她把本来要说的话咽回去，认真地问。', '礼：「等一下！」（停一拍）「你能吃辣吗？」', [{ speaker: '礼', stage_note: '', text: '等一下！' }, { speaker: '礼', stage_note: '停一拍', text: '你能吃辣吗？' }], '两句话中间只留行李轮停下的声音。「辣」字后，先听到烤炉边的铁夹响。', 'shuitingmen_gate', 'action_idle', true, '急停转折 · 问辣'),
    makeFallbackShot('05', 5, 2, '第二幕｜小礼的待客之道', 18, 21.8, '炉边特写', '炉边特写。师傅手边的面坯、葱花和辣椒。游客的手先轻轻挡一下辣椒，再指向葱花。', '客（有点不好意思）：「不辣，能多放点葱吗？」', [{ speaker: '客', stage_note: '有点不好意思', text: '不辣，能多放点葱吗？' }], '保留操作台的拍面声。暖色炉火接替前一场的青黛色。', 'quzhou_kaobing', 'action_idle', false),
    makeFallbackShot('06', 6, 2, '第二幕｜小礼的待客之道', 21.8, 25.2, '俯拍', '俯拍。师傅在第一份馅上又添一撮葱。小礼的袖口停在画面边上，指给游客看。', '礼（对摊主）：「老板，两个烤饼！」「一个不辣，多葱。」', [{ speaker: '礼', stage_note: '对摊主', text: '老板，两个烤饼！' }, { speaker: '礼', stage_note: '', text: '一个不辣，多葱。' }], '「多葱」和第二撮葱一起落下。用案板声起轻快节拍。', 'quzhou_kaobing', 'action_recommend', false),
    makeFallbackShot('07', 7, 2, '第二幕｜小礼的待客之道', 25.2, 28, '切小礼近景', '切小礼近景。前半句还端着，等说到「双倍」，眉眼一下亮起来。', '礼（忍着笑）：「我那个，双倍辣！」', [{ speaker: '礼', stage_note: '忍着笑', text: '我那个，双倍辣！' }], '「我那个」后空半拍，重音落在「双倍」。不要加夸张辣椒特效。', 'quzhou_kaobing', 'action_explain', true, '双倍辣反差萌'),
    makeFallbackShot('08', 8, 2, '第二幕｜小礼的待客之道', 28, 31.6, '游客视角，跳切至出炉', '游客视角，跳切至出炉。两个独立纸袋，小礼把写有「多葱」的那袋递向镜头，留下画着两枚辣椒的那袋。游客接过，回望棋桌。', '礼：「拿着，路上吃。」客：「那这盘棋呢？」', [{ speaker: '礼', stage_note: '', text: '拿着，路上吃。' }, { speaker: '客', stage_note: '', text: '那这盘棋呢？' }], '纸袋的窸窣声贴近话筒。回望时街声退远。', 'quzhou_kaobing', 'action_recommend', false),
    makeFallbackShot('09', 9, 2, '第二幕｜小礼的待客之道', 31.6, 35.6, '手部大特写', '手部大特写。小礼从罐里取出一枚黑子，放进游客另一只空手。游客慢慢合拢手心，背景是空棋盘。', '礼（轻声）：「棋子你带着，棋盘我留着。」', [{ speaker: '礼', stage_note: '轻声', text: '棋子你带着，棋盘我留着。' }], '「带着」时松手，「留着」时看见棋盘。手握紧前记下机位、焦距和手腕位置。', 'lanke_mountain', 'action_explain', false, '赠子留盘 · 一子定约'),
    makeFallbackShot('10', 10, 3, '第三幕｜一年后，回礼', 35.6, 39, '同机位匹配剪辑', '同机位匹配剪辑。同一只手握紧，遮满画面；切到换了外套的手张开，掌心还是那枚黑子。背景换成同一条街的灯火。画面中央出「一年后 · 水亭门」。', '无。', [], '36.40 秒在握拳最紧处硬切。列车经过的声音从左到右，接回熟悉的铁夹声。字卡至少停两秒。', 'shuitingmen_lanterns', 'action_idle', false, '同机位匹配硬切 · 一年后'),
    makeFallbackShot('11', 11, 3, '第三幕｜一年后，回礼', 39, 41.6, '主观镜头推近', '主观镜头推近。游客走向同一摊位，手伸出来比了个「二」。画面里还没有小礼。', '客（熟门熟路）：「老板，来两个烤饼！」', [{ speaker: '客', stage_note: '熟门熟路', text: '老板，来两个烤饼！' }], '音乐先不进。游客吸一口气准备报口味，话头被人接走。', 'quzhou_kaobing', 'action_idle', false),
    makeFallbackShot('12', 12, 3, '第三幕｜一年后，回礼', 41.6, 44, '先听后见', '先听后见。从葱花转向声源，先认出青黛袖口，再看到熟悉的棋子簪和小礼的眼睛。', '礼（画外抢答）：「一个不辣，多葱！」', [{ speaker: '礼', stage_note: '画外抢答', text: '一个不辣，多葱！' }], '语速照应第 06 镜。说到「葱」才让观众看清她。', 'quzhou_kaobing', 'action_recommend', true, '先听后见 · 抢答点单'),
    makeFallbackShot('13', 13, 3, '第三幕｜一年后，回礼', 44, 47, '反应近景', '反应近景。镜头不离开小礼。游客在画面边缘又竖起两根手指，这回说的是辣度。小礼听完才笑。', '客（学她上次的语气）：「另一个，双倍辣！」', [{ speaker: '客', stage_note: '学她上次的语气', text: '另一个，双倍辣！' }], '「双倍辣」复刻第 07 镜的节奏。给她留近半秒反应，别切去拍饼。', 'quzhou_kaobing', 'action_explain', true),
    makeFallbackShot('14', 14, 3, '第三幕｜一年后，回礼', 47, 49.84, '俯拍回棋桌', '俯拍回棋桌。两只纸袋靠在一起。游客摊开手，把那颗黑子亮给小礼看。她那边的棋盘仍是空的。', '客（声音放轻）：「小礼，让你等了一年。」', [{ speaker: '客', stage_note: '声音放轻', text: '小礼，让你等了一年。' }], '回到开场三颗拨音，只弹前两颗。让观众等着第三声。', 'shuitingmen_lanterns', 'action_explain', false, '等了一年 · 亮出黑子'),
    makeFallbackShot('15', 15, 3, '第三幕｜一年后，回礼', 49.84, 55, '中近景', '中近景。小礼抬眼，笑着接住第一句话。她向空棋盘轻轻一引，视线回到游客。', '礼：「还好，没到一千年。」（停一拍）「这一手，你先。」', [{ speaker: '礼', stage_note: '', text: '还好，没到一千年。' }, { speaker: '礼', stage_note: '停一拍', text: '这一手，你先。' }], '前一句笑着说，后一句放轻。最后两个字看着镜头说。音乐全停。', 'lanke_mountain', 'action_recommend', true, '还好，没到一千年 · 这一手，你先'),
    makeFallbackShot('16', 16, 3, '第三幕｜一年后，回礼', 55, 57, '极近景', '极近景。游客手执黑子，悬在空棋盘上。56.00 秒，黑子落在右上星位。手指离开，让画面停住。', '无。', [], '一声干净的「啪」，代替没弹出的第三个音。全片只有这一次落子。', 'lanke_mountain', 'action_idle', false, '56.00 秒 · 全片唯一落子'),
    makeFallbackShot('17', 17, 3, '第三幕｜一年后，回礼', 57, 60, '定版', '定版。黑子圆形接发簪。右侧小礼半身像，左侧大字「衢有礼」，下款「南孔圣地 · 衢州有礼」。文字一出现就完整可读，静留三秒。', '无。', [], '留落子余音和一点水亭门的街声。最后不念口号，不接技术页。', 'shuitingmen_lanterns', 'action_zuoyi', true, '定版留白 · 南孔圣地'),
  ],
  production_notes: [
    { title: '一张棋桌', shot_refs: ['01', '03', '09', '10', '14', '16'], detail: '木纹桌、棋盘、黑白棋罐、黑子、手机、行李箱。游客从画面下方伸手，小礼的青黛金纹袖始终从对面入画。09 和 10 连拍，换外套不换机位；16 单独录落子声。空盘一直保持到第 56 秒。' },
    { title: '一个衢州烤饼摊', shot_refs: ['05', '06', '08', '11', '12'], detail: '取得同意后拍同一摊位的两次来访。备两套相同的「多葱／双辣」纸袋，另录炉火、铁夹、纸袋声各十秒。不要使用素材库中来源写作「河南开封高炉烧饼」的图片。' },
    { title: '小礼出镜', shot_refs: ['02', '04', '07', '12', '13', '15', '17'], detail: '统一用写实形象。02、04、15 分别可用作揖、待机、引荐完整动作作底片，另做对白口型。原片为竖构图，横版合成时保留双手，左右补同一环境。07 和 12—13 补拍或生成近景；12 的抢答可全放画外，13 只要听和笑。' },
    { title: '水亭门日暮两景', shot_refs: ['01', '10'], detail: '同一方位各取一次日景与亮灯后实景。地点、年代字卡单独上图层；确认影像授权和署名，按赛事要求放置 AI 标识。烂柯山千年观棋为传说，人物重逢为原创剧情。' },
  ],
  subtitles: [],
  assets: {
    portrait_url: '/files/assets/avatar/quyouli_real.png',
    showcase_video_url: '',
    action_urls: {
      action_zuoyi: '/files/assets/avatar/actions/action_zuoyi_25fps.mp4',
      action_explain: '/files/assets/avatar/actions/action_explain_25fps.mp4',
      action_recommend: '/files/assets/avatar/actions/action_recommend_25fps.mp4',
      action_idle: '/files/assets/avatar/actions/action_idle_25fps.mp4',
    },
    scene_urls: {
      shuitingmen_gate: '/files/assets/broll/shuitingmen_gate.jpg',
      shuitingmen_lanterns: '/files/assets/broll/shuitingmen_night.jpg',
      lanke_mountain: '/files/assets/broll/lanke_weiqi.jpg',
      quzhou_kaobing: '/files/assets/broll/quzhou_kaobing.jpg',
    },
  },
  source_files: {
    script: 'docs/finals/quyouli_60s.md',
    subtitles: 'docs/finals/quyouli_60s.srt',
  },
};

export function resolveFinalsShowcase(finals?: FinalsShowcase | null): FinalsShowcase {
  if (finals && Array.isArray(finals.shots) && finals.shots.length > 0) {
    return finals;
  }
  return FALLBACK_FINALS_SHOWCASE;
}

export function resolveRichPersona(
  rich?: RichPersonaDetail | null,
  fallbackPersona?: PersonaInfo,
  fallbackLibrary?: Library,
): RichPersonaDetail {
  if (rich && rich.name) {
    return {
      ...FALLBACK_RICH_PERSONA,
      ...rich,
      portrait_url: rich.portrait_url || fallbackPersona?.portrait_url || FALLBACK_RICH_PERSONA.portrait_url,
    };
  }
  return {
    ...FALLBACK_RICH_PERSONA,
    name: fallbackPersona?.name || FALLBACK_RICH_PERSONA.name,
    brand_slogan: fallbackPersona?.brand_slogan || FALLBACK_RICH_PERSONA.brand_slogan,
    role: fallbackPersona?.role || FALLBACK_RICH_PERSONA.role,
    portrait_url: fallbackPersona?.portrait_url || FALLBACK_RICH_PERSONA.portrait_url,
    appearance: {
      ...FALLBACK_RICH_PERSONA.appearance,
      signature_elements: fallbackLibrary?.signature?.length
        ? fallbackLibrary.signature
        : FALLBACK_RICH_PERSONA.appearance.signature_elements,
    },
    voice: {
      ...FALLBACK_RICH_PERSONA.voice,
      style: fallbackLibrary?.voice_style || FALLBACK_RICH_PERSONA.voice.style,
    },
    personality: {
      ...FALLBACK_RICH_PERSONA.personality,
      traits: fallbackLibrary?.traits?.length ? fallbackLibrary.traits : FALLBACK_RICH_PERSONA.personality.traits,
    },
  };
}

export function formatSec(sec: number): string {
  const safe = Number.isFinite(sec) && sec >= 0 ? sec : 0;
  return `${safe.toFixed(2).padStart(5, '0')}s`;
}

export function formatTimeRange(startSec: number, endSec: number): string {
  return `${formatSec(startSec).replace(/s$/, '')}–${formatSec(endSec)}`;
}

export function shotWidthPercent(shot: Pick<FinalsShot, 'duration_sec'>, totalDurationSec = 60): number {
  const total = totalDurationSec > 0 ? totalDurationSec : 60;
  const raw = (Math.max(0.5, shot.duration_sec) / total) * 100;
  return Math.round(raw * 100) / 100;
}

export function actShots(showcase: FinalsShowcase, actNumber: number): FinalsShot[] {
  return showcase.shots.filter(shot => shot.act_number === actNumber);
}

export function filterShots(shots: FinalsShot[], filter: ShotFilter): FinalsShot[] {
  switch (filter) {
    case 'act_1':
      return shots.filter(s => s.act_number === 1);
    case 'act_2':
      return shots.filter(s => s.act_number === 2);
    case 'act_3':
      return shots.filter(s => s.act_number === 3);
    case 'on_camera':
      return shots.filter(s => s.on_camera_quyouli);
    case 'key_moments':
      return shots.filter(s => Boolean(s.key_moment));
    default:
      return shots;
  }
}

function clampSingleLine(text: string, maxLen: number): string {
  const clean = text.replace(/[\r\n]+/g, ' ').replace(/\s+/g, ' ').trim();
  if (clean.length <= maxLen) return clean;
  return `${clean.slice(0, Math.max(1, maxLen - 1))}…`;
}

function pickValidId(preferred: string, validList: string[] | undefined, fallback: string): string {
  if (!validList || validList.length === 0) return preferred || fallback;
  if (validList.includes(preferred)) return preferred;
  if (validList.includes(fallback)) return fallback;
  return validList[0];
}

function shotToSpokenLine(shot: FinalsShot): string {
  if (shot.lines.length > 0) {
    const quyouliLines = shot.lines.filter(l => l.speaker === '礼').map(l => l.text);
    const chosen = quyouliLines.length > 0 ? quyouliLines.join(' ') : shot.lines.map(l => l.text).join(' ');
    return clampSingleLine(chosen, 58);
  }
  if (shot.number === '10') return '一年后水亭门华灯初上，掌心黑子如约归来。';
  if (shot.number === '16') return '一声干净落子，黑子稳稳落在右上星位。';
  if (shot.number === '17') return '南孔圣地，衢州有礼，我在水亭门等你。';
  return clampSingleLine(shot.visual || `第 ${shot.number} 镜画面呈现。`, 58);
}

function toShotEdit(shot: FinalsShot, validScenes?: string[], validActions?: string[]): ShotEdit {
  return {
    text: shotToSpokenLine(shot),
    scene: pickValidId(shot.recommended_scene, validScenes, 'shuitingmen_gate'),
    action: pickValidId(shot.recommended_action, validActions, 'action_idle'),
  };
}

const HIGHLIGHT_SHOT_NUMBERS = new Set(['02', '04', '07', '09', '12', '15']);

export function buildClipSeedFromAct(
  showcase: FinalsShowcase,
  actNumber: number,
  validScenes?: string[],
  validActions?: string[],
): ChatState {
  const act = showcase.acts.find(item => item.act_number === actNumber);
  const selected = act
    ? actShots(showcase, act.act_number).slice(0, 8)
    : showcase.shots.filter(shot => HIGHLIGHT_SHOT_NUMBERS.has(shot.number)).slice(0, 8);
  const fallbackShots = selected.length > 0 ? selected : showcase.shots.slice(0, 6);
  const title = clampSingleLine(
    act ? `${showcase.title} · 第${act.act_number}幕` : `${showcase.title} · 精华剪辑`,
    28,
  );
  const label = act ? act.title : '全片精华 6 镜';
  return {
    ...emptyChat,
    platform: 'douyin',
    draft: {
      title,
      shots: fallbackShots.map(shot => toShotEdit(shot, validScenes, validActions)),
    },
    turns: [
      {
        provider: 'local',
        message: `从决赛主片${showcase.title}导入「${label}」进行单片精剪。`,
        reply: `已为你载入「${label}」（共 ${fallbackShots.length} 镜），已自动匹配衢州实景与小礼动作底片。你可以直接微调每镜台词，或让小礼帮你改写成竖屏口播版。`,
      },
    ],
  };
}

export function buildClipSeedFromShot(
  shot: FinalsShot,
  showcase: FinalsShowcase,
  validScenes?: string[],
  validActions?: string[],
): ChatState {
  const title = clampSingleLine(`${showcase.title} · 第${shot.number}镜`, 28);
  return {
    ...emptyChat,
    platform: 'douyin',
    draft: {
      title,
      shots: [toShotEdit(shot, validScenes, validActions)],
    },
    turns: [
      {
        provider: 'local',
        message: `导入决赛主片第 ${shot.number} 镜（${shot.time_range}）单镜精修。`,
        reply: `已载入第 ${shot.number} 镜「${shot.framing || shot.act_title}」。建议声音与剪点：${shot.audio_and_cut}`,
      },
    ],
  };
}

export function buildQuyouliIntroSeed(
  persona: RichPersonaDetail,
  validScenes?: string[],
  validActions?: string[],
): ChatState {
  const opening = persona.personality.catchphrases.opening[0] || '作揖有礼啦！我是衢州文旅推荐官衢有礼。';
  const closing = persona.personality.catchphrases.closing[0] || '南孔圣地，衢州有礼，我在衢州等你来打卡！';
  const shots: ShotEdit[] = [
    {
      text: clampSingleLine(opening, 58),
      scene: pickValidId('shuitingmen_gate', validScenes, 'shuitingmen_gate'),
      action: pickValidId('action_zuoyi', validActions, 'action_zuoyi'),
    },
    {
      text: '白天带你看水亭门古墙、烂柯山石梁，感受八百余年南孔儒风。',
      scene: pickValidId('lanke_mountain', validScenes, 'lanke_mountain'),
      action: pickValidId('action_explain', validActions, 'action_explain'),
    },
    {
      text: '晚上吃一锅鲜辣入味的衢州鸭头与炭炉烤饼，再配冰镇双柚汁解辣！',
      scene: pickValidId('quzhou_kaobing', validScenes, 'quzhou_kaobing'),
      action: pickValidId('action_recommend', validActions, 'action_recommend'),
    },
    {
      text: clampSingleLine(closing, 58),
      scene: pickValidId('shuitingmen_lanterns', validScenes, 'shuitingmen_lanterns'),
      action: pickValidId('action_zuoyi', validActions, 'action_zuoyi'),
    },
  ];
  return {
    ...emptyChat,
    platform: 'douyin',
    draft: {
      title: `${persona.name} · 15秒形象名片`,
      shots,
    },
    turns: [
      {
        provider: 'local',
        message: `生成「${persona.name}」官方形象名片口播分镜。`,
        reply: `已按「${persona.brand_slogan}」人设生成 4 镜形象名片，包含开场作揖礼、南孔烂柯文脉与鲜辣烤饼烟火气，可直接微调并一键合成。`,
      },
    ],
  };
}
