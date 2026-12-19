// ---------------------------------------------------------------------------
// Khelo Chess - the board as one real 3D scene
//
// This follows how the 3D chess boards in the popular games are actually
// built: a slab with a bevelled walnut frame, an 8x8 playing surface, pieces
// standing on it that CAST REAL SHADOWS, and a single strong key light from
// the front left. Tone mapping is ACES filmic, the shadow map is 2048 px and
// soft, and the whole thing is rendered once per position.
// ---------------------------------------------------------------------------

const THREE_URL = "https://cdn.jsdelivr.net/npm/three@0.186.1/build/three.module.js";
const SQ = 1.0;                 // one square is one world unit
const FRAME = 0.55;             // the walnut border round the playing surface
const SLAB = 0.38;              // how thick the board is

let THREE = null;
let renderer = null, scene = null, camera = null;
let pieceMeshes = {};           // "w:p" -> THREE.Object3D prototype
let boardGroup = null, piecesGroup = null;
let envMap = null;
let matLight = null, matDark = null, matFrame = null;
let surfaceMesh = null;
let flipped = false;              // true when Black is at the bottom
let lastW = 0, lastH = 0, lastDpr = 1;

export function setFlipped(on) {
  flipped = !!on;
  lastKey = "";                  // the old picture is the other way round
  if (renderer && lastW) resize(lastW, lastH, lastDpr);
}

let look = { light: 0xebecd0, dark: 0x2f332e, frame: 0x4a3524,
             mat: "wood", pieces: 0 };
let lastKey = "", lastCanvas = null;
let W = 900, H = 560, DPR = 1;

// ---- piece geometry -------------------------------------------------------
const HEIGHTS = { k: 1.00, q: 0.90, b: 0.76, n: 0.72, r: 0.62, p: 0.54 };

const P = {
  p: [
    [0.000, 0.000], [0.300, 0.000], [0.315, 0.010], [0.315, 0.028],
    [0.270, 0.042], [0.215, 0.062], [0.180, 0.090],
    [0.150, 0.130], [0.132, 0.180], [0.126, 0.230],
    [0.140, 0.255], [0.168, 0.272], [0.172, 0.288],
    [0.140, 0.300], [0.150, 0.322], [0.178, 0.352],
    [0.196, 0.390], [0.196, 0.428], [0.178, 0.462],
    [0.140, 0.492], [0.085, 0.515], [0.000, 0.525],
  ],
  r: [
    [0.000, 0.000], [0.335, 0.000], [0.350, 0.012], [0.350, 0.034],
    [0.300, 0.050], [0.250, 0.072], [0.215, 0.104],
    [0.190, 0.150], [0.178, 0.220], [0.172, 0.360],
    [0.180, 0.400], [0.210, 0.424], [0.216, 0.442],
    [0.186, 0.456], [0.196, 0.478], [0.238, 0.504],
    [0.252, 0.536], [0.252, 0.580], [0.238, 0.600],
    [0.190, 0.612], [0.000, 0.618],
  ],
  b: [
    [0.000, 0.000], [0.320, 0.000], [0.335, 0.012], [0.335, 0.032],
    [0.288, 0.048], [0.240, 0.070], [0.205, 0.100],
    // the stem, with a bead ring partway up
    [0.180, 0.145], [0.168, 0.190], [0.176, 0.215],
    [0.160, 0.240], [0.158, 0.300],
    // the collar: a hard step out, then a hard step back
    [0.172, 0.330], [0.212, 0.352], [0.216, 0.372],
    [0.176, 0.384],
    // the mitre: it bulges, then tapers to the point
    [0.198, 0.412], [0.222, 0.452], [0.226, 0.492],
    [0.214, 0.530], [0.190, 0.572], [0.160, 0.618],
    [0.128, 0.664], [0.100, 0.700], [0.072, 0.726],
    [0.000, 0.742],
  ],
  n: [
    [0.000, 0.000], [0.330, 0.000], [0.345, 0.012], [0.345, 0.034],
    [0.296, 0.050], [0.248, 0.072], [0.212, 0.104],
    [0.188, 0.150], [0.178, 0.210], [0.176, 0.260],
    [0.200, 0.286], [0.216, 0.306], [0.216, 0.332], [0.000, 0.332],
  ],
  q: [
    [0.000, 0.000], [0.345, 0.000], [0.360, 0.012], [0.360, 0.036],
    [0.310, 0.052], [0.258, 0.076], [0.220, 0.110],
    [0.192, 0.160], [0.178, 0.230], [0.172, 0.420],
    [0.182, 0.462], [0.214, 0.488], [0.222, 0.508],
    [0.188, 0.522], [0.198, 0.546], [0.238, 0.574],
    [0.252, 0.606], [0.256, 0.648], [0.240, 0.676],
    [0.190, 0.694], [0.130, 0.706], [0.000, 0.712],
  ],
  k: [
    [0.000, 0.000], [0.360, 0.000], [0.376, 0.012], [0.376, 0.038],
    [0.322, 0.055], [0.268, 0.080], [0.228, 0.116],
    [0.198, 0.168], [0.184, 0.240], [0.178, 0.450],
    [0.188, 0.494], [0.222, 0.522], [0.230, 0.542],
    [0.196, 0.556], [0.206, 0.582], [0.248, 0.612],
    [0.262, 0.646], [0.266, 0.690], [0.248, 0.720],
    [0.196, 0.740], [0.140, 0.752], [0.000, 0.758],
  ],
};

