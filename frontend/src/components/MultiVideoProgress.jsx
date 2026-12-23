import React from 'react';
import { CheckCircle2, Loader2, AlertCircle, RotateCcw, Trash2, LayoutGrid, Maximize2 } from 'lucide-react';

const MODE_LABELS = {
  gaming: 'Gaming',
  movie: 'Movie',
  web_series: 'Series',
  anime: 'Anime',
};

export default function MultiVideoProgress({
  jobs,
  selectedJobId,
  onSelectJob,
  onRetryJob,
  onTrashJob,
  viewMode,
  onToggleViewMode
}) {
  if (!jobs || jobs.length === 0) return null;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-baseline gap-2">
          <h2 className="text-sm font-semibold text-slate-100">Active Sessions</h2>
          <span className="text-xs text-slate-500 font-mono">{jobs.length}</span>
        </div>

        {jobs.length > 1 && (
          <div className="flex items-center gap-0.5 p-0.5 rounded-md bg-dark-900 border border-dark-700">
            <button
              type="button"
              onClick={() => onToggleViewMode('side_by_side')}
              className={`flex items-center gap-1 px-2 py-1 rounded text-xs transition ${
                viewMode === 'side_by_side' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <LayoutGrid className="w-3.5 h-3.5" />
              <span>Grid</span>
            </button>
            <button
              type="button"
              onClick={() => onToggleViewMode('focused')}
              className={`flex items-center gap-1 px-2 py-1 rounded text-xs transition ${
                viewMode === 'focused' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Maximize2 className="w-3.5 h-3.5" />
              <span>Focus</span>
            </button>
          </div>
        )}
      </div>

      <div className={`grid gap-3 ${
        jobs.length === 1 ? 'grid-cols-1' : jobs.length === 2 ? 'grid-cols-1 md:grid-cols-2' : 'grid-cols-1 md:grid-cols-2 lg:grid-cols-3'
      }`}>
        {jobs.map((j) => {
          const isSelected = selectedJobId === j.id;
          const isCompleted = j.status === 'completed';
          const isFailed = j.status === 'failed';

          return (
            <div
              key={j.id}
              onClick={() => onSelectJob(j.id)}
              className={`rounded-lg p-3.5 space-y-2.5 cursor-pointer border transition ${
                isSelected
                  ? 'bg-dark-850 border-brand-500/70'
                  : 'bg-dark-900 border-dark-700 hover:border-dark-600'
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="text-xs font-medium text-slate-100 truncate" title={j.file_name}>
                    {j.content_title ? `${j.content_title} — ` : ''}{j.file_name}
                  </h3>
                  <div className="flex items-center gap-2 mt-1 text-[11px] text-slate-500 font-mono">
                    <span>{MODE_LABELS[j.content_type] || 'Video'}</span>
                    <span>•</span>
                    <span>{(j.aspect_ratio || 'vertical') === 'horizontal' ? '16:9' : '9:16'}</span>
                    <span>•</span>
                    <span>{j.file_size_gb} GB</span>
                    {j.clip_count > 0 && (
                      <>
                        <span>•</span>
                        <span>{j.clip_count} clips</span>
                      </>
                    )}
                  </div>
                </div>
                <span className="text-xs font-mono text-slate-300 shrink-0">{j.progress}%</span>
              </div>

              <div className="w-full h-1 rounded-full bg-dark-800 overflow-hidden">
                <div
                  className={`h-full transition-all duration-300 ${
                    isCompleted ? 'bg-accent-green' : isFailed ? 'bg-accent-red' : 'bg-brand-500'
                  }`}
                  style={{ width: `${Math.max(3, j.progress)}%` }}
                />
              </div>

              <div className="flex items-center justify-between gap-2 text-[11px]">
                <span className={`truncate flex items-center gap-1.5 ${
                  isCompleted ? 'text-accent-green' : isFailed ? 'text-accent-red' : 'text-slate-400'
                }`}>
                  {isCompleted ? (
                    <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                  ) : isFailed ? (
                    <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                  ) : (
                    <Loader2 className="w-3.5 h-3.5 shrink-0 animate-spin" />
                  )}
                  <span className="truncate">
                    {isCompleted ? 'Ready' : isFailed ? (j.error_message || 'Failed') : (j.current_step || 'Processing...')}
                  </span>
                </span>

                <div className="flex items-center gap-1 shrink-0">
                  {!isCompleted && onRetryJob && (
                    <button
                      type="button"
                      onClick={(e) => { e.stopPropagation(); onRetryJob(j.id); }}
                      className="p-1 rounded text-slate-500 hover:text-slate-200 hover:bg-dark-800 transition"
                      title="Restart extraction"
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                    </button>
                  )}
                  {onTrashJob && (
                    <button
                      type="button"
                      onClick={(e) => { e.stopPropagation(); onTrashJob(j.id); }}
                      className="p-1 rounded text-slate-500 hover:text-accent-red hover:bg-dark-800 transition"
                      title="Move to trash"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
