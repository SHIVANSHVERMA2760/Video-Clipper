import React, { useState } from 'react';
import { Play, RefreshCw, CheckCircle2, SlidersHorizontal, ChevronDown, ChevronUp, Download } from 'lucide-react';
import { getClipMediaUrl } from '../api';

const MOMENT_LABELS = {
  combat_action: 'Action',
  crucial_dialogue: 'Dialogue',
  iconic_scene: 'Iconic',
  emotional_dialogue: 'Emotional',
  action_climax: 'Action',
  twist_reveal: 'Twist',
  anime_hype: 'Hype',
  funny_reaction: 'Funny',
  nice_talking: 'Talking',
  intense_scene: 'Intense',
  thrill_scene: 'Thrill',
  sad_scene: 'Sad / Emotional',
};

const DURATION_LABELS = {
  '15s': '15s',
  '30-45s': '30–55s',
  '60-120s': '60–120s',
  '120s+': '120s+',
};

export default function ClipCard({ clip, onPreview, onRender }) {
  const [boxOpen, setBoxOpen] = useState(false);
  const [selectedAspect, setSelectedAspect] = useState((clip.aspect_ratio || 'vertical').toLowerCase());
  const [selectedRes, setSelectedRes] = useState((clip.resolution || '1080p').toLowerCase());
  const [selectedLayout, setSelectedLayout] = useState((clip.layout || 'auto').toLowerCase());
  const [effectPreset, setEffectPreset] = useState(clip.effect_preset || 'none');
  const [fadeEdges, setFadeEdges] = useState(Boolean(clip.fade_edges));

  const isBest = Boolean(clip.is_best_pick);
  const isRendered = clip.render_status === 'ready';
  const isRendering = clip.render_status === 'rendering';

  const mediaUrl = getClipMediaUrl(clip);
  const momentLabel = MOMENT_LABELS[clip.moment_type] || 'Scene';
  const durationLabel = DURATION_LABELS[clip.duration_category] || `${Math.round(clip.duration)}s`;
  const score = clip.virality_score || 80;

  const handleApplyAll = () => {
    onRender(
      clip.id,
      null,
      selectedRes,
      selectedAspect,
      selectedLayout,
      true,
      effectPreset,
      fadeEdges
    );
  };

  return (
    <div className={`rounded-lg bg-dark-900 flex flex-col justify-between border transition ${
      isBest ? 'border-accent-yellow/60' : 'border-dark-700 hover:border-dark-600'
    }`}>
      <div className="p-4 space-y-3 flex-1">
        {/* Meta row */}
        <div className="flex items-center justify-between gap-2 text-[11px]">
          <div className="flex items-center gap-1.5 flex-wrap text-slate-400">
            {isBest && (
              <span className="px-1.5 py-0.5 rounded bg-accent-yellow/15 text-accent-yellow border border-accent-yellow/30 font-medium">
                Best
              </span>
            )}
            <span className="px-1.5 py-0.5 rounded bg-dark-850 border border-dark-700 text-slate-300">
              {momentLabel}
            </span>
            <span className="font-mono text-slate-400">{durationLabel}</span>
            <span className="font-mono text-slate-500">
              {clip.start_time.toFixed(0)}s–{clip.end_time.toFixed(0)}s
            </span>
          </div>
          <span className="font-mono text-xs text-slate-300 shrink-0">{score}</span>
        </div>

        {/* Title & short reason */}
        <div className="space-y-1">
          <h3 className="text-sm font-medium text-slate-100 line-clamp-2 leading-snug">
            {clip.youtube_title}
          </h3>
          <p className="text-xs text-slate-500 line-clamp-2 leading-relaxed">
            {clip.hook_reason}
          </p>
        </div>

        {/* Collapsible Render Settings (no captions) */}
        <div className="rounded-md bg-dark-950 border border-dark-700 overflow-hidden">
          <button
            type="button"
            onClick={() => setBoxOpen(!boxOpen)}
            className="w-full px-3 py-1.5 flex items-center justify-between bg-dark-850 hover:bg-dark-800 text-xs text-slate-300 transition"
          >
            <span className="flex items-center gap-1.5">
              <SlidersHorizontal className="w-3.5 h-3.5 text-slate-400" />
              <span>Customize Render</span>
            </span>
            <span className="flex items-center gap-1.5 text-[11px] font-mono text-slate-500">
              <span>{selectedAspect === 'horizontal' ? '16:9' : '9:16'} · {selectedRes.toUpperCase()}</span>
              {boxOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </span>
          </button>

          {boxOpen && (
            <div className="p-3 space-y-2.5 text-[11px] border-t border-dark-700">
              <div className="grid grid-cols-2 gap-2">
                <div className="space-y-1">
                  <span className="text-[10px] text-slate-500 uppercase tracking-wide">Framing</span>
                  <div className="grid grid-cols-2 gap-1 p-0.5 rounded bg-dark-900 border border-dark-700">
                    <button
                      type="button"
                      onClick={() => setSelectedAspect('vertical')}
                      className={`py-1 rounded text-[11px] transition ${selectedAspect === 'vertical' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400 hover:text-slate-200'}`}
                    >
                      9:16
                    </button>
                    <button
                      type="button"
                      onClick={() => setSelectedAspect('horizontal')}
                      className={`py-1 rounded text-[11px] transition ${selectedAspect === 'horizontal' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400 hover:text-slate-200'}`}
                    >
                      16:9
                    </button>
                  </div>
                </div>

                <div className="space-y-1">
                  <span className="text-[10px] text-slate-500 uppercase tracking-wide">Resolution</span>
                  <div className="grid grid-cols-2 gap-1 p-0.5 rounded bg-dark-900 border border-dark-700">
                    <button
                      type="button"
                      onClick={() => setSelectedRes('1080p')}
                      className={`py-1 rounded text-[11px] transition ${selectedRes === '1080p' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400 hover:text-slate-200'}`}
                    >
                      1080p
                    </button>
                    <button
                      type="button"
                      onClick={() => setSelectedRes('4k')}
                      className={`py-1 rounded text-[11px] transition ${selectedRes === '4k' ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400 hover:text-slate-200'}`}
                    >
                      4K
                    </button>
                  </div>
                </div>
              </div>

              <div className="space-y-1">
                <span className="text-[10px] text-slate-500 uppercase tracking-wide">Layout</span>
                <div className="grid grid-cols-5 gap-1 p-0.5 rounded bg-dark-900 border border-dark-700">
                  {[
                    { id: 'single', label: 'Pan' },
                    { id: 'cinematic_blur', label: 'Blur' },
                    { id: 'streamer_split', label: 'Split' },
                    { id: 'podcast', label: 'Dual' },
                    { id: 'auto', label: 'Auto' },
                  ].map((l) => (
                    <button
                      key={l.id}
                      type="button"
                      onClick={() => setSelectedLayout(l.id)}
                      className={`py-1 rounded text-[10px] transition ${selectedLayout === l.id ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400 hover:text-slate-200'}`}
                    >
                      {l.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-12 gap-2 items-center pt-1 border-t border-dark-800">
                <div className="col-span-7 space-y-1">
                  <span className="text-[10px] text-slate-500 uppercase tracking-wide">Video Effect</span>
                  <select
                    value={effectPreset}
                    onChange={(e) => setEffectPreset(e.target.value)}
                    className="w-full px-2 py-1 rounded bg-dark-900 border border-dark-700 text-xs text-slate-200 focus:outline-none focus:border-brand-500"
                  >
                    <option value="none">None</option>
                    <option value="cinematic">Cinema Grade</option>
                    <option value="vivid">Vivid &amp; Sharp</option>
                    <option value="anime_pop">Anime Crisp</option>
                    <option value="moody">Moody Dark</option>
                    <option value="bw_drama">B&amp;W Drama</option>
                    <option value="warm_film">Warm Film</option>
                    <option value="crisp">Crisp Contrast</option>
                  </select>
                </div>
                <label className="col-span-5 flex items-center gap-1.5 text-[11px] text-slate-300 cursor-pointer select-none pt-4">
                  <input
                    type="checkbox"
                    checked={fadeEdges}
                    onChange={(e) => setFadeEdges(e.target.checked)}
                    className="rounded border-dark-600 bg-dark-950 accent-brand-500"
                  />
                  <span>Fade in/out</span>
                </label>
              </div>

              <button
                type="button"
                disabled={isRendering}
                onClick={handleApplyAll}
                className="w-full py-1.5 rounded bg-brand-600 hover:bg-brand-500 text-white text-xs font-medium transition disabled:opacity-50"
              >
                {isRendering ? 'Rendering...' : 'Apply & Re-render'}
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Footer actions */}
      <div className="px-4 py-2.5 border-t border-dark-800 flex items-center justify-between gap-2 bg-dark-950/60">
        <div className="flex items-center gap-1.5">
          {isRendered && mediaUrl ? (
            <button
              type="button"
              onClick={() => onPreview(clip, mediaUrl)}
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-dark-800 hover:bg-dark-700 border border-dark-600 text-xs text-slate-100 transition"
            >
              <Play className="w-3 h-3" />
              <span>Preview</span>
            </button>
          ) : (
            <button
              type="button"
              disabled={isRendering}
              onClick={handleApplyAll}
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-brand-600 hover:bg-brand-500 text-xs text-white transition disabled:opacity-50"
            >
              <RefreshCw className={`w-3 h-3 ${isRendering ? 'animate-spin' : ''}`} />
              <span>{isRendering ? 'Rendering...' : 'Render'}</span>
            </button>
          )}
          {isRendered && (
            <span className="flex items-center gap-1 text-[11px] text-accent-green">
              <CheckCircle2 className="w-3 h-3" />
              <span>Ready</span>
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {isRendered && mediaUrl && (
            <a
              href={mediaUrl}
              download={`clip_${clip.id}_${clip.aspect_ratio || 'vertical'}_${clip.resolution || '1080p'}.mp4`}
              className="flex items-center gap-1 px-2.5 py-1.5 rounded-md bg-dark-850 hover:bg-dark-800 border border-dark-700 text-xs text-slate-300 transition"
            >
              <Download className="w-3 h-3" />
              <span>Save</span>
            </a>
          )}
        </div>
      </div>
    </div>
  );
}
