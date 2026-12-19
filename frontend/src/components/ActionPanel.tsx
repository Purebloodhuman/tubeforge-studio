import { useRef } from 'react';
import { ClosedCaptioning, MusicNotes, VideoCamera } from '@phosphor-icons/react';
import type { ActionTab, SourceTab } from '../types/studio';

interface ActionPanelProps {
  sourceTab: SourceTab;
  actionTab: ActionTab;
  onActionTabChange: (tab: ActionTab) => void;
  children: React.ReactNode;
}

const TABS: { id: ActionTab; label: string; icon: typeof VideoCamera }[] = [
  { id: 'video', label: 'Video', icon: VideoCamera },
  { id: 'audio', label: 'Audio', icon: MusicNotes },
  { id: 'subtitles', label: 'Subtitles', icon: ClosedCaptioning },
];

export function ActionPanel({
  sourceTab,
  actionTab,
  onActionTabChange,
  children,
}: ActionPanelProps) {
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const handleKeyDown = (e: React.KeyboardEvent, idx: number) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    e.preventDefault();
    const nextIdx =
      e.key === 'ArrowRight'
        ? (idx + 1) % TABS.length
        : (idx - 1 + TABS.length) % TABS.length;
    onActionTabChange(TABS[nextIdx].id);
    tabRefs.current[nextIdx]?.focus();
  };

  return (
    <div className="space-y-4 pt-3.5 border-t border-slate-700/50">
      {sourceTab === 'youtube' && (
        <div
          className="grid grid-cols-3 p-1 rounded-xl bg-slate-950/75 border border-slate-700/40 text-xs font-medium"
          role="tablist"
          aria-label="YouTube action mode"
        >
          {TABS.map(({ id, label, icon: Icon }, idx) => {
            const active = actionTab === id;
            return (
              <button
                key={id}
                ref={(el) => {
                  tabRefs.current[idx] = el;
                }}
                type="button"
                role="tab"
                aria-selected={active}
                tabIndex={active ? 0 : -1}
                onClick={() => onActionTabChange(id)}
                onKeyDown={(e) => handleKeyDown(e, idx)}
                className={`py-2 px-2 rounded-lg flex items-center justify-center gap-1.5 cursor-pointer transition-all ${
                  active
                    ? 'bg-slate-800/90 text-slate-100 shadow-sm border border-cyan-400/30'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <Icon size={15} weight="bold" aria-hidden="true" />
                {label}
              </button>
            );
          })}
        </div>
      )}

      <div>{children}</div>
    </div>
  );
}
