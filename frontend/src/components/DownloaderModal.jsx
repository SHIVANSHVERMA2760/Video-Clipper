import React, { useEffect, useState } from 'react';
import {
  X,
  Download,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  Sparkles,
  Link2,
  FolderOpen,
  Save,
} from 'lucide-react';
import {
  downloadVideoWithProgress,
  fetchDownloadSettings,
  updateDownloadSettings,
  openDownloadsFolder,
} from '../api';

export default function DownloaderModal({
  isOpen,
  onClose,
  activeProject = null,
  defaultOutputDir = '',
  onUseInAiClips,
}) {
  const [url, setUrl] = useState('');
  const [format, setFormat] = useState('mp4');
  const [quality, setQuality] = useState('1080p');
  const [downloadDir, setDownloadDir] = useState('');
  const [dirSavedMsg, setDirSavedMsg] = useState('');
  const [isSavingDir, setIsSavingDir] = useState(false);
  const [isDownloading, setIsDownloading] = useState(false);
  const [progress, setProgress] = useState(null);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (!isOpen) return;
    setDirSavedMsg('');
    fetchDownloadSettings()
      .then((s) => {
        if (s?.download_dir) setDownloadDir(s.download_dir);
      })
      .catch(() => {
        const fallback = activeProject?.output_dir || defaultOutputDir || 'outputs';
        setDownloadDir(`${fallback}\\downloads`);
      });
  }, [isOpen, activeProject, defaultOutputDir]);

  if (!isOpen) return null;

  const handleSaveDir = async () => {
    setError('');
    setDirSavedMsg('');
    setIsSavingDir(true);
    try {
      const updated = await updateDownloadSettings(downloadDir.trim());
      setDownloadDir(updated.download_dir);
      setDirSavedMsg(updated.is_custom ? 'Saved' : 'Default');
      setTimeout(() => setDirSavedMsg(''), 2000);
    } catch (err) {
      setError(err.message || 'Could not save download folder.');
    } finally {
      setIsSavingDir(false);
    }
  };

  const handleOpenFolder = async () => {
    setError('');
    try {
      await openDownloadsFolder(result?.folder || downloadDir.trim());
    } catch (err) {
      setError(err.message || 'Could not open downloads folder.');
    }
  };

  const handleDownload = async (e) => {
    e.preventDefault();
    const cleaned = url.trim();
    if (!cleaned || !/^https:\/\/\S+$/i.test(cleaned)) {
      setError('Paste a valid https:// video link (YouTube, etc.).');
      return;
    }
    setError('');
    setResult(null);
    setProgress({ percent: 0, status: 'Connecting...', downloaded_mb: 0, total_mb: 0, speed_mb_s: 0, eta: null });
    setIsDownloading(true);
    try {
      const res = await downloadVideoWithProgress(
        {
          url: cleaned,
          container: format,
          quality,
          project_id: activeProject?.id || '',
          output_dir: downloadDir.trim(),
        },
        (evt) => setProgress(evt)
      );
      setProgress({ percent: 100, status: 'Completed!' });
      setResult(res);
    } catch (err) {
      setError(err.message || 'Download failed.');
      setProgress(null);
    } finally {
      setIsDownloading(false);
    }
  };

  const pctValue = Math.max(0, Math.min(100, Number(progress?.percent ?? 0)));

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75">
      <div className="w-full max-w-lg rounded-lg border border-dark-700 bg-dark-900 overflow-hidden flex flex-col">
        <div className="px-5 py-3.5 border-b border-dark-700 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Download className="w-4 h-4 text-brand-400" />
            <h2 className="text-sm font-semibold text-slate-100">Video &amp; Audio Downloader</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-md text-slate-400 hover:text-slate-100 hover:bg-dark-800"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleDownload} className="p-5 space-y-4">
          {error && (
            <div className="px-3 py-2 rounded-md bg-accent-red/10 border border-accent-red/30 text-accent-red text-xs flex items-start gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {/* Dedicated Download Folder */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <label className="text-xs font-medium text-slate-300 flex items-center gap-1.5">
                <FolderOpen className="w-3.5 h-3.5 text-slate-400" />
                <span>Dedicated Downloads Folder</span>
              </label>
              {dirSavedMsg && (
                <span className="text-[11px] text-accent-green font-medium">{dirSavedMsg}</span>
              )}
            </div>
            <div className="flex items-center gap-1.5">
              <input
                type="text"
                value={downloadDir}
                onChange={(e) => setDownloadDir(e.target.value)}
                placeholder="outputs\downloads"
                className="flex-1 min-w-0 px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-[11px] font-mono text-slate-200 placeholder-slate-500 focus:outline-none focus:border-brand-500"
              />
              <button
                type="button"
                onClick={handleSaveDir}
                disabled={isSavingDir}
                title="Save as default downloads folder"
                className="px-2.5 py-1.5 rounded-md border border-dark-700 bg-dark-850 hover:bg-dark-800 text-[11px] text-slate-200 flex items-center gap-1 shrink-0 disabled:opacity-50"
              >
                <Save className="w-3 h-3" />
                <span>Save</span>
              </button>
              <button
                type="button"
                onClick={handleOpenFolder}
                title="Open downloads folder"
                className="px-2.5 py-1.5 rounded-md border border-dark-700 bg-dark-850 hover:bg-dark-800 text-[11px] text-slate-200 flex items-center gap-1 shrink-0"
              >
                <FolderOpen className="w-3 h-3" />
                <span>Open</span>
              </button>
            </div>
          </div>

          {/* URL */}
          <div className="space-y-1.5">
            <label className="text-xs font-medium text-slate-300 flex items-center gap-1.5">
              <Link2 className="w-3.5 h-3.5 text-slate-400" />
              <span>Video / Audio Link (https://)</span>
            </label>
            <input
              type="url"
              value={url}
              onChange={(e) => { setUrl(e.target.value); setError(''); }}
              placeholder="https://www.youtube.com/watch?v=..."
              className="w-full px-3 py-2 rounded-md bg-dark-950 border border-dark-700 text-xs font-mono text-slate-200 placeholder-slate-500 focus:outline-none focus:border-brand-500"
            />
          </div>

          {/* Format + Quality */}
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <span className="text-[11px] text-slate-400">Format</span>
              <div className="grid grid-cols-3 gap-1 p-0.5 rounded-md bg-dark-950 border border-dark-700">
                {['mp4', 'mkv', 'mp3'].map((ext) => (
                  <button
                    key={ext}
                    type="button"
                    onClick={() => setFormat(ext)}
                    disabled={isDownloading}
                    className={`py-1.5 rounded text-xs uppercase font-mono transition disabled:opacity-50 ${
                      format === ext ? 'bg-dark-800 text-slate-100 font-semibold' : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    .{ext}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-1">
              <span className="text-[11px] text-slate-400">{format === 'mp3' ? 'Audio Bitrate' : 'Quality'}</span>
              {format === 'mp3' ? (
                <div className="px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-xs font-mono text-slate-400">
                  192 kbps MP3
                </div>
              ) : (
                <select
                  value={quality}
                  onChange={(e) => setQuality(e.target.value)}
                  disabled={isDownloading}
                  className="w-full px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-200 focus:outline-none focus:border-brand-500 disabled:opacity-50"
                >
                  <option value="best">Best Available</option>
                  <option value="1080p">1080p Full HD</option>
                  <option value="720p">720p HD</option>
                  <option value="480p">480p SD</option>
                </select>
              )}
            </div>
          </div>

          {/* Live Download Progress */}
          {isDownloading && progress && (
            <div className="p-3 rounded-md bg-dark-950 border border-brand-500/40 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-200 font-medium">{progress.status || 'Downloading...'}</span>
                <span className="font-mono font-semibold text-brand-400">{pctValue.toFixed(1)}%</span>
              </div>
              <div className="w-full h-2 rounded-full bg-dark-800 overflow-hidden">
                <div
                  className="h-full bg-brand-500 transition-all duration-150"
                  style={{ width: `${pctValue}%` }}
                />
              </div>
              <div className="flex items-center justify-between text-[11px] font-mono text-slate-500">
                <span>
                  {progress.total_mb > 0
                    ? `${progress.downloaded_mb} / ${progress.total_mb} MB`
                    : progress.downloaded_mb > 0
                    ? `${progress.downloaded_mb} MB`
                    : 'Preparing stream...'}
                </span>
                <span>
                  {progress.speed_mb_s > 0 ? `${progress.speed_mb_s} MB/s` : ''}
                  {progress.eta != null ? ` · ETA ${progress.eta}s` : ''}
                </span>
              </div>
            </div>
          )}

          {/* Success result */}
          {result && (
            <div className="p-3 rounded-md bg-dark-950 border border-accent-green/40 space-y-2 text-xs">
              <div className="flex items-center gap-2 text-accent-green font-medium">
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                <span className="truncate">{result.title || result.file_name}</span>
              </div>
              <div className="text-[11px] font-mono text-slate-400 break-all">
                {result.output_path}
              </div>
              <div className="flex items-center justify-between gap-2 pt-1">
                <span className="text-[11px] font-mono text-slate-500">
                  {result.file_size_mb} MB · .{result.container}
                  {result.duration > 0 ? ` · ${Math.round(result.duration)}s` : ''}
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={handleOpenFolder}
                    className="flex items-center gap-1 px-2.5 py-1 rounded border border-dark-700 bg-dark-850 hover:bg-dark-800 text-slate-200 text-[11px]"
                  >
                    <FolderOpen className="w-3 h-3" />
                    <span>Open Folder</span>
                  </button>
                  {onUseInAiClips && result.container !== 'mp3' && (
                    <button
                      type="button"
                      onClick={() => onUseInAiClips(result.output_path)}
                      className="flex items-center gap-1 px-2.5 py-1 rounded bg-brand-600 hover:bg-brand-500 text-white text-[11px] font-medium"
                    >
                      <Sparkles className="w-3 h-3" />
                      <span>Send to AI Clips</span>
                    </button>
                  )}
                </div>
              </div>
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-3 border-t border-dark-700">
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-2 rounded-md border border-dark-700 text-xs text-slate-300 hover:bg-dark-800"
            >
              Close
            </button>
            <button
              type="submit"
              disabled={isDownloading || !url.trim()}
              className="flex items-center gap-1.5 px-4 py-2 rounded-md bg-brand-600 hover:bg-brand-500 text-xs font-medium text-white disabled:opacity-50"
            >
              {isDownloading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
              <span>
                {isDownloading
                  ? `Downloading ${Math.round(pctValue)}%...`
                  : `Download .${format.toUpperCase()}`}
              </span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
