import React, { useState } from 'react';
import { ArrowRight } from 'lucide-react';

export default function WelcomeModal({ onComplete }) {
  const [name, setName] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    const cleaned = name.trim();
    if (!cleaned) {
      setError('Please enter your name to continue.');
      return;
    }
    setError('');
    setSaving(true);
    try {
      await onComplete(cleaned);
    } catch (err) {
      setError(err.message || 'Could not save your name.');
      setSaving(false);
    }
  };

  return (
    <div className="min-h-screen bg-dark-950 text-slate-100 flex items-center justify-center p-6">
      <div className="w-full max-w-md rounded-lg border border-dark-700 bg-dark-900 p-7 space-y-6">
        <div className="space-y-2">
          <h1 className="text-xl font-semibold text-slate-100 tracking-tight">
            Welcome , Happy to see you here
          </h1>
          <p className="text-xs text-slate-400">
            This setup appears only once. Enter your name to personalize your studio.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {error && (
            <div className="px-3 py-2 rounded-md bg-accent-red/10 border border-accent-red/30 text-accent-red text-xs">
              {error}
            </div>
          )}

          <div className="space-y-1.5">
            <label htmlFor="welcome-name-input" className="block text-xs font-medium text-slate-300">
              Your name magestic person
            </label>
            <input
              id="welcome-name-input"
              type="text"
              autoFocus
              maxLength={60}
              value={name}
              onChange={(e) => { setName(e.target.value); setError(''); }}
              placeholder="Your name magestic person"
              className="w-full px-3.5 py-2.5 rounded-md bg-dark-950 border border-dark-700 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-brand-500"
            />
          </div>

          <button
            type="submit"
            disabled={saving}
            className="w-full flex items-center justify-center gap-2 py-2.5 rounded-md bg-brand-600 hover:bg-brand-500 text-sm font-medium text-white transition disabled:opacity-50"
          >
            <span>{saving ? 'Saving...' : 'Continue'}</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </form>
      </div>
    </div>
  );
}
