import React from 'react';
import {
  Bus,
  Clock,
  FileCheck2,
  FolderKanban,
  IndianRupee,
  LayoutDashboard,
  X,
} from 'lucide-react';
import type { DatasetInfo, PageId } from '../types/api';

interface SidebarProps {
  activePage: PageId;
  onNavigate: (page: PageId) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  activeDataset?: DatasetInfo;
}

const NAV_ITEMS: { id: PageId; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'overview', label: 'Summary', icon: LayoutDashboard },
  { id: 'agreements-approvals', label: 'Agreements & Approvals', icon: FileCheck2 },
  { id: 'price-comparison', label: 'Price Comparison', icon: IndianRupee },
  { id: 'timeline', label: 'Timeline', icon: Clock },
  { id: 'workspace', label: 'Questions & Checker', icon: FolderKanban },
];

export const Sidebar: React.FC<SidebarProps> = ({
  activePage,
  onNavigate,
  mobileOpen,
  onCloseMobile,
  activeDataset,
}) => {
  if (!mobileOpen) return null;

  return (
    <div className="fixed inset-0 z-50 lg:hidden flex">
      <div className="fixed inset-0 bg-zinc-950/60 backdrop-blur-sm" onClick={onCloseMobile} />
      <aside className="relative w-72 max-w-[82vw] h-full z-10 flex flex-col bg-zinc-900 text-white border-r border-zinc-800">
        <div className="flex items-center justify-between px-4 h-16 border-b border-zinc-800">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Bus className="h-4 w-4" />
            </div>
            <div className="truncate">
              <p className="text-sm font-display font-bold text-white truncate">Fleet Renewal</p>
              <p className="text-[11px] text-zinc-400 truncate">
                {activeDataset ? activeDataset.label : 'Loading...'}
              </p>
            </div>
          </div>
          <button
            onClick={onCloseMobile}
            className="p-1.5 rounded-md text-zinc-400 hover:text-white hover:bg-zinc-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  onNavigate(item.id);
                  onCloseMobile();
                }}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  active
                    ? 'bg-indigo-600 text-white'
                    : 'text-zinc-300 hover:text-white hover:bg-zinc-800'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>

        {activeDataset?.default_cutoff && (
          <div className="p-3 m-3 rounded-lg bg-zinc-950 border border-zinc-800 text-xs">
            <p className="font-medium text-zinc-300 mb-1">Booking Cut-off</p>
            <p className="text-amber-300 font-semibold text-[11px]">{activeDataset.default_cutoff}</p>
          </div>
        )}
      </aside>
    </div>
  );
};
