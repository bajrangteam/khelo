// ---------------------------------------------------------------------------
// Khelo Chess - the pieces, as real 3D objects
//
// Each piece is turned on a lathe (a profile revolved around its axis), lit by
// three lights, and rendered once into a small transparent canvas. The board
// then draws those finished images, which is why they look rendered rather
// than drawn, and why the board itself stays perfectly sharp.
// ---------------------------------------------------------------------------

const THREE_URL = "https://cdn.jsdelivr.net/npm/three@0.186.1/build/three.module.js";
const SIZE = 320;               // each piece is rendered at this size

let THREE = null;
const cache = {};               // "w:p" -> HTMLCanvasElement

// ---- the profiles ---------------------------------------------------------
// x is the radius, y the height, both in a unit where the piece is 1 tall.

const P_PAWN = [
  [0.00, 0.00], [0.36, 0.00], [0.38, 0.03], [0.36, 0.08],
  [0.22, 0.11], [0.19, 0.14], [0.22, 0.17], [0.14, 0.21],
  [0.12, 0.42], [0.14, 0.46], [0.21, 0.50], [0.21, 0.54],
  [0.14, 0.57], [0.15, 0.62], [0.17, 0.68], [0.17, 0.74],
  [0.13, 0.79], [0.07, 0.82], [0.00, 0.83],
];

const P_ROOK = [
  [0.00, 0.00], [0.40, 0.00], [0.42, 0.03], [0.40, 0.08],
  [0.28, 0.11], [0.26, 0.14], [0.29, 0.17], [0.24, 0.21],
  [0.21, 0.62], [0.24, 0.66], [0.31, 0.70], [0.31, 0.74],
  [0.26, 0.77], [0.30, 0.82], [0.30, 0.88], [0.00, 0.88],
];

const P_BISHOP = [
  [0.00, 0.00], [0.36, 0.00], [0.38, 0.03], [0.36, 0.08],
  [0.21, 0.11], [0.18, 0.14], [0.21, 0.17], [0.13, 0.22],
  [0.11, 0.40], [0.14, 0.44], [0.21, 0.48], [0.21, 0.53],
  [0.12, 0.56], [0.10, 0.62], [0.14, 0.66], [0.13, 0.74],
  [0.10, 0.82], [0.06, 0.87], [0.00, 0.90],
];

const P_QUEEN = [
  [0.00, 0.00], [0.40, 0.00], [0.42, 0.03], [0.40, 0.08],
  [0.25, 0.11], [0.22, 0.14], [0.25, 0.17], [0.17, 0.22],
  [0.14, 0.44], [0.18, 0.49], [0.25, 0.53], [0.25, 0.57],
  [0.16, 0.60], [0.20, 0.68], [0.22, 0.76], [0.19, 0.82],
  [0.12, 0.86], [0.00, 0.88],
];

const P_KING = [
  [0.00, 0.00], [0.41, 0.00], [0.43, 0.03], [0.41, 0.08],
  [0.26, 0.11], [0.23, 0.14], [0.26, 0.17], [0.18, 0.22],
  [0.15, 0.44], [0.19, 0.49], [0.26, 0.53], [0.26, 0.57],
  [0.17, 0.60], [0.21, 0.68], [0.23, 0.76], [0.20, 0.82],
  [0.13, 0.85], [0.00, 0.86],
];

// the knight is not a shape you can turn on a lathe, so it is a flat
// silhouette with a bevelled edge, which is how a real set carves it
// traced clockwise from the base: up the back of the neck, over the mane,
// the ear, down the face, out along the muzzle, then back down the chest
const KNIGHT_OUTLINE = [
  // base, then up the back of the neck
  [-0.30, 0.00], [0.28, 0.00], [0.30, 0.12], [0.30, 0.30],
  [0.28, 0.48], [0.24, 0.62],
  // mane rises to the poll
  [0.17, 0.72], [0.09, 0.80], [0.04, 0.88],
  // the ear
  [0.00, 1.00], [-0.06, 0.88],
  // forehead, then the face slopes down to the muzzle
  [-0.14, 0.82], [-0.24, 0.74], [-0.34, 0.66],
  [-0.46, 0.60], [-0.50, 0.52],
  // the jaw and throat
  [-0.42, 0.46], [-0.31, 0.43], [-0.25, 0.36],
  [-0.22, 0.24], [-0.26, 0.12], [-0.29, 0.06],
];

