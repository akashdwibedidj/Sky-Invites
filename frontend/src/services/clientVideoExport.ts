import { ArrayBufferTarget, Muxer } from 'mp4-muxer';
import { getFontCssFamily } from '../data/fontRegistry';
import {
  CameraMovement,
  FallingEffect,
  Invitation,
  PageTransition,
  Scene,
  TextAnimation,
  TextElement,
  TextLine,
} from '../types/invitation';

export type ExportResolution = '1080p' | '720p';

export interface ExportSupportInfo {
  supported: boolean;
  engine: 'webcodecs' | 'mediarecorder' | 'none';
  isInAppBrowser: boolean;
  isLowMemory: boolean;
  reason?: string;
}

export interface ClientExportResult {
  blob: Blob;
  url: string;
  fileName: string;
  sizeMb: string;
  mimeType: string;
  width: number;
  height: number;
}

export interface ClientExportOptions {
  resolution?: ExportResolution;
  signal?: AbortSignal;
  onProgress?: (progress: number, stage: string) => void;
}

export class ExportAbortedError extends Error {
  constructor(message = 'Export was cancelled.') {
    super(message);
    this.name = 'ExportAbortedError';
  }
}

export class ExportMemoryError extends Error {
  constructor(message = 'Device ran low on memory while rendering.') {
    super(message);
    this.name = 'ExportMemoryError';
  }
}

export function checkExportSupport(): ExportSupportInfo {
  const ua = typeof navigator !== 'undefined' ? navigator.userAgent || '' : '';
  const isInAppBrowser = /FBAN|FBAV|Instagram|Line\/|MicroMessenger|Snapchat|LinkedInApp/i.test(ua);
  const deviceMem = typeof navigator !== 'undefined' ? (navigator as { deviceMemory?: number }).deviceMemory : undefined;
  const isLowMemory = typeof deviceMem === 'number' && deviceMem <= 2;

  const hasWebCodecs =
    typeof VideoEncoder !== 'undefined' && typeof VideoFrame !== 'undefined';

  if (hasWebCodecs) {
    return {
      supported: true,
      engine: 'webcodecs',
      isInAppBrowser,
      isLowMemory,
    };
  }

  const hasMediaRecorder = typeof MediaRecorder !== 'undefined';
  if (hasMediaRecorder) {
    const canMp4 = MediaRecorder.isTypeSupported('video/mp4');
    const canWebm =
      MediaRecorder.isTypeSupported('video/webm;codecs=vp8') ||
      MediaRecorder.isTypeSupported('video/webm');
    if (canMp4 || canWebm) {
      return {
        supported: true,
        engine: 'mediarecorder',
        isInAppBrowser,
        isLowMemory,
      };
    }
  }

  return {
    supported: false,
    engine: 'none',
    isInAppBrowser,
    isLowMemory,
    reason: isInAppBrowser
      ? 'This in-app browser cannot render MP4 videos. Please open this link in Chrome or Safari.'
      : 'Your browser does not support client-side video encoding. Please use Chrome, Edge, or Safari 16.4+.',
  };
}

function throwIfAborted(signal?: AbortSignal): void {
  if (signal?.aborted) {
    throw new ExportAbortedError();
  }
}

async function preloadFonts(scenes: Scene[]): Promise<void> {
  if (typeof document === 'undefined' || !document.fonts) return;
  const families = new Set<string>();
  for (const sc of scenes) {
    const tl = sc.textLayer;
    if (tl.headingFont) families.add(tl.headingFont);
    if (tl.bodyFont) families.add(tl.bodyFont);
    for (const el of tl.elements ?? []) {
      if (el.fontFamily) families.add(el.fontFamily);
    }
  }
  await Promise.allSettled(
    Array.from(families).map((f) => document.fonts.load(`400 36px ${getFontCssFamily(f)}`))
  );
  await document.fonts.ready;
}

