import React from 'react';
import { useNavigate } from 'react-router-dom';
import { FileQuestion } from 'lucide-react';

export const NotFoundPage: React.FC = () => {
  const navigate = useNavigate();
  return (
    <div className="flex flex-col items-center justify-center min-h-[70vh] gap-4 text-center px-6">
      <FileQuestion className="w-12 h-12 text-peacock-soft" />
      <h1 className="font-site-serif text-3xl font-semibold text-peacock">Page not found</h1>
      <p className="text-sm text-ink-muted max-w-sm">
        The URL you visited doesn't exist. Check the address or head back to the dashboard.
      </p>
      <button
        type="button"
        onClick={() => navigate('/')}
        className="btn-glass-peacock mt-2 px-5 py-2.5 text-sm font-medium transition-colors cursor-pointer"
      >
        ← Back to Home
      </button>
    </div>
  );
};
