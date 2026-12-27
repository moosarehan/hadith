// The book, in daylight, from the design prototype (design/prototype/scene.js). Only types were added.
// Everything here is procedural: no models, photographs or HDR files.
//
// Black goatskin with a blind-tooled cover (pressed, not gilded), red-stained page edges, and
// marbled "abri" paper inside. The sun comes through a jali, the pierced stone screen.
// An Arabic or Urdu book is bound on the RIGHT, so the cover opens to the right and the first
// page is on the left. x = 0 is the gutter, y is up, z runs down the page.
import * as THREE from 'three'; // written for and tested with three 0.188.0
import { sheet, type CombName, type PaperName, type SheetOptions } from '@/scene/marble';

type Point = [number, number];
type Corners = [Point, Point, Point, Point];
type Context = CanvasRenderingContext2D;
type Lit = THREE.MeshLambertMaterial | THREE.MeshPhongMaterial;
type Shader = THREE.WebGLProgramParametersWithUniforms;

export interface PageLayout { vw: number; vh: number; w: number; h: number; left: number; top: number; m: { o: number; g: number; t: number; b: number }; phone: boolean; both: boolean; side: boolean; short: boolean }
/** Where the pages are on the screen, as corners from the top left, clockwise. `box` holds the volumes. */
export interface Quads { box: false | [number, number, number, number][]; left: Corners; right: Corners; plate: Corners }
export interface Volume { n: number; seed: number; paper: PaperName; comb: CombName; label: HTMLCanvasElement }
export interface SceneOptions { night: boolean; still: boolean; step?: number | undefined; fine?: boolean | undefined }
export interface SceneState { intro: number; turn: number; dive: number; shelf: number; pick: number; px: number; py: number; tx: number; ty: number; lx: number; lz: number; mx: number; my: number; still: boolean; idle?: ReturnType<typeof setTimeout> | undefined }
type Moving = 'intro' | 'turn' | 'dive' | 'shelf' | 'pick';
interface Piece { kind: 'star' | 'petal' | 'dart' | 'small' | 'leaf'; pts: Point[]; at: number; a?: number }
interface Tween { key: Moving; a: number; b: number; dur: number; t: number; done: () => void }
interface VolumeData { t: number; s: THREE.Mesh<THREE.PlaneGeometry, THREE.MeshBasicMaterial>; up: number; v: number; turn: number; x: number; row: number }
type Attribute = THREE.BufferAttribute;
const attribute = (g: THREE.BufferGeometry, name: string) => g.getAttribute(name) as Attribute;
const uvOf = (g: THREE.BufferGeometry) => attribute(g, 'uv');
type Leaf = THREE.Mesh<THREE.PlaneGeometry, Lit>;
type Path = (g: Context) => void;
interface Pose { p: THREE.Vector3; q: THREE.Quaternion }
type VolumeGroup = THREE.Group & { userData: VolumeData };
interface Parts { page: Leaf; leaves: [Leaf, Leaf, Leaf]; cover: THREE.Group; front: THREE.Group; lining: THREE.Mesh; plate: THREE.Mesh<THREE.BoxGeometry, THREE.MeshPhongMaterial>; strip: THREE.Group; flap: THREE.Group; a1: Shade; a2: Shade; pw: number; ph: number }
type Shade = THREE.Mesh<THREE.PlaneGeometry, THREE.MeshBasicMaterial>;
export type Book = ReturnType<typeof createScene>;


const H = 10, T = .8, BOARD = .13, FOV = 28;
const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const span = (t: number, a: number, b: number) => clamp((t - a) / (b - a));
const io = (k: number) => k < .5 ? 4 * k ** 3 : 1 - ((-2 * k + 2) ** 3) / 2;
const out = (k: number) => 1 - (1 - k) ** 4;
const soft = (k: number) => k * k * (3 - 2 * k);
const lerp = (a: number, b: number, k: number) => a + (b - a) * k;
// a heavy board coming to rest: lands, lifts a hair, settles
const settle = (k: number) => k < .82 ? io(k / .82) : 1 - .012 * Math.sin((k - .82) / .18 * Math.PI);
export const INTRO = 5.2;

const THEME = {
  day: { desk: '#d0cfcb', page: '#fafbfb', ink: '#161514', line: '#161514', red: '#a3231c', leather: '#191715', label: '#f3f2ee', sun: '#fffbf5', power: 2.4, sky: '#f4f4f2', ground: '#b4b3ae', fill: 2.05, room: .5, glow: 0 },
  night: { desk: '#565451', page: '#262321', ink: '#ece6db', line: '#8f877b', red: '#d9705c', leather: '#151311', label: '#efe9dd', sun: '#ffeedb', power: 1.45, sky: '#a5a5a6', ground: '#33312f', fill: .95, room: .25, glow: .18 },
};

// ---------- where the page sits on screen ----------
export function layout(vw: number, vh: number): PageLayout {
  // a phone held sideways gets a wide, album-shaped book instead of a tall one
  const short = vh < 560, phone = vw < 640 || short, head = phone ? 60 : 72, foot = phone ? 14 : 36;
  const h = Math.min(vh - head - foot, 980); let w = short ? Math.min(h * 1.75, vw - 120) : Math.min(h * .76, vw - 28);
  if (!short && vw < 2 * w + 48 && vw > 1.7 * w + 48) w = (vw - 48) / 2; // a little narrower, so the whole spread fits
  const both = !short && vw >= 2 * w + 48, side = vw > vh * 1.15;
  const flap = both ? clamp(vw / 2 - w - 52, 0, (1.33 + 4.3 * w / h) * h / 20) : 0; // on a wide screen, centre the whole binding, open flap included
  const left = both ? vw / 2 - w + flap : Math.min(24, (vw - w) / 2) + (short ? (vw - w) / 3 : 0);
  const m = short ? { o: .03, g: .06, t: .05, b: .05 } : phone ? { o: .045, g: .075, t: .032, b: .032 } : { o: .075, g: .115, t: .058, b: .058 };
  return { vw, vh, w, h, left, top: head + (vh - head - foot - h) / 2, m, phone, both, side, short };
}

// ---------- soft sunlight: shadows are crisp at the contact and blur with distance ----------
// Written for weak laptop graphics: 8 looks to find what is in the way, 12 more only inside a soft edge.
const SUN = { near: 8, far: 116, angle: .40 };
const disc = (n: number) => `vec2[${n}](` + Array.from({ length: n }, (_, i) => { const r = Math.sqrt((i + .5) / n), t = i * 2.39996323; return `vec2(${(r * Math.cos(t)).toFixed(4)},${(r * Math.sin(t)).toFixed(4)})`; }).join(',') + ')';
{
  const C = THREE.ShaderChunk, k = 'shadowmap_pars_fragment', at = C[k].lastIndexOf('float getShadow( sampler2D shadowMap'), read = 'float depth = textureLod( shadowMap, shadowCoord.xy, 0.0 ).r;', tm = 'vec3 CustomToneMapping( vec3 color ) { return color; }';
  // This edits three's own shader text, so it depends on the version. If three is upgraded and the text
  // changes, fail loudly here instead of quietly losing the soft shadows.
  if (!C[k].includes('sunlit') && !(at > 0 && C[k].includes(read) && C.tonemapping_pars_fragment.includes(tm))) throw new Error('scene.js: the shader text of this three.js version is different. See "Upgrading three" in DESIGN.md.');
  if (!C[k].includes('sunlit')) C[k] = (C[k].slice(0, at) + `
  const vec2 LOOK[8] = ${disc(8)}; const vec2 EDGE[12] = ${disc(12)};
  uniform vec4 zone;
  float sunDepth(float d){ return ${(SUN.near * SUN.far).toFixed(1)} / (${SUN.far.toFixed(1)} - d * ${(SUN.far - SUN.near).toFixed(1)}); }
  float sunlit(sampler2D m, vec3 c, float k){
    vec3 dx = dFdx(c), dy = dFdy(c); float D = dx.x * dy.y - dx.y * dy.x;
    vec2 g = abs(D) < 1e-12 ? vec2(0.) : clamp(vec2(dy.y * dx.z - dx.y * dy.z, dx.x * dy.z - dy.x * dx.z) / D, -.6, .6);
    if (c.x < zone.x || c.y < zone.y || c.x > zone.z || c.y > zone.w) return 1.;                       // nothing stands between here and the sun
    float a = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(.06711056, .00583715)))) * 6.2832, s = 0., n = 0., ref = c.z - .00016; vec2 q = vec2(cos(a), sin(a)); mat2 turn = mat2(q.x, q.y, -q.y, q.x);
    for (int i = 0; i < 8; i++) { vec2 o = turn * LOOK[i] * .0095 * k; float d = textureLod(m, c.xy + o, 0.).r, b = step(d, ref + dot(g, o)); s += b * sunDepth(d); n += b; }
    if (n < .5) return 1.;
    float w = clamp((sunDepth(c.z) - s / n) * .00165 * k, .0005, .0095), l = 0.;
    for (int i = 0; i < 12; i++) { vec2 o = turn * EDGE[i] * w; l += step(ref + dot(g, o), textureLod(m, c.xy + o, 0.).r); }
    return l / 12.;
  }
  ` + C[k].slice(at)).replace(read, 'return mix( 1.0, sunlit( shadowMap, shadowCoord.xyz, shadowRadius ), shadowIntensity ); ' + read);
  // colours stay as painted; only the brightest tenth is eased, so white paper never burns out
  C.tonemapping_pars_fragment = C.tonemapping_pars_fragment.replace(tm, 'vec3 CustomToneMapping( vec3 color ) { color *= toneMappingExposure; float p = max( color.r, max( color.g, color.b ) ); if ( p < .86 ) return color; float e = 1. - .0196 / ( p - .72 ); return mix( color * e / p, vec3( e ), 1. - 1. / ( .15 * ( p - e ) + 1. ) ); }');
}

