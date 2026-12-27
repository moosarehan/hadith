// Abri: marbled paper, made the way it is made by hand.
// Pigments float on a bath in nested islands. A stylus is raked to and fro, then combs are drawn
// through. Every one of those movements has an exact inverse, so the colour of any point is found
// by undoing the movements in reverse order (after Lu, Jaffer et al., "Mathematical Marbling").

export function hash(text: string): number { let h = 2166136261; for (const c of text) { h ^= c.codePointAt(0) ?? 0; h = Math.imul(h, 16777619); } return (h >>> 0) || 1; }
const random = (s: number) => () => { s |= 0; s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };

// Pigments and how much of each is sprinkled: [colour, share]. The last one is lead white, used in thin veins.
type Pigment = readonly [colour: string, share: number];
type Paper = readonly [Pigment, Pigment, Pigment, Pigment, Pigment];
export type PaperName = 'madder' | 'soot' | 'moss' | 'ochre' | 'rose' | 'bone';
export const PAPERS: Record<PaperName, Paper> = {
  madder: [['#96281e', 34], ['#1d1815', 20], ['#c8963f', 17], ['#6d7d66', 13], ['#ece4d3', 9]],
  soot: [['#1f1b18', 34], ['#96281e', 22], ['#cbbfa8', 17], ['#b8893c', 12], ['#efe8d9', 9]],
  moss: [['#4b6451', 34], ['#1d1815', 20], ['#c8963f', 16], ['#96281e', 13], ['#ece4d3', 9]],
  ochre: [['#c18f39', 34], ['#1d1815', 18], ['#96281e', 18], ['#5c7260', 12], ['#f0e7d4', 9]],
  rose: [['#c08374', 34], ['#241b18', 18], ['#8a2a20', 18], ['#cda15a', 12], ['#f2e8da', 9]],
  bone: [['#d6ccb8', 34], ['#1d1815', 18], ['#96281e', 16], ['#7b8570', 14], ['#f4eee2', 9]],
};
export const COMBS = ['shawl', 'nonpareil', 'bouquet', 'nest', 'tide'] as const;
export type CombName = (typeof COMBS)[number];
/** What decides how a sheet looks. */
export interface Recipe { seed: number; paper: PaperName; comb: CombName }
export interface SheetOptions extends Partial<Recipe> { w?: number; h?: number; zoom?: number; shift?: number; made?: number; into?: HTMLCanvasElement | null }
type Stroke = [kind: number, angle: number, spacing: number, pull: number, softness: number, phase: number, cx: number, cy: number];

export function recipe(seed: number, comb: CombName, ratio = .76, tall = 1): Stroke[] {
  const r = random(seed), combs: Stroke[] = [];
  // [kind, angle, spacing, pull, softness, phase, cx, cy]
  const line = (deg: number, gap: number, pull: number, soft: number, ph = r()) => combs.push([0, deg * Math.PI / 180, gap, pull, soft, ph, 0, 0]);
  const sway = (deg: number, amp: number, len: number, ph = r()) => combs.push([1, deg * Math.PI / 180, amp, len, 0, ph, 0, 0]);
  const curl = (x: number, y: number, size: number, turn: number) => combs.push([2, 0, size, turn, .05, 0, x, y]);
  sway(90, .010, .45);
  if (comb === 'shawl') { line(90, .040, .062, .0075); sway(0, .020, .46); }
  if (comb === 'nonpareil') { line(90, .0205, .046, .0036); sway(0, .003, .8); }
  if (comb === 'bouquet') { line(90, .0215, .046, .0038); line(90, .125, .085, .016, .25); line(-90, .125, .085, .016, .75); }
  if (comb === 'nest') { line(90, .030, .044, .0052); 
    if (tall === 1) for (let i = 0; i < 5; i++) curl((i % 2 ? .24 + r() * .12 : .64 + r() * .12) * ratio, .07 + (i + .3 + r() * .4) / 5.4, .064 + r() * .02, (.62 + r() * .3) * (i % 2 ? 1 : -1));
    else { const n = Math.min(7, Math.round(ratio / .23)); for (let i = 0; i < n; i++) curl((i + .32 + r() * .36) / n * ratio, (i % 2 ? .30 : .68) * tall, .064 + r() * .02, (.62 + r() * .3) * (i % 2 ? 1 : -1)); } }
  if (comb === 'tide') { line(90, .0205, .046, .0036); sway(0, .030, .21); }
  return combs;
}

