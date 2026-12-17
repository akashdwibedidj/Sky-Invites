import React, { useEffect, useMemo, useState } from 'react';
import { motion } from 'motion/react';
import {
  CheckCircle2,
  Clock,
  Film,
  FolderOpen,
  Loader2,
  MessageCircle,
  Plus,
  RotateCcw,
  Search,
  Trash2,
} from 'lucide-react';
import { useInvitations } from '../context/InvitationContext';
import { GENERATED_SCENE_IMAGES } from '../data/mockInvitations';
import { InvitationStatus, ScreenRoute } from '../types/invitation';
import { PhoneFrame } from './PhoneFrame';
import { listSavedInvitations, getSavedInvitation, SavedInvitationSummary } from '../services/api';
import { COPY } from '../site/content/copy';

const STATUS_FILTERS: ('All' | InvitationStatus)[] = ['All', 'Ready', 'Generating', 'Draft'];

const StatusBadge: React.FC<{ status: InvitationStatus }> = ({ status }) => {
  if (status === 'Ready') {
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200/80 whitespace-nowrap shrink-0">
        <CheckCircle2 className="w-3.5 h-3.5" />
        <span>Ready</span>
      </span>
    );
  }
  if (status === 'Generating') {
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-amber-50 text-amber-800 border border-amber-200/80 whitespace-nowrap shrink-0">
        <Loader2 className="w-3.5 h-3.5 animate-spin" />
        <span>Generating</span>
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-stone-100 text-stone-700 border border-stone-200 whitespace-nowrap shrink-0">
      <Clock className="w-3.5 h-3.5" />
      <span>Draft</span>
    </span>
  );
};