// Traced round the outside of a Staunton knight, clockwise from the bottom
// left: chest, throat, jaw, muzzle, nose, forehead, ear, then the mane
// running down the back of the neck. The corners matter - an ear is a point,
// not a curve - so this one is not passed through the spline.
const KNIGHT_HEAD = [
  // bottom edge, sitting on the base
  [-0.26, 0.00], [0.24, 0.00],
  // up the back of the neck, with the mane notched
  [0.28, 0.10], [0.30, 0.22], [0.29, 0.34],
  [0.26, 0.44], [0.24, 0.50],
  // the mane rises to the poll
  [0.18, 0.56], [0.13, 0.62], [0.09, 0.68],
  // the ear: up, across, down
  [0.06, 0.78], [-0.01, 0.70],
  // forehead sloping down to the face
  [-0.08, 0.66], [-0.15, 0.60], [-0.21, 0.54],
  // the nose bridge
  [-0.29, 0.50], [-0.36, 0.47],
  // the muzzle: out, round the end, back under
  [-0.42, 0.45], [-0.45, 0.41], [-0.44, 0.36],
  [-0.38, 0.33], [-0.31, 0.33],
  // the jaw and the throat
  [-0.25, 0.30], [-0.21, 0.25], [-0.19, 0.18],
  [-0.22, 0.10], [-0.25, 0.04],
];

function smooth2(points, steps) {
  const out = [];
  const n = points.length;
  const get = (i) => points[Math.max(0, Math.min(n - 1, i))];
  for (let i = 0; i < n - 1; i++) {
    const p0 = get(i - 1), p1 = get(i), p2 = get(i + 1), p3 = get(i + 2);
    for (let t = 0; t < steps; t++) {
      const u = t / steps, u2 = u * u, u3 = u2 * u;
      const x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * u +
                (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * u2 +
                (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * u3);
      const y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * u +
                (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * u2 +
                (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * u3);
      out.push([x, y]);
    }
  }
  out.push(points[n - 1]);
  return out;
}

function buildPiece(kind) {
  const g = new THREE.Group();

  if (kind === "n") {
    g.add(new THREE.Mesh(lathe(P.n), null));
    const pts = KNIGHT_HEAD.map(([x, y]) => [x * 1.05, y * 0.72 + 0.30]);
    const shape = new THREE.Shape();
    shape.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i++) shape.lineTo(pts[i][0], pts[i][1]);
    shape.closePath();
    const geo = new THREE.ExtrudeGeometry(shape, {
      depth: 0.34, bevelEnabled: true, bevelThickness: 0.030,
      bevelSize: 0.016, bevelSegments: 3, curveSegments: 10,
    });
    geo.translate(0, 0, -0.17);
    geo.computeVertexNormals();
    g.add(new THREE.Mesh(geo, null));
    return g;
  }

  g.add(new THREE.Mesh(lathe(P[kind]), null));

  if (kind === "r") {
    for (let i = 0; i < 4; i++) {
      const a = (i / 4) * Math.PI * 2 + Math.PI / 4;
      const m = new THREE.Mesh(new THREE.CylinderGeometry(0.085, 0.10, 0.13, 24), null);
      m.position.set(Math.cos(a) * 0.165, 0.605, Math.sin(a) * 0.165);
      g.add(m);
    }
  } else if (kind === "b") {
    const s = new THREE.Mesh(new THREE.SphereGeometry(0.055, 24, 16), null);
    s.position.y = 0.785;
    g.add(s);
  } else if (kind === "q") {
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * Math.PI * 2;
      const s = new THREE.Mesh(new THREE.SphereGeometry(0.042, 20, 14), null);
      s.position.set(Math.cos(a) * 0.185, 0.715, Math.sin(a) * 0.185);
      g.add(s);
    }
    const top = new THREE.Mesh(new THREE.SphereGeometry(0.062, 24, 16), null);
    top.position.y = 0.745;
    g.add(top);
  } else if (kind === "k") {
    const a = new THREE.Mesh(new THREE.BoxGeometry(0.085, 0.20, 0.085), null);
    a.position.y = 0.855;
    g.add(a);
    const b = new THREE.Mesh(new THREE.BoxGeometry(0.20, 0.085, 0.085), null);
    b.position.y = 0.895;
    g.add(b);
  }
  return g;
}

function lathe(points) {
  const v = smooth2(points, 8).map(([x, y]) => new THREE.Vector2(Math.max(0, x), y));
  const g = new THREE.LatheGeometry(v, 96);
  g.computeVertexNormals();
  return g;
}


// ---------------------------------------------------------------------------
// Board textures
//
// Every board used to be a flat colour. These are drawn, not downloaded: a
// small value-noise function plus the two classic recipes - rings for wood,
// a noise-bent sine for marble - and a handful of others for felt, slate,
// glass, leather and brushed metal.
//
// The noise and the ring/vein recipes follow the standard approach: wood is
// the distance from a centre point, wobbled by noise, keeping the fractional
// part so it starts over every ring; marble is sin(x + y) with noise added to
// bend the stripes into veins. Low octaves give smooth marble, more octaves
// give the fine grain of wood.
// ---------------------------------------------------------------------------

