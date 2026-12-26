import React from 'react';
import { Captions, Languages } from 'lucide-react';
import {
  CAPTION_STYLES,
  WORLD_LANGUAGES,
  TEXT_COLOR_SWATCHES,
  HIGHLIGHT_COLOR_SWATCHES,
} from '../constants/captionOptions';

export default function CaptionSettingsSection({
  stylePreset = 'tiktok_style',
  onChangeStyle,
  captionColor = '#ffffff',
  onChangeColor,
  captionHighlightColor = '#facc15',
  onChangeHighlightColor,
  captionSize = 18,
  onChangeSize,
  captionPosition = 'bottom',
  onChangePosition,
  translateLang = '',
  onChangeTranslateLang,
}) {
  const isEnabled = stylePreset && stylePreset !== 'none';
  const hexOk = (v) => /^#[0-9a-fA-F]{6}$/.test((v || '').trim());
  const safeText = captionColor || '#ffffff';
  const safeHi = captionHighlightColor || '#facc15';
  const pickerText = hexOk(safeText) ? safeText : '#ffffff';
  const pickerHi = hexOk(safeHi) ? safeHi : '#facc15';

  return (
    <div className="space-y-3 pt-4 border-t border-dark-700">
      <div className="flex items-center justify-between gap-2">
        <label className="text-xs font-medium text-slate-300 flex items-center gap-1.5">
          <Captions className="w-3.5 h-3.5 text-brand-400" />
          <span>Captions, Colors &amp; Translation</span>
        </label>
        <span className="text-[11px] text-slate-500">
          {isEnabled ? 'Burned into rendered video' : 'Captions turned off'}
        </span>
      </div>

      {/* Style + Translation row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div className="space-y-1">
          <span className="text-[11px] text-slate-400">Caption Style</span>
          <select
            value={stylePreset || 'none'}
            onChange={(e) => onChangeStyle(e.target.value)}
            className="w-full px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-200 focus:outline-none focus:border-brand-500"
          >
            {CAPTION_STYLES.map((s) => (
              <option key={s.id} value={s.id}>{s.label}</option>
            ))}
          </select>
        </div>

        <div className="space-y-1">
          <span className="text-[11px] text-slate-400 flex items-center gap-1">
            <Languages className="w-3 h-3 text-slate-400" />
            <span>Translate Captions To</span>
          </span>
          <select
            value={translateLang || ''}
            onChange={(e) => onChangeTranslateLang(e.target.value)}
            disabled={!isEnabled}
            className="w-full px-2.5 py-1.5 rounded-md bg-dark-950 border border-dark-700 text-xs text-slate-200 focus:outline-none focus:border-brand-500 disabled:opacity-40"
          >
            <option value="">Same as Audio (No Translation)</option>
            <option value="hinglish">Hinglish (Offline Roman Hindi)</option>
            <option value="en">English (Offline Local Whisper)</option>
            {WORLD_LANGUAGES.filter((l) => l.code !== 'en').map((l) => (
              <option key={l.code} value={l.code}>{l.label}</option>
            ))}
          </select>
        </div>
      </div>

      {isEnabled && (
        <>
          {/* Color pickers */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <span className="text-[11px] text-slate-400">Caption Text Color</span>
              <div className="flex items-center gap-2">
                <input
                  type="color"
                  value={pickerText}
                  onChange={(e) => onChangeColor(e.target.value)}
                  className="w-8 h-7 rounded bg-dark-950 border border-dark-700 cursor-pointer shrink-0 p-0.5"
                  title="Pick caption text color"
                />
                <input
                  type="text"
                  value={safeText}
                  onChange={(e) => onChangeColor(e.target.value)}
                  maxLength={7}
                  className="w-20 px-2 py-1 rounded bg-dark-950 border border-dark-700 text-[11px] font-mono text-slate-200 focus:outline-none focus:border-brand-500"
                />
                <div className="flex items-center gap-1 flex-wrap">
                  {TEXT_COLOR_SWATCHES.map((hex) => (
                    <button
                      key={hex}
                      type="button"
                      onClick={() => onChangeColor(hex)}
                      style={{ backgroundColor: hex }}
                      className={`w-4 h-4 rounded-sm border transition ${
                        safeText.toLowerCase() === hex ? 'border-white scale-110' : 'border-dark-600'
                      }`}
                      title={hex}
                    />
                  ))}
                </div>
              </div>
            </div>

            <div className="space-y-1.5">
              <span className="text-[11px] text-slate-400">Active Word Highlight Color</span>
              <div className="flex items-center gap-2">
                <input
                  type="color"
                  value={pickerHi}
                  onChange={(e) => onChangeHighlightColor(e.target.value)}
                  className="w-8 h-7 rounded bg-dark-950 border border-dark-700 cursor-pointer shrink-0 p-0.5"
                  title="Pick highlight word color"
                />
                <input
                  type="text"
                  value={safeHi}
                  onChange={(e) => onChangeHighlightColor(e.target.value)}
                  maxLength={7}
                  className="w-20 px-2 py-1 rounded bg-dark-950 border border-dark-700 text-[11px] font-mono text-slate-200 focus:outline-none focus:border-brand-500"
                />
                <div className="flex items-center gap-1 flex-wrap">
                  {HIGHLIGHT_COLOR_SWATCHES.map((hex) => (
                    <button
                      key={hex}
                      type="button"
                      onClick={() => onChangeHighlightColor(hex)}
                      style={{ backgroundColor: hex }}
                      className={`w-4 h-4 rounded-sm border transition ${
                        safeHi.toLowerCase() === hex ? 'border-white scale-110' : 'border-dark-600'
                      }`}
                      title={hex}
                    />
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* Position + Size + Mini Preview */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-center">
            <div className="space-y-1">
              <span className="text-[11px] text-slate-400">Position</span>
              <div className="grid grid-cols-3 gap-1 p-0.5 rounded-md bg-dark-950 border border-dark-700">
                {['top', 'middle', 'bottom'].map((pos) => (
                  <button
                    key={pos}
                    type="button"
                    onClick={() => onChangePosition(pos)}
                    className={`py-1 rounded text-[11px] capitalize ${
                      captionPosition === pos ? 'bg-dark-800 text-slate-100 font-medium' : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {pos}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-1">
              <div className="flex items-center justify-between text-[11px]">
                <span className="text-slate-400">Font Size</span>
                <span className="font-mono text-slate-200">{captionSize}px</span>
              </div>
              <input
                type="range"
                min={12}
                max={30}
                step={1}
                value={captionSize}
                onChange={(e) => onChangeSize(Number(e.target.value))}
                className="w-full accent-brand-500"
              />
            </div>
          </div>

          {/* Live mini preview */}
          <div className="px-3 py-2 rounded-md bg-black/70 border border-dark-800 flex items-center justify-between gap-2 text-xs">
            <span className="font-black tracking-wide" style={{ color: safeText }}>
              Sample{' '}
              <span style={{ color: safeHi }}>CAPTION</span>{' '}
              preview
            </span>
            <span className="text-[10px] text-slate-500 shrink-0">
              {translateLang === 'hinglish'
                ? 'Offline Hindi → Hinglish'
                : translateLang === 'en'
                ? 'Local Whisper → EN'
                : translateLang
                ? `Gemini API → ${translateLang.toUpperCase()}`
                : 'Source language'}
            </span>
          </div>
        </>
      )}
    </div>
  );
}
