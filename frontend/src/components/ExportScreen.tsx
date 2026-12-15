import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  CheckCircle2,
  Copy,
  Download,
  Film,
  Loader2,
  MessageCircle,
  Pause,
  Play,
  Share2,
  SlidersHorizontal,
  Smartphone,
  X,
} from 'lucide-react';
import { useInvitations } from '../context/InvitationContext';
import {
  checkExportSupport,
  ClientExportResult,
  ExportAbortedError,
  exportInvitationVideo,
  ExportMemoryError,
  ExportResolution,
} from '../services/clientVideoExport';
import { PhoneFrame } from './PhoneFrame';
import { COPY } from '../site/content/copy';

export const ExportScreen: React.FC = () => {
  const { activeInvitation, updateActiveStatus, navigateTo, setIsExporting: setGlobalExporting } =
    useInvitations();

  const [isExporting, setIsExporting] = useState(false);
  const [exportProgress, setExportProgress] = useState(0);
  const [exportStage, setExportStage] = useState('');
  const [exportError, setExportError] = useState<string | null>(null);
  const [canRetry720p, setCanRetry720p] = useState(false);
  const [backgroundWarning, setBackgroundWarning] = useState(false);
  const [exportedMeta, setExportedMeta] = useState<ClientExportResult | null>(null);

  const [isPlayingResult, setIsPlayingResult] = useState(true);
  const [activeSceneIdx, setActiveSceneIdx] = useState(0);
  const [showShareModal, setShowShareModal] = useState(false);
  const [copiedLink, setCopiedLink] = useState(false);
  const [downloadNotice, setDownloadNotice] = useState<string | null>(null);

  const abortControllerRef = useRef<AbortController | null>(null);
  const wasBackgroundedRef = useRef(false);
  const exportedUrlRef = useRef<string | null>(null);

  const support = useMemo(() => checkExportSupport(), []);
  const scenes = activeInvitation?.scenes ?? [];

  useEffect(() => {
    setGlobalExporting(isExporting);
    return () => setGlobalExporting(false);
  }, [isExporting, setGlobalExporting]);

  // Revoke any generated blob URL on unmount
  useEffect(() => {
    return () => {
      if (exportedUrlRef.current) {
        URL.revokeObjectURL(exportedUrlRef.current);
      }
      abortControllerRef.current?.abort();
    };
  }, []);

  // Warn before closing/refreshing tab while exporting
  useEffect(() => {
    if (!isExporting) return;
    const handleBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = 'Video export is in progress. Leaving now will cancel it.';
      return e.returnValue;
    };
    const handleVisibility = () => {
      if (document.hidden) {
        wasBackgroundedRef.current = true;
        setBackgroundWarning(true);
      }
    };
    window.addEventListener('beforeunload', handleBeforeUnload);
    document.addEventListener('visibilitychange', handleVisibility);
    return () => {
      window.removeEventListener('beforeunload', handleBeforeUnload);
      document.removeEventListener('visibilitychange', handleVisibility);
    };
  }, [isExporting]);

  useEffect(() => {
    if (!exportedMeta || !isPlayingResult || scenes.length === 0) return;
    const currentDuration = (scenes[activeSceneIdx]?.durationSec || 4) * 1000;
    const timer = window.setTimeout(() => {
      setActiveSceneIdx((prev) => (prev + 1) % scenes.length);
    }, currentDuration);
    return () => window.clearTimeout(timer);
  }, [exportedMeta, isPlayingResult, activeSceneIdx, scenes]);

  if (!activeInvitation || scenes.length === 0) {
    return (
      <div className="max-w-3xl mx-auto px-6 py-16 text-center">
        <p className="text-stone-600">No invitation cards ready for download.</p>
        <button
          type="button"
          onClick={() => navigateTo('dashboard')}
          className="mt-4 px-5 py-2.5 rounded-xl bg-[var(--color-peacock)] text-white text-sm font-medium cursor-pointer"
        >
          Return to Dashboard
        </button>
      </div>
    );
  }

  const handleExport = async (resolution: ExportResolution = '1080p') => {
    if (exportedUrlRef.current) {
      URL.revokeObjectURL(exportedUrlRef.current);
      exportedUrlRef.current = null;
    }

    const controller = new AbortController();
    abortControllerRef.current = controller;
    wasBackgroundedRef.current = false;

    setIsExporting(true);
    setExportProgress(0);
    setExportStage('Preparing...');
    setExportError(null);
    setCanRetry720p(false);
    setBackgroundWarning(false);
    setExportedMeta(null);

    let wakeLock: { release: () => Promise<void> } | null = null;
    try {
      const navWithWakeLock = navigator as Navigator & {
        wakeLock?: { request: (type: 'screen') => Promise<{ release: () => Promise<void> }> };
      };
      if (navWithWakeLock.wakeLock) {
        wakeLock = await navWithWakeLock.wakeLock.request('screen').catch(() => null);
      }

      const result = await exportInvitationVideo(activeInvitation, {
        resolution,
        signal: controller.signal,
        onProgress: (pct, label) => {
          setExportProgress(pct);
          setExportStage(label);
        },
      });

      exportedUrlRef.current = result.url;
      setExportedMeta(result);
      updateActiveStatus('Ready', result.url);
    } catch (err) {
      if (err instanceof ExportAbortedError) {
        setExportError('Video export was cancelled. Tap below whenever you are ready to try again.');
      } else if (err instanceof ExportMemoryError) {
        setCanRetry720p(resolution === '1080p');
        setExportError(
          resolution === '1080p'
            ? 'Your phone ran low on memory for Full HD (1080p). Try Standard HD (720p) below.'
            : 'Your device ran out of memory while rendering. Close other apps/tabs and try again.'
        );
      } else {
        console.error('Video export failed:', err);
        const reason = err instanceof Error ? err.message : String(err);
        if (wasBackgroundedRef.current) {
          setExportError(
            'Export stopped because the browser went into the background or your screen locked. Keep this screen open and try again.'
          );
        } else {
          setCanRetry720p(resolution === '1080p');
          setExportError(`Video export failed: ${reason}. Please keep this screen open and try again.`);
        }
      }
    } finally {
      abortControllerRef.current = null;
      setIsExporting(false);
      if (wakeLock) {
        wakeLock.release().catch(() => {});
      }
    }
  };

  const handleCancelExport = () => {
    abortControllerRef.current?.abort();
  };

  const handleDownload = async () => {
    if (!exportedMeta) return;
    const { url, fileName, sizeMb } = exportedMeta;

    const a = document.createElement('a');
    a.href = url;
    a.download = fileName;
    document.body.appendChild(a);
    a.click();
    a.remove();

    setDownloadNotice(
      `Downloading ${fileName} (${sizeMb}). On iPhone, if the video opens in a tab, tap Share → Save Video.`
    );
    window.setTimeout(() => setDownloadNotice(null), 6000);
  };

  const handleNativeSaveOrShare = async () => {
    if (!exportedMeta) return;
    const file = new File([exportedMeta.blob], exportedMeta.fileName, {
      type: exportedMeta.mimeType,
    });
    const navWithShare = navigator as Navigator & {
      canShare?: (data: { files?: File[] }) => boolean;
    };
    if (navWithShare.canShare && navWithShare.canShare({ files: [file] })) {
      try {
        await navigator.share({
          files: [file],
          title: activeInvitation.title || 'Sky Invites Video',
        });
        return;
      } catch {
        // User cancelled share sheet or unsupported; fall back to share modal
      }
    }
    setShowShareModal(true);
  };

  const shareUrl = `${window.location.origin}/?invite=${activeInvitation.id}`;

  const handleCopyShareLink = async () => {
    try {
      await navigator.clipboard.writeText(shareUrl);
      setCopiedLink(true);
      window.setTimeout(() => setCopiedLink(false), 2500);
    } catch {
      setCopiedLink(true);
    }
  };

  const previewScene = scenes[activeSceneIdx] ?? scenes[0];

  return (
    <main className="max-w-5xl mx-auto px-4 sm:px-8 py-10 sm:py-12">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-6 border-b border-stone-200/80">
        <div>
          <p className="text-xs font-medium tracking-[0.16em] uppercase text-[var(--color-peacock-deep)] mb-1.5">
            Stage 6 · Video &amp; Delivery
          </p>
          <h1 className="font-serif text-3xl font-semibold text-stone-900">
            Download Invitation Video
          </h1>
        </div>

        <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-stone-100 border border-stone-200 text-xs font-semibold text-stone-800 tabular-nums self-start sm:self-auto">
          <Film className="w-3.5 h-3.5 text-[var(--color-peacock)]" />
          <span>{exportedMeta ? `${exportedMeta.width}×${exportedMeta.height}` : 'MP4 Video'}</span>
        </div>
      </div>

      {/* Browser / In-App WebView Compatibility Warning */}
      {(!support.supported || support.isInAppBrowser) && (
        <div
          role="alert"
          className="mt-6 rounded-2xl border border-amber-200 bg-amber-50 p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
        >
          <div className="flex items-start gap-3">
            <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
            <div className="text-sm text-amber-900">
              <p className="font-semibold">
                {support.isInAppBrowser
                  ? 'In-app browser detected'
                  : 'Browser video export not supported'}
              </p>
              <p className="text-xs text-amber-800 mt-1">
                {support.reason ||
                  'For reliable video rendering and saving to your phone, open this link in Chrome or Safari.'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleCopyShareLink}
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-amber-900 text-white text-xs font-medium shrink-0 cursor-pointer"
          >
            {copiedLink ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
            <span>{copiedLink ? 'Link Copied' : 'Copy Link'}</span>
          </button>
        </div>
      )}

      <div className="mt-10 grid grid-cols-1 md:grid-cols-12 gap-10 items-center">
        {/* Left: 9:16 Result / Preview Player */}
        <div className="md:col-span-5 flex flex-col items-center">
          <div className="w-full max-w-[300px]">
            {exportedMeta ? (
              <div className="relative aspect-[9/16] w-full overflow-hidden rounded-[26px] border border-stone-200/90 bg-black shadow-[0_14px_40px_rgba(28,25,23,0.12)]">
                <video
                  src={exportedMeta.url}
                  controls
                  playsInline
                  loop
                  className="w-full h-full object-cover"
                />
              </div>
            ) : (
              <PhoneFrame
                scene={previewScene}
                fallingEffects={activeInvitation.design.fallingEffects}
                fallingIntensity={activeInvitation.design.fallingEffectIntensity}
                isPlaying={false}
                animateMotion={false}
                animateText={false}
                playbackTrigger={activeSceneIdx}
              />
            )}
          </div>

          {!exportedMeta && scenes.length > 1 && (
            <div className="mt-4 flex items-center gap-3">
              <button
                type="button"
                onClick={() => setIsPlayingResult((p) => !p)}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl border border-stone-200 bg-white text-xs font-medium text-stone-700 hover:bg-stone-50 cursor-pointer"
              >
                {isPlayingResult ? (
                  <>
                    <Pause className="w-3.5 h-3.5" />
                    <span>Pause</span>
                  </>
                ) : (
                  <>
                    <Play className="w-3.5 h-3.5" />
                    <span>Play</span>
                  </>
                )}
              </button>
              <span className="text-xs text-stone-500 tabular-nums">
                Card {activeSceneIdx + 1} of {scenes.length}
              </span>
            </div>
          )}
        </div>

        {/* Right: Export Controls & Delivery Actions */}
        <div className="md:col-span-7 space-y-6">
          <div className="rounded-2xl border border-stone-200 bg-white p-6 sm:p-8 shadow-[0_2px_12px_rgba(28,25,23,0.03)] space-y-6">
            <div>
              <div className="flex items-center justify-between gap-2 mb-2">
                <h2 className="font-serif text-2xl font-semibold text-stone-900">
                  {activeInvitation.title}
                </h2>
                <span className="px-2.5 py-1 rounded-full text-xs font-medium bg-[var(--color-ivory-soft)] border border-[var(--color-hairline)] text-[var(--color-peacock)]">
                  MP4 Video
                </span>
              </div>
              <p className="text-sm text-stone-600 leading-relaxed">
                {scenes.length} cards · {activeInvitation.design.theme} style
              </p>
            </div>

            {/* Export Trigger / Progress */}
            {!exportedMeta && !isExporting && (
              <div className="space-y-4">
                {/* Pre-export Stay-on-Screen Warning */}
                <div className="rounded-xl bg-stone-50 border border-stone-200/90 p-3.5 flex items-start gap-3">
                  <Smartphone className="w-4 h-4 text-[var(--color-peacock)] shrink-0 mt-0.5" />
                  <p className="text-xs text-stone-700 leading-relaxed">
                    <span className="font-semibold text-stone-900">Rendered on your device:</span>{' '}
                    Please keep this screen open and do not switch apps, close the tab, or lock your
                    phone until export reaches 100%.
                  </p>
                </div>

                {exportError && (
                  <div
                    role="alert"
                    className="rounded-xl bg-red-50 border border-red-200 p-4 text-sm text-red-800 space-y-3"
                  >
                    <p>{exportError}</p>
                    {canRetry720p && (
                      <button
                        type="button"
                        onClick={() => handleExport('720p')}
                        className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-red-800 hover:bg-red-900 text-white text-xs font-medium cursor-pointer"
                      >
                        <Film className="w-3.5 h-3.5" />
                        <span>Retry in Standard HD (720p)</span>
                      </button>
                    )}
                  </div>
                )}

                <button
                  type="button"
                  disabled={!support.supported}
                  onClick={() => handleExport(support.isLowMemory ? '720p' : '1080p')}
                  className="w-full inline-flex items-center justify-center gap-2.5 px-6 py-4 rounded-xl bg-[var(--color-peacock)] hover:bg-[var(--color-peacock-deep)] disabled:opacity-50 disabled:cursor-not-allowed text-white text-sm font-medium shadow-sm transition-colors cursor-pointer"
                >
                  <Film className="w-4 h-4" />
                  <span>
                    {support.isLowMemory
                      ? 'Prepare & Download Video (720p)'
                      : 'Prepare & Download Video'}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => navigateTo('step-5-compose')}
                  className="w-full inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl border border-stone-200 bg-white hover:bg-stone-50 text-stone-700 text-xs font-medium transition-colors cursor-pointer"
                >
                  <ArrowLeft className="w-3.5 h-3.5" />
                  <span>Back to Compose</span>
                </button>
              </div>
            )}

            {isExporting && (
              <div className="space-y-4 py-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-stone-800 flex items-center gap-2">
                    <Loader2 className="w-4 h-4 text-[var(--color-peacock)] animate-spin" />
                    <span>{exportStage || 'Compositing layers...'}</span>
                  </span>
                  <span className="font-semibold text-stone-900 tabular-nums">
                    {exportProgress}%
                  </span>
                </div>
                <div className="h-2.5 w-full rounded-full bg-stone-100 overflow-hidden">
                  <div
                    style={{ width: `${exportProgress}%` }}
                    className="h-full bg-[var(--color-peacock)] transition-all duration-300"
                  />
                </div>

                {backgroundWarning && (
                  <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 text-xs text-amber-800 flex items-start gap-2">
                    <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                    <span>
                      You switched away from this tab. Keep this screen visible so your phone does not
                      pause rendering.
                    </span>
                  </div>
                )}

                <div className="flex items-center justify-between gap-3 pt-1">
                  <p className="text-[11px] text-stone-500">
                    Do not close this tab or lock your phone.
                  </p>
                  <button
                    type="button"
                    onClick={handleCancelExport}
                    className="px-3.5 py-1.5 rounded-lg border border-stone-200 text-xs font-medium text-stone-700 hover:bg-stone-50 cursor-pointer shrink-0"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}

            {/* Exported Result Actions */}
            {exportedMeta && !isExporting && (
              <div className="space-y-5">
                <div className="rounded-xl bg-emerald-50/70 border border-emerald-200 p-4 flex items-start gap-3">
                  <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0 mt-0.5" />
                  <div>
                    <div className="text-sm font-semibold text-emerald-900">
                      {exportedMeta.width}×{exportedMeta.height} Portrait Video Ready
                    </div>
                    <div className="text-xs text-emerald-800 mt-0.5 tabular-nums">
                      {exportedMeta.fileName} · {exportedMeta.sizeMb}
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <button
                    type="button"
                    onClick={handleDownload}
                    className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-[var(--color-peacock)] hover:bg-[var(--color-peacock-deep)] text-white text-sm font-medium shadow-sm transition-colors cursor-pointer"
                  >
                    <Download className="w-4 h-4" />
                    <span>Download</span>
                  </button>

                  <button
                    type="button"
                    onClick={handleNativeSaveOrShare}
                    className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl border border-stone-200 bg-white hover:bg-stone-50 text-stone-800 text-sm font-medium transition-colors cursor-pointer"
                  >
                    <Share2 className="w-4 h-4" />
                    <span>Save / Share</span>
                  </button>
                </div>

                {downloadNotice && (
                  <p className="text-xs text-stone-600 text-center bg-stone-50 border border-stone-200 rounded-lg py-2 px-3">
                    {downloadNotice}
                  </p>
                )}

                <div className="pt-4 border-t border-stone-100">
                  <button
                    type="button"
                    onClick={() => navigateTo('step-5-compose')}
                    className="w-full inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-stone-900 hover:bg-stone-800 text-white text-sm font-medium transition-colors cursor-pointer"
                  >
                    <SlidersHorizontal className="w-4 h-4" />
                    <span>Edit text again &amp; re-export</span>
                  </button>
                </div>
              </div>
            )}
          </div>
          <a
            href={COPY.contactPage.whatsappUrl}
            target="_blank"
            rel="noreferrer"
            className="flex items-center gap-3 rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4 text-emerald-950 transition-colors hover:bg-emerald-50"
          >
            <MessageCircle className="h-5 w-5 shrink-0 text-emerald-700" />
            <span className="text-sm">
              Need help with your invitation? WhatsApp us at{' '}
              <span className="font-semibold">{COPY.contactPage.whatsappDisplay}</span>
            </span>
          </a>
        </div>
      </div>

      {/* Share Sheet Modal */}
      {showShareModal && (
        <div
          className="fixed inset-0 z-50 bg-stone-900/40 backdrop-blur-xs flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Share invitation"
        >
          <div className="w-full max-w-md rounded-2xl border border-stone-200 bg-white p-6 shadow-xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-serif text-xl font-semibold text-stone-900">
                Share Invitation
              </h3>
              <button
                type="button"
                onClick={() => setShowShareModal(false)}
                aria-label="Close share dialog"
                className="p-1.5 rounded-lg text-stone-400 hover:text-stone-700 hover:bg-stone-100 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <p className="text-xs text-stone-600">
              Send this portrait invitation link directly to guests on WhatsApp, iMessage, or email.
            </p>

            <div className="flex items-center gap-2">
              <input
                type="text"
                readOnly
                value={shareUrl}
                className="flex-1 px-3 py-2 text-xs rounded-xl border border-stone-200 bg-stone-50 text-stone-700"
              />
              <button
                type="button"
                onClick={handleCopyShareLink}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[var(--color-peacock)] hover:bg-[var(--color-peacock-deep)] text-white text-xs font-medium cursor-pointer"
              >
                {copiedLink ? (
                  <>
                    <Check className="w-3.5 h-3.5" />
                    <span>Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="w-3.5 h-3.5" />
                    <span>Copy</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
};