/**
 * A Catmull-Rom spline through the control points.
 *
 * Turning a lathe straight through the control points gives visible corners,
 * which is what made the pieces look carved out of a bar of soap. Passing them
 * through a spline first rounds every join, the way a real profile is cut.
 */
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

function lathe(points, seg) {
  // 6 steps between each pair of control points, then 96 slices around:
  // smooth in both directions
  const v = smooth2(points, 6).map(([x, y]) => new THREE.Vector2(Math.max(0, x), y));
  const g = new THREE.LatheGeometry(v, seg || 96);
  g.computeVertexNormals();
  return g;
}

function box(w, h, d, x, y, z) {
  const g = new THREE.BoxGeometry(w, h, d);
  g.translate(x, y, z);
  return g;
}

function cone(r, h, x, y, z) {
  const g = new THREE.ConeGeometry(r, h, 24);
  g.translate(x, y, z);
  return g;
}

function sphere(r, x, y, z) {
  const g = new THREE.SphereGeometry(r, 24, 16);
  g.translate(x, y, z);
  return g;
}

// ---- one piece, as a group ------------------------------------------------
function buildPiece(kind) {
  const g = new THREE.Group();

  if (kind === "n") {
    // the corners are the point: an ear and a muzzle are not curves
    const shape = new THREE.Shape();
    KNIGHT_OUTLINE.forEach(([x, y], i) => {
      const px = x * 1.02, py = y * 0.86 + 0.02;
      if (i === 0) shape.moveTo(px, py); else shape.lineTo(px, py);
    });
    shape.closePath();
    // a light bevel only: a heavy one rounds the muzzle away at small sizes
    const geo = new THREE.ExtrudeGeometry(shape, {
      depth: 0.30, bevelEnabled: true, bevelThickness: 0.018,
      bevelSize: 0.014, bevelSegments: 4, curveSegments: 12
    });
    geo.translate(0, 0, -0.17);
    geo.computeVertexNormals();
    g.add(new THREE.Mesh(geo, null));
    return g;
  }

  if (kind === "r") {
    g.add(new THREE.Mesh(lathe(P_ROOK), null));
    // the merlons on top
    for (let i = 0; i < 4; i++) {
      const a = (i / 4) * Math.PI * 2 + Math.PI / 4;
      const m = new THREE.Mesh(new THREE.CylinderGeometry(0.072, 0.088, 0.15, 24),
                               null);
      // sunk into the rim, so it looks cut from the same block
      m.position.set(Math.cos(a) * 0.205, 0.875, Math.sin(a) * 0.205);
      g.add(m);
    }
    return g;
  }

  if (kind === "b") {
    g.add(new THREE.Mesh(lathe(P_BISHOP), null));
    g.add(new THREE.Mesh(sphere(0.075, 0, 0.95, 0), null));
    return g;
  }

  if (kind === "q") {
    g.add(new THREE.Mesh(lathe(P_QUEEN), null));
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * Math.PI * 2;
      g.add(new THREE.Mesh(cone(0.05, 0.10,
        Math.cos(a) * 0.185, 0.905, Math.sin(a) * 0.185), null));
      g.add(new THREE.Mesh(sphere(0.032,
        Math.cos(a) * 0.185, 0.955, Math.sin(a) * 0.185), null));
    }
    g.add(new THREE.Mesh(sphere(0.055, 0, 0.955, 0), null));
    return g;
  }

  if (kind === "k") {
    g.add(new THREE.Mesh(lathe(P_KING), null));
    // the cross
    g.add(new THREE.Mesh(box(0.09, 0.30, 0.09, 0, 0.99, 0), null));
    g.add(new THREE.Mesh(box(0.22, 0.09, 0.09, 0, 1.02, 0), null));
    return g;
  }

  g.add(new THREE.Mesh(lathe(P_PAWN), null));
  return g;
}

// ---- render one piece to a canvas ---------------------------------------
let renderer = null, scene = null, camera = null, envMap = null;

