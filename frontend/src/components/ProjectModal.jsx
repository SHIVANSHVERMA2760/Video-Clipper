import React, { useState, useEffect } from 'react';
import { X, FolderOpen, FolderPlus } from 'lucide-react';
import FolderBrowserModal from './FolderBrowserModal';

export default function ProjectModal({ isOpen, onClose, onSave, existingProject = null, defaultOutputDir = '' }) {
  const [name, setName] = useState('');
  const [contentType, setContentType] = useState('mixed');
  const [outputDir, setOutputDir] = useState('');
  const [description, setDescription] = useState('');
  const [browseOpen, setBrowseOpen] = useState(false);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setError('');
      if (existingProject) {
        setName(existingProject.name || '');
        setContentType(existingProject.content_type || 'mixed');
        setOutputDir(existingProject.output_dir || '');
        setDescription(existingProject.description || '');
      } else {
        setName('');
        setContentType('mixed');
        setOutputDir(defaultOutputDir || '');
        setDescription('');
      }
    }
  }, [isOpen, existingProject, defaultOutputDir]);

  if (!isOpen) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!name.trim()) {
      setError('Enter a project name.');
      return;
    }
    if (!outputDir.trim()) {
      setError('Choose a destination folder for outputs.');
      return;
    }
    setError('');
    setSaving(true);
    try {
      await onSave({
        name: name.trim(),
        content_type: contentType,
        output_dir: outputDir.trim(),
        description: description.trim(),
      });
      onClose();
    } catch (err) {
      setError(err.message || 'Could not save project.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75">
        <div className="w-full max-w-md rounded-lg border border-dark-700 bg-dark-900 overflow-hidden">
          <div className="px-5 py-3.5 border-b border-dark-700 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <FolderPlus className="w-4 h-4 text-brand-400" />
              <h2 className="text-sm font-semibold text-slate-100">
                {existingProject ? 'Edit Project' : 'New Project'}
              </h2>
            </div>
            <button onClick={onClose} className="p-1 rounded text-slate-400 hover:text-slate-100 hover:bg-dark-800">
              <X className="w-4 h-4" />
            </button>
          </div>

          <form onSubmit={handleSubmit} className="p-5 space-y-4">
            {error && (
              <div className="px-3 py-2 rounded-md bg-accent-red/10 border border-accent-red/30 text-accent-red text-xs">
                {error}
              </div>
            )}

            <div className="space-y-1">
              <label className="text-xs text-slate-300">Project Name</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Anime Shorts, Movie Reels, Gaming Clips"
                className="w-full px-3 py-2 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-brand-500"
              />
            </div>

            <div className="space-y-1">
              <label className="text-xs text-slate-300">Content Type</label>
              <div className="grid grid-cols-5 gap-1 p-0.5 rounded-md bg-dark-950 border border-dark-700">
                {[
                  { id: 'mixed', label: 'Any' },
                  { id: 'gaming', label: 'Game' },
                  { id: 'movie', label: 'Movie' },
                  { id: 'web_series', label: 'Series' },
                  { id: 'anime', label: 'Anime' },
                ].map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setContentType(opt.id)}
                    className={`py-1.5 rounded text-[11px] transition ${
                      contentType === opt.id ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-1">
              <label className="text-xs text-slate-300">Output Destination Folder</label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={outputDir}
                  onChange={(e) => setOutputDir(e.target.value)}
                  placeholder="Choose where this project saves clips"
                  className="flex-1 px-3 py-2 rounded-md bg-dark-950 border border-dark-700 text-xs font-mono text-slate-200 placeholder-slate-500 focus:outline-none focus:border-brand-500"
                />
                <button
                  type="button"
                  onClick={() => setBrowseOpen(true)}
                  className="flex items-center gap-1.5 px-3 py-2 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-200 shrink-0"
                >
                  <FolderOpen className="w-3.5 h-3.5 text-slate-400" />
                  <span>Browse</span>
                </button>
              </div>
            </div>

            <div className="space-y-1">
              <label className="text-xs text-slate-400">Notes (optional)</label>
              <input
                type="text"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Short description"
                className="w-full px-3 py-2 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-brand-500"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t border-dark-700">
              <button type="button" onClick={onClose} className="px-3.5 py-2 rounded-md border border-dark-700 text-xs text-slate-300 hover:bg-dark-800">
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="px-4 py-2 rounded-md bg-brand-600 hover:bg-brand-500 text-xs font-medium text-white disabled:opacity-50"
              >
                {saving ? 'Saving...' : existingProject ? 'Save Changes' : 'Create Project'}
              </button>
            </div>
          </form>
        </div>
      </div>

      <FolderBrowserModal
        isOpen={browseOpen}
        onClose={() => setBrowseOpen(false)}
        onSelect={(folder) => setOutputDir(folder)}
        initialPath={outputDir}
      />
    </>
  );
}
