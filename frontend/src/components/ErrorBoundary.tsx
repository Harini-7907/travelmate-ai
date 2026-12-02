import { Component, ErrorInfo, ReactNode } from 'react';
import { AlertTriangle, RefreshCw, Home } from 'lucide-react';

interface ErrorBoundaryProps {
  children: ReactNode;
  fallback?: ReactNode;
  sectionName?: string;
  onReset?: () => void;
}

interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  public state: ErrorBoundaryState = {
    hasError: false,
    error: null,
  };

  public static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, error };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('ErrorBoundary caught an unhandled component error:', error, errorInfo);
  }

  private handleReset = () => {
    this.setState({ hasError: false, error: null });
    if (this.props.onReset) {
      this.props.onReset();
    }
  };

  public render() {
    if (this.state.hasError) {
      if (this.props.fallback) {
        return this.props.fallback;
      }

      const sectionTitle = this.props.sectionName || 'Application Component';

      return (
        <div
          role="alert"
          aria-live="assertive"
          className="min-h-[280px] p-6 rounded-2xl bg-amber-50/80 border border-amber-200/90 text-amber-950 flex flex-col items-center justify-center text-center shadow-sm my-4"
        >
          <div className="w-12 h-12 rounded-full bg-amber-100 flex items-center justify-center mb-4 text-amber-600 shadow-sm">
            <AlertTriangle className="w-6 h-6 stroke-[2.2]" />
          </div>

          <h3 className="text-lg font-bold text-slate-900 mb-1">
            {sectionTitle} Encountered an Issue
          </h3>

          <p className="text-sm text-slate-600 max-w-md mb-4 leading-relaxed">
            A temporary rendering error occurred. You can retry loading this section or return to the dashboard.
          </p>

          {this.state.error && (
            <div className="w-full max-w-md bg-white/80 border border-amber-200 rounded-lg p-2.5 mb-4 text-left font-mono text-xs text-rose-700 overflow-x-auto">
              {this.state.error.message || 'Unknown runtime error'}
            </div>
          )}

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={this.handleReset}
              className="inline-flex items-center gap-1.5 px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold rounded-lg shadow transition-colors"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Try Again
            </button>

            <a
              href="/"
              className="inline-flex items-center gap-1.5 px-4 py-2 bg-white hover:bg-slate-50 border border-slate-300 text-slate-700 text-xs font-semibold rounded-lg shadow-sm transition-colors"
            >
              <Home className="w-3.5 h-3.5" />
              Back to Dashboard
            </a>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
