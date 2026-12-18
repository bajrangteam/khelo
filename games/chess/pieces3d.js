// ---------------------------------------------------------------------------
// Khelo Chess - the pieces
//
// Each piece is turned on a lathe from a profile traced from a real Staunton
// set: base, stem, collar, head. They are all built at the SAME world scale,
// so a pawn really is half the height of a king - drawing them all the same
// size is the thing that makes a chess board look fake.
//
// Every piece is rendered once, with three lights and a soft contact shadow,
// into a transparent picture. The board then draws those pictures.
// ---------------------------------------------------------------------------

const THREE_URL = "https://cdn.jsdelivr.net/npm/three@0.186.1/build/three.module.js";
const SIZE = 512;                 // each piece is rendered at this size

let THREE = null;
const cache = {};
let renderer = null, scene = null, camera = null, envMap = null;

// ---- how tall each piece is, relative to the king ------------------------
export const HEIGHTS = { k: 1.00, q: 0.90, b: 0.76, n: 0.72, r: 0.62, p: 0.54 };

// ---- the profiles ---------------------------------------------------------
// (radius, height) from the middle of the base outwards and upwards. The
// numbers come from a Staunton set: a wide stepped base, a slim waisted stem,
// a collar, then the head.

const P_PAWN = [
  [0.000, 0.000], [0.300, 0.000], [0.315, 0.010], [0.315, 0.028],
  [0.270, 0.042], [0.215, 0.062], [0.180, 0.090],
  [0.150, 0.130], [0.132, 0.180], [0.126, 0.230],
  [0.140, 0.255], [0.168, 0.272], [0.172, 0.288],
  [0.140, 0.300], [0.150, 0.322], [0.178, 0.352],
  [0.196, 0.390], [0.196, 0.428], [0.178, 0.462],
  [0.140, 0.492], [0.085, 0.515], [0.000, 0.525],
];

const P_ROOK = [
  [0.000, 0.000], [0.335, 0.000], [0.350, 0.012], [0.350, 0.034],
  [0.300, 0.050], [0.250, 0.072], [0.215, 0.104],
  [0.190, 0.150], [0.178, 0.220], [0.172, 0.360],
  [0.180, 0.400], [0.210, 0.424], [0.216, 0.442],
  [0.186, 0.456], [0.196, 0.478], [0.238, 0.504],
  [0.252, 0.536], [0.252, 0.580], [0.238, 0.600],
  [0.190, 0.612], [0.000, 0.618],
];

const P_BISHOP = [
  [0.000, 0.000], [0.320, 0.000], [0.335, 0.012], [0.335, 0.032],
  [0.288, 0.048], [0.240, 0.070], [0.205, 0.100],
  [0.180, 0.145], [0.168, 0.200], [0.162, 0.300],
  [0.170, 0.340], [0.200, 0.364], [0.206, 0.382],
  [0.176, 0.396], [0.186, 0.418], [0.220, 0.446],
  [0.212, 0.486], [0.180, 0.532], [0.150, 0.586],
  [0.126, 0.640], [0.112, 0.686], [0.096, 0.716],
  [0.062, 0.742], [0.000, 0.752],
];

const P_KNIGHT = [
  [0.000, 0.000], [0.330, 0.000], [0.345, 0.012], [0.345, 0.034],
  [0.296, 0.050], [0.248, 0.072], [0.212, 0.104],
  [0.188, 0.150], [0.178, 0.210], [0.176, 0.260],
  [0.200, 0.286], [0.216, 0.306],
  // a flat top, so the carved head has something to sit on
  [0.216, 0.332], [0.000, 0.332],
];

const P_QUEEN = [
  [0.000, 0.000], [0.345, 0.000], [0.360, 0.012], [0.360, 0.036],
  [0.310, 0.052], [0.258, 0.076], [0.220, 0.110],
  [0.192, 0.160], [0.178, 0.230], [0.172, 0.420],
  [0.182, 0.462], [0.214, 0.488], [0.222, 0.508],
  [0.188, 0.522], [0.198, 0.546], [0.238, 0.574],
  [0.252, 0.606], [0.256, 0.648], [0.240, 0.676],
  [0.190, 0.694], [0.130, 0.706], [0.000, 0.712],
];

