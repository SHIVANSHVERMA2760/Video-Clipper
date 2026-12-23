import React, { useState, useEffect } from 'react';
import {
  X, FolderOpen, ArrowUpDown, Play, Download, Trash2, RefreshCw,
  CheckCircle2, AlertCircle, Volume2
} from 'lucide-react';
import FileBrowserModal from './FileBrowserModal';
import CaptionSettingsSection from './CaptionSettingsSection';
import { CLIP_COUNT_OPTIONS } from '../constants/captionOptions';
import { mergeVideos, fetchMergedVideos, deleteMergedVideo, inspectVideo, BACKEND_URL } from '../api';

const DIVIDER_SWATCHES = ['#2e343e', '#111315', '#e5e7eb', '#4b7ec2', '#c49a47'];

export default function VideoMergerModal({ isOpen, onClose, activeProject = null }) {
  const [topPath, setTopPath] = useState('');
  const [bottomPath, setBottomPath] = useState('');
  const [topFit, setTopFit] = useState('fill');
  const [bottomFit, setBottomFit] = useState('fill');
  const [topStart, setTopStart] = useState(0);
  const [bottomStart, setBottomStart] = useState(0);
  const [topMeta, setTopMeta] = useState(null);
  const [bottomMeta, setBottomMeta] = useState(null);
  const [topAudioTrack, setTopAudioTrack] = useState(0);
  const [bottomAudioTrack, setBottomAudioTrack] = useState(0);
  const [splitRatio, setSplitRatio] = useState(50);
  const [resolution, setResolution] = useState('1080p');
  const [audioSource, setAudioSource] = useState('top');
  const [durationMode, setDurationMode] = useState('shortest');
  const [durationLimit, setDurationLimit] = useState(0);
  const [dividerHeight, setDividerHeight] = useState(2);
  const [dividerColor, setDividerColor] = useState('#2e343e');
  const [effectPreset, setEffectPreset] = useState('none');
  const [fadeEdges, setFadeEdges] = useState(false);
  const [capStyle, setCapStyle] = useState('none');
  const [capColor, setCapColor] = useState('#ffffff');
  const [capHiColor, setCapHiColor] = useState('#facc15');
  const [capSize, setCapSize] = useState(18);
  const [capPos, setCapPos] = useState('bottom');
  const [capTranslate, setCapTranslate] = useState('');
  const [maxClips, setMaxClips] = useState(30);

  const [browserTarget, setBrowserTarget] = useState(null);
  const [isMerging, setIsMerging] = useState(false);
  const [error, setError] = useState('');
  const [latestResult, setLatestResult] = useState(null);
  const [history, setHistory] = useState([]);

  const loadHistory = async () => {
    try {
      const items = await fetchMergedVideos(activeProject?.id || '');
      setHistory(items);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    if (isOpen) {
      loadHistory();
      setError('');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, activeProject?.id]);

  if (!isOpen) return null;

  const baseName = (p) => (p ? p.split(/[\\/]/).pop() : 'None selected');

  const handleSwap = () => {
    const tmpP = topPath;
    const tmpF = topFit;
    const tmpS = topStart;
    const tmpM = topMeta;
    const tmpA = topAudioTrack;
    setTopPath(bottomPath);
    setTopFit(bottomFit);
    setTopStart(bottomStart);
    setTopMeta(bottomMeta);
    setTopAudioTrack(bottomAudioTrack);
    setBottomPath(tmpP);
    setBottomFit(tmpF);
    setBottomStart(tmpS);
    setBottomMeta(tmpM);
    setBottomAudioTrack(tmpA);
    if (audioSource === 'top') setAudioSource('bottom');
    else if (audioSource === 'bottom') setAudioSource('top');
  };

  const handleMerge = async (e) => {
    e.preventDefault();
    if (!topPath.trim() || !bottomPath.trim()) {
      setError('Select both a top video and a bottom video.');
      return;
    }
    setError('');
    setIsMerging(true);
    try {
      const res = await mergeVideos({
        top_video_path: topPath.trim(),
        bottom_video_path: bottomPath.trim(),
        split_ratio: splitRatio / 100,
        resolution,
        top_fit: topFit,
        bottom_fit: bottomFit,
        audio_source: audioSource,
        duration_mode: durationMode,
        top_start: Number(topStart) || 0,
        bottom_start: Number(bottomStart) || 0,
        duration_limit: Number(durationLimit) || 0,
        divider_height: Number(dividerHeight) || 0,
        divider_color: dividerColor,
        top_audio_track: Number(topAudioTrack) || 0,
        bottom_audio_track: Number(bottomAudioTrack) || 0,
        effect_preset: effectPreset,
        fade_edges: fadeEdges,
        subtitle_style: capStyle,
        caption_color: capColor,
        caption_highlight_color: capHiColor,
        caption_size: capSize,
        caption_position: capPos,
        caption_translate_lang: capTranslate,
        max_clips: maxClips,
        project_id: activeProject?.id || '',
        output_dir: activeProject?.output_dir || ''
      });
      setLatestResult(res);
      await loadHistory();
    } catch (err) {
      setError(err.message || 'Merge failed.');
    } finally {
      setIsMerging(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await deleteMergedVideo(id);
      if (latestResult?.id === id) setLatestResult(null);
      await loadHistory();
    } catch (err) {
      setError(err.message || 'Could not delete merged video.');
    }
  };

  const handlePicked = async (paths) => {
    const picked = Array.isArray(paths) ? paths[0] : paths;
    if (!picked) return;
    const target = browserTarget;
    if (target === 'top') setTopPath(picked);
    else if (target === 'bottom') setBottomPath(picked);
    setBrowserTarget(null);
    setError('');
    try {
      const info = await inspectVideo(picked);
      if (target === 'top') {
        setTopMeta(info);
        setTopAudioTrack(0);
      } else {
        setBottomMeta(info);
        setBottomAudioTrack(0);
      }
    } catch {
      // non-blocking
    }
  };

  return (
    <>
      <div className="fixed inset-0 z-40 flex items-center justify-center p-4 bg-black/70">
        <div className="w-full max-w-5xl rounded-lg border border-dark-700 bg-dark-900 max-h-[92vh] flex flex-col overflow-hidden">
          <div className="px-5 py-3.5 border-b border-dark-700 flex items-center justify-between shrink-0">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">Merge Two Videos (Top / Bottom)</h2>
              <p className="text-xs text-slate-500">Choose placement, height ratio, fit mode, and which audio track plays</p>
            </div>
            <button onClick={onClose} className="p-1 rounded-md text-slate-400 hover:text-slate-100 hover:bg-dark-800">
              <X className="w-4 h-4" />
            </button>
          </div>

          <form id="merge-form" onSubmit={handleMerge} className="flex-1 overflow-y-auto p-5 custom-scrollbar">
            {error && (
              <div className="mb-4 px-3 py-2 rounded-md bg-accent-red/10 border border-accent-red/30 text-accent-red text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              {/* Controls */}
              <div className="lg:col-span-8 space-y-4">
                {/* Top slot */}
                <div className="p-3.5 rounded-md bg-dark-950 border border-dark-700 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium text-slate-200">Top Video ({splitRatio}%)</span>
                    <div className="flex items-center gap-1 p-0.5 rounded bg-dark-900 border border-dark-700 text-[11px]">
                      <button type="button" onClick={() => setTopFit('fill')} className={`px-2 py-0.5 rounded ${topFit === 'fill' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400'}`}>Fill</button>
                      <button type="button" onClick={() => setTopFit('fit')} className={`px-2 py-0.5 rounded ${topFit === 'fit' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400'}`}>Fit</button>
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      placeholder="Select or paste top video path"
                      value={topPath}
                      onChange={(e) => setTopPath(e.target.value)}
                      className="flex-1 px-3 py-1.5 rounded-md bg-dark-900 border border-dark-700 text-xs font-mono text-slate-200 placeholder-slate-500 focus:outline-none focus:border-brand-500"
                    />
                    <button type="button" onClick={() => setBrowserTarget('top')} className="px-3 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-200 flex items-center gap-1.5">
                      <FolderOpen className="w-3.5 h-3.5 text-slate-400" />
                      <span>Browse</span>
                    </button>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                    <div className="flex items-center gap-2">
                      <span>Start (s)</span>
                      <input type="number" min="0" step="0.5" value={topStart} onChange={(e) => setTopStart(e.target.value)} className="w-16 px-2 py-1 rounded bg-dark-900 border border-dark-700 text-xs font-mono text-slate-200" />
                    </div>
                    <button
                      type="button"
                      onClick={() => setAudioSource(audioSource === 'top' ? 'both' : 'top')}
                      className={`px-2.5 py-1 rounded border text-[11px] flex items-center gap-1.5 transition ${
                        audioSource === 'top' || audioSource === 'both'
                          ? 'bg-dark-800 border-accent-green/50 text-accent-green'
                          : 'bg-dark-900 border-dark-700 text-slate-500 hover:text-slate-300'
                      }`}
                    >
                      <Volume2 className="w-3 h-3" />
                      <span>{audioSource === 'top' ? 'Audio On' : audioSource === 'both' ? 'Mixed' : 'Use Audio'}</span>
                    </button>
                  </div>
                  {topMeta?.audio_tracks?.length > 1 && (
                    <div className="flex items-center gap-2 text-[11px] text-slate-400">
                      <span>Audio track</span>
                      <select value={topAudioTrack} onChange={(e) => setTopAudioTrack(Number(e.target.value))} className="px-2 py-1 rounded bg-dark-900 border border-dark-700 text-slate-200">
                        {topMeta.audio_tracks.map((tr) => (
                          <option key={tr.track_index} value={tr.track_index}>
                            Track {tr.track_index + 1} · {tr.language.toUpperCase()} ({tr.codec})
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                </div>

                {/* Swap */}
                <div className="flex justify-center -my-1.5">
                  <button
                    type="button"
                    onClick={handleSwap}
                    className="flex items-center gap-1.5 px-3 py-1 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-200 transition"
                  >
                    <ArrowUpDown className="w-3.5 h-3.5 text-slate-400" />
                    <span>Swap Top / Bottom</span>
                  </button>
                </div>

                {/* Bottom slot */}
                <div className="p-3.5 rounded-md bg-dark-950 border border-dark-700 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium text-slate-200">Bottom Video ({100 - splitRatio}%)</span>
                    <div className="flex items-center gap-1 p-0.5 rounded bg-dark-900 border border-dark-700 text-[11px]">
                      <button type="button" onClick={() => setBottomFit('fill')} className={`px-2 py-0.5 rounded ${bottomFit === 'fill' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400'}`}>Fill</button>
                      <button type="button" onClick={() => setBottomFit('fit')} className={`px-2 py-0.5 rounded ${bottomFit === 'fit' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400'}`}>Fit</button>
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      placeholder="Select or paste bottom video path"
                      value={bottomPath}
                      onChange={(e) => setBottomPath(e.target.value)}
                      className="flex-1 px-3 py-1.5 rounded-md bg-dark-900 border border-dark-700 text-xs font-mono text-slate-200 placeholder-slate-500 focus:outline-none focus:border-brand-500"
                    />
                    <button type="button" onClick={() => setBrowserTarget('bottom')} className="px-3 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-200 flex items-center gap-1.5">
                      <FolderOpen className="w-3.5 h-3.5 text-slate-400" />
                      <span>Browse</span>
                    </button>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                    <div className="flex items-center gap-2">
                      <span>Start (s)</span>
                      <input type="number" min="0" step="0.5" value={bottomStart} onChange={(e) => setBottomStart(e.target.value)} className="w-16 px-2 py-1 rounded bg-dark-900 border border-dark-700 text-xs font-mono text-slate-200" />
                    </div>
                    <button
                      type="button"
                      onClick={() => setAudioSource(audioSource === 'bottom' ? 'both' : 'bottom')}
                      className={`px-2.5 py-1 rounded border text-[11px] flex items-center gap-1.5 transition ${
                        audioSource === 'bottom' || audioSource === 'both'
                          ? 'bg-dark-800 border-accent-green/50 text-accent-green'
                          : 'bg-dark-900 border-dark-700 text-slate-500 hover:text-slate-300'
                      }`}
                    >
                      <Volume2 className="w-3 h-3" />
                      <span>{audioSource === 'bottom' ? 'Audio On' : audioSource === 'both' ? 'Mixed' : 'Use Audio'}</span>
                    </button>
                  </div>
                  {bottomMeta?.audio_tracks?.length > 1 && (
                    <div className="flex items-center gap-2 text-[11px] text-slate-400">
                      <span>Audio track</span>
                      <select value={bottomAudioTrack} onChange={(e) => setBottomAudioTrack(Number(e.target.value))} className="px-2 py-1 rounded bg-dark-900 border border-dark-700 text-slate-200">
                        {bottomMeta.audio_tracks.map((tr) => (
                          <option key={tr.track_index} value={tr.track_index}>
                            Track {tr.track_index + 1} · {tr.language.toUpperCase()} ({tr.codec})
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                </div>

                {/* Split ratio */}
                <div className="p-3.5 rounded-md bg-dark-950 border border-dark-700 space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-300">Height Split</span>
                    <span className="font-mono text-slate-400">{splitRatio}% / {100 - splitRatio}%</span>
                  </div>
                  <input type="range" min="25" max="75" step="5" value={splitRatio} onChange={(e) => setSplitRatio(Number(e.target.value))} className="w-full accent-brand-500" />
                  <div className="flex gap-1.5 flex-wrap">
                    {[35, 40, 50, 60, 65].map((pct) => (
                      <button
                        key={pct}
                        type="button"
                        onClick={() => setSplitRatio(pct)}
                        className={`px-2 py-0.5 rounded border text-[11px] font-mono ${splitRatio === pct ? 'bg-dark-800 border-dark-600 text-slate-100' : 'bg-dark-900 border-dark-700 text-slate-400'}`}
                      >
                        {pct}/{100 - pct}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Output options */}
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 text-xs">
                  <div className="space-y-1">
                    <span className="text-[11px] text-slate-400">Audio</span>
                    <select value={audioSource} onChange={(e) => setAudioSource(e.target.value)} className="w-full px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-slate-200">
                      <option value="top">Top Only</option>
                      <option value="bottom">Bottom Only</option>
                      <option value="both">Mix Both</option>
                      <option value="mute">Mute</option>
                    </select>
                  </div>
                  <div className="space-y-1">
                    <span className="text-[11px] text-slate-400">Resolution</span>
                    <select value={resolution} onChange={(e) => setResolution(e.target.value)} className="w-full px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-slate-200">
                      <option value="1080p">1080p (9:16)</option>
                      <option value="4k">4K (9:16)</option>
                    </select>
                  </div>
                  <div className="space-y-1">
                    <span className="text-[11px] text-slate-400">Length</span>
                    <select value={durationMode} onChange={(e) => setDurationMode(e.target.value)} className="w-full px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-slate-200">
                      <option value="shortest">Match Shorter</option>
                      <option value="longest">Match Longer</option>
                    </select>
                  </div>
                  <div className="space-y-1">
                    <span className="text-[11px] text-slate-400">Max Clips</span>
                    <select value={maxClips} onChange={(e) => setMaxClips(Number(e.target.value))} className="w-full px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-slate-200 font-mono">
                      {CLIP_COUNT_OPTIONS.map((n) => (
                        <option key={n} value={n}>{n} clips</option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1">
                    <span className="text-[11px] text-slate-400">Max Sec (0=all)</span>
                    <input type="number" min="0" value={durationLimit} onChange={(e) => setDurationLimit(e.target.value)} className="w-full px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 font-mono text-slate-200" />
                  </div>
                </div>

                {/* Divider & Effects */}
                <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-dark-700 text-xs">
                  <div className="flex items-center gap-2 text-slate-400">
                    <span>Divider</span>
                    <input type="number" min="0" max="16" value={dividerHeight} onChange={(e) => setDividerHeight(e.target.value)} className="w-14 px-2 py-1 rounded bg-dark-950 border border-dark-700 font-mono text-slate-200" />
                    <span>px</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    {DIVIDER_SWATCHES.map((sw) => (
                      <button key={sw} type="button" onClick={() => setDividerColor(sw)} className={`w-4 h-4 rounded-sm border ${dividerColor === sw ? 'border-slate-200 ring-1 ring-slate-200' : 'border-dark-600'}`} style={{ backgroundColor: sw }} />
                    ))}
                    <input type="color" value={dividerColor} onChange={(e) => setDividerColor(e.target.value)} className="w-5 h-5 rounded-sm cursor-pointer bg-transparent border-0" />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1 text-xs">
                  <div className="space-y-1">
                    <span className="text-[11px] text-slate-400">Video Effect</span>
                    <select value={effectPreset} onChange={(e) => setEffectPreset(e.target.value)} className="w-full px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-slate-200">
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
                  <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer select-none sm:pt-5">
                    <input type="checkbox" checked={fadeEdges} onChange={(e) => setFadeEdges(e.target.checked)} className="rounded border-dark-600 bg-dark-950 accent-brand-500" />
                    <span>Smooth fade in / out</span>
                  </label>
                </div>

                <CaptionSettingsSection
                  stylePreset={capStyle}
                  onChangeStyle={setCapStyle}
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

              {/* Preview & History */}
              <div className="lg:col-span-4 space-y-4">
                <div className="p-4 rounded-md bg-dark-950 border border-dark-700 flex flex-col items-center gap-3">
                  <span className="text-[11px] text-slate-400 uppercase tracking-wide">Preview (9:16)</span>

                  {latestResult?.media_url ? (
                    <div className="w-full max-w-[200px] aspect-[9/16] rounded-md overflow-hidden border border-dark-700 bg-black">
                      <video src={`${BACKEND_URL}${latestResult.media_url}`} controls autoPlay loop playsInline className="w-full h-full object-contain" />
                    </div>
                  ) : (
                    <div className="w-full max-w-[180px] aspect-[9/16] rounded-md overflow-hidden border border-dark-700 bg-dark-900 flex flex-col">
                      <div className="flex flex-col items-center justify-center p-2 text-center bg-dark-850 overflow-hidden" style={{ height: `${splitRatio}%` }}>
                        <span className="text-[10px] font-medium text-slate-300">TOP {splitRatio}%</span>
                        <span className="text-[10px] text-slate-500 truncate w-full mt-1 font-mono">{baseName(topPath)}</span>
                      </div>
                      {Number(dividerHeight) > 0 && (
                        <div className="w-full shrink-0" style={{ height: `${Math.max(1, Math.min(8, Number(dividerHeight)))}px`, backgroundColor: dividerColor }} />
                      )}
                      <div className="flex flex-col items-center justify-center p-2 text-center bg-dark-900 overflow-hidden flex-1">
                        <span className="text-[10px] font-medium text-slate-300">BOTTOM {100 - splitRatio}%</span>
                        <span className="text-[10px] text-slate-500 truncate w-full mt-1 font-mono">{baseName(bottomPath)}</span>
                      </div>
                    </div>
                  )}

                  {latestResult && (
                    <div className="w-full space-y-2">
                      <div className="flex items-center gap-1.5 text-[11px] text-accent-green justify-center">
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        <span>{latestResult.duration}s · {latestResult.file_size_mb} MB</span>
                      </div>
                      <a
                        href={`${BACKEND_URL}${latestResult.media_url}`}
                        download={`merged_${latestResult.id}.mp4`}
                        className="w-full flex items-center justify-center gap-1.5 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-slate-200 text-xs font-medium"
                      >
                        <Download className="w-3.5 h-3.5" />
                        <span>Download MP4</span>
                      </a>
                    </div>
                  )}
                </div>

                {history.length > 0 && (
                  <div className="p-3 rounded-md bg-dark-950 border border-dark-700 space-y-1.5 max-h-48 overflow-y-auto custom-scrollbar">
                    <span className="text-[11px] text-slate-400">Saved ({history.length})</span>
                    {history.map((item) => (
                      <div key={item.id} className="p-2 rounded bg-dark-900 border border-dark-700 flex items-center justify-between gap-2 text-[11px]">
                        <button type="button" onClick={() => setLatestResult(item)} className="text-left min-w-0 flex-1 hover:text-white">
                          <div className="font-mono text-slate-300 truncate">{item.top_file_name}</div>
                          <div className="font-mono text-slate-500 truncate">{item.bottom_file_name}</div>
                        </button>
                        <button type="button" onClick={() => handleDelete(item.id)} className="p-1 text-slate-500 hover:text-accent-red">
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </form>

          <div className="px-5 py-3 border-t border-dark-700 bg-dark-950 flex items-center justify-end gap-2 shrink-0">
            <button type="button" onClick={onClose} className="px-3.5 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-300">
              Close
            </button>
            <button
              type="submit"
              form="merge-form"
              disabled={isMerging || !topPath.trim() || !bottomPath.trim()}
              className="flex items-center gap-1.5 px-4 py-1.5 rounded-md bg-brand-600 hover:bg-brand-500 text-white text-xs font-medium disabled:opacity-50"
            >
              {isMerging ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3 h-3 fill-current" />}
              <span>{isMerging ? 'Merging...' : 'Merge Videos'}</span>
            </button>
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
