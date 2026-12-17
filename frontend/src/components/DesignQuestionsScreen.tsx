import React, { useEffect, useState } from 'react';
import { ArrowLeft, ArrowRight, Loader2, Palette, Sparkles, SkipForward } from 'lucide-react';
import { useInvitations } from '../context/InvitationContext';
import { fetchDesignQuestions, type DesignQuestionsData } from '../services/api';

const DEFAULT_DESIGN_QUESTIONS: DesignQuestionsData = {
  art_styles: [
    { id: 'mughal-art', name: 'Mughal Art', description: 'Ornate arches, miniature brushwork, and royal gold accents.' },
    { id: 'floral', name: 'Floral', description: 'Lush botanical blooms, soft petals, and garden romance.' },
    { id: 'watercolor', name: 'Watercolor', description: 'Soft hand-painted washes with dreamy organic edges.' },
    { id: 'traditional', name: 'Traditional', description: 'Classic heritage motifs, rich borders, and timeless elegance.' },
    { id: 'god-related', name: 'God Related (Devotional)', description: 'Sacred blessings, temple bells, diyas, and auspicious symbols.' },
    { id: '3d', name: '3D', description: 'Sculpted depth, soft studio lighting, and tactile dimensional forms.' },
    { id: 'caricature', name: 'Caricature', description: 'Playful illustrated charm with lighthearted storytelling.' },
    { id: 'futuristic', name: 'Futuristic', description: 'Sleek metallic lines, glowing accents, and modern geometry.' },
  ],
  feelings: ['Happy', 'Romantic', 'Royal', 'Peaceful', 'Nature', 'Funny'],
  personal_touch: {
    question: 'Is there a special symbol, flower, or place you would love to see in the artwork?',
    suggestions: ['Marigold & jasmine', 'Peacock feathers', 'Starry night sky', 'City skyline'],
  },
};

const PLACEHOLDER_GRADIENTS = [
  'from-amber-200 via-rose-100 to-amber-100',
  'from-emerald-200 via-teal-100 to-cyan-100',
  'from-violet-200 via-fuchsia-100 to-pink-100',
  'from-sky-200 via-indigo-100 to-blue-100',
  'from-orange-200 via-amber-100 to-yellow-100',
  'from-rose-200 via-pink-100 to-red-100',
];

function StyleCardImage({ id, name, index }: { id: string; name: string; index: number }) {
  const [imgFailed, setImgFailed] = useState(false);
  const gradient = PLACEHOLDER_GRADIENTS[index % PLACEHOLDER_GRADIENTS.length];

  if (imgFailed) {
    return (
      <div className={`w-full h-24 rounded-lg bg-gradient-to-br ${gradient} flex items-center justify-center border border-stone-200/60`}>
        <Palette className="w-6 h-6 text-stone-600/70" />
      </div>
    );
  }

  return (
    <img
      src={`/style-samples/${id}.jpg`}
      alt={name}
      onError={() => setImgFailed(true)}
      className="w-full h-24 object-cover rounded-lg border border-stone-200/60"
    />
  );
}