const P_KING = [
  [0.000, 0.000], [0.360, 0.000], [0.376, 0.012], [0.376, 0.038],
  [0.322, 0.055], [0.268, 0.080], [0.228, 0.116],
  [0.198, 0.168], [0.184, 0.240], [0.178, 0.450],
  [0.188, 0.494], [0.222, 0.522], [0.230, 0.542],
  [0.196, 0.556], [0.206, 0.582], [0.248, 0.612],
  [0.262, 0.646], [0.266, 0.690], [0.248, 0.720],
  [0.196, 0.740], [0.140, 0.752], [0.000, 0.758],
];

// the knight's head, carved as a flat silhouette with a bevelled edge
const KNIGHT_HEAD = [
  [-0.28, 0.00], [0.26, 0.00], [0.29, 0.06], [0.30, 0.16],
  [0.29, 0.28], [0.27, 0.38], [0.24, 0.46],
  [0.19, 0.53], [0.12, 0.58], [0.06, 0.63], [0.02, 0.70],
  [-0.04, 0.62], [-0.12, 0.57], [-0.20, 0.51],
  [-0.31, 0.45], [-0.38, 0.38], [-0.34, 0.31],
  [-0.25, 0.28], [-0.20, 0.23], [-0.18, 0.15],
  [-0.22, 0.07], [-0.26, 0.02],
];

// ---- geometry -------------------------------------------------------------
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

function lathe(points) {
  const v = smooth2(points, 8).map(([x, y]) => new THREE.Vector2(Math.max(0, x), y));
  const g = new THREE.LatheGeometry(v, 128);
  g.computeVertexNormals();
  return g;
}

function envTexture(rend) {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 128;
  const g = c.getContext("2d");
  const grd = g.createLinearGradient(0, 0, 0, 128);
  grd.addColorStop(0.00, "#ffffff");
  grd.addColorStop(0.28, "#f6f2ea");
  grd.addColorStop(0.46, "#d8d2c6");
  grd.addColorStop(0.50, "#a89f90");
  grd.addColorStop(0.72, "#5f5850");
  grd.addColorStop(1.00, "#2b2724");
  g.fillStyle = grd;
  g.fillRect(0, 0, 256, 128);
  // a bright window on the left, which is what gives the pieces their sheen
  const win = g.createRadialGradient(52, 34, 4, 52, 34, 58);
  win.addColorStop(0, "rgba(255,255,255,0.95)");
  win.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = win;
  g.fillRect(0, 0, 128, 80);

  const tex = new THREE.CanvasTexture(c);
  tex.mapping = THREE.EquirectangularReflectionMapping;
  tex.colorSpace = THREE.SRGBColorSpace;
  const pmrem = new THREE.PMREMGenerator(rend);
  const env = pmrem.fromEquirectangular(tex).texture;
  pmrem.dispose();
  tex.dispose();
  return env;
}

// ---- one piece ------------------------------------------------------------
function buildPiece(kind) {
  const g = new THREE.Group();

  if (kind === "n") {
    // base, turned like the others
    g.add(new THREE.Mesh(lathe(P_KNIGHT), null));
    // the head, a bevelled slab
    const pts = KNIGHT_HEAD.map(([x, y]) => [x * 1.05, y * 0.72 + 0.30]);
    const shape = new THREE.Shape();
    shape.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i++) shape.lineTo(pts[i][0], pts[i][1]);
    shape.closePath();
    const geo = new THREE.ExtrudeGeometry(shape, {
      depth: 0.26, bevelEnabled: true, bevelThickness: 0.03,
      bevelSize: 0.02, bevelSegments: 5, curveSegments: 16,
    });
    geo.translate(0, 0, -0.13);
    geo.computeVertexNormals();
    g.add(new THREE.Mesh(geo, null));
    return g;
  }

  const table = { p: P_PAWN, r: P_ROOK, b: P_BISHOP, q: P_QUEEN, k: P_KING };
  g.add(new THREE.Mesh(lathe(table[kind]), null));

  if (kind === "r") {
    // the merlons on the tower
    for (let i = 0; i < 4; i++) {
      const a = (i / 4) * Math.PI * 2 + Math.PI / 4;
      const m = new THREE.Mesh(new THREE.CylinderGeometry(0.085, 0.10, 0.13, 24), null);
      m.position.set(Math.cos(a) * 0.165, 0.605, Math.sin(a) * 0.165);
      g.add(m);
    }
  } else if (kind === "b") {
    g.add(new THREE.Mesh(new THREE.SphereGeometry(0.055, 24, 16), null));
    g.children[g.children.length - 1].position.y = 0.785;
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
    // the cross
    const a = new THREE.Mesh(new THREE.BoxGeometry(0.085, 0.20, 0.085), null);
    a.position.y = 0.855;
    g.add(a);
    const b = new THREE.Mesh(new THREE.BoxGeometry(0.20, 0.085, 0.085), null);
    b.position.y = 0.895;
    g.add(b);
  }
  return g;
}

