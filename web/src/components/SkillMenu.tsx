import { useEffect, useRef } from 'react';
import { CalendarDays, Check, Clapperboard, FlaskConical, PenLine, Sparkles } from 'lucide-react';
import { skills, type Skill } from '@/lib/skills';

const icons = { auto: Sparkles, strategy: CalendarDays, social: PenLine, experiment: FlaskConical, storyboard: Clapperboard };

type Props = {
  options: Skill[];
  active: number;
  selected: Skill;
  online: boolean;
  onSelect: (id: Skill) => void;
};

export function SkillMenu({ options, active, selected, online, onSelect }: Props) {
  const highlighted = useRef<HTMLButtonElement>(null);
  const current = options[active];
  useEffect(() => {
    highlighted.current?.scrollIntoView({ block: 'nearest' });
  }, [current]);

  return (
    <div className="absolute right-3.5 bottom-[calc(100%-4px)] left-3.5 z-50 max-h-[min(48dvh,24rem)] overflow-y-auto rounded-xl border border-border bg-popover p-1.5 text-popover-foreground shadow-lg">
      <div className="flex items-center justify-between px-2.5 py-1.5 text-[11px] text-muted-foreground">
        <span>本次技能</span><span>↑ ↓ 选择 · 回车确认</span>
      </div>
      <div role="listbox" id="skill-options" aria-label="选择技能">
        {options.map(id => {
          const Icon = icons[id];
          return (
            <button type="button" key={id} id={`skill-${id}`} role="option" aria-selected={id === selected}
              ref={id === current ? highlighted : undefined} tabIndex={-1}
              onMouseDown={e => e.preventDefault()} onClick={() => onSelect(id)}
              className={`flex w-full cursor-pointer items-center gap-3 rounded-lg px-2.5 py-2 text-left hover:bg-muted ${id === current ? 'bg-muted' : ''}`}>
              <Icon className="size-4 shrink-0" strokeWidth={1.7} />
              <span className="flex-1">
                <span className="block text-[13px] font-medium">{skills[id].label}</span>
                <span className="block text-[11.5px] text-muted-foreground">{skills[id].hint}</span>
              </span>
              {selected === id && <Check className="size-4" />}
            </button>
          );
        })}
      </div>
      {!options.length && <p role="status" className="p-3 text-xs">没有匹配的技能，按 Esc 退出。</p>}
      {!online && <p className="px-2.5 py-1.5 text-[11px] leading-4 text-muted-foreground">本地提供模板。自由创作请切换至 Claude Code 或 Codex。</p>}
    </div>
  );
}
