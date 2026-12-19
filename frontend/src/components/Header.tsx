import React, { useEffect, useState } from 'react';
import { HomeSky } from '../types';
import { Moon, TonightMoon } from './Moon';

interface HeaderProps {
  placeName: string;
  home: HomeSky | null;
  moon: TonightMoon;
  southern: boolean;
  busy: boolean;
  nightMode: boolean;
  onSearch: (query: string) => void;
  onLocate: () => void;
  onToggleNight: () => void;
}

export const Header: React.FC<HeaderProps> = ({ placeName, home, moon, southern, busy, nightMode, onSearch, onLocate, onToggleNight }) => {
  const [query, setQuery] = useState(placeName);
  useEffect(() => setQuery(placeName), [placeName]);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = query.trim();
    if (q && q !== placeName) onSearch(q);
  };

  return (
    <header>
      <div className="header-row">
        <span className="header-brand">
          <Moon moon={moon} home={home} placeName={placeName} southern={southern} red={nightMode} />
          Stargazr
        </span>
        <form onSubmit={submit} role="search" className="header-search">
          <label htmlFor="place" className="sr-only">Where are you?</label>
          <input
            id="place"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search a place"
            autoComplete="off"
            enterKeyHint="search"
            disabled={busy}
            style={{
              flex: 1, minWidth: 0, height: 44, padding: 0, background: 'transparent', border: 0,
              color: 'var(--muted)', outline: 'none',
            }}
          />
          <button type="button" className="quiet-button" onClick={onLocate} disabled={busy} aria-label="Use my location"
            style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', width: 44 }}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
              <circle cx="12" cy="12" r="3.5" />
              <path d="M12 2v4M12 18v4M2 12h4M18 12h4" />
            </svg>
          </button>
        </form>
        <button type="button" className="quiet-button header-night" onClick={onToggleNight} aria-pressed={nightMode}>
          {nightMode ? 'Night mode on' : 'Night mode'}
        </button>
      </div>
    </header>
  );
};
