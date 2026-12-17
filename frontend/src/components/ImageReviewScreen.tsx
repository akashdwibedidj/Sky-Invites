import React, { useEffect, useRef, useState } from 'react';
import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Download,
  Layers,
  Loader2,
  Move,
  Plus,
  RefreshCw,
  RotateCcw,
  Undo2,
  Redo2,
  Trash2,
  Wand2,
} from 'lucide-react';
import { useInvitations } from '../context/InvitationContext';
import { GOOGLE_FONT_OPTIONS } from '../data/mockInvitations';
import { ApiError, downloadInvitationPdf, editImageWithInstruction, patchScene, regenerateImage, resetSceneText } from '../services/api';
import { useAuth } from '../site/context/AuthContext';
import { InsufficientCreditsBanner } from './InsufficientCreditsBanner';
import { TextElement, TextLayer, TextLine } from '../types/invitation';
import { ElementToolbar, LEVEL_PRESETS, TextLevel } from './ElementToolbar';
import { PhoneFrame } from './PhoneFrame';

const TEXT_COLOR_SWATCHES = ['#292524', '#382510', '#3A2826', '#687860', '#8F6534', '#FAF6EE'];

export const ImageReviewScreen: React.FC = () => {
  const {
    activeInvitation,
    selectedSceneId,
    setSelectedSceneId,
    updateScene,
    updateSceneTextLayer,
    saveStatus,
    setActiveScenes,
    navigateTo,
  } = useInvitations();

  const { refreshCredits } = useAuth();
  const [selectedLineId, setSelectedLineId] = useState<string | null>(null);
  const [selectedElementIds, setSelectedElementIds] = useState<string[]>([]);
  const [addLevel, setAddLevel] = useState<TextLevel>('detail');
  const [history, setHistory] = useState<{ past: TextElement[][]; future: TextElement[][] }>({
    past: [],
    future: [],
  });
  const lastCommittedRef = useRef<TextElement[]>([]);
  const typingTimerRef = useRef<number | null>(null);

  useEffect(() => {
    const sc =
      activeInvitation?.scenes.find((s) => s.id === selectedSceneId) ??
      activeInvitation?.scenes[0];
    lastCommittedRef.current = sc?.textLayer.elements
      ? JSON.parse(JSON.stringify(sc.textLayer.elements))
      : [];
    setHistory({ past: [], future: [] });
  }, [selectedSceneId, activeInvitation?.id]);

  const getActiveScene = () =>
    activeInvitation?.scenes.find((s) => s.id === selectedSceneId) ??
    activeInvitation?.scenes[0];

  const commitHistory = (snapshot?: TextElement[]) => {
    const sc = getActiveScene();
    const current = snapshot ?? sc?.textLayer.elements ?? [];
    const prev = lastCommittedRef.current;
    if (JSON.stringify(prev) === JSON.stringify(current)) return;
    const clonedPrev: TextElement[] = JSON.parse(JSON.stringify(prev));
    const clonedCurr: TextElement[] = JSON.parse(JSON.stringify(current));
    setHistory((h) => ({
      past: [...h.past, clonedPrev].slice(-50),
      future: [],
    }));
    lastCommittedRef.current = clonedCurr;
  };

  const handleUndo = () => {
    const sc = getActiveScene();
    if (!sc || history.past.length === 0) return;
    const prevSnapshot = history.past[history.past.length - 1];
    const currentSnapshot: TextElement[] = JSON.parse(
      JSON.stringify(sc.textLayer.elements || [])
    );
    setHistory((h) => ({
      past: h.past.slice(0, -1),
      future: [currentSnapshot, ...h.future].slice(0, 50),
    }));
    lastCommittedRef.current = JSON.parse(JSON.stringify(prevSnapshot));
    updateSceneTextLayer(sc.id, (layer) => ({
      ...layer,
      elements: prevSnapshot,
    }));
  };

  const handleRedo = () => {
    const sc = getActiveScene();
    if (!sc || history.future.length === 0) return;
    const nextSnapshot = history.future[0];
    const currentSnapshot: TextElement[] = JSON.parse(
      JSON.stringify(sc.textLayer.elements || [])
    );
    setHistory((h) => ({
      past: [...h.past, currentSnapshot].slice(-50),
      future: h.future.slice(1),
    }));
    lastCommittedRef.current = JSON.parse(JSON.stringify(nextSnapshot));
    updateSceneTextLayer(sc.id, (layer) => ({
      ...layer,
      elements: nextSnapshot,
    }));
  };

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable)
      ) {
        return;
      }

      const mod = e.ctrlKey || e.metaKey;
      if (mod && e.key.toLowerCase() === 'z' && !e.shiftKey) {
        e.preventDefault();
        handleUndo();
        return;
      }
      if ((mod && e.key.toLowerCase() === 'y') || (mod && e.key.toLowerCase() === 'z' && e.shiftKey)) {
        e.preventDefault();
        handleRedo();
        return;
      }
      if (e.key === 'Escape') {
        setSelectedLineId(null);
        return;
      }
      const sc = getActiveScene();
      if (!sc || !selectedLineId) return;

      if (e.key === 'Delete' || e.key === 'Backspace') {
        e.preventDefault();
        const next = (sc.textLayer.elements || []).filter((el) => el.id !== selectedLineId);
        updateSceneTextLayer(sc.id, (layer) => ({ ...layer, elements: next }));
        setSelectedLineId(null);
        commitHistory(next);
        return;
      }

      if (mod && e.key.toLowerCase() === 'd') {
        e.preventDefault();
        const selectedEl = (sc.textLayer.elements || []).find((el) => el.id === selectedLineId);
        if (!selectedEl) return;
        const copy: TextElement = {
          ...selectedEl,
          id: `el-${Date.now()}`,
          x: Math.min(90, selectedEl.x + 4),
          y: Math.min(90, selectedEl.y + 4),
          paragraphs: selectedEl.paragraphs.map((p) => ({
            spans: p.spans.map((s) => ({ ...s })),
          })),
        };
        const next = [...(sc.textLayer.elements || []), copy];
        updateSceneTextLayer(sc.id, (layer) => ({ ...layer, elements: next }));
        setSelectedLineId(copy.id);
        commitHistory(next);
        return;
      }

      if (['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(e.key)) {
        e.preventDefault();
        const step = e.shiftKey ? 1 : 0.2;
        const dx = e.key === 'ArrowLeft' ? -step : e.key === 'ArrowRight' ? step : 0;
        const dy = e.key === 'ArrowUp' ? -step : e.key === 'ArrowDown' ? step : 0;
        const next = (sc.textLayer.elements || []).map((el) =>
          el.id === selectedLineId
            ? {
                ...el,
                x: Math.round(Math.max(7, Math.min(93, el.x + dx)) * 10) / 10,
                y: Math.round(Math.max(7, Math.min(93, el.y + dy)) * 10) / 10,
              }
            : el
        );
        updateSceneTextLayer(sc.id, (layer) => ({ ...layer, elements: next }));
        commitHistory(next);
      }
    };

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });
  const [isRegenerating, setIsRegenerating] = useState(false);
  const [editInstruction, setEditInstruction] = useState('');
  const [isEditingImage, setIsEditingImage] = useState(false);
  const [imageError, setImageError] = useState<string | null>(null);
  const [isDownloadingPdf, setIsDownloadingPdf] = useState(false);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const [insufficientCredits, setInsufficientCredits] = useState<{
    needed?: number;
    available?: number;
  } | null>(null);

  if (!activeInvitation || activeInvitation.scenes.length === 0) {
    return (
      <div className="max-w-3xl mx-auto px-6 py-16 text-center">
        <h2 className="font-serif text-2xl font-semibold text-stone-900">
          No scenes generated yet
        </h2>
        <p className="mt-2 text-sm text-stone-600">
          Complete Design Preferences to generate your 9:16 invitation scenes.
        </p>
        <button
          type="button"
          onClick={() => navigateTo('step-2-design')}
          className="mt-5 px-5 py-2.5 rounded-xl bg-[var(--color-peacock)] text-white text-sm font-medium cursor-pointer"
        >
          Go to Design Preferences
        </button>
      </div>
    );
  }

  const scenes = activeInvitation.scenes;
  const activeScene =
    scenes.find((s) => s.id === selectedSceneId) ?? scenes[0];

  const imageGenerations = activeScene.imageGenerations ?? (activeScene.imageUrl ? 1 : 0);
  const maxImageGenerations = activeScene.maxImageGenerations ?? 2;
  const regenLimitReached = imageGenerations >= maxImageGenerations;
  const isImageBusy = isRegenerating || isEditingImage || activeScene.imageStatus === 'generating';

  const handleRegenerate = async () => {
    if (regenLimitReached || isImageBusy) return;
    setImageError(null);
    setInsufficientCredits(null);
    setIsRegenerating(true);
    try {
      const updated = await regenerateImage(activeScene, activeScene.imagePrompt);
      updateScene(activeScene.id, () => updated);
    } catch (err: any) {
      if (err instanceof ApiError && (err.status === 402 || err.code === 'INSUFFICIENT_CREDITS')) {
        setInsufficientCredits({});
      } else {
        if (err instanceof ApiError && err.code === 'LIMIT_REACHED') {
          updateScene(activeScene.id, (sc) => ({ ...sc, imageGenerations: maxImageGenerations }));
        }
        setImageError(err?.message || 'Unable to regenerate image.');
      }
    } finally {
      setIsRegenerating(false);
      void refreshCredits();
    }
  };

  const handleEditWithInstruction = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editInstruction.trim() || regenLimitReached || isImageBusy) return;
    setImageError(null);
    setIsEditingImage(true);
    try {
      const updated = await editImageWithInstruction(activeScene, editInstruction);
      updateScene(activeScene.id, () => updated);
      setEditInstruction('');
    } catch (err: any) {
      if (err instanceof ApiError && err.code === 'LIMIT_REACHED') {
        updateScene(activeScene.id, (sc) => ({ ...sc, imageGenerations: maxImageGenerations }));
      }
      setImageError(err?.message || 'Unable to apply image edit.');
    } finally {
      setIsEditingImage(false);
    }
  };

  const updateAndPatchTextLayer = (updater: (l: TextLayer) => TextLayer) => {
    updateSceneTextLayer(activeScene.id, (layer) => {
      const next = updater(layer);
      patchScene(activeScene, { text_layer: next }).catch(console.error);
      return next;
    });
  };

  const handleUpdateLine = (lineId: string, text: string) => {
    updateSceneTextLayer(activeScene.id, (layer) => ({
      ...layer,
      lines: layer.lines.map((l) => (l.id === lineId ? { ...l, text } : l)),
      elements: layer.elements?.map((el) =>
        el.id === lineId
          ? { ...el, paragraphs: [{ spans: [{ ...(el.paragraphs[0]?.spans[0] || {}), text }] }] }
          : el
      ),
    }));
  };

  const handleAddLine = () => {
    const newId = `line-${Date.now()}`;
    const newLine: TextLine = {
      id: newId,
      role: 'detail',
      text: 'New detail line',
    };
    updateAndPatchTextLayer((layer) => {
      const lastEl = layer.elements?.[layer.elements.length - 1];
      const newEl = lastEl
        ? {
            ...lastEl,
            id: newId,
            role: 'detail' as const,
            y: Math.min(93, lastEl.y + 6),
            paragraphs: [{ spans: [{ text: 'New detail line' }] }],
          }
        : undefined;
      return {
        ...layer,
        lines: [...layer.lines, newLine],
        elements: layer.elements && newEl ? [...layer.elements, newEl] : layer.elements,
      };
    });
  };

  const handleDeleteLine = (lineId: string) => {
    updateAndPatchTextLayer((layer) => ({
      ...layer,
      lines: layer.lines.filter((l) => l.id !== lineId),
      elements: layer.elements?.filter((el) => el.id !== lineId),
    }));
  };

  const handleResetText = async () => {
    if (!window.confirm('Reset this sceneâ€™s text back to the AI-generated default? Your manual text edits on this scene will be lost.')) {
      return;
    }
    try {
      const updated = await resetSceneText(activeScene);
      updateScene(activeScene.id, () => updated);
    } catch (err) {
      console.error('Reset text failed:', err);
    }
  };

  const handleConfirmAll = () => {
    const confirmedScenes = scenes.map((sc) => ({ ...sc, confirmed: true }));
    setActiveScenes(confirmedScenes);
    navigateTo('step-4-animation');
  };

  return (
    <main className="max-w-[1440px] mx-auto px-4 sm:px-8 py-8 sm:py-10">
      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-6 border-b border-stone-200/80">
        <div>
          <p className="text-xs font-medium tracking-[0.16em] uppercase text-[var(--color-peacock-deep)] mb-1.5">
            Stage 3 Â· Separate Layer Editor
          </p>
          <h1 className="font-serif text-2xl sm:text-3xl font-semibold text-stone-900">
            Image & Typography Review
          </h1>
          <p className="mt-1 text-xs sm:text-sm text-stone-600 flex items-center gap-2">
            <Layers className="w-4 h-4 text-[var(--color-peacock)] shrink-0" />
            <span>
              Text layer and image layer are saved separately â€” font, size, color, and position stay editable without altering the artwork.
            </span>
          </p>
        </div>

        <div className="flex items-center gap-3 shrink-0">
          <button
            type="button"
            onClick={() => navigateTo('step-2-design')}
            className="inline-flex items-center gap-1.5 px-4 py-2.5 text-xs sm:text-sm font-medium text-stone-700 bg-white border border-stone-200 rounded-xl hover:bg-stone-50 cursor-pointer"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Design</span>
          </button>
          <button
            type="button"
            disabled={isDownloadingPdf || !activeInvitation.id}
            onClick={async () => {
              if (!activeInvitation.id || isDownloadingPdf) return;
              setIsDownloadingPdf(true);
              setPdfError(null);
              try {
                const { blob, filename } = await downloadInvitationPdf(activeInvitation.id);
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = filename;
                document.body.appendChild(a);
                a.click();
                a.remove();
                URL.revokeObjectURL(url);
              } catch (err) {
                setPdfError(
                  err instanceof Error ? err.message : 'Could not generate PDF. Please try again.'
                );
              } finally {
                setIsDownloadingPdf(false);
              }
            }}
            className="inline-flex items-center gap-2 px-4 py-2.5 text-xs sm:text-sm font-medium text-stone-700 bg-white border border-stone-200 rounded-xl hover:bg-stone-50 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
          >
            {isDownloadingPdf ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Download className="w-4 h-4" />
            )}
            <span>{isDownloadingPdf ? 'Making PDF...' : 'Download PDF'}</span>
          </button>
          <button
            type="button"
            onClick={handleConfirmAll}
            className="inline-flex items-center gap-2 px-5 py-2.5 text-xs sm:text-sm font-medium text-white bg-[var(--color-peacock)] hover:bg-[var(--color-peacock-deep)] rounded-xl shadow-sm transition-colors cursor-pointer"
          >
            <CheckCircle2 className="w-4 h-4" />
            <span>Confirm All Designs</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      {pdfError && (
        <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {pdfError}
        </div>
      )}

      {/* Main 3-Zone Workspace: Gallery Strip + Draggable 9:16 Canvas + Side Inspector */}
      <div className="mt-8 grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
        {/* Left: 9:16 Scene Gallery */}
        <section className="lg:col-span-3 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-stone-500">
              Cards ({scenes.length})
            </h2>
            <span className="text-[11px] text-stone-400">Vertical</span>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-2 gap-3">
            {scenes.map((sc) => {
              const isSelected = sc.id === activeScene.id;
              return (
                <button
                  key={sc.id}
                  type="button"
                  onClick={() => setSelectedSceneId(sc.id)}
                  className={`group rounded-2xl border p-2 text-left transition-all cursor-pointer ${
                    isSelected
                      ? 'border-[var(--color-peacock)] bg-[var(--color-ivory-soft)] ring-2 ring-[var(--color-peacock)]/20'
                      : 'border-stone-200 bg-white hover:border-stone-300'
                  }`}
                >
                  <div className="pointer-events-none">
                    <PhoneFrame scene={sc} compact className="rounded-[14px]" />
                  </div>
                  <div className="mt-2 px-1 flex items-center justify-between gap-1">
                    <span className="text-[11px] font-medium text-stone-800 truncate">
                      {sc.order}. {sc.title}
                    </span>
                    {sc.confirmed && (
                      <CheckCircle2 className="w-3 h-3 text-emerald-600 shrink-0" />
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        {/* Center: Interactive 9:16 Canvas with Draggable Text Block */}
        <section className="lg:col-span-4 flex flex-col items-center">
          <div className="w-full max-w-[330px]">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-1.5 text-xs font-medium text-stone-700">
                <Move className="w-3.5 h-3.5 text-[var(--color-peacock)]" />
                <span>Drag text block on canvas</span>
              </div>
              <div className="flex items-center gap-3">
                {saveStatus !== 'idle' && (
                  <span className="text-[11px] font-medium text-stone-500">
                    {saveStatus === 'saving' ? 'Saving...' : saveStatus === 'saved' ? 'Saved' : 'Save failed'}
                  </span>
                )}
                <button
                  type="button"
                  onClick={handleResetText}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-stone-500 hover:text-stone-900 cursor-pointer"
                >
                  <RotateCcw className="w-3 h-3" />
                  <span>Reset text</span>
                </button>
                <button
                  type="button"
                  onClick={() =>
                    updateSceneTextLayer(activeScene.id, (layer) => ({
                      ...layer,
                      xOffset: 0,
                      yOffset: 0,
                      elements: layer.elements?.map((el) => ({ ...el, x: 50 })),
                    }))
                  }
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-stone-500 hover:text-stone-900 cursor-pointer"
                >
                  <RotateCcw className="w-3 h-3" />
                  <span>Center</span>
                </button>
              </div>
            </div>

            <div className="relative">
              <PhoneFrame
                scene={activeScene}
                editableText
                showSafeFrameHint
                selectedLineId={selectedLineId}
                selectedElementIds={selectedElementIds}
                onSelectLine={(id, shiftKey) => {
                  if (shiftKey) {
                    setSelectedElementIds((prev) => {
                      const base = prev.length > 0 ? prev : selectedLineId ? [selectedLineId] : [];
                      return base.includes(id) ? base.filter((x) => x !== id) : [...base, id];
                    });
                    setSelectedLineId(id);
                  } else if (selectedElementIds.length > 1 && selectedElementIds.includes(id)) {
                    // Keep multi-selection intact when clicking an already-selected element to drag the group
                    setSelectedLineId(id);
                  } else {
                    setSelectedLineId(id);
                    setSelectedElementIds([]);
                  }
                }}
                onSelectElements={(ids) => {
                  setSelectedElementIds(ids);
                  setSelectedLineId(ids.length > 0 ? ids[0] : null);
                }}
                onDeselect={() => {
                  setSelectedLineId(null);
                  setSelectedElementIds([]);
                }}
                onUpdateElement={(elementId, updater) =>
                  updateSceneTextLayer(activeScene.id, (layer) => ({
                    ...layer,
                    elements: (layer.elements || []).map((el) =>
                      el.id === elementId ? updater(el) : el
                    ),
                  }))
                }
                onCommitElement={() => commitHistory()}
                onAutoColorDetected={(color) =>
                  updateSceneTextLayer(activeScene.id, (l) => ({
                    ...l,
                    color: l.colorManuallySet ? l.color : color,
                    elements: l.elements?.map((el) =>
                      el.colorManuallySet
                        ? el
                        : {
                            ...el,
                            color,
                            paragraphs: el.paragraphs.map((p) => ({
                              ...p,
                              spans: p.spans.map((s) => ({ ...s, color })),
                            })),
                          }
                    ),
                  }))
                }
              />

              {(isRegenerating || isEditingImage) && (
                <div className="absolute inset-0 z-40 rounded-[26px] bg-white/80 backdrop-blur-xs flex flex-col items-center justify-center text-center p-6">
                  <Loader2 className="w-7 h-7 text-[var(--color-peacock)] animate-spin mb-2" />
                  <p className="text-sm font-medium text-stone-900">
                    {isRegenerating
                      ? 'Regenerating background plate...'
                      : 'Applying edit instruction...'}
                  </p>
                  <p className="text-xs text-stone-500 mt-1">
                    Your text layer stays preserved
                  </p>
                </div>
              )}
            </div>

            <div className="mt-3 flex items-center justify-between text-[11px] text-stone-500 tabular-nums px-1">
              <span>
                Offset: X {activeScene.textLayer.xOffset}% Â· Y {activeScene.textLayer.yOffset}%
              </span>
              <span>Layer: Text + Artwork (Separate)</span>
            </div>
          </div>
        </section>

        {/* Right: Side Inspector Panel */}
        <section className="lg:col-span-5 space-y-6">
          {/* Text Layer Controls */}
          <div className="rounded-2xl border border-stone-200 bg-white p-6 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-serif text-lg font-semibold text-stone-900">
                Text Layer â€” Card {activeScene.order}
              </h2>
              <div className="flex items-center gap-1.5">
                <select
                  value={addLevel}
                  onChange={(e) => setAddLevel(e.target.value as TextLevel)}
                  aria-label="New text box level"
                  className="px-2 py-1 rounded-lg border border-stone-200 bg-white text-xs text-stone-700 focus:outline-none focus:border-[var(--color-peacock)]"
                >
                  {(['kicker', 'heading', 'subheading', 'detail'] as TextLevel[]).map((lvl) => (
                    <option key={lvl} value={lvl}>
                      {LEVEL_PRESETS[lvl].label}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => {
                    const preset = LEVEL_PRESETS[addLevel];
                    const newEl: TextElement = {
                      id: `el-${Date.now()}`,
                      role: addLevel,
                      x: 50,
                      y: 50,
                      width: 80,
                      alignment: 'center',
                      lineSpacing: 1.3,
                      letterSpacing: preset.letterSpacing,
                      uppercase: preset.uppercase,
                      fontFamily: activeScene.textLayer.bodyFont || 'Cormorant Garamond',
                      fontSize: preset.fontSize,
                      weight: preset.weight,
                      color: activeScene.textLayer.color || '#1C1917',
                      isHighlighted: false,
                      paragraphs: [
                        {
                          spans: [
                            {
                              text: 'New text',
                              bold: preset.weight >= 600,
                              italic: false,
                              fontSize: preset.fontSize,
                              color: activeScene.textLayer.color || '#1C1917',
                            },
                          ],
                        },
                      ],
                    };
                    updateSceneTextLayer(activeScene.id, (layer) => ({
                      ...layer,
                      schemaVersion: 2,
                      elements: [...(layer.elements || []), newEl],
                    }));
                    setSelectedLineId(newEl.id);
                  }}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-stone-200 bg-white text-xs font-medium text-stone-800 hover:bg-stone-50 cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Add text box</span>
                </button>
              </div>
            </div>

            {(() => {
              const selectedEl = activeScene.textLayer.elements?.find(
                (el) => el.id === selectedLineId
              );
              if (!selectedEl) {
                return (
                  <p className="text-xs text-stone-500 rounded-xl border border-dashed border-stone-200 bg-stone-50/60 px-3.5 py-3">
                    Click a text line to edit it
                  </p>
                );
              }
              return (
                <ElementToolbar
                  element={selectedEl}
                  onUpdate={(updater) => {
                    const targetIds =
                      selectedElementIds.length > 1 && selectedElementIds.includes(selectedEl.id)
                        ? selectedElementIds
                        : [selectedEl.id];
                    const nextElements = (activeScene.textLayer.elements || []).map((el) =>
                      targetIds.includes(el.id) ? updater(el) : el
                    );
                    updateSceneTextLayer(activeScene.id, (layer) => ({
                      ...layer,
                      elements: nextElements,
                    }));
                    if (typingTimerRef.current) window.clearTimeout(typingTimerRef.current);
                    typingTimerRef.current = window.setTimeout(() => {
                      commitHistory(nextElements);
                    }, 400);
                  }}
                  onDuplicate={() => {
                    const copy: TextElement = {
                      ...selectedEl,
                      id: `el-${Date.now()}`,
                      x: Math.min(90, selectedEl.x + 4),
                      y: Math.min(90, selectedEl.y + 4),
                      paragraphs: selectedEl.paragraphs.map((p) => ({
                        spans: p.spans.map((s) => ({ ...s })),
                      })),
                    };
                    updateSceneTextLayer(activeScene.id, (layer) => ({
                      ...layer,
                      elements: [...(layer.elements || []), copy],
                    }));
                    setSelectedLineId(copy.id);
                  }}
                  onDelete={() => {
                    const targetIds =
                      selectedElementIds.length > 1 && selectedElementIds.includes(selectedEl.id)
                        ? selectedElementIds
                        : [selectedEl.id];
                    updateSceneTextLayer(activeScene.id, (layer) => ({
                      ...layer,
                      elements: (layer.elements || []).filter((el) => !targetIds.includes(el.id)),
                    }));
                    setSelectedLineId(null);
                    setSelectedElementIds([]);
                  }}
                />
              );
            })()}
          </div>

          {/* Background Image Layer Controls */}
          <div className="rounded-2xl border border-stone-200 bg-white p-6 space-y-4">
            <h2 className="font-serif text-lg font-semibold text-stone-900">
              Background Image Layer
            </h2>

            <div>
              <label className="block text-xs font-medium text-stone-700 mb-1.5">
                Artwork Description
              </label>
              <textarea
                rows={3}
                value={activeScene.imagePrompt}
                onChange={(e) =>
                  updateScene(activeScene.id, (sc) => ({
                    ...sc,
                    imagePrompt: e.target.value,
                  }))
                }
                onBlur={(e) =>
                  patchScene(activeScene, { image_prompt: e.target.value }).catch(console.error)
                }
                className="w-full px-3 py-2 text-xs rounded-xl border border-stone-200 bg-[var(--color-ivory)] text-stone-800 focus:outline-none focus:border-[var(--color-peacock)]"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                disabled={regenLimitReached || isImageBusy}
                onClick={handleRegenerate}
                className="inline-flex items-center gap-2 px-4 py-2 text-xs font-medium text-stone-800 bg-[var(--color-ivory-soft)] hover:bg-[var(--color-ivory)] border border-[var(--color-hairline)] rounded-xl transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isRegenerating ? 'animate-spin' : ''}`} />
                <span>{regenLimitReached ? 'Regeneration used' : 'Regenerate image Â· Free regeneration'}</span>
              </button>
              {insufficientCredits && (
                <div className="mt-3">
                  <InsufficientCreditsBanner
                    needed={insufficientCredits.needed}
                    available={insufficientCredits.available}
                    creditType="image"
                  />
                </div>
              )}
              {regenLimitReached && (
                <span className="text-[11px] text-stone-500">
                  1 of 1 regeneration used for this card
                </span>
              )}
            </div>

            {imageError && (
              <p className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
                {imageError}
              </p>
            )}

            <form
              onSubmit={handleEditWithInstruction}
              className="pt-3 border-t border-stone-100 space-y-2"
            >
              <label className="block text-xs font-medium text-stone-700">
                Edit image with instruction
              </label>
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  disabled={regenLimitReached || isImageBusy}
                  value={editInstruction}
                  onChange={(e) => setEditInstruction(e.target.value)}
                  placeholder={
                    regenLimitReached
                      ? 'Regeneration used for this card'
                      : 'e.g., Add warmer candlelight or softer floral framing'
                  }
                  className="flex-1 px-3 py-2 text-xs rounded-xl border border-stone-200 bg-white text-stone-900 focus:outline-none focus:border-[var(--color-peacock)] disabled:bg-stone-50 disabled:text-stone-400"
                />
                <button
                  type="submit"
                  disabled={regenLimitReached || isImageBusy || !editInstruction.trim()}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium text-white bg-stone-900 hover:bg-stone-800 rounded-xl disabled:opacity-40 disabled:cursor-not-allowed whitespace-nowrap cursor-pointer"
                >
                  <Wand2 className="w-3.5 h-3.5" />
                  <span>{regenLimitReached ? 'Regeneration used' : 'Apply'}</span>
                </button>
              </div>
            </form>
          </div>
        </section>
      </div>
    </main>
  );
};