// ---------- small drawing helpers ----------
/** An entry that is known to be there. */
const nth = <V,>(list: ArrayLike<V>, i: number): V => { const v = list[i]; if (v === undefined) throw new RangeError(`nothing at ${i}`); return v; };
const isMesh = (o: THREE.Object3D): o is THREE.Mesh => (o as THREE.Mesh).isMesh;
const pen = (c: HTMLCanvasElement): Context => { const g = c.getContext('2d'); if (!g) throw new Error('no 2D canvas'); return g; };
const canvas = (w: number, h: number) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; };
let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;

function grain(size = 256, n = 700) { // goatskin: wrapped cellular noise, so it tiles
  const pts = Array.from({ length: n }, () => [rnd() * size, rnd() * size] as Point), c = canvas(size, size), g = pen(c), im = g.createImageData(size, size);
  const cell = 16, grid = new Map<string, Point[]>(), nc = size / cell;
  pts.forEach(p => { const k = (p[0] / cell | 0) + ',' + (p[1] / cell | 0); grid.set(k, [...(grid.get(k) || []), p]); });
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    let a = 1e9, b = 1e9; const cx = x / cell | 0, cy = y / cell | 0;
    for (let i = -1; i < 2; i++) for (let j = -1; j < 2; j++) for (const p of grid.get((cx + i + nc) % nc + ',' + (cy + j + nc) % nc) || []) {
      let dx = Math.abs(p[0] - x), dy = Math.abs(p[1] - y); if (dx > size / 2) dx = size - dx; if (dy > size / 2) dy = size - dy;
      const d = Math.hypot(dx, dy); if (d < a) { b = a; a = d; } else if (d < b) b = d;
    }
    const v = 150 + 75 * clamp((b - a) / 4.4) - 12 * rnd(), o = (y * size + x) * 4; im.data[o] = im.data[o + 1] = im.data[o + 2] = v; im.data[o + 3] = 255;
  }
  g.putImageData(im, 0, 0); return c;
}
function stone(size = 1024) { // honed limestone: faint clouds, fossils and pits
  const c = canvas(size, size), g = pen(c); g.fillStyle = '#fff'; g.fillRect(0, 0, size, size);
  const wrap = (f: () => void) => { for (const x of [-size, 0, size]) for (const y of [-size, 0, size]) { g.save(); g.translate(x, y); f(); g.restore(); } };
  for (let i = 0; i < 60; i++) { const x = rnd() * size, y = rnd() * size, r = 60 + rnd() * 220, d = rnd() > .5; wrap(() => { const a = g.createRadialGradient(x, y, 0, x, y, r); a.addColorStop(0, d ? 'rgba(90,80,66,.05)' : 'rgba(255,255,255,.10)'); a.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = a; g.fillRect(x - r, y - r, 2 * r, 2 * r); }); }
  for (let i = 0; i < 2600; i++) { const x = rnd() * size, y = rnd() * size, r = .5 + rnd() ** 3 * 3; g.fillStyle = rnd() > .45 ? `rgba(70,62,52,${.06 + rnd() * .14})` : `rgba(255,255,255,${.15 + rnd() * .2})`; g.beginPath(); g.ellipse(x, y, r * (1 + rnd() * 1.6), r, rnd() * 3, 0, 7); g.fill(); }
  g.lineWidth = 1; for (let i = 0; i < 120; i++) { const x = rnd() * size, y = rnd() * size, a = rnd() * 6.3, l = 6 + rnd() * 16; g.strokeStyle = 'rgba(80,72,60,.10)'; g.beginPath(); g.arc(x, y, l, a, a + .6 + rnd()); g.stroke(); }
  return c;
}

const pol = (r: number, deg: number): Point => [r * Math.cos(deg * Math.PI / 180), r * Math.sin(deg * Math.PI / 180)];
const star = (r: number, k = .765, n = 8, off = 0): Point[] => Array.from({ length: n * 2 }, (_, i) => pol(i % 2 ? r * k : r, off + i * 180 / n));
function inset(p: Point[], d: number): Point[] { // inset a convex, counter-clockwise polygon
  const n = p.length, L = p.map((a, i) => { const b = nth(p, (i + 1) % n), l = Math.hypot(b[0] - a[0], b[1] - a[1]), nx = -(b[1] - a[1]) / l, ny = (b[0] - a[0]) / l; return [nx, ny, nx * a[0] + ny * a[1] + d] as const; });
  return L.map((l, i) => { const k = nth(L, (i + n - 1) % n), D = k[0] * l[1] - k[1] * l[0]; return [(k[2] * l[1] - k[1] * l[2]) / D, (k[0] * l[2] - k[2] * l[0]) / D]; });
}
// The eight-fold rosette, as a list of flat pieces.
export function rosette(): Piece[] {
  const P: Piece[] = [{ kind: 'star', pts: star(.93), at: 0 }];
  for (let i = 0; i < 8; i++) {
    const a = i * 45;
    P.push({ kind: 'petal', at: 1 + i * .12, a: a + 22.5, pts: inset([pol(.765, a + 22.5), pol(1, a + 45), pol(1.78, a + 39), pol(2.3, a + 22.5), pol(1.78, a + 6), pol(1, a)].reverse(), .045) });
    P.push({ kind: 'dart', at: 2 + i * .12, a, pts: inset([pol(1.06, a), pol(1.74, a + 5.2), pol(2.3, a), pol(1.74, a - 5.2)], .03) });
    P.push({ kind: 'small', at: 3 + i * .12, a, pts: star(.43, .765, 8, a).map(([x, y]) => { const c = pol(2.79, a); return [x + c[0], y + c[1]]; }) });
    P.push({ kind: 'leaf', at: 3 + i * .12, a: a + 22.5, pts: inset([pol(2.32, a + 22.5), pol(2.5, a + 11.5), pol(3.0, a + 13.2), pol(3.22, a + 22.5), pol(3.0, a + 31.8), pol(2.5, a + 33.5)], .035) });
  }
  return P;
}

// The six volumes, in the order they are usually listed. Thickness follows the number of hadiths.
export const PLATE = { w: 3.8, h: 4.7 };

