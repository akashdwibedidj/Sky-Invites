import React from 'react';
import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  Bold,
  Copy,
  Italic,
  Trash2,
} from 'lucide-react';
import { TextAlignment, TextElement } from '../types/invitation';
import { FONT_REGISTRY, resolveFont } from '../data/fontRegistry';

export type TextLevel = 'kicker' | 'heading' | 'subheading' | 'detail';

export const LEVEL_PRESETS: Record<
  TextLevel,
  { fontSize: number; weight: number; letterSpacing: number; uppercase: boolean; label: string }
> = {
  kicker: { fontSize: 3.0, weight: 600, letterSpacing: 0.14, uppercase: true, label: 'Kicker' },
  heading: { fontSize: 7.0, weight: 700, letterSpacing: 0.02, uppercase: false, label: 'Heading' },
  subheading: { fontSize: 4.5, weight: 600, letterSpacing: 0.04, uppercase: false, label: 'Subheading' },
  detail: { fontSize: 3.6, weight: 400, letterSpacing: 0.01, uppercase: false, label: 'Detail' },
};

interface ElementToolbarProps {
  element: TextElement;
  onUpdate: (updater: (el: TextElement) => TextElement) => void;
  onDuplicate: () => void;
  onDelete: () => void;
}

export const ElementToolbar: React.FC<ElementToolbarProps> = ({
  element: el,
  onUpdate,
  onDuplicate,
  onDelete,
}) => {
  const firstSpan = el.paragraphs[0]?.spans[0];
  const currentFont = resolveFont(el.fontFamily);
  const currentSize = firstSpan?.fontSize ?? el.fontSize;
  const currentBold = firstSpan?.bold ?? el.weight >= 600;
  const currentItalic = firstSpan?.italic ?? false;
  const currentColor = firstSpan?.color || el.color;

  const updateAllSpans = (
    patchSpan: (s: { bold?: boolean; italic?: boolean; fontSize?: number; color?: string }) => {
      bold?: boolean;
      italic?: boolean;
      fontSize?: number;
      color?: string;
    },
    patchEl?: Partial<TextElement>
  ) => {
    onUpdate((prev) => ({
      ...prev,
      ...patchEl,
      paragraphs: prev.paragraphs.map((p) => ({
        ...p,
        spans: p.spans.map((s) => ({
          ...s,
          ...patchSpan(s),
        })),
      })),
    }));
  };

  return (
    <div className="rounded-xl border border-stone-200 bg-stone-50/80 p-3.5 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-stone-500">
          Selected Text Box
        </span>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={onDuplicate}
            title="Duplicate text box"
            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-stone-200 bg-white text-xs text-stone-700 hover:bg-stone-100 cursor-pointer"
          >
            <Copy className="w-3.5 h-3.5" />
            <span>Duplicate</span>
          </button>
          <button
            type="button"
            onClick={onDelete}
            title="Delete text box"
            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-red-200 bg-white text-xs text-red-600 hover:bg-red-50 cursor-pointer"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>Delete</span>
          </button>
        </div>
      </div>

      {/* Text Content & Level */}
      <div className="space-y-2.5">
        <div>
          <label className="block text-[11px] font-medium text-stone-600 mb-1">
            Text
          </label>
          <textarea
            rows={2}
            value={el.paragraphs.map((p) => p.spans.map((s) => s.text).join('')).join('\n')}
            onChange={(e) => {
              const lines = e.target.value.split('\n');
              onUpdate((prev) => ({
                ...prev,
                paragraphs: lines.map((lineText) => ({
                  spans: [
                    {
                      text: lineText,
                      bold: currentBold,
                      italic: currentItalic,
                      fontSize: currentSize,
                      color: currentColor,
                    },
                  ],
                })),
              }));
            }}
            placeholder="Type text..."
            className="w-full px-2.5 py-1.5 rounded-lg border border-stone-200 bg-white text-xs text-stone-800 focus:outline-none focus:border-[var(--color-peacock)] resize-y"
          />
        </div>

        <div className="grid grid-cols-2 gap-2.5 items-center">
          <div>
            <label className="block text-[11px] font-medium text-stone-600 mb-1">
              Level
            </label>
            <select
              value={el.role === 'footer' ? 'detail' : el.role}
              onChange={(e) => {
                const lvl = e.target.value as TextLevel;
                const preset = LEVEL_PRESETS[lvl];
                updateAllSpans(
                  () => ({
                    fontSize: preset.fontSize,
                    bold: preset.weight >= 600,
                  }),
                  {
                    role: lvl,
                    fontSize: preset.fontSize,
                    weight: preset.weight,
                    letterSpacing: preset.letterSpacing,
                    uppercase: preset.uppercase,
                  }
                );
              }}
              className="w-full px-2.5 py-1.5 rounded-lg border border-stone-200 bg-white text-xs text-stone-800 focus:outline-none focus:border-[var(--color-peacock)]"
            >
              {(['kicker', 'heading', 'subheading', 'detail'] as TextLevel[]).map((lvl) => (
                <option key={lvl} value={lvl}>
                  {LEVEL_PRESETS[lvl].label}
                </option>
              ))}
            </select>
          </div>

          <label className="inline-flex items-center gap-2 pt-4 text-xs text-stone-700 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={Boolean(el.isHighlighted)}
              onChange={(e) =>
                onUpdate((prev) => ({ ...prev, isHighlighted: e.target.checked }))
              }
              className="rounded border-stone-300 text-[var(--color-peacock)] focus:ring-[var(--color-peacock)] cursor-pointer"
            />
            <span>Highlight</span>
          </label>
        </div>
      </div>

      {/* Font & Size */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <div>
          <label className="block text-[11px] font-medium text-stone-600 mb-1">
            Font
          </label>
          <select
            value={currentFont.id}
            onChange={(e) =>
              onUpdate((prev) => ({ ...prev, fontFamily: e.target.value }))
            }
            className="w-full px-2.5 py-1.5 rounded-lg border border-stone-200 bg-white text-xs text-stone-800 focus:outline-none focus:border-[var(--color-peacock)]"
          >
            {FONT_REGISTRY.map((f) => (
              <option key={f.id} value={f.id}>
                {f.displayName}
              </option>
            ))}
          </select>
        </div>

        <div>
          <div className="flex items-center justify-between mb-1">
            <label className="text-[11px] font-medium text-stone-600">
              Size
            </label>
            <span className="text-[11px] font-semibold text-stone-700 tabular-nums">
              {currentSize.toFixed(1)}%
            </span>
          </div>
          <input
            type="range"
            min={2.2}
            max={12}
            step={0.2}
            value={currentSize}
            onChange={(e) => {
              const val = Number(e.target.value);
              updateAllSpans(() => ({ fontSize: val }), { fontSize: val });
            }}
            className="w-full accent-[var(--color-peacock)] cursor-pointer"
          />
        </div>
      </div>

      {/* Style buttons: Bold, Italic, Uppercase, Alignment, Color */}
      <div className="flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          onClick={() => {
            const next = !currentBold;
            updateAllSpans(() => ({ bold: next }), { weight: next ? 700 : 400 });
          }}
          title="Bold"
          className={`p-1.5 rounded-lg border text-xs cursor-pointer ${
            currentBold
              ? 'border-[var(--color-peacock)] bg-[var(--color-ivory-soft)] text-[var(--color-peacock)]'
              : 'border-stone-200 bg-white text-stone-700 hover:bg-stone-100'
          }`}
        >
          <Bold className="w-3.5 h-3.5" />
        </button>

        <button
          type="button"
          onClick={() => {
            const next = !currentItalic;
            updateAllSpans(() => ({ italic: next }));
          }}
          title="Italic"
          className={`p-1.5 rounded-lg border text-xs cursor-pointer ${
            currentItalic
              ? 'border-[var(--color-peacock)] bg-[var(--color-ivory-soft)] text-[var(--color-peacock)]'
              : 'border-stone-200 bg-white text-stone-700 hover:bg-stone-100'
          }`}
        >
          <Italic className="w-3.5 h-3.5" />
        </button>

        <button
          type="button"
          onClick={() =>
            onUpdate((prev) => ({ ...prev, uppercase: !prev.uppercase }))
          }
          title="Uppercase"
          className={`px-2 py-1 rounded-lg border text-[11px] font-semibold cursor-pointer ${
            el.uppercase
              ? 'border-[var(--color-peacock)] bg-[var(--color-ivory-soft)] text-[var(--color-peacock)]'
              : 'border-stone-200 bg-white text-stone-700 hover:bg-stone-100'
          }`}
        >
          AA
        </button>

        <div className="h-4 w-px bg-stone-200 mx-0.5" />

        {(['left', 'center', 'right'] as TextAlignment[]).map((align) => {
          const Icon =
            align === 'left'
              ? AlignLeft
              : align === 'center'
                ? AlignCenter
                : AlignRight;
          return (
            <button
              key={align}
              type="button"
              onClick={() => onUpdate((prev) => ({ ...prev, alignment: align }))}
              title={`Align ${align}`}
              className={`p-1.5 rounded-lg border text-xs cursor-pointer ${
                el.alignment === align
                  ? 'border-[var(--color-peacock)] bg-[var(--color-ivory-soft)] text-[var(--color-peacock)]'
                  : 'border-stone-200 bg-white text-stone-700 hover:bg-stone-100'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
            </button>
          );
        })}

        <div className="h-4 w-px bg-stone-200 mx-0.5" />

        <div className="flex flex-wrap items-center gap-1.5">
          {[
            '#1C1917',
            '#FFFFFF',
            '#FAF6EE',
            '#B88B58',
            '#8B2635',
            '#1E3A5F',
            '#2D4A3E',
          ].map((swatch) => (
            <button
              key={swatch}
              type="button"
              onClick={() =>
                updateAllSpans(() => ({ color: swatch }), {
                  color: swatch,
                  colorManuallySet: true,
                })
              }
              title={`Color ${swatch}`}
              style={{ backgroundColor: swatch }}
              className={`w-5 h-5 rounded-full border cursor-pointer transition-transform ${
                currentColor.toUpperCase() === swatch.toUpperCase()
                  ? 'border-[var(--color-peacock)] ring-2 ring-[var(--color-peacock)]/30 scale-110'
                  : 'border-stone-300 hover:scale-105'
              }`}
            />
          ))}
          <label className="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg border border-stone-200 bg-white text-[11px] text-stone-700 cursor-pointer">
            <input
              type="color"
              value={currentColor}
              onChange={(e) => {
                const val = e.target.value;
                updateAllSpans(() => ({ color: val }), {
                  color: val,
                  colorManuallySet: true,
                });
              }}
              className="w-4 h-4 rounded border-0 bg-transparent p-0 cursor-pointer"
            />
            <span>Color</span>
          </label>
        </div>
      </div>

      {/* Line Spacing & Letter Spacing */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">
        <div>
          <div className="flex items-center justify-between mb-1">
            <label className="text-[11px] font-medium text-stone-600">
              Line Spacing
            </label>
            <span className="text-[11px] font-semibold text-stone-700 tabular-nums">
              {el.lineSpacing.toFixed(2)}
            </span>
          </div>
          <input
            type="range"
            min={0.9}
            max={2.0}
            step={0.05}
            value={el.lineSpacing}
            onChange={(e) =>
              onUpdate((prev) => ({
                ...prev,
                lineSpacing: Number(e.target.value),
              }))
            }
            className="w-full accent-[var(--color-peacock)] cursor-pointer"
          />
        </div>

        <div>
          <div className="flex items-center justify-between mb-1">
            <label className="text-[11px] font-medium text-stone-600">
              Letter Spacing
            </label>
            <span className="text-[11px] font-semibold text-stone-700 tabular-nums">
              {el.letterSpacing.toFixed(2)}em
            </span>
          </div>
          <input
            type="range"
            min={-0.04}
            max={0.3}
            step={0.01}
            value={el.letterSpacing}
            onChange={(e) =>
              onUpdate((prev) => ({
                ...prev,
                letterSpacing: Number(e.target.value),
              }))
            }
            className="w-full accent-[var(--color-peacock)] cursor-pointer"
          />
        </div>
      </div>
    </div>
  );
};