const VS = `#version 300 es
in vec2 p; void main(){ gl_Position = vec4(p, 0., 1.); }`;
const FS = `#version 300 es
precision highp float; out vec4 o;
uniform vec4 A[10]; uniform vec4 B[10]; uniform int nC; uniform vec3 K[5]; uniform vec2 R; uniform float Z, S, I, V, Q[10]; uniform sampler2D L;
float h2(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float vn(vec2 p){ vec2 i = floor(p), f = p - i; f = f*f*f*(f*(f*6.-15.)+10.); return mix(mix(h2(i),h2(i+vec2(1,0)),f.x), mix(h2(i+vec2(0,1)),h2(i+vec2(1,1)),f.x), f.y); }
void main(){
  vec2 size = vec2(R.x / R.y, 1.) * Z, P = vec2(gl_FragCoord.x, R.y - gl_FragCoord.y) / R * size + vec2(S, 0.);
  for (int j = 0; j < 10; j++) { int i = nC - 1 - j; if (i < 0) break; vec4 a = A[i], b = B[i]; float k = Q[i]; vec2 M = vec2(cos(a.y), sin(a.y)), N = vec2(-M.y, M.x);   // k: how far the comb has travelled
    if (a.x < .5) { float s = a.z, d = abs(fract(dot(P, N) / s + b.y) - .5) * s, t = min(dot((P - vec2(S, 0.)) / size - .5, M) + .5, 1.); P -= M * a.w * exp2(-d / b.x) * smoothstep(0., .15, k * 1.15 - t); }
    else if (a.x < 1.5) P -= M * k * a.z * sin(6.2832 * (dot(P, N) / a.w + b.y));
    else { vec2 q = P - b.zw; float l = length(q) / a.z, t = -k * a.w * 3.4 * exp(-l * l * .756) * (1.2 - l * .3333), c = cos(t), s = sin(t); P = b.zw + mat2(c, s, -s, c) * q; } }
  // nested islands of pigment, drawn out sideways by the stylus
  vec2 q = P + vec2(I * 3.7, I * 1.9), g = gl_FragCoord.xy * .5;
  float v = vn(q * vec2(1.7, 10.)) * .56 + vn(q * vec2(3.9, 21.) + 11.) * .30 + vn(q * vec2(8., 44.) + 23.) * .14;
  vec2 e = textureLod(L, vec2(clamp((v - .5) * 1.25 * V + .5, .002, .998), .5), 0.).xy; int hit = int(e.x * 6.375 + .5);
  vec3 c = K[hit]; c *= 1. + (vn(P * vec2(7., 15.) + float(hit) * 7.) - .5) * .20;                       // pigment thins as it spreads
  c = mix(c, K[4], .24 * smoothstep(.35, .0, e.y));                                                       // the pale line where two colours meet
  c += (h2(floor(g * 2.)) - .5) * .05 + (vn(g * vec2(.09, .5)) - .5) * .03; c = mix(c, K[4], step(.9975, h2(floor(g / 1.6) + 9.)) * .45);   // grain, fibres, specks the pigment missed
  o = vec4(c, 1.);
}`;

interface Bench { gl: WebGL2RenderingContext; board: HTMLCanvasElement; U: (name: string) => WebGLUniformLocation | null }
let bench: Bench | null = null;
function setup(): Bench | null {
  const board = document.createElement('canvas'), gl = board.getContext('webgl2', { preserveDrawingBuffer: true, antialias: false }); if (!gl) return null;
  const sh = (t: number, s: string) => { const x = gl.createShader(t); if (!x) throw Error('no shader'); gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(x) ?? 'shader'); return x; };
  const p = gl.createProgram(); gl.attachShader(p, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(p) ?? 'program'); gl.useProgram(p);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); const a = gl.getAttribLocation(p, 'p'); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]] as const) gl.texParameteri(gl.TEXTURE_2D, k, v);
  return { gl, board, U: n => gl.getUniformLocation(p, n) };
}
const rgb = (h: string) => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);

