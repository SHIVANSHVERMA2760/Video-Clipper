import React, { useState, useEffect } from 'react';
import { Folder, FileVideo, HardDrive, ArrowLeft, X, Search, AlertCircle, RefreshCw } from 'lucide-react';
import { browseFiles } from '../api';

export default function FileBrowserModal({ isOpen, onClose, onSelectFile, onSelectFiles }) {
  const [currentPath, setCurrentPath] = useState('');
  const [parentPath, setParentPath] = useState(null);
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedPaths, setSelectedPaths] = useState([]);

  const loadDirectory = async (path = '') => {
    setLoading(true);
    setError('');
    try {
      const data = await browseFiles(path);
      setCurrentPath(data.current_path || '');
      setParentPath(data.parent_path);
      setItems(data.items || []);
    } catch (err) {
      setError(err.message || 'Failed to load directory');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isOpen) {
      setSelectedPaths([]);
      loadDirectory(currentPath);
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const filteredItems = items.filter(item =>
    item.name.toLowerCase().includes(searchQuery.toLowerCase())
  );

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75">
      <div className="w-full max-w-3xl rounded-lg border border-dark-700 bg-dark-900 flex flex-col max-h-[85vh] overflow-hidden">
        <div className="px-4 py-3 border-b border-dark-700 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <HardDrive className="w-4 h-4 text-slate-400" />
            <h2 className="text-sm font-semibold text-slate-100">Select Local Video</h2>
          </div>
          <button onClick={onClose} className="p-1 rounded-md text-slate-400 hover:text-slate-100 hover:bg-dark-800">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-2.5 bg-dark-950 border-b border-dark-700 flex items-center gap-2">
          {parentPath !== null && (
            <button onClick={() => loadDirectory(parentPath)} disabled={loading} className="p-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-300">
              <ArrowLeft className="w-3.5 h-3.5" />
            </button>
          )}
          <button onClick={() => loadDirectory('')} className="px-2.5 py-1 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-300">
            Drives
          </button>
          <div className="flex-1 px-2.5 py-1 rounded-md bg-dark-900 border border-dark-700 text-xs text-slate-300 font-mono truncate select-all">
            {currentPath || 'Drives'}
          </div>
          <button onClick={() => loadDirectory(currentPath)} disabled={loading} className="p-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-300">
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>

        <div className="px-3 py-2 border-b border-dark-700 flex items-center gap-2 bg-dark-900">
          <Search className="w-3.5 h-3.5 text-slate-500" />
          <input
            type="text"
            placeholder="Filter..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="bg-transparent text-xs text-slate-200 placeholder-slate-500 focus:outline-none w-full"
          />
        </div>

        <div className="flex-1 p-2 overflow-y-auto space-y-0.5 custom-scrollbar">
          {error && (
            <div className="p-2.5 m-1 rounded-md bg-accent-red/10 border border-accent-red/30 text-accent-red text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {loading ? (
            <div className="py-12 flex flex-col items-center justify-center gap-2 text-slate-500 text-xs">
              <RefreshCw className="w-4 h-4 animate-spin" />
              <span>Loading...</span>
            </div>
          ) : filteredItems.length === 0 ? (
            <div className="py-12 text-center text-slate-500 text-xs">No matching folders or video files.</div>
          ) : (
            filteredItems.map((item, idx) => {
              const isSelected = selectedPaths.includes(item.path);
              return (
                <div
                  key={idx}
                  className={`group flex items-center justify-between px-2.5 py-2 rounded-md cursor-pointer border transition ${
                    isSelected
                      ? 'bg-dark-800 border-brand-500/60'
                      : 'border-transparent hover:bg-dark-850'
                  }`}
                  onClick={() => {
                    if (item.is_dir) {
                      loadDirectory(item.path);
                    } else if (isSelected) {
                      setSelectedPaths(prev => prev.filter(p => p !== item.path));
                    } else {
                      setSelectedPaths(prev => [...prev, item.path]);
                    }
                  }}
                >
                  <div className="flex items-center gap-2.5 truncate">
                    {!item.is_dir && (
                      <input
                        type="checkbox"
                        checked={isSelected}
                        onChange={(e) => {
                          e.stopPropagation();
                          if (e.target.checked) setSelectedPaths(prev => [...prev, item.path]);
                          else setSelectedPaths(prev => prev.filter(p => p !== item.path));
                        }}
                        className="rounded border-dark-600 bg-dark-950 accent-brand-500"
                      />
                    )}
                    {item.is_drive ? (
                      <HardDrive className="w-4 h-4 text-slate-400 shrink-0" />
                    ) : item.is_dir ? (
                      <Folder className="w-4 h-4 text-slate-400 shrink-0" />
                    ) : (
                      <FileVideo className="w-4 h-4 text-brand-400 shrink-0" />
                    )}
                    <div className="truncate">
                      <p className="text-xs text-slate-200 truncate">{item.name}</p>
                      {!item.is_dir && (
                        <p className="text-[11px] font-mono text-slate-500">
                          {item.size_gb} GB · {item.extension?.toUpperCase()}
                        </p>
                      )}
                    </div>
                  </div>

                  {!item.is_dir && (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        if (onSelectFiles && selectedPaths.length > 0) {
                          const paths = selectedPaths.includes(item.path) ? selectedPaths : [...selectedPaths, item.path];
                          onSelectFiles(paths);
                        } else {
                          onSelectFile(item.path);
                        }
                        onClose();
                      }}
                      className="opacity-0 group-hover:opacity-100 px-2.5 py-1 rounded bg-dark-800 hover:bg-brand-600 text-slate-200 hover:text-white text-xs border border-dark-600 transition shrink-0"
                    >
                      Use
                    </button>
                  )}
                </div>
              );
            })
          )}
        </div>

        <div className="px-4 py-2.5 bg-dark-950 border-t border-dark-700 flex items-center justify-between text-xs text-slate-500">
          <span>
            {selectedPaths.length > 0
              ? `${selectedPaths.length} selected`
              : '.mp4, .mkv, .mov, .avi, .webm, .m4v, .ts, .flv, .wmv'}
          </span>
          <div className="flex items-center gap-2">
            <button onClick={onClose} className="px-3 py-1 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-300">
              Cancel
            </button>
            {selectedPaths.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  if (onSelectFiles) onSelectFiles(selectedPaths);
                  else onSelectFile(selectedPaths[0]);
                  onClose();
                }}
                className="px-3 py-1 rounded-md bg-brand-600 hover:bg-brand-500 text-white font-medium"
              >
                Add {selectedPaths.length}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