export function createScene(el: HTMLCanvasElement, opts: SceneOptions) {
  const R = new THREE.WebGLRenderer({ canvas: el, antialias: true, powerPreference: 'high-performance' });
  R.outputColorSpace = THREE.SRGBColorSpace; R.toneMapping = THREE.CustomToneMapping;
  R.shadowMap.enabled = true; R.shadowMap.type = THREE.BasicShadowMap; R.shadowMap.autoUpdate = false; // sampled by sunlit() above; redrawn only when something moves
  const aniso = R.capabilities.getMaxAnisotropy(), small = Math.min(innerWidth, innerHeight) < 640;
  const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(FOV, 1, .5, 160);
  let making = false; const trash: THREE.Texture[] = [];
  const tex = (c: HTMLCanvasElement, srgb = false) => { const t = new THREE.CanvasTexture(c); t.anisotropy = Math.min(aniso, 6); if (srgb) t.colorSpace = THREE.SRGBColorSpace; if (making) trash.push(t); return t; };
  let night = opts.night, Q = THEME[night ? 'night' : 'day'];

  // ---------- sunlight through the jali ----------
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2)), flat = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1), stageQ = new THREE.Scene(); stageQ.add(quad); quad.frustumCulled = false;
  const pass = <U extends Record<string, THREE.IUniform>>(frag: string, uniforms: U) => Object.assign(new THREE.ShaderMaterial({ uniforms, depthTest: false, depthWrite: false, toneMapped: false, vertexShader: 'varying vec2 u; void main(){ u = uv; gl_Position = vec4(position.xy, 0., 1.); }', fragmentShader: 'varying vec2 u;\n' + frag }), { uniforms });
  const blit = (mat: THREE.Material, to: THREE.WebGLRenderTarget) => { const t = R.getRenderTarget(); quad.material = mat; R.setRenderTarget(to); R.render(stageQ, flat); R.setRenderTarget(t); };
  const gobo = new THREE.WebGLRenderTarget(768, 768, { depthBuffer: false, generateMipmaps: false });
  const jali = pass(`uniform float open, base, soft_, tile, tan_, feather, plane; uniform vec2 shift, mid, half_; uniform vec3 at, f, r, up;
    float box(vec2 p, float a){ p = abs(p); return max(p.x, p.y) - a; }
    void main(){
      vec2 p = (u - .5) * tile + shift, q = fract(p) - .5; const float k = .70710678;
      float s = min(box(q, .3536), box(mat2(k, k, -k, k) * q, .3536));                       // eight-pointed star
      float bar = abs(s);                                                                    // stone between star and cross
      float spoke = min(min(abs(q.x), abs(q.y)), min(abs(q.x + q.y), abs(q.x - q.y)) * k);   // eight ribs inside the star
      float hub = abs(length(q) - .085);
      float l = smoothstep(.040 - soft_, .040 + soft_, bar);
      if (s < 0.) l = min(l, max(smoothstep(.013 - soft_ * .8, .013 + soft_ * .8, spoke), 0.));
      l = min(l, smoothstep(.016 - soft_ * .7, .016 + soft_ * .7, hub)); if (length(q) < .085) l = max(l, smoothstep(.0, .03, .085 - length(q)));
      // where this ray lands on the book, so the light over the text can be kept clear
      vec3 d = f + ((u.x - .5) * r + (u.y - .5) * up) * 2. * tan_, P = at + d * (plane - at.y) / d.y;
      vec2 e = abs(P.xz - mid) - half_; float clear = open * smoothstep(feather, -.1, length(max(e, 0.)) + min(max(e.x, e.y), 0.));
      l = mix(max(l, base), 1., clear); gl_FragColor = vec4(vec3(l), 1.); }`, { open: { value: 0 }, base: { value: 0 }, soft_: { value: .03 }, tile: { value: 13 }, shift: { value: new THREE.Vector2() }, tan_: { value: Math.tan(SUN.angle) }, feather: { value: 3 }, plane: { value: T }, mid: { value: new THREE.Vector2() }, half_: { value: new THREE.Vector2() }, at: { value: new THREE.Vector3() }, f: { value: new THREE.Vector3() }, r: { value: new THREE.Vector3() }, up: { value: new THREE.Vector3() } });

  const sun = new THREE.SpotLight(Q.sun, Q.power, 0, SUN.angle, .25, 0); sun.castShadow = true; sun.map = gobo.texture;
  sun.shadow.mapSize.setScalar(small ? 1024 : 1536); sun.shadow.camera.near = SUN.near; sun.shadow.camera.far = SUN.far; sun.shadow.bias = 0; sun.shadow.normalBias = .02;
  const sky = new THREE.HemisphereLight(Q.sky, Q.ground, Q.fill); scene.add(sun, sun.target, sky);

  // ---------- materials ----------
