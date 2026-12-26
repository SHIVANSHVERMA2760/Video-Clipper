import React from 'react';
import { Scissors, Layers, Plus, Settings, Cpu, Trash2, Activity, Download } from 'lucide-react';

export default function Header({ systemStatus, trashedCount = 0, onOpenNewJob, onOpenMerger, onOpenManualCut, onOpenDownloader, onOpenTrash, onOpenSettings }) {
  const isNvencReady = systemStatus?.ffmpeg?.nvenc_available;

  return (
    <header className="border-b border-dark-700 bg-dark-900 sticky top-0 z-30">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-4">
        {/* Brand */}
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-7 h-7 rounded-md bg-brand-600 flex items-center justify-center shrink-0">
            <Scissors className="w-3.5 h-3.5 text-white" />
          </div>
          <div className="flex items-baseline gap-2 truncate">
            <h1 className="text-sm font-semibold text-slate-100 tracking-tight">AutoShorts</h1>
            <span className="hidden sm:inline text-xs text-slate-500">Local Video Clipper</span>
          </div>
        </div>

        {/* Status indicators (quiet, understated) */}
        <div className="hidden lg:flex items-center gap-3 text-xs text-slate-400">
          <span className="flex items-center gap-1.5">
            <span className={`w-1.5 h-1.5 rounded-full ${isNvencReady ? 'bg-accent-green' : 'bg-accent-yellow'}`} />
            <Cpu className="w-3.5 h-3.5 text-slate-500" />
            <span>{isNvencReady ? 'GPU NVENC' : 'CPU Mode'}</span>
          </span>
        </div>

        {/* Primary actions */}
        <div className="flex items-center gap-2 shrink-0">
          <button
            onClick={onOpenManualCut}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-200 text-xs font-medium transition"
            title="Cut multiple clips by exact start/end timestamps"
          >
            <Scissors className="w-3.5 h-3.5 text-slate-400" />
            <span className="hidden sm:inline">Manual Cut</span>
          </button>

          <button
            onClick={onOpenMerger}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-200 text-xs font-medium transition"
            title="Stack two videos top and bottom"
          >
            <Layers className="w-3.5 h-3.5 text-slate-400" />
            <span className="hidden sm:inline">Merge</span>
          </button>

          <button
            onClick={onOpenDownloader}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-200 text-xs font-medium transition"
            title="Download a video by link into MP4 or MKV"
          >
            <Download className="w-3.5 h-3.5 text-slate-400" />
            <span className="hidden sm:inline">Download</span>
          </button>

          <button
            onClick={onOpenNewJob}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-brand-600 hover:bg-brand-500 text-white text-xs font-medium transition"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New Video</span>
          </button>

          <a
            href="/monitor.html"
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-300 hover:text-slate-100 text-xs font-medium transition"
            title="Open live Backend Logic Monitor in a new tab"
          >
            <Activity className="w-3.5 h-3.5 text-accent-green" />
            <span className="hidden md:inline">Backend</span>
          </a>

          <button
            onClick={onOpenTrash}
            className="relative p-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-400 hover:text-slate-100 transition"
            title="Trash / ended sessions"
          >
            <Trash2 className="w-4 h-4" />
            {trashedCount > 0 && (
              <span className="absolute -top-1.5 -right-1.5 min-w-[16px] h-4 px-1 rounded-full bg-accent-red text-white text-[10px] font-mono flex items-center justify-center">
                {trashedCount}
              </span>
            )}
          </button>

          <button
            onClick={onOpenSettings}
            className="p-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-400 hover:text-slate-100 transition"
            title="Settings & diagnostics"
          >
            <Settings className="w-4 h-4" />
          </button>
        </div>
      </div>
    </header>
  );
}
