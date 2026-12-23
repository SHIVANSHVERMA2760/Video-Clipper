import React, { useState } from 'react';
import { X, Save, ExternalLink } from 'lucide-react';
import { updateSettings } from '../api';

export default function SettingsDrawer({ isOpen, onClose, systemStatus, onRefreshStatus }) {
  const [apiKey, setApiKey] = useState('');
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);

  if (!isOpen) return null;

  const handleSave = async (e) => {
    e.preventDefault();
    if (!apiKey.trim()) return;
    setSaving(true);
    try {
      await updateSettings({ gemini_api_key: apiKey.trim() });
      setApiKey('');
      setSaved(true);
      setTimeout(() => setSaved(false), 3000);
      if (onRefreshStatus) onRefreshStatus();
    } catch (err) {
      alert("Failed to save settings: " + err.message);
    } finally {
      setSaving(false);
    }
  };

  const isNvenc = systemStatus?.ffmpeg?.nvenc_available;
  const isGeminiSet = systemStatus?.integrations?.gemini_configured;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60">
      <div className="w-full max-w-sm h-full bg-dark-900 border-l border-dark-700 p-5 flex flex-col justify-between overflow-y-auto">
        <div className="space-y-6">
          <div className="flex items-center justify-between pb-3 border-b border-dark-700">
            <h2 className="text-sm font-semibold text-slate-100">Settings</h2>
            <button onClick={onClose} className="p-1 rounded-md text-slate-400 hover:text-slate-100 hover:bg-dark-800">
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* Gemini Key */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <label className="text-xs font-medium text-slate-200">Gemini API Key</label>
              <span className={`text-[11px] ${isGeminiSet ? 'text-accent-green' : 'text-slate-500'}`}>
                {isGeminiSet ? 'Configured' : 'Local mode'}
              </span>
            </div>
            <form onSubmit={handleSave} className="space-y-2">
              <input
                type="password"
                placeholder={isGeminiSet ? '••••••••••••••••' : 'Paste API key (optional)'}
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                className="w-full px-3 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-xs font-mono text-slate-200 placeholder-slate-500 focus:outline-none focus:border-brand-500"
              />
              <div className="flex items-center justify-between">
                <a
                  href="https://aistudio.google.com/app/apikey"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-[11px] text-brand-400 hover:underline flex items-center gap-1"
                >
                  <span>Get key</span>
                  <ExternalLink className="w-3 h-3" />
                </a>
                <button
                  type="submit"
                  disabled={saving || !apiKey.trim()}
                  className="flex items-center gap-1.5 px-3 py-1 rounded-md bg-brand-600 hover:bg-brand-500 text-white text-xs font-medium disabled:opacity-50"
                >
                  <Save className="w-3 h-3" />
                  <span>{saved ? 'Saved' : 'Save'}</span>
                </button>
              </div>
            </form>
          </div>

          {/* System info */}
          <div className="space-y-2.5 pt-4 border-t border-dark-700">
            <span className="text-xs font-medium text-slate-200">System</span>
            <div className="p-3 rounded-md bg-dark-950 border border-dark-700 text-xs space-y-2 font-mono">
              <div className="flex justify-between">
                <span className="text-slate-500">Encoder</span>
                <span className={isNvenc ? 'text-accent-green' : 'text-slate-300'}>
                  {isNvenc ? 'NVENC' : 'CPU x264'}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">CUDA</span>
                <span className="text-slate-300">{systemStatus?.gpu?.cuda_available ? 'Ready' : 'Off'}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Free Disk</span>
                <span className="text-slate-300">{systemStatus?.storage?.free_space_gb || 0} GB</span>
              </div>
              <p className="text-[11px] text-slate-500 pt-1 border-t border-dark-800 truncate">
                {systemStatus?.storage?.output_dir || 'outputs/'}
              </p>
            </div>
          </div>
        </div>

        <p className="pt-4 border-t border-dark-700 text-center text-[11px] text-slate-500">
          AutoShorts Local Studio
        </p>
      </div>
    </div>
  );
}
