import React from 'react';
import { X, Download } from 'lucide-react';

export default function VideoPlayerModal({ isOpen, onClose, clip, mediaUrl }) {
  if (!isOpen || !clip || !mediaUrl) return null;

  const isHorizontal = (clip.aspect_ratio || 'vertical').toLowerCase() === 'horizontal';
  const resLabel = (clip.resolution || '1080p').toUpperCase();
  const durLabel = clip.duration_category === '15s'
    ? '15s'
    : clip.duration_category === '60-120s'
    ? '60–120s'
    : clip.duration_category === '120s+'
    ? '120s+'
    : '30–55s';

  const layoutLabel = isHorizontal
    ? '16:9 Wide'
    : clip.layout === 'streamer_split'
    ? 'Streamer Split'
    : clip.layout === 'cinematic_blur'
    ? 'Blur Fill'
    : clip.layout === 'podcast'
    ? 'Dual Split'
    : '9:16 Vertical';

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80">
      <div className={`w-full ${isHorizontal ? 'max-w-5xl' : 'max-w-4xl'} rounded-lg border border-dark-700 bg-dark-900 overflow-hidden flex flex-col ${isHorizontal ? 'md:flex-col' : 'md:flex-row'} max-h-[92vh]`}>
        {/* Player */}
        <div className={`bg-black flex items-center justify-center p-4 ${isHorizontal ? 'w-full' : 'md:w-1/2'} shrink-0`}>
          <div className={`${isHorizontal ? 'aspect-video w-full max-h-[54vh]' : 'aspect-[9/16] h-[70vh] max-h-[640px]'} rounded-md overflow-hidden border border-dark-700 bg-black flex items-center justify-center`}>
            <video src={mediaUrl} controls autoPlay loop playsInline className="w-full h-full object-contain" />
          </div>
        </div>

        {/* Info */}
        <div className={`p-5 ${isHorizontal ? 'w-full' : 'md:w-1/2'} flex flex-col justify-between overflow-y-auto gap-4`}>
          <div className="space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-dark-700">
              <div className="flex items-center gap-1.5 text-[11px] font-mono text-slate-400">
                <span className="px-2 py-0.5 rounded bg-dark-850 border border-dark-700 text-slate-300">{durLabel}</span>
                <span className="px-2 py-0.5 rounded bg-dark-850 border border-dark-700 text-slate-300">{layoutLabel}</span>
                <span className="px-2 py-0.5 rounded bg-dark-850 border border-dark-700 text-slate-300">{resLabel}</span>
              </div>
              <button onClick={onClose} className="p-1 rounded-md text-slate-400 hover:text-slate-100 hover:bg-dark-800">
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-3">
              <h2 className="text-base font-semibold text-slate-100 leading-snug">{clip.youtube_title}</h2>
              <div className="p-3 rounded-md bg-dark-950 border border-dark-700 space-y-1">
                <span className="text-[11px] text-slate-500">Selection reason</span>
                <p className="text-xs text-slate-300 leading-relaxed">{clip.hook_reason}</p>
              </div>
              <div className="space-y-1">
                <label className="text-[11px] text-slate-500">Description</label>
                <p className="text-xs text-slate-300 bg-dark-950 p-3 rounded-md border border-dark-700 whitespace-pre-wrap max-h-28 overflow-y-auto font-mono">
                  {clip.youtube_description}
                </p>
              </div>
            </div>
          </div>

          <div className="flex gap-2 pt-3 border-t border-dark-700">
            <a
              href={mediaUrl}
              download={`clip_${clip.id}_${clip.aspect_ratio || 'vertical'}_${clip.resolution || '1080p'}.mp4`}
              className="flex-1 flex items-center justify-center gap-1.5 py-2 px-4 rounded-md bg-brand-600 hover:bg-brand-500 text-white text-xs font-medium"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Download MP4</span>
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}