function seeded(seed) {
  let v = seed % 2147483647;
  if (v <= 0) v += 2147483646;
  return () => (v = (v * 16807) % 2147483647) / 2147483647;
}

/** Smooth value noise on a grid, the cheap cousin of Perlin. */
function makeNoise(seed) {
  const rand = seeded(seed);
  const size = 256;
  const grid = new Float32Array(size * size);
  for (let i = 0; i < grid.length; i++) grid[i] = rand();
  const at = (x, y) => grid[((y & 255) << 8) + (x & 255)];
  const fade = (t) => t * t * (3 - 2 * t);
  return function noise(x, y) {
    const xi = Math.floor(x), yi = Math.floor(y);
    const xf = fade(x - xi), yf = fade(y - yi);
    const a = at(xi, yi), b = at(xi + 1, yi);
    const c = at(xi, yi + 1), d = at(xi + 1, yi + 1);
    return (a + (b - a) * xf) * (1 - yf) + (c + (d - c) * xf) * yf;
  };
}

/** Several octaves of noise, for the finer grain. */
function fbm(noise, x, y, octaves, gain) {
  let sum = 0, amp = 1, norm = 0, fx = x, fy = y;
  for (let i = 0; i < octaves; i++) {
    sum += noise(fx, fy) * amp;
    norm += amp;
    amp *= gain;
    fx *= 2; fy *= 2;
  }
  return sum / norm;
}

function hexToRgb(hex) {
  return [(hex >> 16) & 255, (hex >> 8) & 255, hex & 255];
}

/**
 * Paint the material over the whole board, so the grain runs across the
 * squares the way it does on a real veneer board rather than restarting 64
 * times.
 */
function paintMaterial(ctx, kind, size, seed, dark) {
  const noise = makeNoise(seed);
  const rand = seeded(seed + 7);

  if (kind === "wood") {
    // rings around a point outside the board, wobbled by noise
    const cx = size * (0.15 + rand() * 0.7);
    const cy = -size * 0.35;
    // two pixels at a time: a million fillRects took over a second, and the
    // grain is soft enough that nobody can tell
    for (let y = 0; y < size; y += 2) {
      for (let x = 0; x < size; x += 2) {
        const dx = (x - cx) * 0.22;
        const dy = y - cy;
        let rings = Math.sqrt(dx * dx + dy * dy) * 0.055;
        rings += fbm(noise, x * 0.004, y * 0.012, 4, 0.5) * 2.6;
        const t = Math.pow(rings - Math.floor(rings), 3);
        const a = t * (dark ? 0.62 : 0.46);
        ctx.fillStyle = dark
          ? "rgba(0,0,0," + a.toFixed(3) + ")"
          : "rgba(80,45,20," + a.toFixed(3) + ")";
        ctx.fillRect(x, y, 2, 2);
      }
    }
    // a few long pores, stretched along the grain
    for (let i = 0; i < 90; i++) {
      const x = rand() * size, y = rand() * size;
      const len = 12 + rand() * 70;
      ctx.strokeStyle = "rgba(40,22,10," + (0.10 + rand() * 0.14).toFixed(3) + ")";
      ctx.lineWidth = 1.0 + rand() * 2.4;
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.bezierCurveTo(x + len * 0.3, y + (rand() - 0.5) * 5,
                        x + len * 0.7, y + (rand() - 0.5) * 5, x + len, y);
      ctx.stroke();
    }
    return;
  }

  if (kind === "marble") {
    // veins: a sine bent by noise, then only where it crosses zero
    for (let y = 0; y < size; y += 2) {
      for (let x = 0; x < size; x += 2) {
        const n = fbm(noise, x * 0.004, y * 0.004, 3, 0.5);
        const wave = Math.sin((x + y * 0.5) * 0.014 + n * 11);
        const t = Math.pow(1 - Math.abs(wave), 7);
        if (t > 0.02) {
          const a = t * (dark ? 0.75 : 0.55);
          ctx.fillStyle = dark
            ? "rgba(255,255,255," + a.toFixed(3) + ")"
            : "rgba(90,96,110," + a.toFixed(3) + ")";
          ctx.fillRect(x, y, 2, 2);
        }
      }
    }
    return;
  }

  if (kind === "felt" || kind === "cloth") {
    // a fine, even weave with a little fuzz
    for (let i = 0; i < size * size * 0.22; i++) {
      const x = rand() * size, y = rand() * size;
      const a = 0.05 + rand() * 0.10;
      ctx.fillStyle = rand() < 0.5
        ? "rgba(0,0,0," + a.toFixed(3) + ")"
        : "rgba(255,255,255," + (a * 0.7).toFixed(3) + ")";
      ctx.fillRect(x, y, 1.4, 1.4);
    }
    return;
  }

  if (kind === "slate" || kind === "stone") {
    // mottled patches, then a scatter of grit
    for (let i = 0; i < 260; i++) {
      const x = rand() * size, y = rand() * size;
      const r = 8 + rand() * 44;
      const g = ctx.createRadialGradient(x, y, 0, x, y, r);
      const a = 0.06 + rand() * 0.12;
      g.addColorStop(0, (rand() < 0.5 ? "rgba(255,255,255," : "rgba(0,0,0,") + a.toFixed(3) + ")");
      g.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, 6.2832);
      ctx.fill();
    }
    for (let i = 0; i < size * size * 0.10; i++) {
      ctx.fillStyle = "rgba(255,255,255," + (0.02 + rand() * 0.05).toFixed(3) + ")";
      ctx.fillRect(rand() * size, rand() * size, 1, 1);
    }
    return;
  }

  if (kind === "leather") {
    // pebbles: lots of small soft cells
    for (let i = 0; i < 900; i++) {
      const x = rand() * size, y = rand() * size;
      const r = 3 + rand() * 9;
      const g = ctx.createRadialGradient(x, y, 0, x, y, r);
      const a = 0.08 + rand() * 0.14;
      g.addColorStop(0, "rgba(0,0,0," + a.toFixed(3) + ")");
      g.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, 6.2832);
      ctx.fill();
    }
    return;
  }

  if (kind === "glass") {
    // a soft diagonal sheen and a few long streaks
    const g = ctx.createLinearGradient(0, 0, size, size);
    g.addColorStop(0, "rgba(255,255,255,0.14)");
    g.addColorStop(0.45, "rgba(255,255,255,0.02)");
    g.addColorStop(0.55, "rgba(255,255,255,0.10)");
    g.addColorStop(1, "rgba(255,255,255,0.03)");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, size, size);
    for (let i = 0; i < 40; i++) {
      ctx.strokeStyle = "rgba(255,255,255," + (0.02 + rand() * 0.05).toFixed(3) + ")";
      ctx.lineWidth = 1 + rand() * 3;
      ctx.beginPath();
      const y = rand() * size;
      ctx.moveTo(0, y);
      ctx.lineTo(size, y + (rand() - 0.5) * 60);
      ctx.stroke();
    }
    return;
  }

  if (kind === "metal") {
    // fine brushed lines, all in one direction
    for (let i = 0; i < size * 2.2; i++) {
      const y = rand() * size;
      ctx.strokeStyle = rand() < 0.5
        ? "rgba(255,255,255," + (0.02 + rand() * 0.06).toFixed(3) + ")"
        : "rgba(0,0,0," + (0.02 + rand() * 0.05).toFixed(3) + ")";
      ctx.lineWidth = 0.6 + rand() * 1.2;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(size, y + (rand() - 0.5) * 2);
      ctx.stroke();
    }
    return;
  }

  // paper: a faint fibre scatter
  for (let i = 0; i < size * size * 0.12; i++) {
    ctx.fillStyle = "rgba(0,0,0," + (0.015 + rand() * 0.04).toFixed(3) + ")";
    ctx.fillRect(rand() * size, rand() * size, 1.6, 1.6);
  }
}

