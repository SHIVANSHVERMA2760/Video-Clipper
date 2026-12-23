import React, { useState, useEffect } from 'react';
import {
  X, FolderOpen, Plus, Trash2, Copy, Play, RefreshCw,
  CheckCircle2, AlertCircle, Download, Volume2, ArrowUpDown, Scissors, Layers
} from 'lucide-react';
import FileBrowserModal from './FileBrowserModal';
import CaptionSettingsSection from './CaptionSettingsSection';
import { CLIP_COUNT_OPTIONS } from '../constants/captionOptions';
import { inspectVideo, manualCutClips, mergeVideos, BACKEND_URL } from '../api';

function parseToSec(val) {
  const s = String(val || '').trim();
  if (!s) return 0;
  if (s.includes(':')) {
    const parts = s.split(':').map(Number);
    if (parts.some(Number.isNaN)) return NaN;
    if (parts.length === 2) return parts[0] * 60 + parts[1];
    if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
    return NaN;
  }
  const n = Number(s);
  return Number.isNaN(n) ? NaN : n;
}

function fmtSec(sec) {
  const total = Math.max(0, Math.floor(sec || 0));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

export default function ManualCutterModal({ isOpen, onClose, onCutsCreated, activeProject = null, defaultOutputDir = '' }) {
  const [activeTab, setActiveTab] = useState('cut'); // 'cut' | 'merge'

  // Cut state
  const [videoPath, setVideoPath] = useState('');
  const [meta, setMeta] = useState(null);
  const [inspecting, setInspecting] = useState(false);
  const [audioTrackIdx, setAudioTrackIdx] = useState(0);
  const [rows, setRows] = useState([{ id: 1, start_time: '00:00', end_time: '01:00', title: '' }]);

  const [fastCopy, setFastCopy] = useState(false);
  const [contentType, setContentType] = useState('movie');
  const [aspectRatio, setAspectRatio] = useState('vertical');
  const [layout, setLayout] = useState('auto');
  const [resolution, setResolution] = useState('1080p');
  const [effectPreset, setEffectPreset] = useState('none');
  const [fadeEdges, setFadeEdges] = useState(false);
  const [capStyle, setCapStyle] = useState('none');
  const [capColor, setCapColor] = useState('#ffffff');
  const [capHiColor, setCapHiColor] = useState('#facc15');
  const [capSize, setCapSize] = useState(18);
  const [capPos, setCapPos] = useState('bottom');
  const [capTranslate, setCapTranslate] = useState('');
  const [cutMaxClips, setCutMaxClips] = useState(30);

  const [isCutting, setIsCutting] = useState(false);
  const [results, setResults] = useState([]);

  // Integrated Merge state (top/bottom)
  const [mTopPath, setMTopPath] = useState('');
  const [mBotPath, setMBotPath] = useState('');
  const [mTopFit, setMTopFit] = useState('fill');
  const [mBotFit, setMBotFit] = useState('fill');
  const [mSplitRatio, setMSplitRatio] = useState(50);
  const [mAudioSource, setMAudioSource] = useState('top');
  const [mResolution, setMResolution] = useState('1080p');
  const [mDurationMode, setMDurationMode] = useState('shortest');
  const [mEffect, setMEffect] = useState('none');
  const [mFade, setMFade] = useState(false);
  const [mCapStyle, setMCapStyle] = useState('none');
  const [mCapColor, setMCapColor] = useState('#ffffff');
  const [mCapHiColor, setMCapHiColor] = useState('#facc15');
  const [mCapSize, setMCapSize] = useState(18);
  const [mCapPos, setMCapPos] = useState('bottom');
  const [mCapTranslate, setMCapTranslate] = useState('');
  const [mMaxClips, setMMaxClips] = useState(30);
  const [isMerging, setIsMerging] = useState(false);
  const [mergeResult, setMergeResult] = useState(null);

  const [browserTarget, setBrowserTarget] = useState(null); // 'cut' | 'm_top' | 'm_bot' | null
  const [error, setError] = useState('');

  useEffect(() => {
    if (isOpen) setError('');
  }, [isOpen]);

  const runInspect = async (p) => {
    if (!p || !p.trim()) return;
    setInspecting(true);
    setError('');
    try {
      const info = await inspectVideo(p.trim());
      setMeta(info);
      setAudioTrackIdx(0);
    } catch (err) {
      setMeta(null);
      setError(err.message || 'Could not inspect file.');
    } finally {
      setInspecting(false);
    }
  };

  if (!isOpen) return null;

  const baseName = (p) => (p ? p.split(/[\\/]/).pop() : 'None selected');

  const addRow = (durationSec = 60) => {
    if (rows.length >= cutMaxClips) {
      setError(`Max clip limit reached (${cutMaxClips} clips). Raise Max Clips to add more.`);
      return;
    }
    const last = rows[rows.length - 1];
    const lastEnd = last ? parseToSec(last.end_time) : 0;
    const baseStart = !Number.isNaN(lastEnd) && lastEnd > 0 ? lastEnd : 0;
    const maxEnd = meta?.duration ? Math.min(meta.duration, baseStart + durationSec) : baseStart + durationSec;
    setRows((prev) => [
      ...prev,
      {
        id: Date.now() + Math.random(),
        start_time: fmtSec(baseStart),
        end_time: fmtSec(maxEnd > baseStart ? maxEnd : baseStart + durationSec),
        title: ''
      }
    ]);
  };

  const updateRow = (id, key, val) => {
    setRows((prev) => prev.map((r) => (r.id === id ? { ...r, [key]: val } : r)));
  };

  const duplicateRow = (row) => {
    if (rows.length >= cutMaxClips) {
      setError(`Max clip limit reached (${cutMaxClips} clips). Raise Max Clips to add more.`);
      return;
    }
    setRows((prev) => [...prev, { ...row, id: Date.now() + Math.random() }]);
  };

  const removeRow = (id) => {
    if (rows.length <= 1) return;
    setRows((prev) => prev.filter((r) => r.id !== id));
  };

  const setQuickDuration = (id, secs) => {
    setRows((prev) =>
      prev.map((r) => {
        if (r.id !== id) return r;
        const st = parseToSec(r.start_time);
        const startVal = Number.isNaN(st) ? 0 : st;
        const endVal = meta?.duration ? Math.min(meta.duration, startVal + secs) : startVal + secs;
        return { ...r, end_time: fmtSec(endVal) };
      })
    );
  };

  const handleCutAll = async (e) => {
    e.preventDefault();
    if (!videoPath.trim()) {
      setError('Select a local video file first.');
      return;
    }
    for (let i = 0; i < rows.length; i++) {
      const st = parseToSec(rows[i].start_time);
      const et = parseToSec(rows[i].end_time);
      if (Number.isNaN(st) || Number.isNaN(et) || et <= st + 0.5) {
        setError(`Clip #${i + 1}: enter valid start and end timestamps.`);
        return;
      }
    }

    if (rows.length > cutMaxClips) {
      setError(`Cannot cut more than ${cutMaxClips} clips (you have ${rows.length}).`);
      return;
    }
    setError('');
    setIsCutting(true);
    setResults([]);
    try {
      const res = await manualCutClips({
        video_path: videoPath.trim(),
        clips: rows.slice(0, cutMaxClips).map((r) => ({
          start_time: r.start_time,
          end_time: r.end_time,
          title: r.title.trim()
        })),
        resolution,
        aspect_ratio: aspectRatio,
        layout,
        audio_track_idx: Number(audioTrackIdx) || 0,
        fast_copy: fastCopy,
        content_type: contentType,
        effect_preset: effectPreset,
        fade_edges: fadeEdges,
        style_preset: capStyle,
        caption_color: capColor,
        caption_highlight_color: capHiColor,
        caption_size: capSize,
        caption_position: capPos,
        caption_translate_lang: capTranslate,
        max_clips: cutMaxClips,
        project_id: activeProject?.id || '',
        output_dir: activeProject?.output_dir || ''
      });
      const cutList = res.clips || [];
      setResults(cutList);
      // Pre-fill Merge tab with the first two cut clips for convenience
      if (cutList.length >= 1 && !mTopPath) setMTopPath(cutList[0].rendered_video_path || '');
      if (cutList.length >= 2 && !mBotPath) setMBotPath(cutList[1].rendered_video_path || '');
      if (onCutsCreated && res.job) onCutsCreated(res.job);
    } catch (err) {
      setError(err.message || 'Manual cut failed.');
    } finally {
      setIsCutting(false);
    }
  };

  const handleMergeSwap = () => {
    const tmpP = mTopPath;
    const tmpF = mTopFit;
    setMTopPath(mBotPath);
    setMTopFit(mBotFit);
    setMBotPath(tmpP);
    setMBotFit(tmpF);
    if (mAudioSource === 'top') setMAudioSource('bottom');
    else if (mAudioSource === 'bottom') setMAudioSource('top');
  };

  const handleMergeRun = async (e) => {
    e.preventDefault();
    if (!mTopPath.trim() || !mBotPath.trim()) {
      setError('Select both a top video and a bottom video to merge.');
      return;
    }
    setError('');
    setIsMerging(true);
    try {
      const res = await mergeVideos({
        top_video_path: mTopPath.trim(),
        bottom_video_path: mBotPath.trim(),
        split_ratio: mSplitRatio / 100,
        resolution: mResolution,
        top_fit: mTopFit,
        bottom_fit: mBotFit,
        audio_source: mAudioSource,
        duration_mode: mDurationMode,
        divider_height: 2,
        divider_color: '#2e343e',
        effect_preset: mEffect,
        fade_edges: mFade,
        subtitle_style: mCapStyle,
        caption_color: mCapColor,
        caption_highlight_color: mCapHiColor,
        caption_size: mCapSize,
        caption_position: mCapPos,
        caption_translate_lang: mCapTranslate,
        max_clips: mMaxClips,
        project_id: activeProject?.id || '',
        output_dir: activeProject?.output_dir || ''
      });
      setMergeResult(res);
    } catch (err) {
      setError(err.message || 'Merge failed.');
    } finally {
      setIsMerging(false);
    }
  };

  const handlePicked = (paths) => {
    const picked = Array.isArray(paths) ? paths[0] : paths;
    const target = browserTarget;
    setBrowserTarget(null);
    if (!picked) return;
    setError('');
    if (target === 'cut') {
      setVideoPath(picked);
      runInspect(picked);
    } else if (target === 'm_top') {
      setMTopPath(picked);
    } else if (target === 'm_bot') {
      setMBotPath(picked);
    }
  };

  return (
    <>
      <div className="fixed inset-0 z-40 flex items-center justify-center p-4 bg-black/70">
        <div className="w-full max-w-4xl rounded-lg border border-dark-700 bg-dark-900 max-h-[92vh] flex flex-col overflow-hidden">
          {/* Header with integrated Cut / Merge tabs */}
          <div className="px-5 py-3 border-b border-dark-700 flex items-center justify-between gap-3 shrink-0">
            <div className="flex items-center gap-3">
              <h2 className="text-sm font-semibold text-slate-100">Manual Studio</h2>
              <div className="flex items-center gap-0.5 p-0.5 rounded-md bg-dark-950 border border-dark-700">
                <button
                  type="button"
                  onClick={() => { setActiveTab('cut'); setError(''); }}
                  className={`flex items-center gap-1.5 px-2.5 py-1 rounded text-xs transition ${
                    activeTab === 'cut' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <Scissors className="w-3.5 h-3.5" />
                  <span>Cut Clips</span>
                </button>
                <button
                  type="button"
                  onClick={() => { setActiveTab('merge'); setError(''); }}
                  className={`flex items-center gap-1.5 px-2.5 py-1 rounded text-xs transition ${
                    activeTab === 'merge' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <Layers className="w-3.5 h-3.5" />
                  <span>Merge Top / Bottom</span>
                </button>
              </div>
            </div>
            <button onClick={onClose} className="p-1 rounded-md text-slate-400 hover:text-slate-100 hover:bg-dark-800">
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* BODY */}
          <div className="flex-1 overflow-y-auto p-5 custom-scrollbar space-y-5">
            {error && (
              <div className="px-3 py-2 rounded-md bg-accent-red/10 border border-accent-red/30 text-accent-red text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            {activeTab === 'cut' ? (
              <form id="manual-cut-form" onSubmit={handleCutAll} className="space-y-5">
                {/* Source */}
                <div className="space-y-2">
                  <label className="text-xs font-medium text-slate-300">Source Video</label>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      placeholder="Paste path to .mp4 / .mkv or click Browse"
                      value={videoPath}
                      onChange={(e) => setVideoPath(e.target.value)}
                      onBlur={() => { if (videoPath.trim()) runInspect(videoPath); }}
                      className="flex-1 px-3 py-2 rounded-md bg-dark-950 border border-dark-700 text-xs font-mono text-slate-200 placeholder-slate-500 focus:outline-none focus:border-brand-500"
                    />
                    <button
                      type="button"
                      onClick={() => runInspect(videoPath)}
                      disabled={!videoPath.trim() || inspecting}
                      className="px-3 py-2 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-300"
                    >
                      {inspecting ? 'Reading...' : 'Inspect'}
                    </button>
                    <button
                      type="button"
                      onClick={() => setBrowserTarget('cut')}
                      className="flex items-center gap-1.5 px-3 py-2 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-200"
                    >
                      <FolderOpen className="w-3.5 h-3.5 text-slate-400" />
                      <span>Browse</span>
                    </button>
                  </div>

                  {meta && (
                    <div className="px-3 py-2 rounded-md bg-dark-950 border border-dark-700 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-slate-400">
                      <div className="flex items-center gap-3 flex-wrap">
                        <span>Duration <strong className="text-slate-200">{fmtSec(meta.duration)}</strong></span>
                        <span>{meta.resolution}</span>
                        <span>{meta.fps} fps</span>
                        <span>{meta.file_size_gb} GB</span>
                      </div>
                      {meta.audio_tracks && meta.audio_tracks.length > 0 && (
                        <div className="flex items-center gap-1.5 font-sans">
                          <Volume2 className="w-3.5 h-3.5 text-slate-500" />
                          <select
                            value={audioTrackIdx}
                            onChange={(e) => setAudioTrackIdx(Number(e.target.value))}
                            className="px-2 py-0.5 rounded bg-dark-900 border border-dark-700 text-[11px] text-slate-200"
                          >
                            {meta.audio_tracks.map((tr) => (
                              <option key={tr.track_index} value={tr.track_index}>
                                Track {tr.track_index + 1} · {tr.language.toUpperCase()} ({tr.codec})
                              </option>
                            ))}
                          </select>
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {/* Timestamps */}
                <div className="space-y-2 pt-4 border-t border-dark-700">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <label className="text-xs font-medium text-slate-300">Timestamp Ranges ({rows.length}/{cutMaxClips})</label>
                      <select
                        value={cutMaxClips}
                        onChange={(e) => {
                          const next = Number(e.target.value);
                          setCutMaxClips(next);
                          if (rows.length > next) {
                            setRows((prev) => prev.slice(0, next));
                          }
                          setError('');
                        }}
                        className="px-2 py-0.5 rounded bg-dark-950 border border-dark-700 text-[11px] font-mono text-slate-200 focus:outline-none focus:border-brand-500"
                        title="Maximum number of clips allowed"
                      >
                        {CLIP_COUNT_OPTIONS.map((n) => (
                          <option key={n} value={n}>Max {n} clips</option>
                        ))}
                      </select>
                    </div>
                    <div className="flex items-center gap-1">
                      {[15, 45, 60, 120].map((s) => (
                        <button key={s} type="button" disabled={rows.length >= cutMaxClips} onClick={() => addRow(s)} className="px-2 py-1 rounded bg-dark-950 hover:bg-dark-850 border border-dark-700 text-[11px] font-mono text-slate-300 disabled:opacity-40">+{s}s</button>
                      ))}
                      <button type="button" disabled={rows.length >= cutMaxClips} onClick={() => addRow(60)} className="flex items-center gap-1 px-2.5 py-1 rounded bg-brand-600 hover:bg-brand-500 text-white text-[11px] font-medium ml-1 disabled:opacity-40">
                        <Plus className="w-3 h-3" />
                        <span>Add</span>
                      </button>
                    </div>
                  </div>

                  <div className="space-y-1.5 max-h-48 overflow-y-auto custom-scrollbar">
                    {rows.map((row, idx) => {
                      const st = parseToSec(row.start_time);
                      const et = parseToSec(row.end_time);
                      const dur = !Number.isNaN(st) && !Number.isNaN(et) ? et - st : -1;
                      const durValid = dur > 0.5;
                      return (
                        <div key={row.id} className="p-2 rounded-md bg-dark-950 border border-dark-700 grid grid-cols-1 sm:grid-cols-12 gap-2 items-center">
                          <div className="sm:col-span-2 flex items-center gap-2 text-xs font-mono">
                            <span className="text-slate-500">#{idx + 1}</span>
                            <span className={durValid ? 'text-accent-green' : 'text-accent-red'}>{durValid ? `${dur.toFixed(0)}s` : 'invalid'}</span>
                          </div>
                          <input type="text" value={row.start_time} onChange={(e) => updateRow(row.id, 'start_time', e.target.value)} placeholder="00:00" className="sm:col-span-2 px-2.5 py-1 rounded bg-dark-900 border border-dark-700 text-xs font-mono text-slate-100" />
                          <input type="text" value={row.end_time} onChange={(e) => updateRow(row.id, 'end_time', e.target.value)} placeholder="01:00" className="sm:col-span-2 px-2.5 py-1 rounded bg-dark-900 border border-dark-700 text-xs font-mono text-slate-100" />
                          <input type="text" value={row.title} onChange={(e) => updateRow(row.id, 'title', e.target.value)} placeholder="Optional title" className="sm:col-span-3 px-2.5 py-1 rounded bg-dark-900 border border-dark-700 text-xs text-slate-200 placeholder-slate-500" />
                          <div className="sm:col-span-3 flex items-center justify-end gap-1">
                            <button type="button" onClick={() => setQuickDuration(row.id, 60)} className="px-1.5 py-1 rounded bg-dark-850 hover:bg-dark-800 border border-dark-700 text-[10px] font-mono text-slate-400">60s</button>
                            <button type="button" onClick={() => setQuickDuration(row.id, 120)} className="px-1.5 py-1 rounded bg-dark-850 hover:bg-dark-800 border border-dark-700 text-[10px] font-mono text-slate-400">120s</button>
                            <button type="button" onClick={() => duplicateRow(row)} className="p-1 rounded text-slate-500 hover:text-slate-200 hover:bg-dark-800"><Copy className="w-3.5 h-3.5" /></button>
                            <button type="button" onClick={() => removeRow(row.id)} disabled={rows.length <= 1} className="p-1 rounded text-slate-500 hover:text-accent-red hover:bg-dark-800 disabled:opacity-30"><Trash2 className="w-3.5 h-3.5" /></button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Output, 9:16 Auto-Detect, Effects & Subtitles */}
                <div className="space-y-3 pt-4 border-t border-dark-700">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <label className="text-xs font-medium text-slate-300">Output, Effects &amp; Subtitles</label>
                    <label className="flex items-center gap-2 text-xs text-slate-400 cursor-pointer select-none">
                      <input type="checkbox" checked={fastCopy} onChange={(e) => setFastCopy(e.target.checked)} className="rounded border-dark-600 bg-dark-950 accent-brand-500" />
                      <span>Fast lossless copy (skips 9:16 crop &amp; effects)</span>
                    </label>
                  </div>

                  {!fastCopy && (
                    <div className="space-y-2.5">
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                        <select value={contentType} onChange={(e) => setContentType(e.target.value)} className="px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-200">
                          <option value="movie">Movie</option>
                          <option value="web_series">Web Series</option>
                          <option value="anime">Anime</option>
                          <option value="gaming">Gaming</option>
                        </select>
                        <select
                          value={aspectRatio}
                          onChange={(e) => { setAspectRatio(e.target.value); if (e.target.value === 'vertical') setFastCopy(false); }}
                          className="px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-200"
                        >
                          <option value="vertical">9:16 Vertical</option>
                          <option value="horizontal">16:9 Horizontal</option>
                        </select>
                        <select value={layout} onChange={(e) => setLayout(e.target.value)} className="px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-200">
                          <option value="auto">Auto Detect (Smart 9:16)</option>
                          <option value="cinematic_blur">Blur Fill (Full Shot)</option>
                          <option value="single">Face Zoom (Full 9:16)</option>
                          <option value="streamer_split">Streamer Split</option>
                          <option value="podcast">Dual Split</option>
                        </select>
                        <select value={resolution} onChange={(e) => setResolution(e.target.value)} className="px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-200">
                          <option value="1080p">1080p</option>
                          <option value="4k">4K</option>
                        </select>
                      </div>

                      {/* Effects & Fade row */}
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                        <div className="flex items-center gap-2">
                          <span className="text-[11px] text-slate-400 shrink-0">Effect</span>
                          <select
                            value={effectPreset}
                            onChange={(e) => { setEffectPreset(e.target.value); if (e.target.value !== 'none') setFastCopy(false); }}
                            className="flex-1 px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-200"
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
                        <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer select-none">
                          <input type="checkbox" checked={fadeEdges} onChange={(e) => setFadeEdges(e.target.checked)} className="rounded border-dark-600 bg-dark-950 accent-brand-500" />
                          <span>Smooth fade in / out (video &amp; audio)</span>
                        </label>
                      </div>

                      <CaptionSettingsSection
                        stylePreset={capStyle}
                        onChangeStyle={(v) => { setCapStyle(v); if (v !== 'none') setFastCopy(false); }}
                        captionColor={capColor}
                        onChangeColor={setCapColor}
                        captionHighlightColor={capHiColor}
                        onChangeHighlightColor={setCapHiColor}
                        captionSize={capSize}
                        onChangeSize={setCapSize}
                        captionPosition={capPos}
                        onChangePosition={setCapPos}
                        translateLang={capTranslate}
                        onChangeTranslateLang={setCapTranslate}
                      />
                    </div>
                  )}
                </div>

                {/* Cut Results */}
                {results.length > 0 && (
                  <div className="p-3.5 rounded-md bg-dark-950 border border-accent-green/30 space-y-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex items-center gap-2 text-accent-green text-xs font-medium">
                        <CheckCircle2 className="w-4 h-4" />
                        <span>Cut {results.length} clip(s) — added to dashboard.</span>
                      </span>
                      {results.length >= 2 && (
                        <button
                          type="button"
                          onClick={() => setActiveTab('merge')}
                          className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-200"
                        >
                          <Layers className="w-3.5 h-3.5" />
                          <span>Merge These Clips</span>
                        </button>
                      )}
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {results.map((c, idx) => (
                        <div key={c.id} className="px-3 py-2 rounded bg-dark-900 border border-dark-700 flex items-center justify-between gap-2 text-xs">
                          <div className="min-w-0">
                            <div className="text-slate-100 truncate">{c.youtube_title}</div>
                            <div className="text-[11px] font-mono text-slate-500">{fmtSec(c.start_time)}–{fmtSec(c.end_time)} ({c.duration}s)</div>
                          </div>
                          <div className="flex items-center gap-1 shrink-0">
                            <button type="button" onClick={() => { setMTopPath(c.rendered_video_path); setActiveTab('merge'); }} className="px-1.5 py-1 rounded bg-dark-850 hover:bg-dark-800 border border-dark-700 text-[10px] text-slate-300">Top</button>
                            <button type="button" onClick={() => { setMBotPath(c.rendered_video_path); setActiveTab('merge'); }} className="px-1.5 py-1 rounded bg-dark-850 hover:bg-dark-800 border border-dark-700 text-[10px] text-slate-300">Bot</button>
                            <a href={`${BACKEND_URL}${c.media_url}`} download={`manual_cut_${idx + 1}.mp4`} className="p-1.5 rounded bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-200">
                              <Download className="w-3 h-3" />
                            </a>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </form>
            ) : (
              /* INTEGRATED MERGE TOP / BOTTOM TAB */
              <form id="manual-merge-form" onSubmit={handleMergeRun} className="grid grid-cols-1 lg:grid-cols-12 gap-5">
                <div className="lg:col-span-8 space-y-4">
                  {/* Quick pick from cut clips */}
                  {results.length > 0 && (
                    <div className="p-3 rounded-md bg-dark-950 border border-dark-700 space-y-1.5">
                      <span className="text-[11px] text-slate-400">Quick-pick from your cut clips:</span>
                      <div className="flex flex-wrap gap-1.5">
                        {results.map((c, idx) => (
                          <div key={c.id} className="flex items-center gap-1 px-2 py-1 rounded bg-dark-900 border border-dark-700 text-[11px]">
                            <span className="text-slate-300 truncate max-w-[130px]">#{idx + 1} {c.duration}s</span>
                            <button type="button" onClick={() => setMTopPath(c.rendered_video_path)} className="px-1.5 py-0.5 rounded bg-dark-800 hover:bg-brand-600 text-[10px] text-slate-200">Top</button>
                            <button type="button" onClick={() => setMBotPath(c.rendered_video_path)} className="px-1.5 py-0.5 rounded bg-dark-800 hover:bg-brand-600 text-[10px] text-slate-200">Bottom</button>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Top slot */}
                  <div className="p-3.5 rounded-md bg-dark-950 border border-dark-700 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium text-slate-200">Top Video ({mSplitRatio}%)</span>
                      <div className="flex items-center gap-1 p-0.5 rounded bg-dark-900 border border-dark-700 text-[11px]">
                        <button type="button" onClick={() => setMTopFit('fill')} className={`px-2 py-0.5 rounded ${mTopFit === 'fill' ? 'bg-dark-800 text-slate-100' : 'text-slate-400'}`}>Fill</button>
                        <button type="button" onClick={() => setMTopFit('fit')} className={`px-2 py-0.5 rounded ${mTopFit === 'fit' ? 'bg-dark-800 text-slate-100' : 'text-slate-400'}`}>Fit</button>
                      </div>
                    </div>
                    <div className="flex gap-2">
                      <input type="text" value={mTopPath} onChange={(e) => setMTopPath(e.target.value)} placeholder="Select or paste top video path" className="flex-1 px-3 py-1.5 rounded-md bg-dark-900 border border-dark-700 text-xs font-mono text-slate-200 placeholder-slate-500" />
                      <button type="button" onClick={() => setBrowserTarget('m_top')} className="px-3 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-200">Browse</button>
                    </div>
                  </div>

                  {/* Swap */}
                  <div className="flex justify-center -my-1.5">
                    <button type="button" onClick={handleMergeSwap} className="flex items-center gap-1.5 px-3 py-1 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-200">
                      <ArrowUpDown className="w-3.5 h-3.5 text-slate-400" />
                      <span>Swap Top / Bottom</span>
                    </button>
                  </div>

                  {/* Bottom slot */}
                  <div className="p-3.5 rounded-md bg-dark-950 border border-dark-700 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-medium text-slate-200">Bottom Video ({100 - mSplitRatio}%)</span>
                      <div className="flex items-center gap-1 p-0.5 rounded bg-dark-900 border border-dark-700 text-[11px]">
                        <button type="button" onClick={() => setMBotFit('fill')} className={`px-2 py-0.5 rounded ${mBotFit === 'fill' ? 'bg-dark-800 text-slate-100' : 'text-slate-400'}`}>Fill</button>
                        <button type="button" onClick={() => setMBotFit('fit')} className={`px-2 py-0.5 rounded ${mBotFit === 'fit' ? 'bg-dark-800 text-slate-100' : 'text-slate-400'}`}>Fit</button>
                      </div>
                    </div>
                    <div className="flex gap-2">
                      <input type="text" value={mBotPath} onChange={(e) => setMBotPath(e.target.value)} placeholder="Select or paste bottom video path" className="flex-1 px-3 py-1.5 rounded-md bg-dark-900 border border-dark-700 text-xs font-mono text-slate-200 placeholder-slate-500" />
                      <button type="button" onClick={() => setBrowserTarget('m_bot')} className="px-3 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-200">Browse</button>
                    </div>
                  </div>

                  {/* Split ratio */}
                  <div className="p-3 rounded-md bg-dark-950 border border-dark-700 space-y-1.5">
                    <div className="flex justify-between text-xs">
                      <span className="text-slate-300">Height Split</span>
                      <span className="font-mono text-slate-400">{mSplitRatio}% / {100 - mSplitRatio}%</span>
                    </div>
                    <input type="range" min="25" max="75" step="5" value={mSplitRatio} onChange={(e) => setMSplitRatio(Number(e.target.value))} className="w-full accent-brand-500" />
                  </div>

                  {/* Audio / Res / Length / Effects */}
                  <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
                    <select value={mAudioSource} onChange={(e) => setMAudioSource(e.target.value)} className="px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-slate-200">
                      <option value="top">Audio: Top Only</option>
                      <option value="bottom">Audio: Bottom Only</option>
                      <option value="both">Audio: Mix Both</option>
                      <option value="mute">Audio: Mute</option>
                    </select>
                    <select value={mResolution} onChange={(e) => setMResolution(e.target.value)} className="px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-slate-200">
                      <option value="1080p">1080p (9:16)</option>
                      <option value="4k">4K (9:16)</option>
                    </select>
                    <select value={mDurationMode} onChange={(e) => setMDurationMode(e.target.value)} className="px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-slate-200">
                      <option value="shortest">Match Shorter</option>
                      <option value="longest">Match Longer</option>
                    </select>
                    <select value={mMaxClips} onChange={(e) => setMMaxClips(Number(e.target.value))} className="px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-slate-200 font-mono">
                      {CLIP_COUNT_OPTIONS.map((n) => (
                        <option key={n} value={n}>{n} clips</option>
                      ))}
                    </select>
                    <select value={mEffect} onChange={(e) => setMEffect(e.target.value)} className="px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-slate-200">
                      <option value="none">Effect: None</option>
                      <option value="cinematic">Cinema Grade</option>
                      <option value="vivid">Vivid &amp; Sharp</option>
                      <option value="anime_pop">Anime Crisp</option>
                      <option value="moody">Moody Dark</option>
                      <option value="bw_drama">B&amp;W Drama</option>
                      <option value="warm_film">Warm Film</option>
                      <option value="crisp">Crisp Contrast</option>
                    </select>
                  </div>

                  <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer select-none">
                    <input type="checkbox" checked={mFade} onChange={(e) => setMFade(e.target.checked)} className="rounded border-dark-600 bg-dark-950 accent-brand-500" />
                    <span>Smooth fade in / out (video &amp; audio)</span>
                  </label>

                  <CaptionSettingsSection
                    stylePreset={mCapStyle}
                    onChangeStyle={setMCapStyle}
                    captionColor={mCapColor}
                    onChangeColor={setMCapColor}
                    captionHighlightColor={mCapHiColor}
                    onChangeHighlightColor={setMCapHiColor}
                    captionSize={mCapSize}
                    onChangeSize={setMCapSize}
                    captionPosition={mCapPos}
                    onChangePosition={setMCapPos}
                    translateLang={mCapTranslate}
                    onChangeTranslateLang={setMCapTranslate}
                  />
                </div>

                {/* Live Stack Preview */}
                <div className="lg:col-span-4 p-4 rounded-md bg-dark-950 border border-dark-700 flex flex-col items-center gap-3">
                  <span className="text-[11px] text-slate-400 uppercase tracking-wide">Preview (9:16)</span>
                  {mergeResult?.media_url ? (
                    <div className="w-full max-w-[200px] aspect-[9/16] rounded-md overflow-hidden border border-dark-700 bg-black">
                      <video src={`${BACKEND_URL}${mergeResult.media_url}`} controls autoPlay loop playsInline className="w-full h-full object-contain" />
                    </div>
                  ) : (
                    <div className="w-full max-w-[175px] aspect-[9/16] rounded-md overflow-hidden border border-dark-700 bg-dark-900 flex flex-col">
                      <div className="flex flex-col items-center justify-center p-2 text-center bg-dark-850 overflow-hidden" style={{ height: `${mSplitRatio}%` }}>
                        <span className="text-[10px] font-medium text-slate-300">TOP {mSplitRatio}%</span>
                        <span className="text-[10px] text-slate-500 truncate w-full mt-1 font-mono">{baseName(mTopPath)}</span>
                      </div>
                      <div className="h-[2px] w-full bg-dark-600 shrink-0" />
                      <div className="flex flex-col items-center justify-center p-2 text-center bg-dark-900 overflow-hidden flex-1">
                        <span className="text-[10px] font-medium text-slate-300">BOTTOM {100 - mSplitRatio}%</span>
                        <span className="text-[10px] text-slate-500 truncate w-full mt-1 font-mono">{baseName(mBotPath)}</span>
                      </div>
                    </div>
                  )}
                  {mergeResult && (
                    <a href={`${BACKEND_URL}${mergeResult.media_url}`} download={`merged_${mergeResult.id}.mp4`} className="w-full flex items-center justify-center gap-1.5 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-200 text-xs font-medium">
                      <Download className="w-3.5 h-3.5" />
                      <span>Download ({mergeResult.file_size_mb} MB)</span>
                    </a>
                  )}
                </div>
              </form>
            )}
          </div>

          {/* Footer */}
          <div className="px-5 py-3 border-t border-dark-700 bg-dark-950 flex items-center justify-end gap-2 shrink-0">
            <button type="button" onClick={onClose} className="px-3.5 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-300">
              Close
            </button>
            {activeTab === 'cut' ? (
              <button
                type="submit"
                form="manual-cut-form"
                disabled={isCutting || !videoPath.trim()}
                className="flex items-center gap-1.5 px-4 py-1.5 rounded-md bg-brand-600 hover:bg-brand-500 text-white text-xs font-medium disabled:opacity-50"
              >
                {isCutting ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3 h-3 fill-current" />}
                <span>{isCutting ? `Cutting ${rows.length}...` : `Cut ${rows.length} Clip${rows.length > 1 ? 's' : ''}`}</span>
              </button>
            ) : (
              <button
                type="submit"
                form="manual-merge-form"
                disabled={isMerging || !mTopPath.trim() || !mBotPath.trim()}
                className="flex items-center gap-1.5 px-4 py-1.5 rounded-md bg-brand-600 hover:bg-brand-500 text-white text-xs font-medium disabled:opacity-50"
              >
                {isMerging ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3 h-3 fill-current" />}
                <span>{isMerging ? 'Merging...' : 'Merge Videos'}</span>
              </button>
            )}
          </div>
        </div>
      </div>

      <FileBrowserModal
        isOpen={Boolean(browserTarget)}
        onClose={() => setBrowserTarget(null)}
        onSelectFile={handlePicked}
        onSelectFiles={handlePicked}
      />
    </>
  );
}
