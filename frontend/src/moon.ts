// A real 3D moon: a ray-traced sphere in one fragment shader, wrapped in the color map from
// NASA's Lunar Reconnaissance Orbiter, with relief and a true-scale ragged limb from its
// elevation map. Images: NASA's Scientific Visualization Studio, CGI Moon Kit (public domain).

const VERTEX = 'attribute vec2 p;varying vec2 v;void main(){v=p;gl_Position=vec4(p,0.,1.);}';

const FRAGMENT = `
precision highp float;
varying vec2 v;
uniform sampler2D uColor, uHeight;
uniform mat3 uRot;
uniform vec3 uSun;
uniform float uPx, uScale, uLit, uTexel, uRed;
const float PI = 3.14159265;
vec2 uvOf(vec3 d) { return vec2(atan(d.x, d.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(d.y, -1.0, 1.0)) / PI); }
void main() {
  vec2 q0 = v / uScale;
  float r0 = length(q0);
  // The edge follows real terrain at true scale: the 8-bit map spans about 20 km, 1.15% of the radius.
  vec2 dir = r0 > 0.0 ? q0 / r0 : vec2(1.0, 0.0);
  float limb = 1.0 + 0.0115 * (texture2D(uHeight, uvOf(normalize(uRot * vec3(dir, 0.0)))).r - 0.42);
  vec2 q = q0 / limb;
  float r = length(q);
  // A soft glow that fades to nothing well inside the canvas, so its square edge never shows.
  float halo = uLit * 0.16 * exp(-max(r - 1.0, 0.0) * 9.0) * step(1.0, r) * (1.0 - smoothstep(1.04, 1.18, r0));
  // Night mode: brightness only, in the same red as the page (#FF453A), so night vision keeps.
  vec3 red = vec3(1.0, 0.271, 0.227);
  if (r > 1.0 + 3.0 * uPx) { gl_FragColor = vec4(mix(vec3(0.86, 0.85, 0.80), 0.85 * red, uRed) * halo, halo); return; }
  vec3 nv = vec3(q, sqrt(max(0.0, 1.0 - r * r)));
  vec3 d = normalize(uRot * nv);
  vec2 uv = uvOf(d);
  vec3 alb = texture2D(uColor, uv).rgb;
  float hL = texture2D(uHeight, uv - vec2(uTexel, 0.0)).r, hR = texture2D(uHeight, uv + vec2(uTexel, 0.0)).r;
  float hN = texture2D(uHeight, uv - vec2(0.0, uTexel)).r, hS = texture2D(uHeight, uv + vec2(0.0, uTexel)).r;
  vec3 east = normalize(cross(vec3(0.0, 1.0, 0.0), d) + vec3(1e-5, 0.0, 0.0));
  vec3 north = cross(d, east);
  vec3 n = normalize(d - 9.0 * ((hR - hL) * east + (hN - hS) * north));
  // The sun is fixed to the moon, so turning it carries the phase along.
  vec3 L = uSun, V = uRot * vec3(0.0, 0.0, 1.0);
  float mu0 = max(dot(n, L), 0.0), mu = max(dot(n, V), 0.05);
  float shade = mix(mu0, 2.0 * mu0 / (mu0 + mu), 0.6) * smoothstep(-0.04, 0.08, dot(d, L));
  // Earthshine: the night side is faintly lit by sunlight reflected off the Earth.
  float earth = 0.085 * max(dot(n, vec3(0.0, 0.0, 1.0)), 0.0) + 0.014;
  vec3 col = alb * (1.18 * shade + earth * (1.0 - shade) * vec3(0.86, 0.93, 1.06));
  float a = 1.0 - smoothstep(1.0 - 1.5 * uPx, 1.0 + 0.5 * uPx, r);
  col = mix(col, dot(col, vec3(0.299, 0.587, 0.114)) * 1.25 * red, uRed);
  gl_FragColor = vec4(col * a + mix(vec3(0.86, 0.85, 0.80), 0.85 * red, uRed) * halo * (1.0 - a), a + halo * (1.0 - a));
}`;

export const MOON_IMAGES = {
  small: ['/moon/color-1k.jpg', '/moon/height-1k.jpg'],
  medium: ['/moon/color-2k.jpg', '/moon/height-1k.jpg'],
  large: ['/moon/color-4k.jpg', '/moon/height-1k.jpg'],
};

const cache = new Map<string, Promise<HTMLImageElement>>();
const loadImage = (url: string) => {
  if (!cache.has(url)) {
    cache.set(url, new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => { cache.delete(url); reject(new Error(`Could not load ${url}`)); };
      img.src = url;
    }));
  }
  return cache.get(url)!;
};
export const loadMoonImages = (urls: string[]) => Promise.all(urls.map(loadImage));