export const DesignQuestionsScreen: React.FC = () => {
  const { activeInvitation, updateActiveInvitation, navigateTo } = useInvitations();

  const [loading, setLoading] = useState(true);
  const [questions, setQuestions] = useState<DesignQuestionsData | null>(null);

  const [artStyle, setArtStyle] = useState(activeInvitation?.designAnswers?.artStyle || '');
  const [customStyle, setCustomStyle] = useState('');
  const [feeling, setFeeling] = useState(activeInvitation?.designAnswers?.feeling || '');
  const [customFeeling, setCustomFeeling] = useState('');
  const [personalTouch, setPersonalTouch] = useState(activeInvitation?.designAnswers?.personalTouch || '');

  useEffect(() => {
    if (!activeInvitation) return;
    let cancelled = false;
    setLoading(true);
    fetchDesignQuestions(activeInvitation.type, activeInvitation.details)
      .then((res) => {
        if (!cancelled) {
          const q = res?.questions;
          if (q?.art_styles?.length && q?.feelings?.length && q?.personal_touch?.question) {
            setQuestions(q);
          } else {
            setQuestions(DEFAULT_DESIGN_QUESTIONS);
          }
        }
      })
      .catch(() => {
        if (!cancelled) {
          setQuestions(DEFAULT_DESIGN_QUESTIONS);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeInvitation?.id]);

  if (!activeInvitation) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <button
          onClick={() => navigateTo('dashboard')}
          className="text-sm text-stone-600 underline"
        >
          Back to Dashboard
        </button>
      </div>
    );
  }

  const handleGenerate = () => {
    const finalStyle = customStyle.trim() || artStyle.trim() || undefined;
    const finalFeeling = customFeeling.trim() || feeling.trim() || undefined;
    const finalPersonal = personalTouch.trim() || undefined;

    updateActiveInvitation((inv) => ({
      ...inv,
      designAnswers:
        finalStyle || finalFeeling || finalPersonal
          ? { artStyle: finalStyle, feeling: finalFeeling, personalTouch: finalPersonal }
          : undefined,
    }));
    navigateTo('generating');
  };

  const handleSkipAll = () => {
    updateActiveInvitation((inv) => ({ ...inv, designAnswers: undefined }));
    navigateTo('generating');
  };

  return (
    <div className="min-h-screen bg-stone-50 py-8 px-4">
      <div className="max-w-3xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-amber-700">
              3 Quick Questions
            </p>
            <h1 className="text-2xl font-semibold text-stone-900 mt-1">
              Shape the Look &amp; Feel
            </h1>
            <p className="text-sm text-stone-600 mt-1">
              Answer any of these to personalize your artwork, or skip to use the default style.
            </p>
          </div>
          <button
            type="button"
            onClick={handleSkipAll}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-sm font-medium text-stone-600 hover:text-stone-900 hover:bg-stone-200/60 transition"
          >
            <SkipForward className="w-4 h-4" />
            Skip all
          </button>
        </div>

        {loading ? (
          <div className="bg-white rounded-2xl border border-stone-200 p-12 flex flex-col items-center justify-center gap-3">
            <Loader2 className="w-6 h-6 animate-spin text-amber-600" />
            <p className="text-sm text-stone-600">Tailoring style ideas for your invitation...</p>
          </div>
        ) : (
          <div className="space-y-6">
            {/* Question 1: Art Style */}
            <section className="bg-white rounded-2xl border border-stone-200 p-6 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <span className="text-xs font-semibold uppercase tracking-wider text-stone-400">
                    Question 1 of 3
                  </span>
                  <h2 className="text-lg font-semibold text-stone-900">Art Style</h2>
                </div>
                {(artStyle || customStyle) && (
                  <button
                    type="button"
                    onClick={() => {
                      setArtStyle('');
                      setCustomStyle('');
                    }}
                    className="text-xs text-stone-500 hover:text-stone-800 underline"
                  >
                    Skip this question
                  </button>
                )}
              </div>

              {questions?.art_styles && (
                <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
                  {questions.art_styles.map((style, idx) => {
                    const selected = !customStyle.trim() && artStyle === style.name;
                    return (
                      <button
                        key={style.id}
                        type="button"
                        onClick={() => {
                          setCustomStyle('');
                          setArtStyle(selected ? '' : style.name);
                        }}
                        className={`text-left rounded-xl border p-2.5 transition flex flex-col gap-2 ${
                          selected
                            ? 'border-[var(--color-accent)] bg-[var(--color-ivory-soft)] ring-2 ring-[var(--color-accent)]/30'
                            : 'border-stone-200 hover:border-stone-300 bg-white'
                        }`}
                      >
                        <StyleCardImage id={style.id} name={style.name} index={idx} />
                        <div>
                          <div className="text-sm font-semibold text-stone-900 leading-tight">
                            {style.name}
                          </div>
                          <div className="text-xs text-stone-500 mt-0.5 line-clamp-2">
                            {style.description}
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}

              <div>
                <input
                  type="text"
                  maxLength={100}
                  value={customStyle}
                  onChange={(e) => setCustomStyle(e.target.value)}
                  placeholder="Or type your own art style (e.g. Rajasthani miniature, Art Nouveau)..."
                  className="w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm text-stone-900 placeholder:text-stone-400 focus:outline-none focus:ring-2 focus:ring-amber-500/30 focus:border-amber-600"
                />
              </div>
            </section>

            {/* Question 2: Feeling */}
            <section className="bg-white rounded-2xl border border-stone-200 p-6 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <span className="text-xs font-semibold uppercase tracking-wider text-stone-400">
                    Question 2 of 3
                  </span>
                  <h2 className="text-lg font-semibold text-stone-900">Feeling &amp; Mood</h2>
                </div>
                {(feeling || customFeeling) && (
                  <button
                    type="button"
                    onClick={() => {
                      setFeeling('');
                      setCustomFeeling('');
                    }}
                    className="text-xs text-stone-500 hover:text-stone-800 underline"
                  >
                    Skip this question
                  </button>
                )}
              </div>

              {questions?.feelings && (
                <div className="flex flex-wrap gap-2">
                  {questions.feelings.map((item) => {
                    const selected = !customFeeling.trim() && feeling === item;
                    return (
                      <button
                        key={item}
                        type="button"
                        onClick={() => {
                          setCustomFeeling('');
                          setFeeling(selected ? '' : item);
                        }}
                        className={`px-4 py-2 rounded-full text-sm font-medium border transition ${
                          selected
                            ? 'border-[var(--color-accent)] bg-[var(--color-accent)] text-[var(--color-peacock-deep)]'
                            : 'border-stone-200 bg-stone-50 text-stone-700 hover:border-stone-300'
                        }`}
                      >
                        {item}
                      </button>
                    );
                  })}
                </div>
              )}

              <div>
                <input
                  type="text"
                  maxLength={100}
                  value={customFeeling}
                  onChange={(e) => setCustomFeeling(e.target.value)}
                  placeholder="Or type your own feeling (e.g. cozy, festive, dreamy)..."
                  className="w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm text-stone-900 placeholder:text-stone-400 focus:outline-none focus:ring-2 focus:ring-amber-500/30 focus:border-amber-600"
                />
              </div>
            </section>

            {/* Question 3: Personal Touch */}
            <section className="bg-white rounded-2xl border border-stone-200 p-6 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <span className="text-xs font-semibold uppercase tracking-wider text-stone-400">
                    Question 3 of 3
                  </span>
                  <h2 className="text-lg font-semibold text-stone-900">
                    {questions?.personal_touch?.question ||
                      'Is there a special symbol, flower, or place you would love to see in the artwork?'}
                  </h2>
                </div>
                {personalTouch && (
                  <button
                    type="button"
                    onClick={() => setPersonalTouch('')}
                    className="text-xs text-stone-500 hover:text-stone-800 underline shrink-0 ml-4"
                  >
                    Skip this question
                  </button>
                )}
              </div>

              {questions?.personal_touch?.suggestions && (
                <div className="flex flex-wrap gap-2">
                  {questions.personal_touch.suggestions.map((sug) => {
                    const selected = personalTouch === sug;
                    return (
                      <button
                        key={sug}
                        type="button"
                        onClick={() => setPersonalTouch(selected ? '' : sug)}
                        className={`px-3.5 py-1.5 rounded-full text-sm border transition ${
                          selected
                            ? 'border-[var(--color-accent)] bg-[var(--color-ivory-soft)] text-[var(--color-peacock)] font-medium'
                            : 'border-stone-200 bg-stone-50 text-stone-700 hover:border-stone-300'
                        }`}
                      >
                        {sug}
                      </button>
                    );
                  })}
                </div>
              )}

              <div>
                <input
                  type="text"
                  maxLength={100}
                  value={personalTouch}
                  onChange={(e) => setPersonalTouch(e.target.value)}
                  placeholder="Type your own personal touch..."
                  className="w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm text-stone-900 placeholder:text-stone-400 focus:outline-none focus:ring-2 focus:ring-amber-500/30 focus:border-amber-600"
                />
              </div>
            </section>
          </div>
        )}

        {/* Footer */}
        <div className="flex items-center justify-between pt-2">
          <button
            type="button"
            onClick={() => navigateTo('step-2-design')}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-stone-200 bg-white text-sm font-medium text-stone-700 hover:bg-stone-100 transition"
          >
            <ArrowLeft className="w-4 h-4" />
            Back
          </button>

          <button
            type="button"
            onClick={handleGenerate}
            className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl bg-[var(--color-accent)] hover:bg-[var(--color-accent-hover)] text-[var(--color-peacock-deep)] text-sm font-semibold shadow-sm transition"
          >
            <Sparkles className="w-4 h-4" />
            Generate Invitation
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};
