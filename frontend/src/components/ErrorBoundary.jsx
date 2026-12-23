import React from 'react';
import { ShieldAlert, RotateCcw } from 'lucide-react';

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, message: '' };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      message: error?.message || 'An unexpected interface error occurred.',
    };
  }

  componentDidCatch(error, info) {
    console.error('[UI ErrorBoundary]', error, info);
  }

  handleReload = () => {
    window.location.reload();
  };

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-dark-950 text-slate-100 flex items-center justify-center p-6">
          <div className="w-full max-w-md rounded-lg border border-accent-red/40 bg-dark-900 p-6 space-y-4">
            <div className="flex items-center gap-2.5 text-accent-red">
              <ShieldAlert className="w-5 h-5 shrink-0" />
              <h1 className="text-base font-semibold">Studio recovered from an error</h1>
            </div>
            <p className="text-xs text-slate-400 leading-relaxed">
              The interface stopped safely to prevent corrupted state. Your projects and rendered video files on disk are untouched.
            </p>
            <div className="px-3 py-2 rounded bg-dark-950 border border-dark-700 text-[11px] font-mono text-slate-400 break-words">
              {this.state.message}
            </div>
            <button
              type="button"
              onClick={this.handleReload}
              className="w-full flex items-center justify-center gap-2 py-2 rounded-md bg-brand-600 hover:bg-brand-500 text-xs font-medium text-white transition"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Reload Studio</span>
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
