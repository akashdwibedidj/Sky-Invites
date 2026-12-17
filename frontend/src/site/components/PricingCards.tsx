import React from 'react';
import { Link } from 'react-router-dom';
import { Check } from 'lucide-react';
import { PRICING_TIERS } from '../mock/data';
import type { PricingTier } from '../types';

interface PricingCardsProps {
  onNotifyClick: () => void;
  onBuyClick?: (tier: PricingTier) => void;
  buyingPackId?: string | null;
  tiers?: PricingTier[];
}

export function PricingCards({
  onBuyClick,
  buyingPackId = null,
  tiers = PRICING_TIERS,
}: PricingCardsProps) {
  return (
    <div
      className={`divide-y divide-hairline border-y border-hairline ${
        tiers.length === 1 ? 'mx-auto max-w-3xl' : ''
      }`}
    >
      {tiers.map((tier) => {
        const highlighted = Boolean(tier.highlighted);
        return (
          <article
            key={tier.id}
            className={`grid items-center gap-5 px-4 py-7 sm:px-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(125px,0.55fr)_minmax(0,1.4fr)_auto] lg:gap-8 ${
              highlighted
                ? 'border-l-4 border-l-gold bg-peacock text-ivory'
                : 'text-ink transition-colors hover:bg-ivory-card'
            }`}
          >
            <div>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <h3 className={`font-site-serif text-2xl font-semibold ${highlighted ? 'text-ivory' : 'text-peacock'}`}>
                  {tier.name}
                </h3>
                {tier.badge && (
                  <span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${highlighted ? 'bg-gold text-peacock-deep' : 'bg-gold/15 text-gold-dark'}`}>
                    {tier.badge}
                  </span>
                )}
              </div>
              <p className={`mt-2 max-w-md text-sm leading-relaxed ${highlighted ? 'text-ivory/80' : 'text-ink-muted'}`}>
                {tier.description}
              </p>
            </div>

            <div>
              <span className={`font-site-serif text-4xl font-semibold tabular-nums ${highlighted ? 'text-ivory' : 'text-peacock'}`}>
                {tier.priceLabel}
              </span>
              <p className={`mt-1 text-xs ${highlighted ? 'text-ivory/70' : 'text-ink-muted'}`}>
                {tier.cadence}
              </p>
            </div>

            <ul className="grid gap-x-5 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-1">
              {tier.features.map((feature) => (
                <li key={feature} className="flex items-start gap-2">
                  <Check className={`mt-0.5 h-4 w-4 shrink-0 ${highlighted ? 'text-gold' : 'text-gold-dark'}`} />
                  <span className={highlighted ? 'text-ivory/90' : 'text-ink'}>{feature}</span>
                </li>
              ))}
            </ul>

            <div className="w-full sm:max-w-[250px] lg:max-w-none">
              {tier.comingSoon ? (
                <button
                  type="button"
                  disabled
                  className="btn-glass-light w-full px-5 py-3 text-sm font-medium whitespace-nowrap opacity-60 cursor-not-allowed"
                >
                  Coming soon
                </button>
              ) : onBuyClick ? (
                <button
                  type="button"
                  disabled={buyingPackId === tier.id}
                  onClick={() => onBuyClick(tier)}
                  className={`w-full px-5 py-3 text-sm font-medium whitespace-nowrap focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gold disabled:opacity-60 ${highlighted ? 'btn-glass-light' : 'btn-glass-peacock'}`}
                >
                  {buyingPackId === tier.id ? 'Processing…' : tier.ctaLabel}
                </button>
              ) : (
                <Link
                  to="/editor/create"
                  className="btn-glass-peacock inline-flex w-full items-center justify-center px-5 py-3 text-sm font-medium whitespace-nowrap focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-peacock"
                >
                  {tier.ctaLabel}
                </Link>
              )}
            </div>
          </article>
        );
      })}
    </div>
  );
}
