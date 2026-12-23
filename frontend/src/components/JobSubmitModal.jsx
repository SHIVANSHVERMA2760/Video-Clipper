import React, { useState, useEffect } from 'react';
import { FolderOpen, Play, X, Scissors, Layers } from 'lucide-react';
import FileBrowserModal from './FileBrowserModal';
import CaptionSettingsSection from './CaptionSettingsSection';
import { WORLD_LANGUAGES, CLIP_COUNT_OPTIONS } from '../constants/captionOptions';

export default function JobSubmitModal({
  isOpen,
  onClose,
  onSubmit,
  onOpenMerger,
  onOpenManualCut,
  isSubmitting,
  activeProject = null,
  defaultOutputDir = ''
}) {
  const [videoPath, setVideoPath] = useState('');
  const [selectedVideos, setSelectedVideos] = useState([]);
  const [resolution, setResolution] = useState('1080p');
  const [aspectRatio, setAspectRatio] = useState('vertical');
  const [layout, setLayout] = useState('auto');
  const [contentType, setContentType] = useState('gaming');
  const [contentTitle, setContentTitle] = useState('');
  const [audioLanguage, setAudioLanguage] = useState('auto');
  const [clipCount, setClipCount] = useState(30);
  const [clipDurationMode, setClipDurationMode] = useState('auto_mix');
  const [effectPreset, setEffectPreset] = useState('none');
  const [fadeEdges, setFadeEdges] = useState(false);

  const [captionStyle, setCaptionStyle] = useState('tiktok_style');
  const [captionColor, setCaptionColor] = useState('#ffffff');
  const [captionHighlightColor, setCaptionHighlightColor] = useState('#facc15');
  const [captionSize, setCaptionSize] = useState(18);
  const [captionPosition, setCaptionPosition] = useState('bottom');
  const [captionTranslateLang, setCaptionTranslateLang] = useState('');

  const [browserOpen, setBrowserOpen] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (isOpen && activeProject && ['gaming', 'movie', 'web_series', 'anime'].includes(activeProject.content_type)) {
      handleSelectContentType(activeProject.content_type);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, activeProject?.id]);

  if (!isOpen) return null;

  const isMediaMode = contentType !== 'gaming';

  const handleSelectContentType = (type) => {
    setContentType(type);
    if (type === 'anime') {
      setAudioLanguage('ja');
      setLayout('cinematic_blur');
    } else if (type === 'movie') {
      setAudioLanguage('auto');
      setLayout('cinematic_blur');
    } else if (type === 'web_series') {
      setAudioLanguage('auto');
      setLayout('cinematic_blur');
    } else {
      setAudioLanguage('auto');
      setLayout('auto');
    }
  };

  const handleAddPaths = (paths) => {
    if (!paths) return;
    const pathList = Array.isArray(paths) ? paths : [paths];
    setSelectedVideos((prev) => {
      const combined = [...prev];
      for (const p of pathList) {
        if (p && !combined.includes(p.trim())) combined.push(p.trim());
      }
      return combined;
    });
    setVideoPath('');
    setError('');
  };

  const handleRemovePath = (pToRemove) => {
    setSelectedVideos((prev) => prev.filter((p) => p !== pToRemove));
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    const allPaths = [...selectedVideos];
    if (videoPath.trim() && !allPaths.includes(videoPath.trim())) {
      allPaths.push(videoPath.trim());
    }
    if (allPaths.length === 0) {
      setError('Select or enter at least one local video file (.mp4, .mkv, etc.).');
      return;
    }
    setError('');
    onSubmit(
      allPaths.length === 1 ? allPaths[0] : allPaths,
      false,
      resolution,
      aspectRatio,
      clipCount,
      layout,
      contentType,
      contentTitle.trim(),
      audioLanguage,
      clipDurationMode,
      effectPreset,
      fadeEdges,
      activeProject?.id || '',
      activeProject?.output_dir || '',
      {
        subtitle_style: captionStyle,
        caption_color: captionColor,
        caption_highlight_color: captionHighlightColor,
        caption_size: captionSize,
        caption_position: captionPosition,
        caption_translate_lang: captionTranslateLang,
      }
    );
  };

  return (
    <>
      <div className="fixed inset-0 z-40 flex items-center justify-center p-4 bg-black/70">
        <div className="w-full max-w-2xl rounded-lg border border-dark-700 bg-dark-900 max-h-[92vh] flex flex-col overflow-hidden">
          {/* Header */}
          <div className="px-5 py-3.5 border-b border-dark-700 flex items-center justify-between shrink-0">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">AI Clip Extraction</h2>
              <p className="text-xs text-slate-500">
                Detects action, thrill, sad/emotional, intense &amp; talking scenes
              </p>
            </div>
            <div className="flex items-center gap-2">
              {onOpenManualCut && (
                <button
                  type="button"
                  onClick={onOpenManualCut}
                  className="flex items-center gap-1 px-2.5 py-1 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-300"
                >
                  <Scissors className="w-3 h-3" />
                  <span>Manual Cut</span>
                </button>
              )}
              {onOpenMerger && (
                <button
                  type="button"
                  onClick={onOpenMerger}
                  className="flex items-center gap-1 px-2.5 py-1 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-300"
                >
                  <Layers className="w-3 h-3" />
                  <span>Merge</span>
                </button>
              )}
              <button
                onClick={onClose}
                className="p-1 rounded-md text-slate-400 hover:text-slate-100 hover:bg-dark-800"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Body */}
          <form id="job-submit-form" onSubmit={handleSubmit} className="p-5 overflow-y-auto flex-1 custom-scrollbar space-y-5">
            {error && (
              <div className="px-3 py-2 rounded-md bg-accent-red/10 border border-accent-red/30 text-accent-red text-xs">
                {error}
              </div>
            )}

            {/* Project destination banner */}
            <div className="px-3 py-2 rounded-md bg-dark-950 border border-dark-700 flex items-center justify-between gap-2 text-[11px]">
              <span className="text-slate-400">
                Project: <span className="text-slate-200 font-medium">{activeProject ? activeProject.name : 'Default'}</span>
              </span>
              <span className="font-mono text-slate-500 truncate max-w-xs" title={activeProject?.output_dir || defaultOutputDir}>
                {activeProject?.output_dir || defaultOutputDir || 'outputs/'}
              </span>
            </div>

            {/* Content Type */}
            <div className="space-y-2">
              <label className="text-xs font-medium text-slate-300">Content Type</label>
              <div className="grid grid-cols-4 gap-2">
                {[
                  { id: 'gaming', label: 'Gaming' },
                  { id: 'movie', label: 'Movie' },
                  { id: 'web_series', label: 'Web Series' },
                  { id: 'anime', label: 'Anime' },
                ].map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => handleSelectContentType(m.id)}
                    className={`py-2 px-3 rounded-md border text-xs transition ${
                      contentType === m.id
                        ? 'bg-dark-800 border-brand-500 text-slate-100 font-medium'
                        : 'bg-dark-950 border-dark-700 text-slate-400 hover:text-slate-200 hover:border-dark-600'
                    }`}
                  >
                    {m.label}
                  </button>
                ))}
              </div>

              {isMediaMode && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">
                  <input
                    type="text"
                    placeholder="Title (optional)"
                    value={contentTitle}
                    onChange={(e) => setContentTitle(e.target.value)}
                    className="px-3 py-2 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-brand-500"
                  />
                  <select
                    value={audioLanguage}
                    onChange={(e) => setAudioLanguage(e.target.value)}
                    className="px-3 py-2 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-200 focus:outline-none focus:border-brand-500"
                  >
                    <option value="auto">Audio: Auto-detect</option>
                    {WORLD_LANGUAGES.map((l) => (
                      <option key={l.code} value={l.code}>Audio: {l.label}</option>
                    ))}
                  </select>
                </div>
              )}
            </div>

            {/* Source file */}
            <div className="space-y-2 pt-4 border-t border-dark-700">
              <label className="text-xs font-medium text-slate-300">Source Video File(s)</label>

              {selectedVideos.length > 0 && (
                <div className="space-y-1 p-2 rounded-md bg-dark-950 border border-dark-700 max-h-24 overflow-y-auto custom-scrollbar">
                  {selectedVideos.map((p, idx) => (
                    <div key={idx} className="flex items-center justify-between px-2 py-1 rounded bg-dark-900 text-xs font-mono text-slate-300">
                      <span className="truncate" title={p}>{p}</span>
                      <button type="button" onClick={() => handleRemovePath(p)} className="text-slate-500 hover:text-accent-red ml-2 shrink-0">
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              )}

              <div className="flex gap-2">
                <input
                  type="text"
                  placeholder="Paste path to .mp4 / .mkv file or click Browse"
                  value={videoPath}
                  onChange={(e) => { setVideoPath(e.target.value); setError(''); }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      if (videoPath.trim()) handleAddPaths(videoPath.trim());
                    }
                  }}
                  className="flex-1 px-3 py-2 rounded-md bg-dark-950 border border-dark-700 text-xs font-mono text-slate-200 placeholder-slate-500 focus:outline-none focus:border-brand-500"
                />
                {videoPath.trim() && (
                  <button
                    type="button"
                    onClick={() => handleAddPaths(videoPath.trim())}
                    className="px-3 py-2 rounded-md bg-dark-800 hover:bg-dark-700 border border-dark-600 text-xs text-slate-100"
                  >
                    Add
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setBrowserOpen(true)}
                  className="flex items-center gap-1.5 px-3 py-2 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-200"
                >
                  <FolderOpen className="w-3.5 h-3.5 text-slate-400" />
                  <span>Browse</span>
                </button>
              </div>
            </div>

            {/* Output framing & layout */}
            <div className="space-y-3 pt-4 border-t border-dark-700">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="space-y-1">
                  <span className="text-[11px] text-slate-400">Framing</span>
                  <div className="grid grid-cols-2 gap-1 p-0.5 rounded-md bg-dark-950 border border-dark-700">
                    <button type="button" onClick={() => setAspectRatio('vertical')} className={`py-1 rounded text-xs ${aspectRatio === 'vertical' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400'}`}>9:16</button>
                    <button type="button" onClick={() => setAspectRatio('horizontal')} className={`py-1 rounded text-xs ${aspectRatio === 'horizontal' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400'}`}>16:9</button>
                  </div>
                </div>
                <div className="space-y-1">
                  <span className="text-[11px] text-slate-400">Resolution</span>
                  <div className="grid grid-cols-2 gap-1 p-0.5 rounded-md bg-dark-950 border border-dark-700">
                    <button type="button" onClick={() => setResolution('1080p')} className={`py-1 rounded text-xs ${resolution === '1080p' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400'}`}>1080p</button>
                    <button type="button" onClick={() => setResolution('4k')} className={`py-1 rounded text-xs ${resolution === '4k' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400'}`}>4K</button>
                  </div>
                </div>
                <div className="space-y-1">
                  <span className="text-[11px] text-slate-400">Layout</span>
                  <select
                    value={layout}
                    onChange={(e) => setLayout(e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-200 focus:outline-none focus:border-brand-500"
                  >
                    <option value="auto">Auto-detect</option>
                    <option value="cinematic_blur">Blur Fill (Full Frame)</option>
                    <option value="single">Face Pan Crop</option>
                    <option value="streamer_split">Cam + Screen Split</option>
                    <option value="podcast">2-Speaker Split</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1">
                  <span className="text-[11px] text-slate-400">Clip Duration</span>
                  <div className="grid grid-cols-4 gap-1 p-0.5 rounded-md bg-dark-950 border border-dark-700">
                    {[
                      { id: 'auto_mix', label: 'Mix' },
                      { id: '15s', label: '15s' },
                      { id: '30-45s', label: '30–45s' },
                      { id: '60-120s', label: '60–120s' },
                    ].map((d) => (
                      <button
                        key={d.id}
                        type="button"
                        onClick={() => setClipDurationMode(d.id)}
                        className={`py-1 rounded text-[11px] ${clipDurationMode === d.id ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400'}`}
                      >
                        {d.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="space-y-1">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="text-slate-400">Number of Clips (max 200)</span>
                    <span className="font-mono text-slate-200">{clipCount}</span>
                  </div>
                  <select
                    value={clipCount}
                    onChange={(e) => setClipCount(Number(e.target.value))}
                    className="w-full px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-xs font-mono text-slate-200 focus:outline-none focus:border-brand-500"
                  >
                    {CLIP_COUNT_OPTIONS.map((n) => (
                      <option key={n} value={n}>{n} clips</option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Effects & Fade */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-center pt-2 border-t border-dark-800">
                <div className="space-y-1">
                  <span className="text-[11px] text-slate-400">Video Effect</span>
                  <select
                    value={effectPreset}
                    onChange={(e) => setEffectPreset(e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-200 focus:outline-none focus:border-brand-500"
                  >
                    <option value="none">None (Original)</option>
                    <option value="cinematic">Cinema Grade</option>
                    <option value="vivid">Vivid &amp; Sharp</option>
                    <option value="anime_pop">Anime Crisp</option>
                    <option value="moody">Moody Dark</option>
                    <option value="bw_drama">B&amp;W Drama</option>
                    <option value="warm_film">Warm Film</option>
                    <option value="crisp">Crisp Contrast</option>
                  </select>
                </div>
                <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer select-none pt-4">
                  <input
                    type="checkbox"
                    checked={fadeEdges}
                    onChange={(e) => setFadeEdges(e.target.checked)}
                    className="rounded border-dark-600 bg-dark-950 accent-brand-500"
                  />
                  <span>Smooth fade in / out (0.35s video + audio)</span>
                </label>
              </div>
            </div>

            {/* Captions, Colors & Translation */}
            <CaptionSettingsSection
              stylePreset={captionStyle}
              onChangeStyle={setCaptionStyle}
              captionColor={captionColor}
              onChangeColor={setCaptionColor}
              captionHighlightColor={captionHighlightColor}
              onChangeHighlightColor={setCaptionHighlightColor}
              captionSize={captionSize}
              onChangeSize={setCaptionSize}
              captionPosition={captionPosition}
              onChangePosition={setCaptionPosition}
              translateLang={captionTranslateLang}
              onChangeTranslateLang={setCaptionTranslateLang}
            />
          </form>

          {/* Footer */}
          <div className="px-5 py-3.5 border-t border-dark-700 flex items-center justify-end gap-2 bg-dark-950 shrink-0">
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-2 rounded-md border border-dark-700 text-xs text-slate-300 hover:bg-dark-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              form="job-submit-form"
              disabled={isSubmitting}
              className="flex items-center gap-1.5 px-4 py-2 rounded-md bg-brand-600 hover:bg-brand-500 text-xs font-medium text-white disabled:opacity-50"
            >
              <Play className="w-3.5 h-3.5" />
              <span>{isSubmitting ? 'Starting...' : 'Start Extraction'}</span>
            </button>
          </div>
        </div>
      </div>

      <FileBrowserModal
        isOpen={browserOpen}
        onClose={() => setBrowserOpen(false)}
        onSelectFile={handleAddPaths}
        onSelectFiles={handleAddPaths}
      />
    </>
  );
}