/** A tiny studio: bright above, dark below, soft in between. */
function makeEnvironment(rend) {
  const c = document.createElement("canvas");
  c.width = 128;
  c.height = 64;
  const g = c.getContext("2d");
  const grd = g.createLinearGradient(0, 0, 0, 64);
  grd.addColorStop(0.00, "#ffffff");
  grd.addColorStop(0.30, "#f2f4f8");
  grd.addColorStop(0.48, "#cdd5e2");
  grd.addColorStop(0.52, "#9aa3b2");
  grd.addColorStop(0.78, "#565c66");
  grd.addColorStop(1.00, "#2c3037");
  g.fillStyle = grd;
  g.fillRect(0, 0, 128, 64);

  const tex = new THREE.CanvasTexture(c);
  tex.mapping = THREE.EquirectangularReflectionMapping;
  tex.colorSpace = THREE.SRGBColorSpace;
  const pmrem = new THREE.PMREMGenerator(rend);
  const env = pmrem.fromEquirectangular(tex).texture;
  pmrem.dispose();
  tex.dispose();
  return env;
}

function setup() {
  const canvas = document.createElement("canvas");
  canvas.width = SIZE;
  canvas.height = SIZE;
  renderer = new THREE.WebGLRenderer({
    canvas: canvas, alpha: true, antialias: true, preserveDrawingBuffer: true
  });
  renderer.setPixelRatio(1);
  renderer.setSize(SIZE, SIZE, false);
  renderer.setClearColor(0x000000, 0);

  envMap = makeEnvironment(renderer);
  scene = new THREE.Scene();
  scene.environment = envMap;
  // The piece sits at y = -0.44..0.51 after the offset below, so the camera
  // has to look at its middle (about 0.05), not at the top of the board.
  // Getting this wrong is what left every piece small and sitting low.
  camera = new THREE.PerspectiveCamera(26, 1, 0.1, 100);
  camera.position.set(0, 0.62, 2.38);
  camera.lookAt(0, 0.06, 0);

  scene.add(new THREE.AmbientLight(0xffffff, 1.05));

  const key = new THREE.DirectionalLight(0xfff4e0, 1.9);
  key.position.set(-2.4, 4.2, 3.0);
  scene.add(key);

  const fill = new THREE.DirectionalLight(0x9fc4ff, 0.85);
  fill.position.set(3.2, 1.8, 1.4);
  scene.add(fill);

  const rim = new THREE.DirectionalLight(0xffffff, 0.9);
  rim.position.set(0.4, 2.0, -3.2);
  scene.add(rim);

  return canvas;
}

const MATERIALS = {
  w: () => new THREE.MeshPhysicalMaterial({
    color: 0xefe6cf, roughness: 0.40, metalness: 0.0,
    clearcoat: 0.22, clearcoatRoughness: 0.40,
    envMapIntensity: 0.45
  }),
  b: () => new THREE.MeshPhysicalMaterial({
    color: 0x2f353c, roughness: 0.20, metalness: 0.42,
    clearcoat: 0.70, clearcoatRoughness: 0.20,
    envMapIntensity: 1.05
  })
};

function renderPiece(kind, colour) {
  const canvas = setup();
  const group = buildPiece(kind);
  const mat = MATERIALS[colour]();
  group.traverse((o) => { if (o.isMesh) o.material = mat; });
  group.position.y = -0.44;
  scene.add(group);
  renderer.render(scene, camera);
  scene.remove(group);
  return canvas;
}

/** Build every piece once. Returns a promise that resolves when they exist. */
export async function buildAll() {
  THREE = await import(THREE_URL);
  const kinds = ["p", "r", "n", "b", "q", "k"];
  const out = { w: {}, b: {} };
  for (const c of ["w", "b"]) {
    for (const k of kinds) {
      const canvas = renderPiece(k, c);
      // copy it, because the next render reuses the same WebGL canvas
      const copy = document.createElement("canvas");
      copy.width = SIZE;
      copy.height = SIZE;
      copy.getContext("2d").drawImage(canvas, 0, 0);
      out[c][k] = copy;
      cache[c + ":" + k] = copy;
    }
  }
  renderer.dispose();
  return out;
}

export function pieceImage(colour, kind) {
  return cache[colour + ":" + kind] || null;
}
