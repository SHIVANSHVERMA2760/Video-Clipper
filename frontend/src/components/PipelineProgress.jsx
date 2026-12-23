import React, { useState, useEffect, useRef } from 'react';
import { CheckCircle2, Loader2, AlertCircle, Terminal, ChevronDown, ChevronUp, Trash2, RotateCcw } from 'lucide-react';

const STAGES = [
  { id: 'stage1_extracting', label: 'Audio' },
  { id: 'stage2_transcribing', label: 'Subtitles' },
  { id: 'stage3_curating', label: 'Analysis' },
  { id: 'stage4_rendering', label: 'Render' },
];

const MODE_LABELS = {
  gaming: 'Gaming',
  movie: 'Movie',
  web_series: 'Series',
  anime: 'Anime',
};

export default function PipelineProgress({ job, onEndSession, onRetry }) {
  const [showLogs, setShowLogs] = useState(false);
  const logContainerRef = useRef(null);

  useEffect(() => {
    if (logContainerRef.current) {
      logContainerRef.current.scrollTop = logContainerRef.current.scrollHeight;
    }
  }, [job?.logs, showLogs]);

  if (!job) return null;

  const currentStageIndex = STAGES.findIndex(s => s.id === job.status);
  const isFailed = job.status === 'failed';
  const isCompleted = job.status === 'completed';

  return (
    <div className="rounded-lg bg-dark-900 border border-dark-700 p-4 space-y-3.5">
      {/* Header row */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <h2 className="text-sm font-semibold text-slate-100 truncate max-w-md">
              {job.content_title ? `${job.content_title} — ` : ''}{job.file_name}
            </h2>
            <span className="text-[11px] px-1.5 py-0.5 rounded bg-dark-850 border border-dark-700 text-slate-400">
              {MODE_LABELS[job.content_type] || 'Video'}
            </span>
            <span className="text-[11px] text-slate-500 font-mono">
              {job.file_size_gb} GB{job.duration > 0 ? ` • ${Math.round(job.duration)}s` : ''}
            </span>
          </div>
          <p className={`text-xs flex items-center gap-1.5 ${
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
              {isCompleted ? 'Complete — clips ready below' : isFailed ? (job.error_message || 'Pipeline failed') : (job.current_step || 'Processing...')}
            </span>
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <span className="text-sm font-mono text-slate-300 mr-1">{job.progress}%</span>
          {onRetry && !isCompleted && (
            <button
              onClick={onRetry}
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-200 transition"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Retry</span>
            </button>
          )}
          {onEndSession && (
            <button
              onClick={onEndSession}
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-400 hover:text-accent-red transition"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>End</span>
            </button>
          )}
        </div>
      </div>

      {/* Progress bar */}
      <div className="w-full h-1.5 rounded-full bg-dark-800 overflow-hidden">
        <div
          className={`h-full transition-all duration-300 ${
            isFailed ? 'bg-accent-red' : isCompleted ? 'bg-accent-green' : 'bg-brand-500'
          }`}
          style={{ width: `${Math.max(job.progress, 2)}%` }}
        />
      </div>

      {/* Minimal 4-step indicator */}
      <div className="grid grid-cols-4 gap-1.5">
        {STAGES.map((stage, idx) => {
          const isDone = isCompleted || (currentStageIndex > idx && !isFailed) || (isFailed && idx < currentStageIndex);
          const isActive = !isCompleted && !isFailed && currentStageIndex === idx;
          const isErr = isFailed && currentStageIndex === idx;
          return (
            <div
              key={stage.id}
              className={`px-2 py-1.5 rounded-md border text-[11px] flex items-center justify-center gap-1.5 ${
                isDone
                  ? 'bg-dark-850 border-accent-green/30 text-accent-green'
                  : isActive
                  ? 'bg-dark-850 border-brand-500/60 text-slate-100 font-medium'
                  : isErr
                  ? 'bg-dark-850 border-accent-red/40 text-accent-red'
                  : 'bg-dark-950 border-dark-800 text-slate-500'
              }`}
            >
              <span className="text-[10px] font-mono opacity-70">{idx + 1}</span>
              <span className="truncate">{stage.label}</span>
            </div>
          );
        })}
      </div>

      {/* Collapsible logs (closed by default to stay uncluttered) */}
      <div className="border border-dark-700 rounded-md bg-dark-950 overflow-hidden">
        <button
          type="button"
          onClick={() => setShowLogs(!showLogs)}
          className="w-full px-3 py-1.5 bg-dark-900 flex items-center justify-between text-xs text-slate-400 hover:text-slate-200 transition"
        >
          <span className="flex items-center gap-1.5">
            <Terminal className="w-3.5 h-3.5" />
            <span>Logs ({job.logs?.length || 0})</span>
          </span>
          {showLogs ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
        </button>

        {showLogs && (
          <div
            ref={logContainerRef}
            className="p-3 font-mono text-[11px] space-y-1 max-h-40 overflow-y-auto leading-relaxed select-text border-t border-dark-800"
          >
            {job.logs && job.logs.length > 0 ? (
              job.logs.map((log, i) => (
                <div key={i} className="flex items-start gap-2 text-slate-300">
                  <span className="text-slate-600 shrink-0 select-none">
                    {log.timestamp ? log.timestamp.split('T')[1]?.slice(0, 8) : ''}
                  </span>
                  <span className={
                    log.level === 'ERROR' ? 'text-accent-red' :
                    log.level === 'WARN' ? 'text-accent-yellow' : 'text-slate-300'
                  }>
                    {log.message}
                  </span>
                </div>
              ))
            ) : (
              <p className="text-slate-600">No logs yet.</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
