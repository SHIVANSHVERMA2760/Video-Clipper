import React, { useState, useEffect } from 'react';
import { X, Folder, HardDrive, ArrowUp, Check } from 'lucide-react';
import { browseFolders } from '../api';

export default function FolderBrowserModal({ isOpen, onClose, onSelect, initialPath = '' }) {
  const [currentPath, setCurrentPath] = useState(initialPath);
  const [parentPath, setParentPath] = useState(null);
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const loadDir = async (dir = '') => {
    setLoading(true);
    setError('');
    try {
      const data = await browseFolders(dir);
      setCurrentPath(data.current_path || '');
      setParentPath(data.parent_path || null);
      setItems(data.items || []);
    } catch (err) {
      setError(err.message || 'Could not open folder.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isOpen) loadDir(initialPath || '');
  }, [isOpen, initialPath]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75">
      <div className="w-full max-w-lg rounded-lg border border-dark-700 bg-dark-900 overflow-hidden flex flex-col max-h-[80vh]">
        <div className="px-4 py-3 border-b border-dark-700 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-medium text-slate-100">Choose Output Folder</h3>
            <p className="text-[11px] font-mono text-slate-500 truncate max-w-sm">
              {currentPath || 'Select a drive'}
            </p>
          </div>
          <button onClick={onClose} className="p-1 rounded text-slate-400 hover:text-slate-100 hover:bg-dark-800">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="px-4 py-2 border-b border-dark-800 flex items-center gap-2 bg-dark-950">
          <button
            type="button"
            onClick={() => loadDir('')}
            className="px-2 py-1 rounded bg-dark-850 hover:bg-dark-800 border border-dark-700 text-[11px] text-slate-300"
          >
            Drives
          </button>
          <button
            type="button"
            disabled={!parentPath}
            onClick={() => parentPath && loadDir(parentPath)}
            className="flex items-center gap-1 px-2 py-1 rounded bg-dark-850 hover:bg-dark-800 border border-dark-700 text-[11px] text-slate-300 disabled:opacity-40"
          >
            <ArrowUp className="w-3 h-3" />
            <span>Up</span>
          </button>
        </div>

        <div className="flex-1 overflow-y-auto custom-scrollbar p-2 space-y-1 min-h-[220px]">
          {error && <div className="p-2 text-xs text-accent-red">{error}</div>}
          {loading ? (
            <div className="p-6 text-center text-xs text-slate-500">Loading...</div>
          ) : items.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-500">No subfolders here.</div>
          ) : (
            items.map((item) => (
              <button
                key={item.path}
                type="button"
                onClick={() => loadDir(item.path)}
                className="w-full px-3 py-2 rounded-md flex items-center gap-2.5 text-left text-xs text-slate-200 hover:bg-dark-800 transition"
              >
                {item.is_drive ? (
                  <HardDrive className="w-4 h-4 text-slate-400 shrink-0" />
                ) : (
                  <Folder className="w-4 h-4 text-brand-400 shrink-0" />
                )}
                <span className="truncate font-mono">{item.name}</span>
              </button>
            ))
          )}
        </div>

        <div className="px-4 py-3 border-t border-dark-700 flex items-center justify-between gap-2 bg-dark-950">
          <span className="text-[11px] text-slate-500 truncate font-mono">{currentPath || 'No folder selected'}</span>
          <div className="flex items-center gap-2 shrink-0">
            <button onClick={onClose} className="px-3 py-1.5 rounded-md border border-dark-700 text-xs text-slate-300 hover:bg-dark-800">
              Cancel
            </button>
            <button
              disabled={!currentPath}
              onClick={() => { onSelect(currentPath); onClose(); }}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-brand-600 hover:bg-brand-500 text-xs font-medium text-white disabled:opacity-40"
            >
              <Check className="w-3.5 h-3.5" />
              <span>Use This Folder</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