const TEX_CACHE = new Map();

/** One textured picture of the whole board: squares, then the material. */
function boardTexture(kind, lightHex, darkHex, seed) {
  const key = kind + "|" + lightHex + "|" + darkHex + "|" + seed;
  if (TEX_CACHE.has(key)) return TEX_CACHE.get(key);

  const size = 1024;
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const g = c.getContext("2d");
  const cell = size / 8;

  for (let r = 0; r < 8; r++) {
    for (let f = 0; f < 8; f++) {
      const light = (r + f) % 2 === 0;
      const rgb = hexToRgb(light ? lightHex : darkHex);
      g.fillStyle = "rgb(" + rgb[0] + "," + rgb[1] + "," + rgb[2] + ")";
      g.fillRect(f * cell, r * cell, cell + 0.6, cell + 0.6);
    }
  }

  // the material runs across the whole board, not once per square
  g.save();
  g.beginPath();
  g.rect(0, 0, size, size);
  g.clip();
  paintMaterial(g, kind, size, seed, false);
  g.restore();

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  TEX_CACHE.set(key, tex);
  return tex;
}

// ---- the board itself -----------------------------------------------------

function woodTexture(base, dark, size) {
  const c = document.createElement("canvas");
  c.width = c.height = size || 512;
  const g = c.getContext("2d");
  g.fillStyle = base;
  g.fillRect(0, 0, c.width, c.height);
  // grain: long soft strokes, so it reads as wood and not as a flat colour
  for (let i = 0; i < 240; i++) {
    const y = Math.random() * c.height;
    const w = 20 + Math.random() * 180;
    const x = Math.random() * c.width - 40;
    g.strokeStyle = Math.random() < 0.5 ? dark : "rgba(255,255,255,0.05)";
    g.globalAlpha = 0.03 + Math.random() * 0.06;
    g.lineWidth = 0.6 + Math.random() * 2.2;
    g.beginPath();
    g.moveTo(x, y);
    g.bezierCurveTo(x + w * 0.3, y - 3, x + w * 0.6, y + 3, x + w, y);
    g.stroke();
  }
  g.globalAlpha = 1;
  return c;
}