interface LoadedSceneMedia {
  scene: Scene;
  video?: HTMLVideoElement;
  bitmap?: ImageBitmap;
  objectUrl?: string;
}

async function fetchBlob(url: string, signal?: AbortSignal): Promise<Blob> {
  const res = await fetch(url, { mode: 'cors', credentials: 'omit', signal });
  if (!res.ok) {
    throw new Error(`Failed to load media (${res.status})`);
  }
  return res.blob();
}

function loadVideoElement(objectUrl: string, signal?: AbortSignal): Promise<HTMLVideoElement> {
  return new Promise((resolve, reject) => {
    const video = document.createElement('video');
    video.muted = true;
    video.playsInline = true;
    video.preload = 'auto';
    video.crossOrigin = 'anonymous';
    video.src = objectUrl;

    const cleanup = () => {
      video.removeEventListener('loadeddata', onLoaded);
      video.removeEventListener('error', onError);
      signal?.removeEventListener('abort', onAbort);
    };
    const onLoaded = () => {
      cleanup();
      resolve(video);
    };
    const onError = () => {
      cleanup();
      reject(new Error('Failed to decode scene video clip'));
    };
    const onAbort = () => {
      cleanup();
      reject(new ExportAbortedError());
    };

    video.addEventListener('loadeddata', onLoaded);
    video.addEventListener('error', onError);
    signal?.addEventListener('abort', onAbort, { once: true });
    video.load();
  });
}

function seekVideo(video: HTMLVideoElement, timeSec: number, signal?: AbortSignal): Promise<void> {
  const clamped = Math.max(0, Math.min(timeSec, Math.max(0.01, (video.duration || 1) - 0.02)));
  if (Math.abs(video.currentTime - clamped) < 0.01) {
    return Promise.resolve();
  }
  return new Promise((resolve) => {
    let settled = false;
    const finish = () => {
      if (settled) return;
      settled = true;
      window.clearTimeout(timer);
      video.removeEventListener('seeked', finish);
      signal?.removeEventListener('abort', finish);
      resolve();
    };
    const timer = window.setTimeout(finish, 2500);
    video.addEventListener('seeked', finish, { once: true });
    signal?.addEventListener('abort', finish, { once: true });
    video.currentTime = clamped;
  });
}

function drawCover(
  ctx: CanvasRenderingContext2D,
  source: CanvasImageSource,
  srcW: number,
  srcH: number,
  dstW: number,
  dstH: number,
  camera: CameraMovement,
  progress: number
): void {
  if (!srcW || !srcH) return;
  const baseScale = Math.max(dstW / srcW, dstH / srcH);

  let zoom = 1;
  let offsetX = 0;
  let offsetY = 0;
  const ease = 0.5 - 0.5 * Math.cos(Math.PI * Math.min(1, Math.max(0, progress)));

  if (camera === 'Slow zoom in') {
    zoom = 1 + 0.09 * ease;
    offsetY = -0.005 * dstH * ease;
  } else if (camera === 'Pan left/right') {
    zoom = 1.07;
    offsetX = (-0.025 + 0.05 * ease) * dstW;
  } else if (camera === 'Parallax') {
    zoom = 1.06 + 0.03 * ease;
    offsetX = (-0.015 + 0.03 * ease) * dstW;
    offsetY = (0.015 - 0.03 * ease) * dstH;
  }

  const drawW = srcW * baseScale * zoom;
  const drawH = srcH * baseScale * zoom;
  const dx = (dstW - drawW) / 2 + offsetX;
  const dy = (dstH - drawH) / 2 + offsetY;
  ctx.drawImage(source, dx, dy, drawW, drawH);
}