export const DashboardScreen: React.FC = () => {
  const {
    invitations,
    isLoadingDashboard,
    startNewInvitationFlow,
    openInvitation,
    deleteInvitation,
    restoreDemoInvitations,
    loadSavedInvitation,
  } = useInvitations();

  const [filter, setFilter] = useState<'All' | InvitationStatus>('All');
  const [searchQuery, setSearchQuery] = useState('');
  const [savedList, setSavedList] = useState<SavedInvitationSummary[]>([]);
  const [savedDetails, setSavedDetails] = useState<Record<string, Invitation>>({});
  const [savedLoading, setSavedLoading] = useState(false);
  const [openingId, setOpeningId] = useState<string | null>(null);

  useEffect(() => {
    setSavedLoading(true);
    listSavedInvitations()
      .then(async (list) => {
        const nonEmpty = list.filter((inv) => inv.scene_count > 0);
        setSavedList(nonEmpty);
        const results = await Promise.allSettled(
          nonEmpty.map((item) => getSavedInvitation(item.invitation_id))
        );
        const details: Record<string, Invitation> = {};
        results.forEach((res, idx) => {
          if (res.status === 'fulfilled' && res.value) {
            details[nonEmpty[idx].invitation_id] = res.value;
          }
        });
        setSavedDetails(details);
      })
      .catch(console.error)
      .finally(() => setSavedLoading(false));
  }, []);

  const handleOpenSaved = async (invId: string) => {
    setOpeningId(invId);
    try {
      const invitation = await getSavedInvitation(invId);
      const hasVideos = invitation.scenes.some((s) => s.videoUrl);
      const target: ScreenRoute = hasVideos ? 'step-4-animation' : 'step-3-review';
      loadSavedInvitation(invitation, target);
    } catch (err) {
      console.error('Failed to open invitation', err);
    } finally {
      setOpeningId(null);
    }
  };

  const filteredInvitations = useMemo(() => {
    return invitations.filter((inv) => {
      const matchesStatus = filter === 'All' || inv.status === filter;
      const q = searchQuery.trim().toLowerCase();
      const matchesSearch =
        !q ||
        inv.title.toLowerCase().includes(q) ||
        inv.type.toLowerCase().includes(q) ||
        inv.details.events.some((ev) => ev.venue.toLowerCase().includes(q));
      return matchesStatus && matchesSearch;
    });
  }, [invitations, filter, searchQuery]);

  return (
    <main className="max-w-[1440px] mx-auto px-4 sm:px-8 py-10 sm:py-12">
      {/* Hero Header */}
      <section className="flex flex-col md:flex-row md:items-end justify-between gap-6 pb-8 border-b border-stone-200/80">
        <div className="max-w-2xl">
          <p className="text-xs font-medium tracking-[0.16em] uppercase text-[var(--color-peacock-deep)] mb-2">
            Invitation Video Studio
          </p>
          <h1 className="font-serif text-3xl sm:text-4xl font-semibold text-stone-900 tracking-tight [text-wrap:balance]">
            Your Invitation Studio
          </h1>
          <p className="mt-2.5 text-sm sm:text-base text-stone-600 leading-relaxed">
            Craft vertical invitation videos with custom calligraphy, card artwork, and gentle motion.
          </p>
        </div>

        <div className="flex flex-col gap-3 shrink-0">
          <button
            type="button"
            onClick={startNewInvitationFlow}
            className="inline-flex items-center justify-center gap-2.5 px-6 py-3.5 text-sm font-medium text-white bg-[var(--color-peacock)] hover:bg-[var(--color-peacock-deep)] rounded-2xl shadow-sm transition-all whitespace-nowrap cursor-pointer"
          >
            <Plus className="w-4 h-4" />
            <span>Create New Invitation</span>
          </button>
          <a
            href={`${COPY.contactPage.whatsappUrl}?text=${encodeURIComponent('I want to create my own personalized creative invite. Here is what I want: ')}`}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-center text-sm font-medium text-emerald-900 transition-colors hover:bg-emerald-100"
          >
            <MessageCircle className="h-4 w-4 shrink-0 text-emerald-700" />
            <span>Create your own personalized creative invite — just WhatsApp us and say what you want</span>
          </a>
        </div>
      </section>

      {/* Toolbar: Segmented Filter & Search */}
      <section className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-4 py-6">
        <div className="inline-flex items-center gap-1 p-1 bg-stone-100/90 rounded-xl self-start">
          {STATUS_FILTERS.map((tab) => {
            const active = filter === tab;
            return (
              <button
                key={tab}
                type="button"
                onClick={() => setFilter(tab)}
                className={`px-3.5 py-1.5 text-xs font-medium rounded-lg transition-all whitespace-nowrap shrink-0 cursor-pointer ${
                  active
                    ? 'bg-white text-stone-900 shadow-xs'
                    : 'text-stone-600 hover:text-stone-900'
                }`}
              >
                {tab}
              </button>
            );
          })}
        </div>

        <div className="relative w-full sm:w-72">
          <Search className="w-4 h-4 text-stone-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by couple, type, or venue..."
            aria-label="Search invitations"
            className="w-full pl-10 pr-4 py-2 text-sm bg-white border border-stone-200 rounded-xl text-stone-900 placeholder:text-stone-400 focus:outline-none focus:border-[var(--color-peacock)] focus:ring-2 focus:ring-[var(--color-peacock)]/15"
          />
        </div>
      </section>

      {/* Loading Skeleton State */}
      {isLoadingDashboard ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
          {[1, 2, 3, 4].map((skeleton) => (
            <div
              key={skeleton}
              className="rounded-2xl border border-stone-200 bg-white p-4 animate-pulse"
            >
              <div className="aspect-[9/16] w-full rounded-xl bg-stone-100 mb-4" />
              <div className="h-5 w-3/4 bg-stone-100 rounded mb-2" />
              <div className="h-4 w-1/2 bg-stone-100 rounded" />
            </div>
          ))}
        </div>
      ) : filteredInvitations.length === 0 ? (
        /* Polished Empty State */
        <div className="rounded-2xl border border-dashed border-stone-300 bg-[var(--color-ivory)] py-16 px-6 text-center max-w-2xl mx-auto my-6">
          <div className="w-12 h-12 rounded-2xl bg-white border border-stone-200 flex items-center justify-center mx-auto mb-4 shadow-xs">
            <FolderOpen className="w-5 h-5 text-[var(--color-peacock)]" />
          </div>
          <h2 className="font-serif text-xl font-semibold text-stone-900">
            {invitations.length === 0
              ? 'No invitations created yet'
              : 'No invitations match your filter'}
          </h2>
          <p className="mt-2 text-sm text-stone-600 max-w-md mx-auto">
            {invitations.length === 0
              ? 'Begin with an occasion type, add your ceremony schedule, and generate a personalized vertical invitation video.'
              : 'Try clearing your search term or switching back to all invitation statuses.'}
          </p>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={startNewInvitationFlow}
              className="inline-flex items-center gap-2 px-5 py-2.5 text-sm font-medium text-white bg-[var(--color-peacock)] hover:bg-[var(--color-peacock-deep)] rounded-xl transition-colors cursor-pointer"
            >
              <Plus className="w-4 h-4" />
              <span>Create New Invitation</span>
            </button>
            {invitations.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  setFilter('All');
                  setSearchQuery('');
                }}
                className="inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium text-stone-700 bg-white border border-stone-200 hover:bg-stone-50 rounded-xl transition-colors cursor-pointer"
              >
                <span>Clear Filters</span>
              </button>
            )}
          </div>
        </div>
      ) : (
        /* Invitations Grid */
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
          {filteredInvitations.map((inv, idx) => {
            const coverScene = inv.scenes[0];
            return (
              <motion.article
                key={inv.id}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25, delay: idx * 0.04 }}
                className="group rounded-2xl border border-stone-200 bg-white p-4 shadow-[0_2px_12px_rgba(28,25,23,0.03)] hover:shadow-[0_10px_28px_rgba(28,25,23,0.07)] hover:border-stone-300 transition-all flex flex-col"
              >
                {/* 9:16 Thumbnail Preview */}
                <button
                  type="button"
                  onClick={() => openInvitation(inv.id)}
                  className="relative w-full text-left cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-peacock)] rounded-[22px]"
                >
                  {coverScene ? (
                    <div className="max-w-[230px] mx-auto pointer-events-none">
                      <PhoneFrame
                        scene={coverScene}
                        compact
                        className="rounded-[20px] shadow-sm group-hover:scale-[1.01] transition-transform duration-300"
                      />
                    </div>
                  ) : (
                    <div className="max-w-[230px] mx-auto aspect-[9/16] rounded-[20px] border border-stone-200 overflow-hidden bg-[#FAF7F2] relative flex flex-col items-center justify-center p-5 text-center">
                      <img
                        src={GENERATED_SCENE_IMAGES[0]}
                        alt={inv.title}
                        referrerPolicy="no-referrer"
                        className="absolute inset-0 w-full h-full object-cover opacity-55"
                      />
                      <div className="relative z-10 bg-white/85 backdrop-blur-xs px-4 py-3 rounded-xl border border-stone-200/80">
                        <Film className="w-4 h-4 text-[var(--color-peacock)] mx-auto mb-1" />
                        <p className="font-serif text-sm font-medium text-stone-900">
                          {inv.title}
                        </p>
                      </div>
                    </div>
                  )}
                </button>

                {/* Metadata & Actions */}
                <div className="mt-4 pt-3 border-t border-stone-100 flex-1 flex flex-col justify-between gap-3">
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => openInvitation(inv.id)}
                        className="font-serif text-lg font-semibold text-stone-900 hover:text-[var(--color-peacock-deep)] transition-colors text-left leading-snug cursor-pointer"
                      >
                        {inv.title}
                      </button>
                      <StatusBadge status={inv.status} />
                    </div>

                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs text-stone-500 tabular-nums">
                      <span>{inv.type}</span>
                      <span aria-hidden="true">·</span>
                      <span>
                        {inv.details.events.length}{' '}
                        {inv.details.events.length === 1 ? 'event' : 'events'}
                      </span>
                      <span aria-hidden="true">·</span>
                      <span>
                        {inv.scenes.length > 0
                          ? `${inv.scenes.length} cards`
                          : 'Setup in progress'}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => openInvitation(inv.id)}
                      className="text-xs font-medium text-[var(--color-gold-dark)] hover:text-[var(--color-peacock)] transition-colors cursor-pointer"
                    >
                      {inv.status === 'Ready'
                        ? 'Open in Compose →'
                        : inv.scenes.length > 0
                          ? 'Review Cards →'
                          : 'Continue Details →'}
                    </button>

                    <button
                      type="button"
                      onClick={() => deleteInvitation(inv.id)}
                      aria-label={`Delete ${inv.title}`}
                      className="p-1.5 rounded-lg text-stone-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              </motion.article>
            );
          })}
        </div>
      )}
      {/* Saved Invitations from Server */}
      {(savedLoading || savedList.length > 0) && (
        <section className="mt-12 pt-8 border-t border-stone-200/80">
          <h2 className="font-serif text-xl font-semibold text-stone-900 mb-4">Saved Invitations</h2>
          {savedLoading ? (
            <div className="flex items-center gap-2 text-sm text-stone-500">
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Loading saved invitations...</span>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
              {savedList.map((inv) => {
                const detail = savedDetails[inv.invitation_id];
                const coverScene = detail?.scenes?.[0];
                return (
                  <article
                    key={inv.invitation_id}
                    onClick={() => inv.scene_count > 0 && handleOpenSaved(inv.invitation_id)}
                    className="group bg-white rounded-2xl border border-stone-200/80 overflow-hidden shadow-xs hover:shadow-xl hover:border-stone-300 transition-all duration-200 flex flex-col cursor-pointer"
                  >
                    <div className="relative aspect-[9/16] bg-stone-100 overflow-hidden">
                      {coverScene ? (
                        <PhoneFrame
                          scene={coverScene}
                          compact
                          className="w-full h-full pointer-events-none group-hover:scale-[1.03] transition-transform duration-500"
                        />
                      ) : (
                        <img
                          src={GENERATED_SCENE_IMAGES[0]}
                          alt={inv.title}
                          className="w-full h-full object-cover opacity-60"
                        />
                      )}
                      <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-black/15 to-transparent opacity-60 group-hover:opacity-80 transition-opacity" />
                      <div className="absolute inset-x-0 bottom-0 p-4 flex items-center justify-between gap-2">
                        <span className="text-xs font-medium text-white/90">
                          {inv.scene_count} {inv.scene_count === 1 ? 'card' : 'cards'}
                        </span>
                        <span className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-[var(--color-peacock)] rounded-lg">
                          {openingId === inv.invitation_id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : null}
                          Open
                        </span>
                      </div>
                    </div>
                    <div className="p-4 flex-1 flex flex-col">
                      <h3 className="font-serif text-lg font-semibold text-stone-900 line-clamp-1">
                        {inv.title}
                      </h3>
                      <p className="text-xs text-stone-500 mt-1">
                        {inv.type}
                        {inv.created_at ? ` · ${new Date(inv.created_at).toLocaleDateString()}` : ''}
                      </p>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>
      )}
    </main>
  );
};