function makeBoard() {
  const g = new THREE.Group();
  const half = 4 * SQ;

  // the slab under the squares
  const slabGeo = new THREE.BoxGeometry(half * 2 + FRAME * 2, SLAB, half * 2 + FRAME * 2);
  const frameCanvas = woodTexture("#4a3524", "#2b1c10", 512);
  const frameTex = new THREE.CanvasTexture(frameCanvas);
  frameTex.colorSpace = THREE.SRGBColorSpace;
  frameTex.wrapS = frameTex.wrapT = THREE.RepeatWrapping;
  frameTex.repeat.set(3, 3);

  const frameMat = new THREE.MeshPhysicalMaterial({
    map: frameTex, color: 0xffffff, roughness: 0.55, metalness: 0.0,
    clearcoat: 0.18, clearcoatRoughness: 0.40, envMapIntensity: 0.35,
  });
  matFrame = frameMat;
  frameMat.map = boardTexture("wood", look.frame, look.frame, 23);
  const slab = new THREE.Mesh(slabGeo, frameMat);
  slab.position.y = -SLAB / 2 - 0.001;
  slab.receiveShadow = true;
  slab.castShadow = true;
  g.add(slab);

  // The playing surface is one plane carrying one picture of the whole board,
  // so the grain runs across it the way it does on a veneered board instead of
  // restarting on all 64 squares.
  const surf = new THREE.MeshPhysicalMaterial({
    map: boardTexture("wood", look.light, look.dark, 11),
    roughness: 0.62, metalness: 0.0,
    clearcoat: 0.22, clearcoatRoughness: 0.45, envMapIntensity: 0.22,
  });
  matLight = surf;
  matDark = null;
  const surfMesh = new THREE.Mesh(
    new THREE.PlaneGeometry(half * 2, half * 2), surf);
  surfMesh.rotation.x = -Math.PI / 2;
  surfMesh.position.y = 0;
  surfMesh.receiveShadow = true;
  g.add(surfMesh);
  surfaceMesh = surfMesh;

  // the letters and numbers, printed on the frame
  const lbl = document.createElement("canvas");
  lbl.width = 1024;
  lbl.height = 1024;
  const lg = lbl.getContext("2d");
  lg.clearRect(0, 0, 1024, 1024);
  lg.fillStyle = "rgba(235,236,208,0.80)";
  lg.textAlign = "center";
  lg.textBaseline = "middle";
  lg.font = "700 30px system-ui, -apple-system, Segoe UI, Roboto, sans-serif";
  const pad = (FRAME / 2) / (half * 2 + FRAME * 2) * 1024;
  for (let i = 0; i < 8; i++) {
    const t = ((i + 0.5) / 8) * 1024;
    lg.fillText("ABCDEFGH"[i], t, pad * 1.05);
    lg.fillText("ABCDEFGH"[i], t, 1024 - pad * 1.05);
  }
  for (let i = 0; i < 8; i++) {
    const t = ((i + 0.5) / 8) * 1024;
    lg.fillText(String(8 - i), pad * 1.05, t);
    lg.fillText(String(8 - i), 1024 - pad * 1.05, t);
  }
  const lblTex = new THREE.CanvasTexture(lbl);
  lblTex.colorSpace = THREE.SRGBColorSpace;
  lblTex.anisotropy = 8;
  const lblGeo = new THREE.PlaneGeometry(half * 2 + FRAME * 2, half * 2 + FRAME * 2);
  const lblMesh = new THREE.Mesh(lblGeo, new THREE.MeshBasicMaterial({
    map: lblTex, transparent: true, depthWrite: false,
  }));
  lblMesh.rotation.x = -Math.PI / 2;
  lblMesh.position.y = 0.002;
  lblMesh.userData.isLabels = true;
  g.add(lblMesh);

  return g;
}

// ---- the scene ------------------------------------------------------------

function envTexture(rend) {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 128;
  const g = c.getContext("2d");
  const grd = g.createLinearGradient(0, 0, 0, 128);
  grd.addColorStop(0.00, "#ffffff");
  grd.addColorStop(0.30, "#f2eee4");
  grd.addColorStop(0.48, "#c9c3b6");
  grd.addColorStop(0.52, "#8d867a");
  grd.addColorStop(0.75, "#4a453e");
  grd.addColorStop(1.00, "#221f1c");
  g.fillStyle = grd;
  g.fillRect(0, 0, 256, 128);
  const win = g.createRadialGradient(56, 30, 4, 56, 30, 62);
  win.addColorStop(0, "rgba(255,255,255,0.95)");
  win.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = win;
  g.fillRect(0, 0, 140, 90);
  const tex = new THREE.CanvasTexture(c);
  tex.mapping = THREE.EquirectangularReflectionMapping;
  tex.colorSpace = THREE.SRGBColorSpace;
  const pmrem = new THREE.PMREMGenerator(rend);
  const env = pmrem.fromEquirectangular(tex).texture;
  pmrem.dispose();
  tex.dispose();
  return env;
}

/**
 * A dark line round a white piece and a light one round a black piece.
 *
 * Measured on the board, a cream piece on a cream square came out at 1.4:1 -
 * far below the 3:1 a shape needs to read. Real sets get away with it through
 * grain and shadow; on a screen the reliable answer is an edge, which is
 * exactly what the flat sets already do.
 */
function outlineFor(colour, kind) {
  const geo = new THREE.Group();
  const src = proto(kind).clone(true);
  const mat = new THREE.MeshBasicMaterial({
    color: colour === "w" ? 0x2a1c0e : 0xd8cdbb,
    side: THREE.BackSide,
  });
  src.traverse((o) => { if (o.isMesh) o.material = mat; });
  // only wider, not taller: scaling the height too put a dark cap on the
  // rounded top of every pawn
  src.scale.set(1.055, 1.0, 1.055);
  geo.add(src);
  return geo;
}