function drawFallingParticles(
  ctx: CanvasRenderingContext2D,
  effects: FallingEffect[],
  intensity: number,
  globalTimeSec: number,
  w: number,
  h: number
): void {
  const active = effects.filter((e): e is Exclude<FallingEffect, 'None'> => e !== 'None');
  if (active.length === 0 || intensity <= 0) return;

  const count = Math.max(6, Math.round((intensity / 100) * 26));
  const scale = w / 327;

  for (let i = 0; i < count; i++) {
    const effect = active[i % active.length];
    const seed = (i * 37 + 13) % 100;
    const seed2 = (i * 53 + 7) % 100;
    const leftPct = 4 + (seed % 92);
    const delay = (seed2 % 40) / 10;
    const duration = 4.5 + (seed % 30) / 10;
    const size = (9 + (seed % 8)) * scale;
    const sway = ((seed2 % 24) - 12) * 1.4 * scale;
    const rotateDeg = (seed % 360) - 180;

    ctx.save();
    if (effect === 'Sparkles') {
      const cycle = ((globalTimeSec + delay * 0.5) % (duration * 0.75)) / (duration * 0.75);
      const alpha = Math.sin(cycle * Math.PI);
      const r = size * 0.35 * (0.5 + 0.6 * alpha);
      const px = (leftPct / 100) * w;
      const py = (((i * 11) % 85) / 100) * h - cycle * 0.12 * h;
      ctx.globalAlpha = Math.max(0, Math.min(0.9, alpha));
      ctx.fillStyle = '#F6DFB0';
      ctx.shadowColor = 'rgba(246, 223, 176, 0.9)';
      ctx.shadowBlur = 8 * scale;
      ctx.beginPath();
      ctx.arc(px, py, r, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
      continue;
    }

    const t = Math.max(0, globalTimeSec - delay);
    const p = (t % duration) / duration;
    const alpha = p < 0.1 ? p / 0.1 : p > 0.9 ? (1 - p) / 0.1 : 0.9;
    const px = (leftPct / 100) * w + Math.sin(p * Math.PI * 2) * sway;
    const py = -0.05 * h + p * 1.13 * h;
    const angle = ((rotateDeg * 1.6 * p) * Math.PI) / 180;

    ctx.globalAlpha = Math.max(0, Math.min(0.9, alpha));
    ctx.translate(px, py);
    ctx.rotate(angle);

    if (effect === 'Flower petals') {
      ctx.fillStyle = i % 2 === 0 ? '#F2ABA5' : '#F8CCC6';
      ctx.beginPath();
      ctx.ellipse(0, 0, size * 0.5, size * 0.65, 0, 0, Math.PI * 2);
      ctx.fill();
    } else if (effect === 'Leaves') {
      ctx.fillStyle = i % 2 === 0 ? '#889974' : '#C29164';
      ctx.beginPath();
      ctx.ellipse(0, 0, size * 0.42, size * 0.72, 0, 0, Math.PI * 2);
      ctx.fill();
    } else if (effect === 'Confetti') {
      ctx.fillStyle = i % 3 === 0 ? '#D4AF37' : i % 3 === 1 ? '#E6B8A2' : '#F3E5AB';
      ctx.fillRect(-size * 0.3, -size * 0.52, size * 0.6, size * 1.05);
    } else {
      ctx.fillStyle = 'rgba(255, 255, 255, 0.9)';
      ctx.beginPath();
      ctx.arc(0, 0, size * 0.32, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }
}

function wrapCanvasText(
  ctx: CanvasRenderingContext2D,
  text: string,
  maxWidth: number,
  letterSpacingPx: number
): string[] {
  const measure = (s: string) => {
    if (letterSpacingPx <= 0 || s.length <= 1) return ctx.measureText(s).width;
    let total = 0;
    for (const ch of s) total += ctx.measureText(ch).width + letterSpacingPx;
    return total - letterSpacingPx;
  };

  const lines: string[] = [];
  for (const para of text.split('\n')) {
    if (!para.trim()) {
      lines.push('');
      continue;
    }
    let current = '';
    for (const word of para.split(' ')) {
      const trial = current ? `${current} ${word}` : word;
      if (measure(trial) <= maxWidth) {
        current = trial;
      } else {
        if (current) lines.push(current);
        current = word;
      }
    }
    if (current) lines.push(current);
  }
  return lines;
}

function drawSpacedLine(
  ctx: CanvasRenderingContext2D,
  line: string,
  x: number,
  y: number,
  align: 'left' | 'center' | 'right',
  letterSpacingPx: number
): void {
  if (letterSpacingPx <= 0 || line.length <= 1) {
    ctx.textAlign = align;
    ctx.fillText(line, x, y);
    return;
  }
  let totalW = 0;
  for (const ch of line) totalW += ctx.measureText(ch).width + letterSpacingPx;
  totalW -= letterSpacingPx;

  let curX = align === 'center' ? x - totalW / 2 : align === 'right' ? x - totalW : x;
  ctx.textAlign = 'left';
  for (const ch of line) {
    ctx.fillText(ch, curX, y);
    curX += ctx.measureText(ch).width + letterSpacingPx;
  }
}

function drawSceneText(
  ctx: CanvasRenderingContext2D,
  scene: Scene,
  sceneTimeSec: number,
  w: number,
  h: number
): void {
  const tl = scene.textLayer;
  const anim: TextAnimation = tl.animation || 'Fade-in';
  const seqDelaySec = (tl.sequentialDelayMs || 250) / 1000;

  if (tl.schemaVersion === 2 && tl.elements && tl.elements.length > 0) {
    tl.elements.forEach((el: TextElement, idx: number) => {
      const rawText = el.paragraphs.map((p) => p.spans.map((s) => s.text).join('')).join('\n');
      const fullText = el.uppercase ? rawText.toUpperCase() : rawText;
      if (!fullText.trim()) return;

      const startSec = idx * seqDelaySec;
      const elapsed = sceneTimeSec - startSec;
      if (elapsed < 0) return;

      const animDur = 0.52;
      const tNorm = Math.min(1, elapsed / animDur);
      const easeOut = 1 - Math.pow(1 - tNorm, 3);

      let alpha = anim === 'Typewriter' ? 1 : easeOut;
      let yOffsetPx = anim === 'Slide-up' ? (1 - easeOut) * (h * 0.015) : 0;

      // Fade out in last 0.4s of scene
      const fadeOutStart = Math.max(0, scene.durationSec - 0.4);
      if (sceneTimeSec > fadeOutStart) {
        alpha *= Math.max(0, (scene.durationSec - sceneTimeSec) / 0.4);
      }

      const firstSpan = el.paragraphs[0]?.spans[0];
      const fontSizePct = firstSpan?.fontSize ?? el.fontSize ?? 3.5;
      const px = Math.max(12, Math.round((fontSizePct / 100) * w));
      const bold = firstSpan?.bold ?? el.weight >= 600;
      const italic = firstSpan?.italic ?? false;
      const color = firstSpan?.color || el.color || '#FFFFFF';
      const fontStyle = `${italic ? 'italic ' : ''}${bold ? '700 ' : '400 '}${px}px ${getFontCssFamily(el.fontFamily)}`;

      ctx.save();
      ctx.globalAlpha = Math.max(0, Math.min(1, alpha));
      ctx.font = fontStyle;
      ctx.fillStyle = color;
      ctx.textBaseline = 'middle';

      const displayText =
        anim === 'Typewriter'
          ? fullText.slice(0, Math.max(1, Math.floor(elapsed / 0.028)))
          : fullText;

      const maxW = ((el.width || 86) / 100) * w;
      const trackingPx = px * (el.letterSpacing || 0);
      const lines = wrapCanvasText(ctx, displayText, maxW, trackingPx);
      const lineH = px * (el.lineSpacing || 1.3);
      const totalH = lines.length * lineH;
      const centerX = (el.x / 100) * w;
      const anchorX =
        el.alignment === 'left'
          ? centerX - maxW / 2
          : el.alignment === 'right'
            ? centerX + maxW / 2
            : centerX;
      const startY = (el.y / 100) * h - totalH / 2 + lineH / 2 + yOffsetPx;

      lines.forEach((line, lIdx) => {
        drawSpacedLine(ctx, line, anchorX, startY + lIdx * lineH, el.alignment || 'center', trackingPx);
      });
      ctx.restore();
    });
    return;
  }

  // v1 fallback
  const v1Lines: TextLine[] = tl.lines || [];
  if (v1Lines.length === 0) return;
  const basePx = (tl.fontSize || 18) * (w / 327);
  const blockY =
    tl.placement === 'top' ? h * 0.18 : tl.placement === 'bottom' ? h * 0.78 : h * 0.5;
  const anchorX =
    tl.alignment === 'left' ? w * 0.07 : tl.alignment === 'right' ? w * 0.93 : w * 0.5;

  v1Lines.forEach((line, idx) => {
    const startSec = idx * seqDelaySec;
    const elapsed = sceneTimeSec - startSec;
    if (elapsed < 0) return;
    const ease = 1 - Math.pow(1 - Math.min(1, elapsed / 0.52), 3);
    const px = line.fontSize ? line.fontSize * (w / 327) : basePx * (line.role === 'heading' ? 1.18 : 0.65);

    ctx.save();
    ctx.globalAlpha = ease;
    ctx.font = `${line.role === 'heading' ? '600' : '400'} ${Math.round(px)}px ${getFontCssFamily(
      line.role === 'heading' ? tl.headingFont : tl.bodyFont
    )}`;
    ctx.fillStyle = line.color || tl.color || '#FFFFFF';
    ctx.textBaseline = 'middle';
    const y = blockY + (idx - (v1Lines.length - 1) / 2) * (px * 1.35);
    drawSpacedLine(ctx, line.text, anchorX, y, tl.alignment || 'center', 0);
    ctx.restore();
  });
}

function renderSceneToCanvas(
  ctx: CanvasRenderingContext2D,
  media: LoadedSceneMedia,
  invitation: Invitation,
  sceneTimeSec: number,
  globalTimeSec: number,
  w: number,
  h: number
): void {
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = '#FAF7F2';
  ctx.fillRect(0, 0, w, h);

  const dur = Math.max(1, media.scene.durationSec || 5);
  const progress = Math.min(1, Math.max(0, sceneTimeSec / dur));
  const cam = media.scene.animationPlan?.cameraMovement || 'Static';

  if (media.video && media.video.videoWidth > 0) {
    drawCover(ctx, media.video, media.video.videoWidth, media.video.videoHeight, w, h, cam, progress);
  } else if (media.bitmap) {
    drawCover(ctx, media.bitmap, media.bitmap.width, media.bitmap.height, w, h, cam, progress);
  }

  if (media.scene.textLayer?.color?.toUpperCase() === '#FAF6EE') {
    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, 'rgba(0,0,0,0.25)');
    grad.addColorStop(0.5, 'rgba(0,0,0,0.15)');
    grad.addColorStop(1, 'rgba(0,0,0,0.30)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);
  }

  drawFallingParticles(
    ctx,
    invitation.design?.fallingEffects || [],
    invitation.design?.fallingEffectIntensity ?? 50,
    globalTimeSec,
    w,
    h
  );

  drawSceneText(ctx, media.scene, sceneTimeSec, w, h);
}

function drawTransition(
  outCtx: CanvasRenderingContext2D,
  fromCanvas: HTMLCanvasElement,
  toCanvas: HTMLCanvasElement,
  transition: PageTransition,
  p: number,
  w: number,
  h: number
): void {
  outCtx.clearRect(0, 0, w, h);
  const ease = 0.5 - 0.5 * Math.cos(Math.PI * Math.min(1, Math.max(0, p)));

  if (transition === 'Slide') {
    const offset = ease * w;
    outCtx.drawImage(fromCanvas, -offset, 0);
    outCtx.drawImage(toCanvas, w - offset, 0);
    return;
  }

  if (transition === 'Curtain') {
    outCtx.drawImage(fromCanvas, 0, 0);
    const revealW = ease * w;
    outCtx.drawImage(toCanvas, 0, 0, revealW, h, 0, 0, revealW, h);
    return;
  }

  if (transition === 'Zoom') {
    outCtx.save();
    outCtx.globalAlpha = 1 - ease;
    const s1 = 1 + 0.08 * ease;
    outCtx.translate(w / 2, h / 2);
    outCtx.scale(s1, s1);
    outCtx.drawImage(fromCanvas, -w / 2, -h / 2);
    outCtx.restore();

    outCtx.save();
    outCtx.globalAlpha = ease;
    const s2 = 0.94 + 0.06 * ease;
    outCtx.translate(w / 2, h / 2);
    outCtx.scale(s2, s2);
    outCtx.drawImage(toCanvas, -w / 2, -h / 2);
    outCtx.restore();
    return;
  }

  // Fade / Dissolve / Page Flip fallback
  outCtx.drawImage(fromCanvas, 0, 0);
  outCtx.save();
  outCtx.globalAlpha = ease;
  outCtx.drawImage(toCanvas, 0, 0);
  outCtx.restore();
}

async function pickSupportedH264Codec(width: number, height: number): Promise<string | null> {
  if (typeof VideoEncoder === 'undefined') return null;
  const candidates = ['avc1.42E01F', 'avc1.4D402A', 'avc1.640028', 'avc1.42001E'];
  for (const codec of candidates) {
    try {
      const support = await VideoEncoder.isConfigSupported({
        codec,
        width,
        height,
        bitrate: width >= 1080 ? 5_000_000 : 2_800_000,
        framerate: 30,
      });
      if (support.supported) return codec;
    } catch {
      // try next
    }
  }
  return null;
}

export async function exportInvitationVideo(
  invitation: Invitation,
  options: ClientExportOptions = {}
): Promise<ClientExportResult> {
  const { resolution = '1080p', signal, onProgress } = options;
  const width = resolution === '1080p' ? 1080 : 720;
  const height = resolution === '1080p' ? 1920 : 1280;
  const fps = 30;
  const scenes = invitation.scenes ?? [];
  if (scenes.length === 0) {
    throw new Error('No scenes available to export.');
  }

  const cleanupUrls: string[] = [];
  const cleanupBitmaps: ImageBitmap[] = [];
  const cleanupVideos: HTMLVideoElement[] = [];

  try {
    throwIfAborted(signal);
    onProgress?.(4, 'Loading typography...');
    await preloadFonts(scenes);

    throwIfAborted(signal);
    const loadedMedia: LoadedSceneMedia[] = [];
    for (let i = 0; i < scenes.length; i++) {
      throwIfAborted(signal);
      const sc = scenes[i];
      onProgress?.(
        Math.round(6 + (i / scenes.length) * 18),
        `Downloading card ${i + 1} of ${scenes.length}...`
      );
      const item: LoadedSceneMedia = { scene: sc };
      if (sc.videoUrl) {
        try {
          const blob = await fetchBlob(sc.videoUrl, signal);
          const objUrl = URL.createObjectURL(blob);
          cleanupUrls.push(objUrl);
          item.objectUrl = objUrl;
          item.video = await loadVideoElement(objUrl, signal);
          cleanupVideos.push(item.video);
        } catch (err) {
          if (err instanceof ExportAbortedError) throw err;
          // Fall back to still image if video clip fails
        }
      }
      if (!item.video && sc.imageUrl) {
        const blob = await fetchBlob(sc.imageUrl, signal);
        const bitmap = await createImageBitmap(blob);
        cleanupBitmaps.push(bitmap);
        item.bitmap = bitmap;
      }
      loadedMedia.push(item);
    }

    const outCanvas = document.createElement('canvas');
    outCanvas.width = width;
    outCanvas.height = height;
    const outCtx = outCanvas.getContext('2d');
    if (!outCtx) throw new Error('Could not initialize 2D canvas.');

    const workCanvasA = document.createElement('canvas');
    workCanvasA.width = width;
    workCanvasA.height = height;
    const workCtxA = workCanvasA.getContext('2d')!;

    const workCanvasB = document.createElement('canvas');
    workCanvasB.width = width;
    workCanvasB.height = height;
    const workCtxB = workCanvasB.getContext('2d')!;

    const transitionDuration = 0.5;
    const totalDuration = loadedMedia.reduce((sum, m) => sum + Math.max(2, m.scene.durationSec || 5), 0);
    const totalFrames = Math.max(1, Math.round(totalDuration * fps));

    const codec = await pickSupportedH264Codec(width, height);
    let finalBlob: Blob;
    let mimeType = 'video/mp4';

    if (codec) {
      const target = new ArrayBufferTarget();
      const muxer = new Muxer({
        target,
        video: { codec: 'avc', width, height },
        fastStart: 'in-memory',
      });

      let encoderError: unknown = null;
      const encoder = new VideoEncoder({
        output: (chunk, meta) => muxer.addVideoChunk(chunk, meta),
        error: (err) => {
          encoderError = err;
        },
      });

      try {
        encoder.configure({
          codec,
          width,
          height,
          bitrate: resolution === '1080p' ? 5_000_000 : 2_800_000,
          framerate: fps,
        });

        let sceneIdx = 0;
        let sceneStartFrame = 0;

        for (let frameIdx = 0; frameIdx < totalFrames; frameIdx++) {
          throwIfAborted(signal);
          if (encoderError) {
            throw new ExportMemoryError(
              encoderError instanceof Error ? encoderError.message : String(encoderError)
            );
          }

          const globalTimeSec = frameIdx / fps;
          let curMedia = loadedMedia[sceneIdx];
          let curDur = Math.max(2, curMedia.scene.durationSec || 5);
          let sceneTimeSec = globalTimeSec - sceneStartFrame / fps;

          while (sceneTimeSec >= curDur && sceneIdx < loadedMedia.length - 1) {
            sceneStartFrame += Math.round(curDur * fps);
            sceneIdx++;
            curMedia = loadedMedia[sceneIdx];
            curDur = Math.max(2, curMedia.scene.durationSec || 5);
            sceneTimeSec = globalTimeSec - sceneStartFrame / fps;
          }

          if (curMedia.video) {
            await seekVideo(curMedia.video, sceneTimeSec % (curMedia.video.duration || curDur), signal);
          }

          const hasNext = sceneIdx < loadedMedia.length - 1;
          const timeLeft = curDur - sceneTimeSec;
          const transitionType = invitation.design?.transition || curMedia.scene.transitionAfter || 'Fade';

          if (hasNext && timeLeft < transitionDuration && transitionType !== 'Fade' && transitionType !== 'Dissolve' ? true : hasNext && timeLeft < transitionDuration) {
            const nextMedia = loadedMedia[sceneIdx + 1];
            if (nextMedia.video) {
              await seekVideo(nextMedia.video, 0, signal);
            }
            renderSceneToCanvas(workCtxA, curMedia, invitation, sceneTimeSec, globalTimeSec, width, height);
            renderSceneToCanvas(workCtxB, nextMedia, invitation, 0, globalTimeSec, width, height);
            const p = 1 - timeLeft / transitionDuration;
            drawTransition(outCtx, workCanvasA, workCanvasB, transitionType, p, width, height);
          } else {
            renderSceneToCanvas(outCtx, curMedia, invitation, sceneTimeSec, globalTimeSec, width, height);
          }

          const vf = new VideoFrame(outCanvas, {
            timestamp: Math.round((frameIdx * 1_000_000) / fps),
            duration: Math.round(1_000_000 / fps),
          });
          try {
            encoder.encode(vf, { keyFrame: frameIdx % 60 === 0 });
          } finally {
            vf.close();
          }

          if (frameIdx % 5 === 0) {
            const pct = Math.min(96, Math.round(25 + (frameIdx / totalFrames) * 71));
            onProgress?.(pct, `Rendering card ${sceneIdx + 1} of ${loadedMedia.length}...`);
            await new Promise((r) => window.setTimeout(r, 0));
          }
        }

        onProgress?.(98, 'Finalizing MP4 video...');
        await encoder.flush();
        muxer.finalize();
        finalBlob = new Blob([target.buffer], { type: 'video/mp4' });
      } finally {
        if (encoder.state !== 'closed') {
          try {
            encoder.close();
          } catch {
            // ignore
          }
        }
      }
    } else {
      // MediaRecorder fallback
      if (typeof MediaRecorder === 'undefined') {
        throw new Error('Video encoding is not supported in this browser.');
      }
      mimeType = MediaRecorder.isTypeSupported('video/mp4')
        ? 'video/mp4'
        : MediaRecorder.isTypeSupported('video/webm;codecs=vp8')
          ? 'video/webm;codecs=vp8'
          : 'video/webm';

      const stream = outCanvas.captureStream(fps);
      const recorder = new MediaRecorder(stream, { mimeType });
      const chunks: BlobPart[] = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunks.push(e.data);
      };

      const stopped = new Promise<void>((resolve) => {
        recorder.onstop = () => resolve();
      });

      recorder.start(250);
      const startMs = performance.now();
      let sceneIdx = 0;
      let sceneStartSec = 0;

      while (true) {
        throwIfAborted(signal);
        const elapsedSec = (performance.now() - startMs) / 1000;
        if (elapsedSec >= totalDuration) break;

        let curMedia = loadedMedia[sceneIdx];
        let curDur = Math.max(2, curMedia.scene.durationSec || 5);
        let sceneTimeSec = elapsedSec - sceneStartSec;
        while (sceneTimeSec >= curDur && sceneIdx < loadedMedia.length - 1) {
          sceneStartSec += curDur;
          sceneIdx++;
          curMedia = loadedMedia[sceneIdx];
          curDur = Math.max(2, curMedia.scene.durationSec || 5);
          sceneTimeSec = elapsedSec - sceneStartSec;
        }
        renderSceneToCanvas(outCtx, curMedia, invitation, sceneTimeSec, elapsedSec, width, height);
        const pct = Math.min(96, Math.round(25 + (elapsedSec / totalDuration) * 71));
        onProgress?.(pct, `Recording card ${sceneIdx + 1} of ${loadedMedia.length}...`);
        await new Promise((r) => window.setTimeout(r, 1000 / fps));
      }

      recorder.stop();
      await stopped;
      finalBlob = new Blob(chunks, { type: mimeType });
    }

    onProgress?.(100, 'Export ready');
    const ext = mimeType.includes('webm') ? 'webm' : 'mp4';
    const slug = (invitation.title || invitation.id || 'sky-invite')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, '');
    const fileName = `${slug || 'sky-invite'}-${width}x${height}.${ext}`;
    const sizeMb = `${(finalBlob.size / (1024 * 1024)).toFixed(1)} MB`;
    const url = URL.createObjectURL(finalBlob);

    return { blob: finalBlob, url, fileName, sizeMb, mimeType, width, height };
  } finally {
    cleanupUrls.forEach((u) => URL.revokeObjectURL(u));
    cleanupBitmaps.forEach((b) => {
      try {
        b.close();
      } catch {
        // ignore
      }
    });
    cleanupVideos.forEach((v) => {
      v.pause();
      v.removeAttribute('src');
      v.load();
    });
  }
}
