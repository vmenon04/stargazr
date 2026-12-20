import React, { useState } from 'react';
import { Outlook } from '../types';
import { dateShort, dateTick, parseNightDate } from '../format';

interface NightsStripProps {
  outlook: Outlook;
  selected: string;
  onPick: (date: string) => void;
}

const HEIGHT = 100; // px for a score of 100

/** The next 30 nights as thin lines whose height is each night's best score anywhere nearby. */
export const NightsStrip: React.FC<NightsStripProps> = ({ outlook, selected, onPick }) => {
  const [hover, setHover] = useState<string | null>(null);
  const nights = outlook.nights.map((n) => {
    const best = n.best_place !== null ? n.places[n.best_place] : null;
    const score = best ? Math.round(best.night_score) : 0;
    const place = n.best_place !== null ? outlook.places[n.best_place] : null;
    return { date: n.date, score, forecast: n.weather_available, place };
  });
  const shown = nights.find((n) => n.date === (hover ?? selected));
  const readout = shown
    ? `${dateShort(shown.date)} · ${shown.score}${shown.forecast ? '' : ' if clear'}${shown.place ? ` at ${shown.place.name}` : ''}`
    : '';

  return (
    <section aria-labelledby="nights-title" style={{ marginTop: 'clamp(64px, 12cqi, 96px)' }}>
      <div className="muted" style={{ display: 'flex', justifyContent: 'space-between', gap: 16, fontSize: 13, marginBottom: 20 }}>
        <span id="nights-title">Next {nights.length} nights</span>
        <span>Dotted: past the forecast</span>
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: '28px minmax(0, 1fr)', columnGap: 8 }}>
      <div className="muted" aria-hidden="true" style={{ position: 'relative', height: HEIGHT, fontSize: 11, fontVariantNumeric: 'tabular-nums' }}>
        <span style={{ position: 'absolute', right: 0, top: -7 }}>100</span>
        <span style={{ position: 'absolute', right: 0, top: HEIGHT / 2 - 7 }}>50</span>
        <span style={{ position: 'absolute', right: 0, bottom: -7 }}>0</span>
      </div>
      <div style={{ position: 'relative', display: 'flex', alignItems: 'flex-end', height: HEIGHT, borderBottom: '1px solid var(--rule)' }}
        onMouseLeave={() => setHover(null)}>
        <div aria-hidden="true" style={{ position: 'absolute', left: 0, right: 0, top: 0, borderTop: '1px dotted var(--rule)' }} />
        <div aria-hidden="true" style={{ position: 'absolute', left: 0, right: 0, top: HEIGHT / 2, borderTop: '1px dotted var(--rule)' }} />
        {nights.map((n) => {
          const isSelected = n.date === selected;
          const color = isSelected ? 'var(--fg)' : n.forecast ? 'var(--muted)' : 'var(--dim)';
          const label = `${parseNightDate(n.date).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })}: `
            + `${n.score}${n.forecast ? '' : ' if clear'}${n.place ? ` at ${n.place.name}` : ''}`;
          return (
            <button
              key={n.date}
              type="button"
              aria-label={label}
              aria-pressed={isSelected}
              onClick={() => onPick(n.date)}
              onMouseEnter={() => setHover(n.date)}
              onFocus={() => setHover(n.date)}
              onBlur={() => setHover(null)}
              style={{
                flex: 1, minWidth: 0, height: '100%', padding: 0, background: 'none', border: 0, cursor: 'pointer',
                display: 'flex', alignItems: 'flex-end', justifyContent: 'center',
              }}
            >
              <span aria-hidden="true" style={{
                display: 'block', width: 3, height: Math.max(3, Math.round((n.score / 100) * HEIGHT)),
                // Dots are painted, not a dotted border: Safari spaces dotted borders to fit and
                // can collapse a short or off-pixel one to a single dot. These start at the baseline.
                background: n.forecast ? color : `repeating-linear-gradient(to top, ${color} 0 3px, transparent 3px 6px)`,
                opacity: hover && hover !== n.date && !isSelected ? 0.7 : 1,
              }} />
            </button>
          );
        })}
      </div>
      <div />
      <div className="muted" aria-hidden="true" style={{ display: 'flex', fontSize: 12, marginTop: 10 }}>
        {nights.map((n, i) => (
          <span key={n.date} style={{ flex: 1, minWidth: 0, whiteSpace: 'nowrap' }}>{i % 7 === 0 ? dateTick(n.date) : ''}</span>
        ))}
      </div>
      </div>
      <p aria-live="polite" style={{ margin: '14px 0 0 36px', minHeight: 20, fontSize: 14 }}>{readout}</p>
    </section>
  );
};
