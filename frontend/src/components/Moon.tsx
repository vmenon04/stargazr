import React, { useCallback, useEffect, useRef, useState } from 'react';
import { HomeSky } from '../types';
import { createMoon, loadMoonImages, MOON_IMAGES, moonSnapshot, MoonPhase } from '../moon';

export interface TonightMoon extends MoonPhase {
  name: string;
}

interface MoonProps {
  moon: TonightMoon;
  home: HomeSky | null;
  placeName: string;
  /** South of the equator the moon looks upside down. */
  southern: boolean;
  red: boolean;
}

const prefersStill = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

const maxTextureSize = () => {
  try {
    const gl = document.createElement('canvas').getContext('webgl');
    const size = gl ? (gl.getParameter(gl.MAX_TEXTURE_SIZE) as number) : 0;
    gl?.getExtension('WEBGL_lose_context')?.loseContext();
    return size;
  } catch {
    return 0;
  }
};

/** Tonight's moon as a small button; it opens a large one you can turn. */
export const Moon: React.FC<MoonProps> = ({ moon, home, placeName, southern, red }) => {
  const [icon, setIcon] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const { lit, waning } = moon;

  useEffect(() => {
    let live = true;
    moonSnapshot(64, { lit, waning, red }).then((url) => { if (live) setIcon(url); }).catch(() => undefined);
    return () => { live = false; };
  }, [lit, waning, red]);

  const percent = Math.round(lit * 100);
  const close = useCallback(() => {
    setOpen(false);
    button.current?.focus();
  }, []);

  return (
    <>
      <button
        ref={button}
        type="button"
        onClick={() => setOpen(true)}
        aria-haspopup="dialog"
        aria-label={`Tonight’s moon: ${moon.name.toLowerCase()}, ${percent}% lit`}
        style={{
          width: 44, height: 44, margin: '0 -6px 0 -10px', padding: 0, background: 'none', border: 0, cursor: 'pointer',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}
      >
        {icon ? (
          <img src={icon} alt="" width={32} height={32}
            style={{ display: 'block', transform: southern ? 'rotate(180deg)' : undefined }} />
        ) : (
          <span aria-hidden="true" style={{ width: 20, height: 20, borderRadius: '50%', background: 'var(--dim)' }} />
        )}
      </button>
      {open && <MoonView moon={moon} home={home} placeName={placeName} southern={southern} red={red} onClose={close} />}
    </>
  );
};

interface MoonViewProps extends MoonProps {
  onClose: () => void;
}

const MoonView: React.FC<MoonViewProps> = ({ moon, home, placeName, southern, red, onClose }) => {
  const canvas = useRef<HTMLCanvasElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const view = useRef({ yaw: 0, pitch: 0, drag: null as null | { x: number; y: number; yaw: number; pitch: number } });
  const wake = useRef<() => void>(() => undefined);
  const redRef = useRef(red);
  useEffect(() => { redRef.current = red; wake.current(); }, [red]);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const { lit, waning } = moon;

  useEffect(() => {
    closeButton.current?.focus({ preventScroll: true });
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    // On the window, so Escape works even after a drag has moved focus off the view.
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
      if (e.key === 'Tab') { e.preventDefault(); closeButton.current?.focus(); } // the only control
    };
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = overflow;
      window.removeEventListener('keydown', onKey);
    };
  }, [onClose]);

  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const still = prefersStill();
    const pixels = el.clientWidth * Math.min(window.devicePixelRatio || 1, 2);
    const urls = pixels > 1000 && maxTextureSize() >= 4096 ? MOON_IMAGES.large : MOON_IMAGES.medium;
    let raf = 0;
    let disposed = false;
    let dispose = () => undefined as void;

    loadMoonImages(urls)
      .then((images) => {
        if (disposed) return;
        const renderer = createMoon(el, images);
        if (!renderer) { setFailed(true); return; }
        dispose = () => renderer.dispose();
        setReady(true);
        const frame = (now: number) => {
          const v = view.current;
          if (!v.drag) {
            // Ease back to the face we see from Earth, with a slow sway like libration.
            const k = still ? 1 : 0.06;
            const ty = still ? 0 : 0.05 * Math.sin(now / 5200), tp = still ? 0 : 0.03 * Math.sin(now / 7300);
            v.yaw += (ty - v.yaw) * k;
            v.pitch += (tp - v.pitch) * k;
          }
          renderer.draw(v.yaw, v.pitch, { lit, waning, red: redRef.current });
          raf = still && !v.drag ? 0 : requestAnimationFrame(frame);
        };
        wake.current = () => { if (!raf) raf = requestAnimationFrame(frame); };
        raf = requestAnimationFrame(frame);
      })
      .catch(() => setFailed(true));

    return () => {
      disposed = true;
      cancelAnimationFrame(raf);
      dispose();
    };
  }, [lit, waning]);

  const turn = southern ? -1 : 1; // the canvas is flipped in the south, so drags flip too
  const onPointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const v = view.current;
    v.drag = { x: e.clientX, y: e.clientY, yaw: v.yaw, pitch: v.pitch };
    e.currentTarget.setPointerCapture(e.pointerId);
    wake.current();
  };
  const onPointerMove = (e: React.PointerEvent) => {
    const v = view.current;
    if (!v.drag) return;
    v.yaw = v.drag.yaw - turn * (e.clientX - v.drag.x) * 0.008;
    v.pitch = Math.max(-1.2, Math.min(1.2, v.drag.pitch - turn * (e.clientY - v.drag.y) * 0.008));
  };
  const onPointerUp = () => {
    if (!view.current.drag) return;
    view.current.drag = null;
    wake.current();
  };

  return (
    <div
      className="moon-view"
      role="dialog"
      aria-modal="true"
      aria-label="Tonight’s moon"
      onClick={onClose}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
    >
      <button ref={closeButton} type="button" className="quiet-button" onClick={onClose}
        style={{ position: 'absolute', top: 16, right: 20, padding: '0 8px', fontSize: 15 }}>
        Close
      </button>
      <canvas
        ref={canvas}
        className={`moon-canvas${ready ? ' ready' : ''}`}
        role="img"
        aria-label={`Tonight’s moon: ${moon.name.toLowerCase()}, ${Math.round(lit * 100)}% lit`}
        onClick={(e) => e.stopPropagation()}
        onPointerDown={onPointerDown}
        style={{ transform: southern ? 'rotate(180deg)' : undefined, display: failed ? 'none' : undefined }}
      />
      <div className="moon-text" onClick={(e) => e.stopPropagation()}>
        <p style={{ margin: 0, fontSize: 22, letterSpacing: '-0.01em' }}>{moon.name}</p>
        <p className="muted" style={{ margin: '8px 0 0', fontSize: 14 }}>
          {Math.round(lit * 100)}% lit
          {home && ` · Bortle ${home.bortle_scale}${home.estimated ? ' (estimated)' : ''} in ${placeName.split(',')[0]}`}
        </p>
      </div>
    </div>
  );
};
