import React, { useEffect, useRef, useState } from 'react';
import { motion } from 'motion/react';
import { TextAnimation, TextElement } from '../types/invitation';
import { getFontCssFamily } from '../data/fontRegistry';

interface EditableTextBoxProps {
  element: TextElement;
  index: number;
  animateText: boolean;
  sequentialDelayMs: number;
  animation: TextAnimation;
  playbackTrigger: number;
  editable: boolean;
  isSelected: boolean;
  isEditing: boolean;
  onSelect: (shiftKey?: boolean) => void;
  onStartEdit: () => void;
  onFinishEdit: (newText: string) => void;
  onChangePosition: (x: number, y: number, snappedCenter: boolean) => void;
  onChangeWidth: (width: number) => void;
  onCommit?: () => void;
  containerRef: React.RefObject<HTMLDivElement | null>;
}

export const EditableTextBox: React.FC<EditableTextBoxProps> = ({
  element: el,
  index,
  animateText,
  sequentialDelayMs,
  animation,
  playbackTrigger,
  editable,
  isSelected,
  isEditing,
  onSelect,
  onStartEdit,
  onFinishEdit,
  onChangePosition,
  onChangeWidth,
  onCommit,
  containerRef,
}) => {
  const elText = el.paragraphs
    .map((p) => p.spans.map((s) => s.text).join(''))
    .join('\n');

  const [draft, setDraft] = useState(elText);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!isEditing) {
      setDraft(elText);
    }
  }, [elText, isEditing]);

  useEffect(() => {
    if (isEditing && textareaRef.current) {
      const ta = textareaRef.current;
      ta.focus();
      ta.setSelectionRange(ta.value.length, ta.value.length);
      ta.style.height = 'auto';
      ta.style.height = `${ta.scrollHeight}px`;
    }
  }, [isEditing]);

  const delaySec = (index * (sequentialDelayMs || 250)) / 1000;
  const firstSpan = el.paragraphs[0]?.spans[0];
  const elColor = firstSpan?.color || el.color;
  const elFontSizePct = firstSpan?.fontSize ?? el.fontSize;
  const elBold = firstSpan?.bold ?? el.weight >= 600;
  const elItalic = firstSpan?.italic ?? false;
  const fontFamilyCss = getFontCssFamily(el.fontFamily);

  const dragRef = useRef<{
    mode: 'move' | 'resize-left' | 'resize-right';
    pointerX: number;
    pointerY: number;
    startX: number;
    startY: number;
    startWidth: number;
  } | null>(null);

  const handlePointerDownMove = (e: React.PointerEvent) => {
    if (!editable || isEditing) return;
    e.stopPropagation();
    onSelect(e.shiftKey);
    if (e.detail >= 2) {
      onStartEdit();
      return;
    }
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    dragRef.current = {
      mode: 'move',
      pointerX: e.clientX,
      pointerY: e.clientY,
      startX: el.x,
      startY: el.y,
      startWidth: el.width,
    };
  };

  const handlePointerDownResize = (side: 'resize-left' | 'resize-right') => (e: React.PointerEvent) => {
    if (!editable || isEditing) return;
    e.stopPropagation();
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    dragRef.current = {
      mode: side,
      pointerX: e.clientX,
      pointerY: e.clientY,
      startX: el.x,
      startY: el.y,
      startWidth: el.width,
    };
  };

  const handlePointerMove = (e: React.PointerEvent) => {
    if (!dragRef.current || !containerRef.current) return;
    const rect = containerRef.current.getBoundingClientRect();
    const dxPct = ((e.clientX - dragRef.current.pointerX) / rect.width) * 100;
    const dyPct = ((e.clientY - dragRef.current.pointerY) / rect.height) * 100;

    if (dragRef.current.mode === 'move') {
      let nextX = Math.round((dragRef.current.startX + dxPct) * 10) / 10;
      const nextY = Math.round((dragRef.current.startY + dyPct) * 10) / 10;
      const snappedCenter = Math.abs(nextX - 50) <= 1.8;
      if (snappedCenter) nextX = 50;
      onChangePosition(nextX, nextY, snappedCenter);
    } else {
      const delta = dragRef.current.mode === 'resize-right' ? dxPct * 2 : -dxPct * 2;
      const nextWidth = Math.max(20, Math.min(96, Math.round(dragRef.current.startWidth + delta)));
      onChangeWidth(nextWidth);
    }
  };

  const handlePointerUp = () => {
    if (dragRef.current) {
      dragRef.current = null;
      onChangePosition(el.x, el.y, false);
      onCommit?.();
    }
  };

  const textStyle: React.CSSProperties = {
    textAlign: el.alignment,
    fontFamily: fontFamilyCss,
    fontSize: `${elFontSizePct}cqw`,
    fontWeight: elBold ? 700 : el.isHighlighted ? 600 : 400,
    fontStyle: elItalic ? 'italic' : 'normal',
    color: elColor,
    lineHeight: el.lineSpacing,
    letterSpacing: `${el.letterSpacing}em`,
    textTransform: el.uppercase ? 'uppercase' : 'none',
    whiteSpace: 'pre-wrap',
    wordBreak: 'break-word',
  };

  return (
    <div
      style={{
        position: 'absolute',
        left: `${el.x}%`,
        top: `${el.y}%`,
        width: `${el.width}%`,
        transform: 'translate(-50%, -50%)',
      }}
      className={editable ? 'pointer-events-auto' : 'pointer-events-none'}
    >
      <motion.div
        key={`${el.id}-${playbackTrigger}`}
        onPointerDown={handlePointerDownMove}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
        onClick={(e) => {
          if (editable) {
            e.stopPropagation();
          }
        }}
        initial={
          animateText
            ? { opacity: 0, y: animation === 'Slide-up' ? 14 : 0 }
            : { opacity: 1, y: 0 }
        }
        animate={{ opacity: 1, y: 0 }}
        transition={{
          duration: 0.52,
          delay: animateText ? delaySec : 0,
          ease: [0.16, 1, 0.3, 1],
        }}
        style={textStyle}
        className={`relative transition-shadow ${
          editable ? 'cursor-move select-none' : ''
        } ${
          isSelected
            ? 'ring-1.5 ring-[var(--color-gold)] rounded px-1.5 py-0.5 bg-black/15'
            : editable
              ? 'hover:ring-1 hover:ring-white/40 rounded px-1.5 py-0.5'
              : ''
        }`}
      >
        {isEditing ? (
          <textarea
            ref={textareaRef}
            value={draft}
            onChange={(e) => {
              setDraft(e.target.value);
              e.target.style.height = 'auto';
              e.target.style.height = `${e.target.scrollHeight}px`;
            }}
            onKeyDown={(e) => {
              e.stopPropagation();
              if (e.key === 'Escape') {
                e.preventDefault();
                onFinishEdit(draft);
              }
            }}
            onBlur={() => onFinishEdit(draft)}
            onPointerDown={(e) => e.stopPropagation()}
            rows={1}
            style={{
              ...textStyle,
              width: '100%',
              background: 'transparent',
              border: 'none',
              outline: 'none',
              resize: 'none',
              overflow: 'hidden',
              padding: 0,
              margin: 0,
            }}
          />
        ) : (
          elText || (editable ? 'Double-click to edit' : '')
        )}

        {editable && isSelected && !isEditing && (
          <>
            <div
              onPointerDown={handlePointerDownResize('resize-left')}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              title="Drag to resize width"
              className="absolute -left-1.5 top-1/2 -translate-y-1/2 w-2.5 h-5 rounded-full bg-[var(--color-gold)] border border-white shadow cursor-ew-resize"
            />
            <div
              onPointerDown={handlePointerDownResize('resize-right')}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              title="Drag to resize width"
              className="absolute -right-1.5 top-1/2 -translate-y-1/2 w-2.5 h-5 rounded-full bg-[var(--color-gold)] border border-white shadow cursor-ew-resize"
            />
          </>
        )}
      </motion.div>
    </div>
  );
};
