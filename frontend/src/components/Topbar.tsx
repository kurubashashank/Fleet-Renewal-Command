import React from 'react';
import {
  Bus,
  Clock,
  FileCheck2,
  FolderKanban,
  IndianRupee,
  LayoutDashboard,
  Menu,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import type { DatasetId, DatasetInfo, PageId } from '../types/api';

interface TopbarProps {
  activePage: PageId;
  onNavigate: (page: PageId) => void;
  pageTitle: string;
  datasets: DatasetInfo[];
  selectedDataset: DatasetId;
  onSelectDataset: (id: DatasetId) => void;
  onOpenMobileNav: () => void;
  onRefresh: () => void;
  onOpenAssistant: () => void;
}

const DESKTOP_TABS: { id: PageId; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'overview', label: 'Summary', icon: LayoutDashboard },
  { id: 'agreements-approvals', label: 'Agreements & Approvals', icon: FileCheck2 },
  { id: 'price-comparison', label: 'Price Comparison', icon: IndianRupee },
  { id: 'timeline', label: 'Timeline', icon: Clock },
  { id: 'workspace', label: 'Questions & Checker', icon: FolderKanban },
];

export const Topbar: React.FC<TopbarProps> = ({
  activePage,
  onNavigate,
  datasets,
  selectedDataset,
  onSelectDataset,
  onOpenMobileNav,
  onRefresh,
  onOpenAssistant,
}) => {
  const activeDs = datasets.find((d) => d.id === selectedDataset);

  return (
    <header className="bg-zinc-900 text-white border-b border-zinc-800 shrink-0 sticky top-0 z-30 shadow-sm">
      <div className="max-w-7xl mx-auto px-4 lg:px-8 h-16 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <button
            onClick={onOpenMobileNav}
            className="lg:hidden p-2 rounded-lg text-zinc-300 hover:text-white hover:bg-zinc-800"
            aria-label="Open navigation"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div className="flex items-center gap-3 min-w-0">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm shrink-0">
              <Bus className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h1 className="text-sm lg:text-base font-display font-bold tracking-tight text-white truncate">
                  Fleet Renewal Command
                </h1>
                {activeDs?.default_cutoff && (
                  <span className="hidden xl:inline-flex items-center px-2.5 py-0.5 rounded-full bg-amber-500/20 border border-amber-400/40 text-[11px] font-semibold text-amber-200">
                    Cut-off {activeDs.default_cutoff}
                  </span>
                )}
              </div>
              <p className="hidden sm:block text-[11px] text-zinc-300 truncate">
                {activeDs?.default_task_title || 'Renewal Decision Assistant'} · {activeDs?.label || ''}
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 flex-wrap justify-end">
          <div className="inline-flex rounded-lg bg-zinc-800 p-0.5 border border-zinc-700">
            {datasets.map((ds) => (
              <button
                key={ds.id}
                onClick={() => onSelectDataset(ds.id)}
                className={`px-2.5 py-1 text-xs font-semibold rounded-md transition-colors ${
                  selectedDataset === ds.id
                    ? 'bg-indigo-600 text-white shadow-sm'
                    : 'text-zinc-300 hover:text-white'
                }`}
              >
                {ds.label}
              </button>
            ))}
          </div>

          <button
            onClick={onOpenAssistant}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold transition-colors shadow-sm"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Ask Chief
          </button>

          <button
            onClick={onRefresh}
            className="p-2 rounded-lg bg-zinc-800 border border-zinc-700 text-zinc-200 hover:text-white hover:border-indigo-400 transition-colors"
            title="Refresh data"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Horizontal Navigation Bar (Desktop) */}
      <div className="hidden lg:block bg-zinc-950 border-t border-zinc-800">
        <nav className="max-w-7xl mx-auto px-8 flex items-center gap-1 overflow-x-auto">
          {DESKTOP_TABS.map((tab) => {
            const Icon = tab.icon;
            const active = activePage === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => onNavigate(tab.id)}
                className={`relative inline-flex items-center gap-2 px-4 py-2.5 text-xs font-semibold transition-colors whitespace-nowrap ${
                  active ? 'text-white' : 'text-zinc-400 hover:text-zinc-100'
                }`}
              >
                <Icon className={`h-3.5 w-3.5 ${active ? 'text-indigo-400' : 'text-zinc-500'}`} />
                <span>{tab.label}</span>
                {active && (
                  <span className="absolute bottom-0 left-3 right-3 h-0.5 bg-indigo-400 rounded-t-full" />
                )}
              </button>
            );
          })}
        </nav>
      </div>
    </header>
  );
};
