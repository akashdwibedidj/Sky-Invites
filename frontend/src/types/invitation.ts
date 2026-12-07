export type InvitationType =
  | 'Wedding'
  | 'Engagement'
  | 'Birthday'
  | 'Baby Shower'
  | 'Anniversary'
  | 'Corporate'
  | 'Other';

export type InvitationStatus = 'Draft' | 'Generating' | 'Ready';

export type ThemeStyle =
  | 'Royal'
  | 'Traditional'
  | 'Minimal'
  | 'Floral'
  | 'Watercolor'
  | 'Modern'
  | 'Rustic'
  | 'Vintage';

export type PageTransition =
  | 'Fade'
  | 'Slide'
  | 'Zoom'
  | 'Page Flip'
  | 'Dissolve'
  | 'Curtain';

export type FallingEffect =
  | 'Flower petals'
  | 'Leaves'
  | 'Sparkles'
  | 'Confetti'
  | 'Snow'
  | 'None';

export type TextAnimation =
  | 'Fade-in'
  | 'Typewriter'
  | 'Slide-up'
  | 'Word-by-word';

export type TextPlacement = 'top' | 'center' | 'bottom';
export type TextAlignment = 'left' | 'center' | 'right';

export type CameraMovement =
  | 'Slow zoom in'
  | 'Pan left/right'
  | 'Parallax'
  | 'Static';

export type ScreenRoute =
  | 'dashboard'
  | 'create-type'
  | 'step-1-details'
  | 'step-2-design'
  | 'step-2b-questions'
  | 'generating'
  | 'step-3-review'
  | 'step-4-animation'
  | 'step-5-compose'
  | 'step-6-export';

export interface EventDate {
  id: string;
  name: string;
  date: string;
  time: string;
  venue: string;
}

export interface ReferencePhoto {
  id: string;
  name: string;
  url: string;
}

export interface InvitationDetails {
  brideName: string;
  groomName: string;
  brideParents: string;
  groomParents: string;
  honoreeName: string;
  hostName: string;
  events: EventDate[];
  message: string;
  referencePhotos: ReferencePhoto[];
}

export interface ColorPalette {
  id: string;
  name: string;
  primary: string;
  secondary: string;
  accent: string;
  text: string;
}

export interface DesignPreferences {
  sceneCount: number;
  transition: PageTransition;
  fallingEffects: FallingEffect[];
  fallingEffectIntensity: number; // 0 to 100
  theme: ThemeStyle;
  palette: ColorPalette;
  textPlacement: TextPlacement;
  textAlignment: TextAlignment;
  headingFont: string;
  bodyFont: string;
  textAnimation: TextAnimation;
  durationPerScene: number; // 3 to 8 seconds
  musicMood: string;
  storyDriven: boolean; // true = one after another, false = parallel
}

export interface TextLine {
  id: string;
  role: 'kicker' | 'heading' | 'subheading' | 'detail' | 'footer';
  text: string;
  fontSize?: number; // optional per-line size override (px in 9:16 preview)
  color?: string; // optional per-line color override
  isHighlighted?: boolean; // optional highlight override (e.g. date vs event)
}

export interface TextSpan {
  text: string;
  bold?: boolean;
  italic?: boolean;
  fontSize?: number; // % of frame width
  color?: string;
}

export interface TextParagraph {
  spans: TextSpan[];
}

export interface TextElement {
  id: string;
  role: 'kicker' | 'heading' | 'subheading' | 'detail' | 'footer';
  x: number; // centre of box, % of 1080x1920 frame (7..93)
  y: number; // centre of box, % of 1080x1920 frame (7..93)
  width: number; // % of frame width
  alignment: TextAlignment;
  lineSpacing: number;
  letterSpacing: number;
  uppercase: boolean;
  fontFamily: string;
  fontSize: number; // % of frame width
  weight: number;
  color: string;
  colorManuallySet?: boolean;
  isHighlighted: boolean;
  paragraphs: TextParagraph[];
}

export interface TextLayer {
  schemaVersion?: number;
  elements?: TextElement[];
  lines: TextLine[];
  headingFont: string;
  bodyFont: string;
  fontSize: number; // multiplier or base px in 9:16 preview (e.g., 14-32)
  color: string;
  colorManuallySet?: boolean; // true once user manually picks a color
  highlightTarget?: 'date' | 'event'; // which element gets subheading highlight (default: 'date')
  alignment: TextAlignment;
  placement: TextPlacement;
  xOffset: number; // percentage offset -35 to 35
  yOffset: number; // percentage offset -40 to 40
  animation: TextAnimation;
  sequentialDelayMs: number; // delay between lines in ms
}

export interface AnimationPlan {
  objectsDetected: string[];
  keepStationary: string[];
  shouldMove: string[];
  cameraMovement: CameraMovement;
  grokPrompt: string;
  videoStatus: 'idle' | 'queued' | 'generating' | 'done' | 'failed';
  videoProgress: number;
}

export interface Scene {
  id: string;
  invitation_id?: string;
  order: number;
  title: string;
  imageUrl: string;
  imagePrompt: string;
  imageStatus: 'pending' | 'generating' | 'done' | 'failed';
  confirmed: boolean;
  durationSec: number;
  transitionAfter: PageTransition;
  textLayer: TextLayer;
  animationPlan: AnimationPlan;
  videoUrl?: string | null;
  animationNote?: string;
  analyzed?: boolean;
  imageGenerations?: number;
  videoGenerations?: number;
  maxImageGenerations?: number;
  maxVideoGenerations?: number;
}

export interface DesignAnswers {
  artStyle?: string;
  feeling?: string;
  personalTouch?: string;
}

export interface Invitation {
  id: string;
  invitation_id?: string;
  title: string;
  type: InvitationType;
  status: InvitationStatus;
  createdAt: string;
  updatedAt: string;
  details: InvitationDetails;
  design: DesignPreferences;
  designAnswers?: DesignAnswers;
  scenes: Scene[];
  exportedVideoUrl?: string;
}

export type AgentStatus = 'waiting' | 'running' | 'done';

export interface AgentPipelineNode {
  id: string;
  label: string;
  role: string;
  status: AgentStatus;
  log: string;
  parallelGroup?: boolean;
}