// The order the pigments were laid down, as a strip of bands: which colour, and how near its edge.
function layers(gl: WebGL2RenderingContext, seed: number, pots: Paper, n = 44) {
  const r = random(seed ^ 0x51ab), N = 2048, data = new Uint8Array(N * 4), sum = pots.reduce((a, p) => a + p[1], 0), run: [number, number][] = []; let was = -1;
  for (let i = 0; i < n; i++) { let c: number; do { let x = r() * sum; c = 0; while ((x -= (pots[c] as Pigment)[1]) > 0) c++; } while (c === was); was = c; run.push([c, c === 4 ? .35 + r() * .3 : c === 0 ? .9 + r() * 1.3 : .5 + r() * 1.1]); }
  const total = run.reduce((a, b) => a + b[1], 0); let at = 0;
  for (const [c, wide] of run) { const a = Math.round(at / total * N), b = Math.round((at += wide) / total * N); for (let i = a; i < b; i++) { data[i * 4] = c * 40; data[i * 4 + 1] = Math.min(255, Math.min(i - a, b - 1 - i) / 9 * 255); data[i * 4 + 3] = 255; } }
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, N, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, data);
}

// Without WebGL2: the same pigments in simple combed rows.
function plain(g: CanvasRenderingContext2D, w: number, h: number, K: Paper, seed: number) {
  const r = random(seed), gap = Math.max(12, Math.min(w, h) / 13), up = gap * .95; g.fillStyle = K[0][0]; g.fillRect(0, 0, w, h);
  for (let y = -up, c = 0; y < h + up; y += gap * (.12 + r() * .34)) { c = (c + 1 + (r() * 4 | 0)) % 5; g.fillStyle = (K[c] as Pigment)[0]; g.beginPath(); g.moveTo(0, h + up); for (let x = 0, sway = r() * .2; x < w + gap; x += gap) { const d = Math.sin(x / w * 5 + sway) * gap * .7; g.lineTo(x, y + up + d); g.quadraticCurveTo(x + gap / 2, y - up * .6 + d, x + gap, y + up + d); } g.lineTo(w + gap, h + up); g.fill(); }
  return g.canvas;
}

// Returns a new 2D canvas holding a sheet of marbled paper.
// zoom < 1 cuts a smaller piece; made (0 to 1) stops part way through the making; into reuses a canvas.
export function sheet({ seed = 1, w = 760, h = 1000, paper = 'madder', comb = 'shawl', zoom = 1, shift = 0, made = 1, into = null }: SheetOptions): HTMLCanvasElement {
  const c = into || document.createElement('canvas'); if (c.width !== w || c.height !== h) { c.width = w; c.height = h; } const g = c.getContext('2d'), K = PAPERS[paper]; if (!g) return c;
  try { bench ??= setup(); } catch { bench = null; }
  if (!bench || bench.gl.isContextLost()) { bench = null; return plain(g, w, h, K, seed); }
  const { gl, board, U } = bench;
  const combs = recipe(seed, comb, Math.max(zoom === 1 ? .76 : 0, w / h * zoom), zoom), n = combs.length, ease = (x: number) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
  const x = Math.max(w, h) > 2048 ? 1 : 2, bw = w * x, bh = h * x; // drawn at double size, so halving it smooths the edges
  if (board.width !== bw || board.height !== bh) { board.width = bw; board.height = bh; } gl.viewport(0, 0, bw, bh); layers(gl, seed, K);
  gl.uniform4fv(U('A'), combs.flatMap(k => k.slice(0, 4))); gl.uniform4fv(U('B'), combs.flatMap(k => k.slice(4))); gl.uniform1i(U('nC'), combs.length);
  gl.uniform3fv(U('K'), K.flatMap(k => rgb(k[0]))); gl.uniform2f(U('R'), bw, bh); gl.uniform1f(U('Z'), zoom); gl.uniform1f(U('S'), shift); gl.uniform1f(U('I'), (seed % 977) / 31);
  gl.uniform1f(U('V'), ease(made / .34)); gl.uniform1fv(U('Q'), combs.map((_, i) => made >= 1 ? 1 : ease((made - .26) / .74 * (n + .6) / 1.6 - i / 1.6)));
  gl.drawArrays(gl.TRIANGLES, 0, 3); g.imageSmoothingQuality = 'high'; g.drawImage(board, 0, 0, w, h); return c;
}