const MATERIALS = {
  w: () => new THREE.MeshPhysicalMaterial({
    color: 0xd7b985, roughness: 0.40, metalness: 0.0,
    clearcoat: 0.28, clearcoatRoughness: 0.38,
    sheen: 0.2, sheenColor: new THREE.Color(0xfff2d8), envMapIntensity: 0.45,
  }),
  b: () => new THREE.MeshPhysicalMaterial({
    color: 0x3d2a1c, roughness: 0.32, metalness: 0.04,
    clearcoat: 0.55, clearcoatRoughness: 0.25, envMapIntensity: 0.95,
  }),
};

const raycaster = { obj: null };
const boardPlane = { obj: null };

export async function init(canvas, cssW, cssH, dpr) {
  THREE = await import(THREE_URL);
  W = cssW; H = cssH; DPR = Math.min(2, dpr || 1);

  renderer = new THREE.WebGLRenderer({
    canvas, alpha: true, antialias: true, preserveDrawingBuffer: true,
  });
  renderer.setPixelRatio(DPR);
  renderer.setSize(W, H, false);
  renderer.setClearColor(0x000000, 0);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  // ACES was squeezing every bright tone towards white, so a cream piece and a
  // cream square ended up the same colour on screen however different they were
  // in the material. A lower exposure keeps the highlights apart.
  renderer.toneMappingExposure = 0.82;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  scene = new THREE.Scene();
  envMap = envTexture(renderer);
  scene.environment = envMap;

  boardGroup = makeBoard();
  scene.add(boardGroup);

  piecesGroup = new THREE.Group();
  scene.add(piecesGroup);

  // the lights: a strong key from the front left that casts the shadows,
  // a warm fill from the right, a cool rim from behind
  scene.add(new THREE.AmbientLight(0xffffff, 0.22));

  const key = new THREE.DirectionalLight(0xfff2dc, 3.0);
  key.position.set(-6, 12, 7);
  key.castShadow = true;
  key.shadow.mapSize.width = 2048;
  key.shadow.mapSize.height = 2048;
  key.shadow.bias = -0.0004;
  key.shadow.normalBias = 0.02;
  const sc = key.shadow.camera;
  sc.left = -8; sc.right = 8; sc.top = 8; sc.bottom = -8; sc.near = 1; sc.far = 34;
  scene.add(key);

  const fill = new THREE.DirectionalLight(0xffd9a8, 0.28);
  fill.position.set(7, 6, 4);
  scene.add(fill);

  // A bright rim from behind separates every piece from the square it stands
  // on. Colour alone could not do it: a cream piece on a cream square measured
  // 1.5:1, and no shade of cream reaches the 3:1 a shape needs. The edge does.
  const rim = new THREE.DirectionalLight(0xfff6e2, 2.6);
  rim.position.set(0.5, 4.2, -9);
  scene.add(rim);

  const rim2 = new THREE.DirectionalLight(0xdfeaff, 1.5);
  rim2.position.set(-8, 3.0, -5);
  scene.add(rim2);

  camera = new THREE.PerspectiveCamera(38, W / H, 0.1, 100);
  raycaster.obj = new THREE.Raycaster();
  boardPlane.obj = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);

  resize(W, H, DPR);
  try {
    await loadModels();
  } catch (e) {
    modelsReady = false;      // the turned profiles are still there
  }
  return true;
}

export function resize(cssW, cssH, dpr) {
  if (!renderer) return;
  W = cssW; H = cssH; DPR = Math.min(2, dpr || 1);
  lastW = cssW; lastH = cssH; lastDpr = DPR;
  renderer.setPixelRatio(DPR);
  renderer.setSize(W, H, false);
  camera.aspect = W / H;

  // Frame the board: fit it by width or by height, whichever is tighter.
  //
  // A phone is tall and narrow, so fitting it the landscape way left the board
  // about three-quarters of the width with a band of empty table above and
  // below. On a tall screen the camera comes closer, looks down harder and
  // keeps only a small margin, so the board fills the phone.
  const tall = camera.aspect < 0.95;
  const half = 4 * SQ + FRAME;
  const elev = tall ? 0.96 : 0.84;          // how far the camera looks down
  const margin = tall ? 1.03 : 1.26;        // the landscape one leaves room for the trays
  const fov = camera.fov * Math.PI / 180;
  const wantH = half * 2 * Math.sin(elev) + 1.5;
  const wantW = half * 2;
  const dV = (wantH / 2) / Math.tan(fov / 2);
  const dH = (wantW / 2) / (Math.tan(fov / 2) * camera.aspect);
  const dist = Math.max(dV, dH) * margin;
  // `flipped` puts Black at the bottom, so the guest sees their own pieces
  // nearest them, exactly like the host does with White.
  const zSide = flipped ? -1 : 1;
  camera.position.set(0, Math.sin(elev) * dist, zSide * Math.cos(elev) * dist);
  camera.lookAt(0, 0, 0.15);
  camera.updateProjectionMatrix();
}

// ---- drawing a position ---------------------------------------------------