const MATERIALS = {
  // boxwood, warm cream
  w: () => new THREE.MeshPhysicalMaterial({
    color: 0xe9dcc0, roughness: 0.38, metalness: 0.0,
    clearcoat: 0.30, clearcoatRoughness: 0.40,
    sheen: 0.25, sheenColor: new THREE.Color(0xfff3dc),
    envMapIntensity: 0.75,
  }),
  // ebony, almost black with a warm edge
  b: () => new THREE.MeshPhysicalMaterial({
    color: 0x241a14, roughness: 0.30, metalness: 0.05,
    clearcoat: 0.55, clearcoatRoughness: 0.25,
    envMapIntensity: 1.0,
  }),
};

// ---- rendering ------------------------------------------------------------
function setup() {
  const canvas = document.createElement("canvas");
  canvas.width = SIZE;
  canvas.height = SIZE;
  renderer = new THREE.WebGLRenderer({
    canvas, alpha: true, antialias: true, preserveDrawingBuffer: true,
  });
  renderer.setPixelRatio(1);
  renderer.setSize(SIZE, SIZE, false);
  renderer.setClearColor(0x000000, 0);
  renderer.shadowMap.enabled = false;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;

  envMap = envTexture(renderer);
  scene = new THREE.Scene();
  scene.environment = envMap;

  // The king is 1.0 tall and sits from y=0 to y=1; the camera frames that
  // box for every piece, so their real heights show against each other.
  camera = new THREE.PerspectiveCamera(24, 1, 0.1, 50);
  camera.position.set(0, 1.30, 3.05);
  camera.lookAt(0, 0.52, 0);

  scene.add(new THREE.AmbientLight(0xffffff, 0.55));

  const key = new THREE.DirectionalLight(0xfff0d8, 2.5);
  key.position.set(-2.2, 3.6, 2.6);
  scene.add(key);

  const fill = new THREE.DirectionalLight(0xc8d8ff, 0.75);
  fill.position.set(2.8, 1.6, 1.6);
  scene.add(fill);

  const rim = new THREE.DirectionalLight(0xffffff, 1.1);
  rim.position.set(0.6, 2.4, -3.0);
  scene.add(rim);

  return canvas;
}

function renderPiece(kind, colour) {
  const canvas = setup();
  const group = buildPiece(kind);
  const mat = MATERIALS[colour]();
  group.traverse((o) => { if (o.isMesh) o.material = mat; });
  scene.add(group);
  renderer.render(scene, camera);
  scene.remove(group);
  const copy = document.createElement("canvas");
  copy.width = SIZE;
  copy.height = SIZE;
  copy.getContext("2d").drawImage(canvas, 0, 0);
  return copy;
}

/** Build every piece once. */
export async function buildAll() {
  THREE = await import(THREE_URL);
  const kinds = ["p", "r", "n", "b", "q", "k"];
  const out = { w: {}, b: {} };
  for (const c of ["w", "b"]) {
    for (const k of kinds) {
      const canvas = renderPiece(k, c);
      out[c][k] = canvas;
      cache[c + ":" + k] = canvas;
    }
  }
  if (renderer) { renderer.dispose(); renderer = null; }
  return out;
}

export function pieceImage(colour, kind) {
  return cache[colour + ":" + kind] || null;
}
