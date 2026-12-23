import React, { useState } from 'react';
import { Trash2, RotateCcw, X, Film } from 'lucide-react';

export default function TrashModal({ isOpen, onClose, trashedJobs, onRestore, onDeletePermanently, onEmptyTrash }) {
  const [confirmDeleteId, setConfirmDeleteId] = useState(null);
  const [confirmEmpty, setConfirmEmpty] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);

  if (!isOpen) return null;

  const handleRestoreClick = async (jobId) => {
    setIsProcessing(true);
    try { await onRestore(jobId); } finally { setIsProcessing(false); }
  };

  const handleDeleteClick = async (jobId) => {
    setIsProcessing(true);
    try { await onDeletePermanently(jobId); setConfirmDeleteId(null); } finally { setIsProcessing(false); }
  };

  const handleEmptyClick = async () => {
    setIsProcessing(true);
    try { await onEmptyTrash(); setConfirmEmpty(false); } finally { setIsProcessing(false); }
  };

  const totalMb = trashedJobs.reduce((sum, j) => sum + (j.processed_size_mb || 0), 0);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75">
      <div className="w-full max-w-2xl rounded-lg border border-dark-700 bg-dark-900 overflow-hidden flex flex-col max-h-[85vh]">
        <div className="px-5 py-3.5 border-b border-dark-700 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-100">Trash ({trashedJobs.length})</h2>
            <p className="text-xs text-slate-500">Original source video files are never deleted</p>
          </div>
          <button onClick={onClose} className="p-1 rounded-md text-slate-400 hover:text-slate-100 hover:bg-dark-800">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 overflow-y-auto flex-1 space-y-3 custom-scrollbar">
          <div className="flex items-center justify-between px-3 py-2 rounded-md bg-dark-950 border border-dark-700 text-xs">
            <span className="text-slate-400">
              Output storage: <strong className="font-mono text-slate-200">
                {totalMb > 1024 ? `${(totalMb / 1024).toFixed(2)} GB` : `${totalMb.toFixed(1)} MB`}
              </strong>
            </span>
            {trashedJobs.length > 0 && (
              confirmEmpty ? (
                <div className="flex items-center gap-2">
                  <button onClick={handleEmptyClick} disabled={isProcessing} className="px-2.5 py-1 rounded bg-accent-red text-white text-xs font-medium">
                    Confirm Empty
                  </button>
                  <button onClick={() => setConfirmEmpty(false)} className="px-2 py-1 rounded bg-dark-850 text-slate-400 text-xs">
                    Cancel
                  </button>
                </div>
              ) : (
                <button onClick={() => setConfirmEmpty(true)} className="px-2.5 py-1 rounded bg-dark-850 hover:bg-dark-800 border border-dark-700 text-accent-red text-xs">
                  Empty Trash
                </button>
              )
            )}
          </div>

          {trashedJobs.length === 0 ? (
            <p className="py-10 text-center text-xs text-slate-500">Trash is empty.</p>
          ) : (
            <div className="space-y-2">
              {trashedJobs.map((j) => (
                <div key={j.id} className="p-3 rounded-md bg-dark-950 border border-dark-700 flex items-center justify-between gap-3">
                  <div className="min-w-0 space-y-0.5">
                    <div className="flex items-center gap-2">
                      <Film className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                      <span className="text-xs font-medium text-slate-200 truncate">{j.file_name}</span>
                    </div>
                    <p className="text-[11px] text-slate-500 font-mono">
                      {j.clip_count} clips · {j.processed_size_mb || 0} MB
                    </p>
                  </div>

                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      onClick={() => handleRestoreClick(j.id)}
                      disabled={isProcessing}
                      className="flex items-center gap-1 px-2.5 py-1 rounded bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-200 text-xs"
                    >
                      <RotateCcw className="w-3 h-3" />
                      <span>Restore</span>
                    </button>
                    {confirmDeleteId === j.id ? (
                      <div className="flex items-center gap-1">
                        <button onClick={() => handleDeleteClick(j.id)} disabled={isProcessing} className="px-2 py-1 rounded bg-accent-red text-white text-xs">
                          Delete
                        </button>
                        <button onClick={() => setConfirmDeleteId(null)} className="p-1 text-slate-400">
                          <X className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ) : (
                      <button
                        onClick={() => setConfirmDeleteId(j.id)}
                        disabled={isProcessing}
                        className="p-1.5 rounded bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-400 hover:text-accent-red"
                        title="Delete permanently"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="px-5 py-3 border-t border-dark-700 bg-dark-950 flex justify-end">
          <button onClick={onClose} className="px-3.5 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-300 text-xs">
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