const PROTOS = {};
const PIECE_SCALE = 1.32;

// The real models, when they have loaded. They come from a CC0 Staunton set
// (OpenGameArt, via jonradoff/chessmata), so they are proper sculpted pieces
// rather than my turned profiles. The profiles stay as the fallback.
const MODELS = {};
let modelsReady = false;
const MODEL_FILES = { p: "pawn", r: "rook", n: "knight", b: "bishop", q: "queen", k: "king" };

function proto(kind) {
  if (modelsReady && MODELS[kind]) return MODELS[kind];
  if (!PROTOS[kind]) PROTOS[kind] = buildPiece(kind);
  return PROTOS[kind];
}

async function loadModels() {
  const { GLTFLoader } = await import(
    "https://cdn.jsdelivr.net/npm/three@0.186.1/examples/jsm/loaders/GLTFLoader.js");
  const loader = new GLTFLoader();
  const raw = {};
  for (const kind of Object.keys(MODEL_FILES)) {
    const g = await loader.loadAsync("./models/" + MODEL_FILES[kind] + ".glb");
    raw[kind] = g.scene;
  }
  // The files are in metres. Measure the king and scale the whole set so the
  // king stands one square tall, which keeps their real proportions.
  const box = new THREE.Box3().setFromObject(raw.k);
  const kingH = box.max.y - box.min.y;
  const k = 1.0 / kingH;
  for (const kind of Object.keys(raw)) {
    const obj = raw[kind];
    const b = new THREE.Box3().setFromObject(obj);
    const c = new THREE.Vector3();
    b.getCenter(c);
    // centre it on the square and put its foot on the board
    obj.position.set(-c.x, -b.min.y, -c.z);
    const wrap = new THREE.Group();
    wrap.add(obj);
    wrap.scale.setScalar(k);
    // remember the normalising scale: the board sets its own scale on the
    // clone, and without this it would throw the normalising away
    wrap.userData.baseScale = k;
    wrap.userData.height = (b.max.y - b.min.y) * k;
    MODELS[kind] = wrap;
  }
  modelsReady = true;
}

/**
 * Render one position. Returns the canvas the board lives in.
 * `key` lets us skip the work when nothing changed.
 */
export function render(boardString, key) {
  if (!renderer) return null;
  if (key === lastKey && lastCanvas) return lastCanvas;

  while (piecesGroup.children.length) {
    piecesGroup.remove(piecesGroup.children[0]);
  }

  for (let i = 0; i < 64; i++) {
    const ch = boardString[i];
    if (!ch || ch === ".") continue;
    const colour = ch === ch.toUpperCase() ? "w" : "b";
    const kind = ch.toLowerCase();
    const mesh = proto(kind).clone(true);
    const mat = pieceMaterial(colour);
    mesh.traverse((o) => {
      if (o.isMesh) {
        o.material = mat;
        o.castShadow = true;
        o.receiveShadow = true;
      }
    });
    const f = i % 8, r = Math.floor(i / 8);
    mesh.position.set((f - 3.5) * SQ, 0, (r - 3.5) * SQ);
    if (kind === "n") {
      // knights face each other across the board
      mesh.rotation.y = colour === "w" ? 0 : Math.PI;
    }

    if (modelsReady) {
      const base = mesh.userData.baseScale || 1;
      mesh.scale.setScalar(base * PIECE_SCALE * 1.06);
    } else {
      mesh.scale.setScalar(PIECE_SCALE * HEIGHTS[kind] / HEIGHTS["k"]);
    }
    // scale about the foot, not the middle
    mesh.position.y = 0;
    piecesGroup.add(mesh);
  }

  renderer.render(scene, camera);
  lastKey = key;
  lastCanvas = renderer.domElement;
  return lastCanvas;
}

// ---- where things land on the screen --------------------------------------

const _v = { x: null };

function toScreen(x, y, z) {
  if (!_v.x) _v.x = new THREE.Vector3();
  _v.x.set(x, y, z).project(camera);
  return [(_v.x.x * 0.5 + 0.5) * W, (-_v.x.y * 0.5 + 0.5) * H];
}

/** The four screen corners of a square, in order. */
export function quad(sq) {
  if (!camera) return null;
  const f = sq % 8, r = Math.floor(sq / 8);
  const x0 = (f - 4) * SQ, x1 = (f - 3) * SQ;
  const z0 = (r - 4) * SQ, z1 = (r - 3) * SQ;
  return [toScreen(x0, 0, z0), toScreen(x1, 0, z0),
          toScreen(x1, 0, z1), toScreen(x0, 0, z1)];
}

/** Centre of a square on screen. */
export function centre(sq) {
  if (!camera) return null;
  const f = sq % 8, r = Math.floor(sq / 8);
  return toScreen((f - 3.5) * SQ, 0, (r - 3.5) * SQ);
}

/** Which square is under a point, by casting a ray at the board. */
export function squareAt(px, py) {
  if (!camera) return -1;
  const ndc = { x: (px / W) * 2 - 1, y: -(py / H) * 2 + 1 };
  raycaster.obj.setFromCamera(ndc, camera);
  const hit = { x: null };
  if (!hit.x) hit.x = new THREE.Vector3();
  if (!raycaster.obj.ray.intersectPlane(boardPlane.obj, hit.x)) return -1;
  const f = Math.floor(hit.x.x + 4);
  const r = Math.floor(hit.x.z + 4);
  if (f < 0 || f > 7 || r < 0 || r > 7) return -1;
  return r * 8 + f;
}