export interface MoonPhase {
  lit: number; // 0-1
  waning: boolean;
}

export interface MoonLook extends MoonPhase {
  red?: boolean; // night mode
}

export interface MoonRenderer {
  /** Draw the moon turned by yaw and pitch (radians); 0, 0 is the face we see from Earth. */
  draw(yaw: number, pitch: number, look: MoonLook): void;
  dispose(): void;
}

export const createMoon = (canvas: HTMLCanvasElement, images: HTMLImageElement[]): MoonRenderer | null => {
  const gl = canvas.getContext('webgl', { premultipliedAlpha: true, alpha: true, antialias: false });
  if (!gl) return null;
  const shader = (type: number, source: string) => {
    const s = gl.createShader(type)!;
    gl.shaderSource(s, source);
    gl.compileShader(s);
    return gl.getShaderParameter(s, gl.COMPILE_STATUS) ? s : null;
  };
  const vs = shader(gl.VERTEX_SHADER, VERTEX), fs = shader(gl.FRAGMENT_SHADER, FRAGMENT);
  if (!vs || !fs) return null;
  const program = gl.createProgram()!;
  gl.attachShader(program, vs);
  gl.attachShader(program, fs);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;
  gl.useProgram(program);

  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const position = gl.getAttribLocation(program, 'p');
  gl.enableVertexAttribArray(position);
  gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);

  images.forEach((img, i) => {
    gl.activeTexture(gl.TEXTURE0 + i);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  });
  const u = (name: string) => gl.getUniformLocation(program, name);
  gl.uniform1i(u('uColor'), 0);
  gl.uniform1i(u('uHeight'), 1);
  gl.uniform1f(u('uTexel'), 1 / images[1].width);

  const SCALE = 0.82; // the moon's radius as a share of the canvas; the rest is glow
  return {
    draw(yaw, pitch, { lit, waning, red }) {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = Math.round(canvas.clientWidth * dpr) || canvas.width;
      const h = Math.round(canvas.clientHeight * dpr) || canvas.height;
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      gl.viewport(0, 0, w, h);
      const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
      // R = Ry(yaw) * Rx(pitch), column-major.
      gl.uniformMatrix3fv(u('uRot'), false, [cy, 0, -sy, sy * sp, cp, cy * sp, sy * cp, -sp, cy * cp]);
      // The sun's angle from our line of sight gives the lit share; waxing moons are lit on the right.
      const alpha = Math.acos(Math.max(-1, Math.min(1, 2 * lit - 1)));
      gl.uniform3f(u('uSun'), (waning ? -1 : 1) * Math.sin(alpha), 0, Math.cos(alpha));
      gl.uniform1f(u('uScale'), SCALE);
      gl.uniform1f(u('uPx'), 2 / w / SCALE);
      gl.uniform1f(u('uLit'), 0.3 + 0.7 * lit);
      gl.uniform1f(u('uRed'), red ? 1 : 0);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    },
    dispose() {
      gl.getExtension('WEBGL_lose_context')?.loseContext();
    },
  };
};

/** Render the moon once into a still image (for the small icon), freeing the GL context after. */
export const moonSnapshot = async (size: number, look: MoonLook): Promise<string | null> => {
  const images = await loadMoonImages(MOON_IMAGES.small);
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  const moon = createMoon(canvas, images);
  if (!moon) return null;
  moon.draw(0, 0, look);
  const url = canvas.toDataURL('image/png');
  moon.dispose();
  return url;
};

const SYNODIC_DAYS = 29.530588853;
const KNOWN_NEW_MOON = Date.UTC(2000, 0, 6, 18, 14); // 2000-01-06 18:14 UTC

/** Tonight's phase from the date alone, for before the forecast arrives. Accurate to a percent or so. */
export const approximatePhase = (when = new Date()): MoonPhase & { name: string } => {
  const age = ((((when.getTime() - KNOWN_NEW_MOON) / 86400000) % SYNODIC_DAYS) + SYNODIC_DAYS) % SYNODIC_DAYS;
  const lunation = age / SYNODIC_DAYS;
  const lit = (1 - Math.cos(2 * Math.PI * lunation)) / 2;
  // Same buckets as the backend.
  const name = lunation < 0.03 || lunation > 0.97 ? 'New Moon'
    : lunation < 0.22 ? 'Waxing Crescent'
    : lunation < 0.28 ? 'First Quarter'
    : lunation < 0.47 ? 'Waxing Gibbous'
    : lunation < 0.53 ? 'Full Moon'
    : lunation < 0.72 ? 'Waning Gibbous'
    : lunation < 0.78 ? 'Last Quarter'
    : 'Waning Crescent';
  return { lit, waning: lunation > 0.5, name };
};