// Only four kinds of lit material, so a slow machine has little to compile and little to shade.
  const dab = (v: string) => { const c = canvas(4, 4), g = pen(c); g.fillStyle = v; g.fillRect(0, 0, 4, 4); return c; }, WHITE = tex(dab('#fff'), true), FULL = tex(dab('#fff')), MATTE = tex(dab('#8c8c8c')), SMOOTH = tex(dab('#808080')), STILL = { value: tex(dab('#000')) };
  const zone = { value: new THREE.Vector4(0, 0, 1, 1) }, zoned = (s: Shader) => { s.uniforms.zone = zone; };
  const sheetOf = (map: THREE.Texture | null, o: THREE.MeshLambertMaterialParameters = {}) => { const m = new THREE.MeshLambertMaterial({ map, emissive: '#000', emissiveMap: map, side: THREE.DoubleSide, ...o }); m.onBeforeCompile = zoned; m.customProgramCacheKey = () => 'sheet'; return m; }; // stone, pages, page edges
  const printed = (map: THREE.Texture, flow: { value: THREE.Texture } = STILL, o: THREE.MeshPhongMaterialParameters = {}) => { const m = new THREE.MeshPhongMaterial({ map, specular: '#1d1c1a', shininess: 24, side: THREE.DoubleSide, ...o }); // marbled paper and labels, faintly burnished
    m.onBeforeCompile = s => { zoned(s); s.uniforms.flow = flow; s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nuniform sampler2D flow;').replace('#include <map_fragment>', 'diffuseColor *= texture2D(map, clamp(vMapUv + texture2D(flow, vMapUv).xy, .003, .997));'); }; m.customProgramCacheKey = () => 'printed'; return m; };
  const G = grain(), grainTex = (r: number) => { const t = tex(G); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(r, r); return t; };
  const skins: THREE.MeshPhongMaterial[] = [], room = { value: 1 }; // everything covered in black goatskin
  const gloss = (s: Shader) => { zoned(s); s.uniforms.room = room; s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nuniform float room;').replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
    { vec3 e = normalize(vViewPosition), r = inverseTransformDirection(reflect(-e, normal), viewMatrix);                       // a tall window and a pale ceiling, mirrored in the leather
      reflectedLight.indirectSpecular += room * specularStrength * (.045 + .955 * pow(1. - saturate(dot(normal, e)), 5.)) * (4.2 * pow(saturate(dot(r, vec3(-.755, .503, -.419))), 9.) + .62 * saturate(r.y)); }`); };
  const hide = (o: THREE.MeshPhongMaterialParameters = {}, dyed = true) => { const m = new THREE.MeshPhongMaterial({ color: Q.leather, map: WHITE, specularMap: FULL, bumpMap: SMOOTH, bumpScale: 1.3, specular: '#42403d', shininess: 14, ...o }); m.onBeforeCompile = gloss; m.customProgramCacheKey = () => 'hide'; m.userData.book = making; if (dyed) skins.push(m); return m; };
  const skin = (rep = 1, o: THREE.MeshPhongMaterialParameters = {}) => hide({ bumpMap: grainTex(rep), specularMap: MATTE, ...o });
  const GRAIN = 2.3; // one repeat of the skin, in scene units
  function cut<G extends THREE.BoxGeometry | THREE.CylinderGeometry>(g: G, keep: number[] = []): G { // scale a part's texture coordinates to its real size
    const u = uvOf(g), set = (i: number, a: number, b: number) => u.setXY(i, u.getX(i) * a / GRAIN, u.getY(i) * b / GRAIN);
    if (g instanceof THREE.BoxGeometry) { const { width: w, height: h, depth: d } = g.parameters, f: Point[] = [[d, h], [d, h], [w, d], [w, d], [w, h], [w, h]]; for (let i = 0; i < 24; i++) if (!keep.includes(i / 4 | 0)) set(i, ...nth(f, i / 4 | 0)); }
    else for (let i = 0; i < u.count; i++) set(i, g.parameters.thetaLength * g.parameters.radiusTop, g.parameters.height);
    return g; }
  const burnish = hide({ shininess: 42, specular: '#4a4642' }); // edges rubbed smooth
  const lacquer = hide({ color: '#a51f17', shininess: 160, specular: '#ffffff' }, false);
  const deskTex = tex(stone(), true); deskTex.wrapS = deskTex.wrapT = THREE.RepeatWrapping; deskTex.repeat.set(9, 9);
  const deskMat = sheetOf(deskTex, { color: Q.desk });
  const desk = new THREE.Mesh(new THREE.PlaneGeometry(160, 160), deskMat); desk.rotation.x = -Math.PI / 2; desk.position.y = -BOARD; desk.receiveShadow = true; scene.add(desk); // never casts
  const ec = canvas(8, 256), eg = pen(ec); for (let i = 0; i < 256; i++) { const v = rnd(); eg.fillStyle = `rgb(${134 + v * 50 | 0},${28 + v * 22 | 0},${22 + v * 18 | 0})`; eg.fillRect(0, i, 8, 1); } // leaf edges, stained red
  const edgeTex = tex(ec, true); edgeTex.wrapS = edgeTex.wrapT = THREE.RepeatWrapping; edgeTex.repeat.set(1, 1.25); const edgeMat = sheetOf(edgeTex);
  const aoC = canvas(256, 256), ag = pen(aoC); ag.filter = 'blur(15px)'; ag.fillStyle = '#000'; ag.fillRect(46, 46, 164, 164); const aoTex = tex(aoC);
  const ao = () => { const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: aoTex, transparent: true, opacity: .5, depthWrite: false, toneMapped: false })); m.rotation.x = -Math.PI / 2; m.renderOrder = 1; return m; };

  let L: PageLayout, W: number, book: THREE.Group | undefined, parts: Parts;
  const S: SceneState = { intro: 0, turn: 0, dive: 0, shelf: 0, pick: 0, px: 0, py: 0, tx: 0, ty: 0, lx: 0, lz: 0, mx: 0, my: 0, still: opts.still };

  // ---------- the marbled lining, which can be combed with the pointer ----------
  const rt = () => new THREE.WebGLRenderTarget(256, 336, { type: THREE.HalfFloatType, depthBuffer: false, generateMipmaps: false });
  let flowA = rt(), flowB = rt(), stirred = 0; const flowU = { value: flowA.texture };
  const comb = pass(`uniform sampler2D prev; uniform vec2 a, b, v; uniform float r, asp, keep;
    void main(){ vec2 s = vec2(asp, 1.), p = u * s, A = a * s, d = b * s - A; float t = clamp(dot(p - A, d) / max(dot(d, d), 1e-9), 0., 1.), l = length(p - A - d * t);
      vec2 e = min(u, 1. - u); vec2 m = v * exp(-l * l / (r * r)) * smoothstep(0., .10, min(e.x * asp, e.y));   // the paint is held still at the edges of the sheet
      gl_FragColor = vec4((texture2D(prev, u - m).xy - m) * keep, 0., 1.); }`, { prev: { value: null as THREE.Texture | null }, a: { value: new THREE.Vector2() }, b: { value: new THREE.Vector2() }, v: { value: new THREE.Vector2() }, r: { value: .045 }, asp: { value: .76 }, keep: { value: 1 } });
  function pull(a: THREE.Vector2, b: THREE.Vector2, keep = 1) { const c = comb.uniforms; c.prev.value = flowA.texture; c.a.value.copy(a); c.b.value.copy(b); c.v.value.set((b.x - a.x) * .82, (b.y - a.y) * .82); c.keep.value = keep; blit(comb, flowB); [flowA, flowB] = [flowB, flowA]; flowU.value = flowA.texture; }
  const wipe = () => { const t = R.getRenderTarget(); for (const f of [flowA, flowB]) { R.setRenderTarget(f); R.setClearColor(0x000000, 1); R.clear(); } R.setRenderTarget(t); stirred = 0; };
  const marbled = (o: SheetOptions, live: boolean) => printed(tex(sheet(o), true), live ? flowU : STILL);

  // ---------- blind tooling: the same lines pressed into colour, gloss and relief ----------
  function board() {
    const k = 170, w = Math.round(W * k), h = H * k, cs = [canvas(w, h), canvas(w, h), canvas(w, h)] as const, [col, gl, bp] = cs.map(pen) as [Context, Context, Context];
    col.fillStyle = '#fff'; col.fillRect(0, 0, w, h); gl.fillStyle = '#8c8c8c'; gl.fillRect(0, 0, w, h);
    for (let i = 0; i < 50; i++) { const x = rnd() * w, y = rnd() * h, r = 80 + rnd() * 260, d = rnd() > .5; for (const [g, s] of [[col, d ? 'rgba(0,0,0,.16)' : 'rgba(255,255,255,.2)'], [gl, d ? 'rgba(90,90,90,.3)' : 'rgba(215,215,215,.25)']] as const) { const a = g.createRadialGradient(x, y, 0, x, y, r); a.addColorStop(0, s); a.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = a; g.fillRect(x - r, y - r, 2 * r, 2 * r); } }
    bp.fillStyle = bp.createPattern(G, 'repeat') ?? '#808080'; bp.fillRect(0, 0, w, h);
    const line = (path: Path, lw: number, deep = 1) => { for (const [g, s] of [[col, 'rgba(0,0,0,.34)'], [gl, '#dadada'], [bp, `rgb(${120 - 104 * deep | 0},${120 - 104 * deep | 0},${120 - 104 * deep | 0})`]] as const) { g.strokeStyle = s; g.lineWidth = lw; g.lineJoin = 'round'; g.beginPath(); path(g); g.stroke(); } };
    const press = (path: Path) => { for (const [g, s] of [[col, 'rgba(0,0,0,.28)'], [gl, '#cfcfcf'], [bp, '#3c3c3c']] as const) { g.fillStyle = s; g.beginPath(); path(g); g.fill(); } };
    const poly = (p: Point[], cx: number, cy: number, s: number) => (g: Context) => { p.forEach(([x, y], i) => g[i ? 'lineTo' : 'moveTo'](cx + x * s, cy + y * s)); g.closePath(); };
    const rect = (d: number) => (g: Context) => g.rect(d, d, w - 2 * d, h - 2 * d);
    line(rect(34), 9); line(rect(50), 3, .7); line(rect(136), 3, .7); line(rect(152), 8);
    const bw = 93, nx = Math.round((w - 2 * bw) / 66), ny = Math.round((h - 2 * bw) / 66), one = (x: number, y: number) => { press(poly(star(25, .765), x, y, 1)); for (const [g, s] of [[col, 'rgba(255,255,255,.12)'], [bp, '#c8c8c8']] as const) { g.fillStyle = s; g.beginPath(); poly(star(11, .7), x, y, 1)(g); g.fill(); } };
    for (let i = 0; i <= nx; i++) { const x = bw + i * (w - 2 * bw) / nx; one(x, bw); one(x, h - bw); }
    for (let j = 1; j < ny; j++) { const y = bw + j * (h - 2 * bw) / ny; one(bw, y); one(w - bw, y); }
    for (const [sx, sy] of [[1, 1], [-1, 1], [1, -1], [-1, -1]] as const) { // corner pieces: a quarter of the same rosette
      const ox = sx > 0 ? 152 : w - 152, oy = sy > 0 ? 152 : h - 152, q = 70;
      for (const g of [col, gl, bp]) { g.save(); g.beginPath(); g.rect(Math.min(ox, ox + sx * 320), Math.min(oy, oy + sy * 320), 320, 320); g.clip(); }
      for (const p of rosette()) if (p.kind !== 'small') { if (p.kind === 'dart' || p.kind === 'star') press(poly(p.pts, ox, oy, q)); else line(poly(p.pts, ox, oy, q), 4); }
      line(g => g.arc(ox, oy, 3.42 * q, 0, 7), 6); line(g => g.arc(ox, oy, 3.62 * q, 0, 7), 2.5, .7); for (const g of [col, gl, bp]) g.restore();
    }
    return hide({ map: tex(cs[0], true), specularMap: tex(cs[1]), bumpMap: tex(cs[2]), bumpScale: 2.6 });
  }

  function medallion(scale: number) {
    const g = new THREE.Group(); g.scale.setScalar(scale); const cap = skin(.55, { shininess: 22, specular: '#4d4842', specularMap: FULL, bumpScale: .8 });
    for (const p of rosette()) {
      const s = new THREE.Shape(p.pts.map(([x, y]) => new THREE.Vector2(x, y))); if (p.kind === 'star') s.holes.push(new THREE.Path().absarc(0, 0, .5, 0, Math.PI * 2, true));
      const m = new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: .03, bevelEnabled: true, bevelSize: .035, bevelThickness: .035, bevelSegments: 3, curveSegments: 40 }), [cap, burnish]);
      const c = p.pts.reduce((a, b) => [a[0] + b[0] / p.pts.length, a[1] + b[1] / p.pts.length], [0, 0]); m.userData = { ...p, c, tx: (rnd() - .5) * .07, ty: (rnd() - .5) * .07 }; g.add(m);
    }
    const ring = new THREE.Mesh(new THREE.TorusGeometry(3.42, .04, 8, 120), burnish); ring.userData = { ring: 1 }; g.add(ring);
    const one = new THREE.SphereGeometry(.05, 10, 8).toNonIndexed(), N = 72, nv = attribute(one, 'position').count, all = new THREE.BufferGeometry(); // a ring of beads, as one piece
    for (const k of ['position', 'normal', 'uv']) { const src = attribute(one, k), d = new Float32Array(src.array.length * N); for (let i = 0; i < N; i++) { d.set(src.array, i * src.array.length); if (k === 'position') { const [x, y] = pol(3.62, i * 360 / N); for (let j = 0; j < nv; j++) { const o = (i * nv + j) * 3; d[o] = nth(d, o) + x; d[o + 1] = nth(d, o + 1) + y; } } } all.setAttribute(k, new THREE.BufferAttribute(d, src.itemSize)); }
    const beads = new THREE.Mesh(all, burnish); beads.userData = { ring: 1 }; g.add(beads);
    // the circle and the dot: empty until the copy has been checked
    const circle = new THREE.Mesh(new THREE.TorusGeometry(.36, .038, 12, 64), burnish); circle.userData = { circle: 1 }; circle.position.z = .02; g.add(circle);
    const dot = new THREE.Mesh(new THREE.SphereGeometry(.19, 32, 20), lacquer); dot.scale.z = .5; dot.userData = { dot: 1 }; g.add(dot);
    return g;
  }

  // ---------- paper ----------
  function paper() {
    const s = 1500 / H, w = Math.round(W * s), h = 1500, c = canvas(w, h), g = pen(c); g.fillStyle = Q.page; g.fillRect(0, 0, w, h);
    if (night) for (let i = 0; i < 40; i++) { const x = rnd() * w, y = rnd() * h, r = 120 + rnd() * 320, a = g.createRadialGradient(x, y, 0, x, y, r); a.addColorStop(0, rnd() > .5 ? 'rgba(255,240,220,.018)' : 'rgba(0,0,0,.06)'); a.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = a; g.fillRect(0, 0, w, h); }
    g.lineWidth = 1; for (let i = 0; i < 1100; i++) { const x = rnd() * w, y = rnd() * h, a = rnd() * 6.3, l = 6 + rnd() * 20; g.strokeStyle = night ? 'rgba(255,240,220,.022)' : 'rgba(90,76,56,.035)'; g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(x + Math.cos(a) * l, y + Math.sin(a) * l, x + Math.cos(a + .6) * l * 1.6, y + Math.sin(a + .6) * l * 1.6); g.stroke(); }
    // the jadwal: the ruled frame round the text of a fine manuscript
    const { m } = L, x0 = m.o * w, x1 = w - m.g * w, y0 = m.t * h, y1 = h - m.b * h, r = (d: number, lw: number, col: string) => { g.strokeStyle = col; g.lineWidth = lw; g.strokeRect(x0 - d, y0 - d, x1 - x0 + 2 * d, y1 - y0 + 2 * d); };
    r(12, 1.6, Q.line); r(5, 4.2, Q.line); r(-2, 1.7, Q.red);
    pageMat.map?.dispose(); for (const m of [pageMat, leafMat]) { m.map = m.emissiveMap = pageMat === m ? tex(c, true) : pageMat.map; m.emissive.set('#fff'); m.emissiveIntensity = Q.glow; } return pageMat;
  }
  const pageMat = sheetOf(null), leafMat = sheetOf(null);
  const top = (d: number) => T - .34 * Math.exp(-d / .42) + .05 * Math.sin(clamp(d / W) * Math.PI); // page height at distance d from the gutter
  const NX = 44;
  function leafMesh(mat: Lit): Leaf { const m: Leaf = new THREE.Mesh(new THREE.PlaneGeometry(1, 1, NX, 1), mat); m.castShadow = m.receiveShadow = true; m.frustumCulled = false; m.userData.p = -1; return m; }
  function bend(m: Leaf, p: number, lift = 0, bow = 1) { // p 0: lying on the left. p 1: lying on the open cover
    if (m.userData.p === p) return; m.userData.p = p; m.castShadow = p > .01 && p < .995;
    const pos = attribute(m.geometry, 'position'), uv = uvOf(m.geometry), A = Math.PI * p, lead = (1.5 * Math.sin(Math.PI * p) * Math.cos(Math.PI * p) + .35 * Math.sin(Math.PI * p)) * bow;
    let x = 0, y = top(0) + lift; const hz = H / 2 - .14, du = (W - .06) / NX, slope = Math.asin((T + BOARD) / (W + .2)), rest = soft(span(p, .8, 1));
    for (let i = 0; i <= NX; i++) {
      const u = i / NX, a = clamp(A + lead * (u - .25), 0, Math.PI + slope); if (i) { x -= Math.cos(a) * du; y += Math.sin(a) * du; }
      const floor = x <= 0 ? top(-x) + .012 + lift : T - x * Math.tan(slope) + .05 + .1 * (1 - Math.exp(-x / .6)), yy = Math.max(lerp(y, floor, rest), floor); if (p === 0 || p === 1) y = floor;
      for (const [row, z] of [[0, -hz], [1, hz]] as const) { const k = row * (NX + 1) + i; pos.setXYZ(k, x, yy, z); uv.setXY(k, 1 - u, 1 - row); }
    }
    pos.needsUpdate = uv.needsUpdate = true; m.geometry.computeVertexNormals();
  }

  function build() {
    if (book) { scene.remove(book); book.traverse(o => { if (isMesh(o)) o.geometry.dispose(); }); trash.splice(0).forEach(t => t.dispose()); skins.splice(0, skins.length, ...skins.filter(m => !m.userData.book)); } making = true;
    const group = new THREE.Group(); book = group; scene.add(group);
    const ov = .14, bw = W + ov, bh = H + .1, add = <O extends THREE.Object3D>(o: O, p: THREE.Object3D = group): O => (o.traverse(m => { if (isMesh(m)) m.castShadow = m.receiveShadow = true; }), p.add(o), o);
    const outer = board(), inside = skin(1);
    const boardMesh = (topM: THREE.Material, botM: THREE.Material) => new THREE.Mesh(cut(new THREE.BoxGeometry(bw, BOARD, bh), [topM === outer ? 2 : 3]), [burnish, burnish, topM, botM, burnish, burnish]);
    const back = add(boardMesh(inside, outer)); back.position.set(-bw / 2 + .02, -BOARD / 2, 0);
    const spine = add(new THREE.Mesh(cut(new THREE.CylinderGeometry((T + 2 * BOARD) / 2, (T + 2 * BOARD) / 2, bh, 24, 1, false, 0, Math.PI)), inside)); spine.rotation.set(Math.PI / 2, 0, 0); spine.scale.x = .32; spine.position.set(0, T / 2, 0);
    add(new THREE.Mesh(new THREE.BoxGeometry(.05, T + 2 * BOARD - .02, bh), inside)).position.set(0, T / 2, 0); // the back of the spine
    // text block with red-stained edges
    const sh = new THREE.Shape(); sh.moveTo(0, 0); for (let i = 0; i <= 40; i++) { const d = (W - .06) * i / 40; sh.lineTo(-d, top(d)); } sh.lineTo(-W + .06, 0); sh.closePath();
    const block = add(new THREE.Mesh(new THREE.ExtrudeGeometry(sh, { depth: H - .28, bevelEnabled: false }), edgeMat)); block.position.z = -(H - .28) / 2;
    const page = leafMesh(paper()); add(page); bend(page, 0); page.castShadow = false;
    const leaves = [0, 1, 2].map(i => { const m = leafMesh(leafMat); add(m); bend(m, 0, .012 * (i + 1)); return m; }) as [Leaf, Leaf, Leaf];
    const cover = new THREE.Group(); cover.position.set(0, T + .02, 0); group.add(cover);
    const cm = add(boardMesh(outer, inside), cover); cm.position.set(-bw / 2 + .02, BOARD / 2, 0);
    const front = add(medallion(Math.min(W / 7.6, 1) * .8), cover); front.rotation.x = -Math.PI / 2; front.position.set(-bw / 2 + .02, BOARD, 0);
    // lining: marbled paper pasted inside the turned-in leather
    const pw = bw - .62, ph = bh - .62, asp = pw / ph, art = { seed: 21, paper: 'moss', comb: 'nest' } as const;
    const lining = add(new THREE.Mesh(new THREE.PlaneGeometry(pw, ph), marbled({ ...art, w: Math.round(1500 * asp), h: 1500 }, true)), cover); lining.rotation.set(Math.PI / 2, 0, 0); lining.scale.x = -1; lining.position.set(-bw / 2 + .02, -.006, 0); lining.castShadow = false; comb.uniforms.asp.value = asp;
    const plate = add(new THREE.Mesh(new THREE.BoxGeometry(PLATE.w, .012, PLATE.h), printed(WHITE, STILL, { color: Q.label })), cover); plate.position.set(-bw / 2 + .02, -.016, 0); plate.rotation.y = .022;
    // the lisan: the pointed flap that folds over the fore-edge, lined with the same paper
    const strip = new THREE.Group(); strip.position.set(-W - .14, -BOARD + .04, 0); group.add(strip);
    const sl = T + 2 * BOARD + .13, sm = add(new THREE.Mesh(cut(new THREE.BoxGeometry(sl, .06, bh)), inside), strip); sm.position.x = -sl / 2;
    const flap = new THREE.Group(); flap.position.x = -sl; strip.add(flap);
    const fw = W * .43, five = (d: number) => [[-d * .2, -bh / 2 + d], [-fw * .5 - d * .1, -bh / 2 + d], [-fw + d * 1.2, 0], [-fw * .5 - d * .1, bh / 2 - d], [-d * .2, bh / 2 - d]].map(p => new THREE.Vector2(...p));
    const fm = add(new THREE.Mesh(new THREE.ExtrudeGeometry(new THREE.Shape(five(0)), { depth: .05, bevelEnabled: true, bevelSize: .02, bevelThickness: .02, bevelSegments: 2 }), [skin(1 / GRAIN), burnish]), flap); fm.rotation.x = Math.PI / 2; fm.position.y = .03;
    const fl = new THREE.ShapeGeometry(new THREE.Shape(five(.3))), fp = attribute(fl, 'position'), fu = uvOf(fl); for (let i = 0; i < fp.count; i++) fu.setXY(i, -fp.getX(i) / pw * 1.0, fp.getY(i) / ph + .5);
    const flm = add(new THREE.Mesh(fl, marbled({ ...art, seed: art.seed + 5, w: 760, h: 1000 }, false)), flap); flm.rotation.x = Math.PI / 2; flm.position.y = .054; flm.castShadow = false;
    const ridge = (d: number, r: number) => { const p = five(d), g = new THREE.Group(); p.forEach((a, i) => { const b = nth(p, (i + 1) % 5), l = a.distanceTo(b), m = new THREE.Mesh(new THREE.BoxGeometry(l + r, .02, r), burnish); m.position.set((a.x + b.x) / 2, 0, (a.y + b.y) / 2); m.rotation.y = -Math.atan2(b.y - a.y, b.x - a.x); g.add(m); }); return g; };
    for (const [d, r] of [[.26, .06], [.4, .022]] as const) add(ridge(d, r), flap).position.y = -.045;
    const fs = add(new THREE.Mesh(new THREE.ExtrudeGeometry(new THREE.Shape(star(.62).map(p => new THREE.Vector2(...p))), { depth: .02, bevelSize: .03, bevelThickness: .03, bevelSegments: 2 }), [skin(.5, { shininess: 22, specular: '#4d4842', specularMap: FULL }), burnish]), flap); fs.rotation.x = Math.PI / 2; fs.position.set(-fw * .52, -.04, 0);
    const a1 = ao(), a2 = ao(); a1.position.set(-W / 2 - .1, -BOARD + .012, .06); a1.scale.set((W + .4) * 1.56, (H + .4) * 1.56, 1); a2.position.set(W / 2, -BOARD + .014, .06); a2.scale.set((W + .1) * 1.56, (H + .1) * 1.56, 1); group.add(a1, a2);
    parts = { page, leaves, cover, front, lining, plate, strip, flap, a1, a2, pw, ph }; making = false;
  }

  // ---------- the six volumes, laid on the stone further down the desk ----------
  const FAR = new THREE.Vector3(0, 0, 46), VW = 4.5, VH = 6.4, BD = .1; let shelf: THREE.Group | null = null, hot = -1, pick = 0, back = false; const vols: VolumeGroup[] = [], labels: [THREE.MeshPhongMaterial, string, string][] = [];
  const camS: Pose = { p: new THREE.Vector3(), q: new THREE.Quaternion() }, camP = { p: new THREE.Vector3(), q: new THREE.Quaternion() };
  async function volumes(list: readonly Volume[]) {
    if (shelf) return; shelf = new THREE.Group(); shelf.position.copy(FAR); shelf.position.y = -BOARD; scene.add(shelf);
    const cloth = skin(1), clothX = skin(1 / GRAIN), white = printed(WHITE, STILL, { color: Q.label }); labels.push([white, THEME.day.label, THEME.night.label]);
    const add = <M extends THREE.Material | THREE.Material[]>(g: THREE.Object3D, geo: THREE.BufferGeometry, mat: M, x: number, y: number, z: number) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = m.receiveShadow = true; g.add(m); return m; };
    for (const b of list) {
      const g = new THREE.Group() as VolumeGroup, t = b.n / 7583 * 1.55, y = t + 2 * BD; shelf.add(g);
      add(g, new THREE.BoxGeometry(VW - .12, t, VH - .26), edgeMat, .04, BD + t / 2, 0); add(g, new THREE.BoxGeometry(.05, y, VH), cloth, VW / 2 - .02, y / 2, 0); add(g, cut(new THREE.BoxGeometry(VW, BD, VH)), cloth, 0, BD / 2, 0);
      const top = printed(tex(sheet({ seed: b.seed, paper: b.paper, comb: b.comb, w: 640, h: 910 }), true));
      add(g, cut(new THREE.BoxGeometry(VW, BD, VH), [2]), [cloth, cloth, top, cloth, cloth, cloth], 0, y - BD / 2, 0);
      const sp = add(g, cut(new THREE.CylinderGeometry(y / 2, y / 2, VH, 20, 1, false, 0, Math.PI)), cloth, VW / 2 - .02, y / 2, 0); sp.rotation.x = Math.PI / 2; sp.scale.x = .34;
      add(g, cut(new THREE.BoxGeometry(VW * .2, .03, VH + .02)), cloth, VW / 2 - VW * .1, y + .006, 0); add(g, new THREE.BoxGeometry(.035, .012, VH), cloth, VW * .3 + .12, y + .024, 0);
      for (const k of [-1, 1]) { const c = 1.0, s = new THREE.Shape(([[0, 0], [c, 0], [0, c]] as Point[]).map(q => new THREE.Vector2(...q))), m = add(g, new THREE.ExtrudeGeometry(s, { depth: .03, bevelEnabled: false }), clothX, -VW / 2 - .005, y + .02, k * (VH / 2 + .005)); m.rotation.x = Math.PI / 2; if (k > 0) m.scale.y = -1; }
      const lm = printed(tex(b.label, true), STILL, { color: night ? '#efe9dd' : '#fff' }); labels.push([lm, '#ffffff', '#efe9dd']); add(g, new THREE.BoxGeometry(2.1, .014, 2.8), [white, white, lm, white, white, white], -VW * .1, y + .006, 0).rotation.y = (rnd() - .5) * .03;
      const s = ao(); s.position.y = .012; s.scale.set((VW + .3) * 1.56, (VH + .3) * 1.56, 1); s.material.opacity = .42; g.add(s); g.userData = { t: y, s, up: 0, v: 0, turn: (rnd() - .5) * .05, x: 0, row: 0 }; vols.push(g); shelf.visible = false; await new Promise(r => setTimeout(r, 16));
    }
    arrange();
  }
  function arrange() { // one long row on a desk screen, two columns on a phone
    const { vw, vh } = L, tan = Math.tan(FOV * Math.PI / 360), above = L.short ? 100 : L.phone ? 112 : 196, below = L.phone ? 24 : 48, aw = vw - (L.phone ? 24 : 190), ah = vh - above - below, capW = L.phone ? 132 : 150, capH = L.phone ? 62 : 70;
    // one row, two or three: whichever makes the volumes largest while their names still fit underneath
    const plan = (cols: number) => { const rows = 6 / cols, tilt = rows === 1 ? .66 : .32; let cw = 5.15, cap = 1.9, D = 20; for (let i = 0; i < 6; i++) { const wpp = 2 * D * tan / vh; cw = Math.max(5.15, capW * wpp); cap = Math.max(1.2, capH * wpp) + .55; D = Math.max((cols * cw - .3) * vh / (aw * 2 * tan), rows * (VH + cap) * Math.cos(tilt) * vh / (ah * 2 * tan)); } return { cols, rows, tilt, cw, cap, D }; };
    const { cols, rows, tilt, cw, cap, D } = [6, 3, 2].map(plan).sort((a, b) => a.D * (a.rows === 1 && vw > vh * 1.45 ? .7 : 1) - b.D * (b.rows === 1 && vw > vh * 1.45 ? .7 : 1))[0] as ReturnType<typeof plan>, ch = VH + cap;
    vols.forEach((g, i) => { const c = i % cols, r = i / cols | 0; g.userData.row = r; g.position.x = g.userData.x = ((back ? cols - 1 - c : c) - (cols - 1) / 2) * cw; g.position.z = (r - (rows - 1) / 2) * ch - cap / 2 + .3; });
    const aim = (o: Pose, x: number, y: number, z: number, a: number, d: number, sx: number, sy: number) => { // look at a point, but show it at (sx, sy) on screen
      const f = new THREE.Vector3(0, -Math.cos(a), -Math.sin(a)), u = new THREE.Vector3(0, Math.sin(a), -Math.cos(a)), k = 2 * d * tan / vh; o.p.set(x, y, z).addScaledVector(f, -d).addScaledVector(u, (sy - vh / 2) * k); o.p.x -= (sx - vw / 2) * k; o.q.setFromEuler(new THREE.Euler(-Math.PI / 2 + a, 0, 0)); };
    aim(camS, FAR.x, .5, FAR.z, tilt, D, vw / 2, above + ah / 2);
    const g = vols[pick]; if (g) aim(camP, FAR.x + g.userData.x, g.userData.t, FAR.z + g.position.z, .30, VH / (L.side ? .60 : L.phone ? .36 : .42) / (2 * tan), L.side ? vw * (back ? .69 : .31) : vw / 2, L.side ? vh * (L.short ? .56 : .52) : vh * (L.phone ? .27 : .30));
  }

  // ---------- poses ----------
  const camA = { p: new THREE.Vector3(), q: new THREE.Quaternion() }, camB = { p: new THREE.Vector3(), q: new THREE.Quaternion() }, camC = new THREE.Vector3(), tmp = new THREE.Vector3();
  function cameras() {
    const { vw, vh, h, left, top: ty } = L, tan = Math.tan(FOV * Math.PI / 360), wpp = H / h, D = T + H * vh / (2 * h * tan);
    camB.p.set(-W + (vw / 2 - left) * wpp, D, -(ty + h / 2 - vh / 2) * wpp); camB.q.setFromEuler(new THREE.Euler(-Math.PI / 2, 0, 0));
    const asp = vw / vh, dist = asp > 1 ? 23 : 23 * clamp(1 / asp, 1, 1.52), c = new THREE.Vector3(-W / 2 - (asp > 1 ? .3 : .75), .2, .2);
    camA.p.set(.30, .66, .72).normalize().multiplyScalar(dist).add(c); camA.q.setFromRotationMatrix(new THREE.Matrix4().lookAt(camA.p, c, new THREE.Vector3(0, 1, 0))); camC.set(-W / 2 - .1, T + 3.2, 0);
  }
  const v = new THREE.Vector3(), qx = new THREE.Quaternion(), qz = new THREE.Quaternion(), X = new THREE.Vector3(1, 0, 0), Z = new THREE.Vector3(0, 0, 1), Y = new THREE.Vector3(0, 1, 0);
  const was: { moved?: string; lit?: string } = {}, ray0 = { f: new THREE.Vector3(), r: new THREE.Vector3(), u: new THREE.Vector3() };
  function pose() {
    const t = S.intro, dawn = soft(span(t, 0, 1.1)), near = span(t, 4.4, INTRO);
    // the star assembles from the centre outwards; the dot is the last thing to land
    const hit = span(t, 1.62, 1.92), land = hit < 1 ? 1 - hit * hit : 0, knock = Math.sin(span(t, 1.92, 2.3) * Math.PI) * (1 - span(t, 1.92, 2.3));
    for (const m of parts.front.children) {
      const u = m.userData; if (u.ring) { m.position.z = .02; m.scale.setScalar(lerp(.6, 1, out(span(t, 1.1, 1.9)))); m.visible = t > 1.1; continue; }
      if (u.dot) { m.position.z = .05 + land * 5; m.visible = t > 1.62; continue; } if (u.circle) { m.visible = t > .7; m.scale.setScalar(lerp(.2, 1, out(span(t, .7, 1.4)))); continue; }
      const k = out(span(t, .15 + u.at * .16, 1.0 + u.at * .2)), far = 1 - k, [cx, cy] = u.c;
      m.position.set(cx * far * .55, cy * far * .55, far * (2.6 + u.at * .5) + knock * .05 * Math.max(0, 1 - u.at / 3.6)); m.rotation.set(u.tx * k, u.ty * k, far * (u.kind === 'petal' ? .5 : -.7));
    }
    parts.strip.rotation.z = -Math.PI / 2 * (1 - io(span(t, 2.45, 3.35))); parts.flap.rotation.z = -Math.PI / 2 * (1 - io(span(t, 2.2, 3.2)));
    const slope = Math.asin((T + BOARD) / (W + .2)), c = settle(span(t, 2.85, 4.45)); parts.cover.rotation.z = -(Math.PI + slope) * c;
    parts.page.visible = c > .01; for (const m of parts.leaves) m.visible = c > .01;
    parts.a2.material.opacity = .42 * soft(span(c, .72, 1)); parts.a1.material.opacity = .5;
    const flick = (a: number, b: number, k: number) => k * Math.sin(Math.PI * io(span(t, a, b))), on = S.turn > 0;
    bend(parts.leaves[0], on ? io(S.turn) : flick(3.1, 4.9, .40), .036); bend(parts.leaves[1], on ? 0 : flick(3.22, 4.95, .26), .024); bend(parts.leaves[2], on ? 0 : flick(3.3, 4.9, .13), .012);
    leafMat.emissiveIntensity = Q.glow + (night ? .06 : .16) * Math.sin(Math.PI * Math.max(...parts.leaves.map(m => m.userData.p)));
    // camera
    const k = io(span(t, 2.9, INTRO)), d = io(S.dive); cam.position.lerpVectors(camA.p, camB.p, k); cam.position.y += Math.sin(k * Math.PI) * 1.2; cam.quaternion.slerpQuaternions(camA.q, camB.q, k);
    cam.position.x += (1 - k) * .5 * Math.sin(t * .55); cam.position.z += (1 - k) * (1 - out(span(t, 0, 2.8))) * 1.6;
    if (k > 0 && !S.still) { const a = .026 * near * (1 - d); v.set(-W / 2, T, 0); cam.position.sub(v); qx.setFromAxisAngle(X, S.py * a); qz.setFromAxisAngle(Z, -S.px * a); cam.position.applyQuaternion(qx).applyQuaternion(qz).add(v); cam.quaternion.premultiply(qx).premultiply(qz); }
    if (d > 0) cam.position.lerp(camC, d);
    const sh = io(S.shelf); if (sh > 0) { const pk = io(S.pick); v.lerpVectors(camS.p, camP.p, pk); qx.slerpQuaternions(camS.q, camP.q, pk); cam.position.lerp(v, sh); cam.position.y += Math.sin(sh * Math.PI) * 5; cam.quaternion.slerp(qx, sh);
      cam.position.x += S.px * .35 * sh * (1 - pk * .5); cam.position.z += S.py * .22 * sh;
      const chosen = vols[pick]?.userData ?? { row: 0, x: 0 }; vols.forEach((g, i) => { const u = g.userData, on = Math.max(u.up, i === pick ? pk : 0), r0 = u.row === chosen.row; g.position.x = u.x + (i === pick ? 0 : (r0 ? Math.sign(u.x - chosen.x) : Math.sign(u.x) || 1) * (9 + Math.max(0, L.vw / L.vh - 1.6) * 6) * pk); g.position.y = .75 * on; g.rotation.set(.10 * u.up * (1 - pk), u.turn * (1 - on), .03 * u.up * (1 - pk)); u.s.material.opacity = .42 * (1 - .6 * on); u.s.position.y = .012 - g.position.y; }); }
    if (shelf) shelf.visible = sh > 0; if (book) book.visible = sh < 1;
    // the morning: the sun climbs while the book opens; afterwards the lattice drifts a little with the pointer
    const rise = out(span(t, 0, 4.6)), az = lerp(-2.55, -2.13, rise), up = lerp(.50, 1.02, rise), far = lerp(38, 64, sh), cx = lerp(-W / 2, 0, soft(span(t, 2.8, 5))), cz = FAR.z * sh;
    sun.target.position.set(cx, 0, cz); sun.position.set(cx + Math.cos(az) * Math.cos(up) * far, Math.sin(up) * far, cz + Math.sin(az) * Math.cos(up) * far);
    sun.intensity = Q.power * lerp(.12, 1, dawn); sky.intensity = Q.fill * lerp(.32, 1, dawn); room.value = Q.room * lerp(.35, 1, dawn);
    const moved = [t, S.turn, sh, S.pick, W, vols.length, ...vols.map(g => g.userData.up)].join(), lit = [t, sh, night, W, (S.lx * near).toFixed(3), (S.lz * near).toFixed(3)].join();
    ray0.f.copy(sun.target.position).sub(sun.position).normalize(); ray0.r.crossVectors(ray0.f, Y).normalize(); ray0.u.crossVectors(ray0.r, ray0.f);
    if (moved !== was.moved) { was.moved = moved; R.shadowMap.needsUpdate = true;
      const Bx: number[] | null = sh > 0 && sh < 1 ? null : sh ? [-19, 19, -BOARD, 2.6, FAR.z - 13, FAR.z + 13] : [-W - 4.2, t > 2.8 ? W + .8 : .6, -BOARD, t < 1.7 ? 4.6 : t < 2.2 ? 1.4 : t < 4.6 || S.turn > 0 ? W + 1.5 : 1.5, -H / 2 - .3, H / 2 + .3]; // everything that can cast a shadow now
      if (!Bx) zone.value.set(0, 0, 1, 1); else { zone.value.set(9, 9, -9, -9); for (let i = 0; i < 8; i++) { tmp.set(nth(Bx, i & 1), nth(Bx, 2 + (i >> 1 & 1)), nth(Bx, 4 + (i >> 2))).sub(sun.position); const k = 2 * Math.tan(SUN.angle) * tmp.dot(ray0.f), a = tmp.dot(ray0.r) / k + .5, b = tmp.dot(ray0.u) / k + .5, q = zone.value; q.x = Math.min(q.x, a - .012); q.y = Math.min(q.y, b - .012); q.z = Math.max(q.z, a + .012); q.w = Math.max(q.w, b + .012); } } }
    if (lit === was.lit) return; was.lit = lit;
    const j = jali.uniforms, o = soft(span(t, 3.0, INTRO)); j.shift.value.set(S.lx * .34 * near, S.lz * .26 * near); j.open.value = lerp(.82, .94, o); j.feather.value = lerp(3.4, 1.5, o); j.base.value = lerp(lerp(0, night ? .74 : .64, o), night ? .62 : .46, sh); j.tile.value = lerp(13, 21, sh); sun.shadow.radius = 38 / far;
    j.mid.value.set(-W / 2, 0); j.half_.value.set(lerp(1.3, W / 2 - .1, o), lerp(1.3, H / 2 - .1, o));
    j.at.value.copy(sun.position); j.f.value.copy(ray0.f); j.r.value.copy(ray0.r); j.up.value.copy(ray0.u); blit(jali, gobo);
  }
  const px = (p: THREE.Vector3): Point => { v.copy(p).project(cam); return [(v.x + 1) / 2 * L.vw, (1 - v.y) / 2 * L.vh]; };
  function quads(): Quads {
    const { m } = L, x0 = -W * (1 - m.o), x1 = -W * m.g, z0 = -H / 2 + m.t * H, z1 = H / 2 - m.b * H, slope = Math.asin((T + BOARD) / (W + .2)), Y0 = T + .04, P = (x: number, y: number, z: number) => px(tmp.set(x, y, z)), r = (x: number) => T - x * Math.tan(slope) + .15;
    const pl = parts.plate, c = (x: number, z: number) => px(pl.localToWorld(tmp.set(x, -.006, z)));
    const desk6 = shelf, box: Quads['box'] = S.shelf > .5 && desk6 !== null && vols.map((g): [number, number, number, number] => { const u = g.userData, X = VW / 2, Z = VH / 2, p = ([[-X, u.t, -Z], [X, u.t, -Z], [X, u.t, Z], [-X, u.t, Z], [X, 0, Z], [-X, 0, Z]] as const).map(q => px(desk6.localToWorld(tmp.set(g.position.x + q[0], q[1], g.position.z + q[2])))), xs = p.map(q => q[0]), ys = p.map(q => q[1]); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; });
    return { box, left: [P(x0, Y0, z0), P(x1, top(-x1) + .04, z0), P(x1, top(-x1) + .04, z1), P(x0, Y0, z1)], right: [P(W * m.g, r(W * m.g), z0), P(W * (1 - m.o), r(W * (1 - m.o)), z0), P(W * (1 - m.o), r(W * (1 - m.o)), z1), P(W * m.g, r(W * m.g), z1)], plate: [c(PLATE.w / 2, -PLATE.h / 2), c(-PLATE.w / 2, -PLATE.h / 2), c(-PLATE.w / 2, PLATE.h / 2), c(PLATE.w / 2, PLATE.h / 2)] };
  }

  // ---------- running ----------
  let raf = 0, last = 0, awake = 0, paused = false, onframe: (quads: Quads, state: SceneState) => void = () => { }, ratio = 1, quick = 1, count = 0, spent = 0; const tweens = new Set<Tween>(), stats = { fps: 0, ms: 0, get quick() { return quick; } };
  const zero = new THREE.Vector2(), base = () => Math.min(devicePixelRatio, L.phone ? 1.75 : 2);
  // moving pictures are drawn at whatever size this machine can keep smooth; the moment they rest, once more at full size
  const sharp = (k: number) => { if (k === ratio) return; ratio = k; R.setPixelRatio(Math.max(.6, base() * k)); R.setSize(L.vw, L.vh, false); };
  function draw() { pose(); cam.updateMatrixWorld(); R.render(scene, cam); onframe(quads(), S); }
  function tick(now: number) {
    raf = 0; const gap = now - last, dt = opts.step || Math.min(.05, gap / 1000 || .016); last = now;
    if (gap < 250 && !opts.step && !opts.fine) { spent += gap; if (++count === 20) { stats.fps = Math.round(20000 / spent); if (spent / 20 > 21) quick = Math.max(.5, quick * .86); count = spent = 0; } }
    for (const w of tweens) { w.t += dt / w.dur; S[w.key] = lerp(w.a, w.b, clamp(w.t)); if (w.t >= 1) { tweens.delete(w); w.done(); } }
    const e = 1 - Math.exp(-dt * 6); for (const [a, b] of [['px', 'tx'], ['py', 'ty'], ['lx', 'mx'], ['lz', 'my']] as const) S[a] += (S[b] - S[a]) * e;
    let live = false; for (const [i, g] of vols.entries()) { const u = g.userData, to = i === hot ? 1 : 0; u.v += ((to - u.up) * 170 - u.v * 17) * dt; u.up += u.v * dt; if (Math.abs(to - u.up) + Math.abs(u.v) > .004) live = true; else { u.up = to; u.v = 0; } }
    if (stirred && now > stirred) { pull(zero, zero, .94); if (now > stirred + 1600) wipe(); }
    const more = tweens.size || now < awake || stirred || live; sharp(more ? quick : 1); draw(); if (more) wake();
  }
  async function warm() { // build the shaders and time a few frames before anything is shown
    pose(); cam.updateMatrixWorld(); await R.compileAsync(scene, cam).catch(() => { }); if (opts.step || opts.fine) return;
    const gl = R.getContext(), px = new Uint8Array(4), one = () => { const a = performance.now(); was.moved = ''; draw(); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); return performance.now() - a; }, t = S.intro; S.intro = 2; one(); await new Promise(r => setTimeout(r));
    let ms = 1e9; for (let i = 0; i < 4; i++) { ms = Math.min(ms, one()); if (ms > 90) break; } stats.ms = ms; quick = clamp(Math.sqrt(13 / ms), .55, 1); if (quick > .92) quick = 1; S.intro = t; draw();
  }
  function wake(ms = 0) { if (ms) awake = Math.max(awake, performance.now() + ms); if (!raf && !paused) { if (performance.now() - last > 100) last = performance.now(); raf = requestAnimationFrame(tick); } }
  const tween = (key: Moving, b: number, dur: number) => new Promise<void>(done => { for (const w of tweens) if (w.key === key) { tweens.delete(w); w.done(); } if (S.still || !dur) { S[key] = b; wake(60); return done(); } tweens.add({ key, a: S[key], b, dur, t: 0, done }); wake(); });
  function size() {
    const vw = innerWidth, vh = innerHeight, old = W; L = layout(vw, vh); W = H * L.w / L.h;
    R.setPixelRatio(Math.max(.6, base() * ratio)); R.setSize(vw, vh, false); cam.aspect = vw / vh; cam.updateProjectionMatrix();
    if (!book || Math.abs(old - W) > .04) build(); else W = old; cameras(); if (vols.length) arrange(); wake(80); return L;
  }
  size(); wipe();
  const off = new AbortController(), ray = new THREE.Raycaster(), at = new THREE.Vector2(); let from: THREE.Vector2 | null = null;
  function stir(e: PointerEvent) { // draw a stylus through the marbling
    if (S.intro < INTRO || S.turn > 0 || S.dive > 0 || S.shelf > 0) return from = null; at.set(e.clientX / L.vw * 2 - 1, 1 - e.clientY / L.vh * 2); ray.setFromCamera(at, cam); const h = ray.intersectObject(parts.lining)[0]; if (!h) return from = null;
    const uv = (h.uv ?? new THREE.Vector2()).clone(); if (from && from.distanceTo(uv) < .35) { pull(from, uv); stirred = performance.now() + 4500; } from = uv;
  }
  addEventListener('pointermove', e => {
    if (S.still || S.dive > 0) return; const nx = e.clientX / L.vw * 2 - 1, ny = e.clientY / L.vh * 2 - 1; S.mx = nx; S.my = ny; S.tx = nx; S.ty = ny; stir(e); wake(900);
    clearTimeout(S.idle); S.idle = setTimeout(() => { S.tx = S.ty = 0; wake(1400); }, 1600); // come back square, so text is crisp while reading
  }, { passive: true, signal: off.signal });
  document.addEventListener('visibilitychange', () => { paused = document.hidden; if (!paused) wake(100); }, { signal: off.signal });
  function dress() { Q = THEME[night ? 'night' : 'day']; for (const m of skins) m.color.set(Q.leather); deskMat.color.set(Q.desk); sun.color.set(Q.sun); sky.color.set(Q.sky); sky.groundColor.set(Q.ground); parts.plate.material.color.set(Q.label); for (const [m, day, dusk] of labels) m.color.set(night ? dusk : day); paper(); wake(200); }
  return {
    ready: warm(), info: R.info, get layout() { return L; }, state: S, stats, resize: size, wake, pull, wipe,
    onframe: (f: typeof onframe) => { onframe = f; wake(60); },
    open: (dur: number) => tween('intro', INTRO, dur), jump: (t: number) => { for (const w of tweens) if (w.key === 'intro') { tweens.delete(w); w.done(); } S.intro = t; wake(80); },
    turn: () => tween('turn', 1, 1.25), dive: (k: 0 | 1) => tween('dive', k, k ? 1 : .9), reset: () => { S.turn = S.dive = S.shelf = S.pick = 0; wipe(); wake(80); },
    volumes, flip: (b: boolean) => { back = b; if (vols.length) { arrange(); wake(80); } }, hover: (i: number) => { hot = S.still ? -1 : i; wake(60); },
    shelf: (k: 0 | 1) => tween('shelf', k, 1.5), pick: (i: number | null) => { if (i == null) return tween('pick', 0, .9); pick = i; hot = -1; arrange(); return tween('pick', 1, 1.05); },
    hush: () => { S.tx = S.ty = 0; wake(900); }, setNight: (n: boolean) => { night = n; dress(); }, stop: (on: boolean) => { paused = on; if (!on) wake(100); },
    seek: (o: Partial<SceneState>) => { Object.assign(S, o); sharp(1); draw(); },
    dispose() { // call this on unmount; the same canvas can be used again afterwards
      off.abort(); clearTimeout(S.idle); cancelAnimationFrame(raf); paused = true; for (const w of tweens) w.done(); tweens.clear();
      scene.traverse(o => { if (!isMesh(o)) return; o.geometry.dispose(); for (const m of [o.material].flat()) { for (const v of Object.values(m)) if (v instanceof THREE.Texture) v.dispose(); m.dispose(); } });
      sun.shadow.map?.dispose(); for (const t of [gobo, flowA, flowB]) t.dispose(); jali.dispose(); comb.dispose(); quad.geometry.dispose(); R.dispose();
    },
  };
}
