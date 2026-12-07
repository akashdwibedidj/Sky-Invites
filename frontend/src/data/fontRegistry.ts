export interface FontEntry {
  id: string;
  displayName: string;
  category: 'serif' | 'sans-serif' | 'script';
  regularFile: string;
  boldFile?: string;
}

export const DEFAULT_FONT_ID = 'Cormorant Garamond';

export const FONT_REGISTRY: FontEntry[] = [
  {
    id: 'Cormorant Garamond',
    displayName: 'Cormorant Garamond',
    category: 'serif',
    regularFile: 'CormorantGaramond-Regular.ttf',
    boldFile: 'CormorantGaramond-Bold.ttf',
  },
  {
    id: 'Playfair Display',
    displayName: 'Playfair Display',
    category: 'serif',
    regularFile: 'PlayfairDisplay-Regular.ttf',
    boldFile: 'PlayfairDisplay-Bold.ttf',
  },
  {
    id: 'Cinzel',
    displayName: 'Cinzel',
    category: 'serif',
    regularFile: 'Cinzel-Regular.ttf',
    boldFile: 'Cinzel-Bold.ttf',
  },
  {
    id: 'Bodoni Moda',
    displayName: 'Bodoni Moda',
    category: 'serif',
    regularFile: 'BodoniModa-Regular.ttf',
    boldFile: 'BodoniModa-Bold.ttf',
  },
  {
    id: 'Fraunces',
    displayName: 'Fraunces',
    category: 'serif',
    regularFile: 'Fraunces-Regular.ttf',
    boldFile: 'Fraunces-Bold.ttf',
  },
  {
    id: 'Lora',
    displayName: 'Lora',
    category: 'serif',
    regularFile: 'Lora-Regular.ttf',
    boldFile: 'Lora-Bold.ttf',
  },
  {
    id: 'Great Vibes',
    displayName: 'Great Vibes',
    category: 'script',
    regularFile: 'GreatVibes-Regular.ttf',
  },
  {
    id: 'Pinyon Script',
    displayName: 'Pinyon Script',
    category: 'script',
    regularFile: 'PinyonScript-Regular.ttf',
  },
  {
    id: 'Inter',
    displayName: 'Inter',
    category: 'sans-serif',
    regularFile: 'Inter-Regular.ttf',
    boldFile: 'Inter-Bold.ttf',
  },
  {
    id: 'DM Sans',
    displayName: 'DM Sans',
    category: 'sans-serif',
    regularFile: 'DMSans-Regular.ttf',
    boldFile: 'DMSans-Bold.ttf',
  },
  {
    id: 'Plus Jakarta Sans',
    displayName: 'Plus Jakarta Sans',
    category: 'sans-serif',
    regularFile: 'PlusJakartaSans-Regular.ttf',
    boldFile: 'PlusJakartaSans-Bold.ttf',
  },
  {
    id: 'Jost',
    displayName: 'Jost',
    category: 'sans-serif',
    regularFile: 'Jost-Regular.ttf',
  },
];

const FONT_MAP = new Map<string, FontEntry>(
  FONT_REGISTRY.map((f) => [f.id.toLowerCase(), f])
);

export function resolveFont(fontId?: string | null): FontEntry {
  if (fontId) {
    const found = FONT_MAP.get(fontId.trim().toLowerCase());
    if (found) return found;
  }
  return FONT_MAP.get(DEFAULT_FONT_ID.toLowerCase())!;
}

export function getFontCssFamily(fontId?: string | null): string {
  const entry = resolveFont(fontId);
  const fallback = entry.category === 'sans-serif' ? 'sans-serif' : 'serif';
  return `"${entry.id}", ${fallback}`;
}