// ---- the look: board colours, piece set, coordinates ----------------------

/** Piece sets, the way a chess site offers a few. Each is a material recipe. */
export const PIECE_SETS = [
  // the eight that are built from the 3D models
  { name: "Wood",     w: 0xc39a63, b: 0x3d2a1c, wr: 0.46, br: 0.32, wc: 0.20, bc: 0.55 },
  { name: "Staunton", w: 0xdcc79c, b: 0x2a2119, wr: 0.42, br: 0.30, wc: 0.24, bc: 0.55 },
  { name: "Marble",   w: 0xe8e9ec, b: 0x2b2f36, wr: 0.18, br: 0.16, wc: 0.80, bc: 0.85 },
  { name: "Plastic",  w: 0xf6f7f4, b: 0x1b1e22, wr: 0.52, br: 0.48, wc: 0.10, bc: 0.20 },
  { name: "Gold",     w: 0xd9b44a, b: 0x4a3a22, wr: 0.26, br: 0.30, wc: 0.60, bc: 0.55 },
  { name: "Slate",    w: 0xb9c2cc, b: 0x30363d, wr: 0.30, br: 0.26, wc: 0.45, bc: 0.60 },
  { name: "Ivory",    w: 0xf3e9d2, b: 0x6b3f2a, wr: 0.34, br: 0.34, wc: 0.40, bc: 0.50 },
  { name: "Rosewood", w: 0xe6c9a8, b: 0x5a2320, wr: 0.38, br: 0.28, wc: 0.32, bc: 0.58 },
  // the five flat ones use these colours for their 2D drawing
  { name: "Solid",    w: 0xfdfaf2, b: 0x20242a, wr: 0.5, br: 0.5, wc: 0.0, bc: 0.0 },
  { name: "Outline",  w: 0xffffff, b: 0x111111, wr: 0.5, br: 0.5, wc: 0.0, bc: 0.0 },
  { name: "Bold",     w: 0xf8f4e6, b: 0x15181c, wr: 0.5, br: 0.5, wc: 0.0, bc: 0.0 },
  { name: "Mono",     w: 0xd8d8d8, b: 0x2a2a2a, wr: 0.5, br: 0.5, wc: 0.0, bc: 0.0 },
  { name: "Shadow",   w: 0xfdfaf2, b: 0x1a1d21, wr: 0.5, br: 0.5, wc: 0.0, bc: 0.0 },
  { name: "Pixel",    w: 0xf0e2c2, b: 0x23262b, wr: 0.5, br: 0.5, wc: 0.0, bc: 0.0 },
  { name: "Letter",   w: 0xf2e4c4, b: 0x1d2024, wr: 0.5, br: 0.5, wc: 0.0, bc: 0.0 },
  { name: "Shapes",   w: 0xefe0bd, b: 0x22252a, wr: 0.5, br: 0.5, wc: 0.0, bc: 0.0 },
  { name: "Papercut", w: 0xf6e9cc, b: 0x26292e, wr: 0.5, br: 0.5, wc: 0.0, bc: 0.0 },
  { name: "Neon",     w: 0xeafff4, b: 0x0f1620, wr: 0.5, br: 0.5, wc: 0.0, bc: 0.0 },
];

let pieceSet = 0;
let coordsOn = true;

/** Change the board colours, the piece set, and whether to print coordinates. */
// Numbers, not an object: Pyodide hands a Python dict over as a Map, and
// `cols.light` would then be undefined, which is exactly how the colours
// silently failed to change.
export function setLook(light, dark, frame, set, coords, mat) {
  if (typeof light === "number") {
    const matChanged = (mat && mat !== look.mat) ||
                       light !== look.light || dark !== look.dark;
    look.light = light;
    look.dark = dark;
    look.frame = frame;
    if (mat) look.mat = String(mat);
    if (matChanged && matLight) {
      matLight.map = boardTexture(look.mat, light, dark, 11);
      matLight.needsUpdate = true;
    }
    if (matFrame) {
      matFrame.color.setHex(0xffffff);
      matFrame.map = boardTexture(look.mat, frame, frame, 23);
      matFrame.needsUpdate = true;
    }
  }
  if (typeof set === "number" && set >= 0 && set < PIECE_SETS.length) pieceSet = set;
  if (typeof coords === "boolean") {
    coordsOn = coords;
    if (boardGroup) {
      boardGroup.traverse((o) => {
        if (o.userData && o.userData.isLabels) o.visible = coords;
      });
    }
  }
  lastKey = "";          // force a redraw with the new look
}

function pieceMaterial(colour) {
  const st = PIECE_SETS[Math.max(0, Math.min(PIECE_SETS.length - 1, pieceSet))];
  const white = colour === "w";
  return new THREE.MeshPhysicalMaterial({
    color: white ? st.w : st.b,
    roughness: white ? st.wr : st.br,
    metalness: 0.0,
    clearcoat: white ? st.wc : st.bc,
    clearcoatRoughness: 0.30,
    envMapIntensity: white ? 0.55 : 0.85,
  });
}
