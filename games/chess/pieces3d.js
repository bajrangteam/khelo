// ---------------------------------------------------------------------------
// Khelo Chess - the pieces, as real 3D objects
//
// Each piece is turned on a lathe (a profile revolved around its axis), lit by
// three lights, and rendered once into a small transparent canvas. The board
// then draws those finished images, which is why they look rendered rather
// than drawn, and why the board itself stays perfectly sharp.
// ---------------------------------------------------------------------------

const THREE_URL = "https://cdn.jsdelivr.net/npm/three@0.186.1/build/three.module.js";
const SIZE = 256;               // each piece is rendered at this size

let THREE = null;
const cache = {};               // "w:p" -> HTMLCanvasElement

// ---- the profiles ---------------------------------------------------------
// x is the radius, y the height, both in a unit where the piece is 1 tall.

const P_PAWN = [
  [0.00, 0.00], [0.34, 0.00], [0.36, 0.03], [0.34, 0.07],
  [0.20, 0.10], [0.17, 0.13], [0.20, 0.16], [0.13, 0.20],
  [0.11, 0.34], [0.13, 0.38], [0.19, 0.42], [0.19, 0.46],
  [0.12, 0.49], [0.15, 0.55], [0.19, 0.63], [0.19, 0.72],
  [0.15, 0.80], [0.09, 0.86], [0.00, 0.89],
];

const P_ROOK = [
  [0.00, 0.00], [0.40, 0.00], [0.42, 0.03], [0.40, 0.08],
  [0.28, 0.11], [0.26, 0.14], [0.29, 0.17], [0.24, 0.21],
  [0.21, 0.62], [0.24, 0.66], [0.31, 0.70], [0.31, 0.74],
  [0.26, 0.77], [0.30, 0.82], [0.30, 0.88], [0.00, 0.88],
];

const P_BISHOP = [
  [0.00, 0.00], [0.36, 0.00], [0.38, 0.03], [0.36, 0.07],
  [0.22, 0.10], [0.19, 0.13], [0.22, 0.16], [0.15, 0.20],
  [0.13, 0.36], [0.16, 0.40], [0.22, 0.44], [0.22, 0.48],
  [0.14, 0.51], [0.17, 0.58], [0.15, 0.68], [0.11, 0.78],
  [0.07, 0.85], [0.05, 0.88], [0.00, 0.90],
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
  [-0.30, 0.00], [0.28, 0.00], [0.30, 0.10], [0.31, 0.26],
  [0.30, 0.42], [0.27, 0.56], [0.23, 0.66],
  [0.17, 0.74], [0.10, 0.81], [0.05, 0.88], [0.02, 1.00],
  [-0.04, 0.87], [-0.13, 0.81], [-0.22, 0.74],
  [-0.33, 0.68], [-0.46, 0.62], [-0.51, 0.55],
  [-0.45, 0.48], [-0.33, 0.45], [-0.25, 0.39],
  [-0.22, 0.30], [-0.26, 0.18], [-0.29, 0.08],
];

function lathe(points, seg) {
  const v = points.map(([x, y]) => new THREE.Vector2(x, y));
  const g = new THREE.LatheGeometry(v, seg || 48);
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
    const shape = new THREE.Shape();
    KNIGHT_OUTLINE.forEach(([x, y], i) => {
      const px = x * 1.15, py = y * 0.92 + 0.04;
      if (i === 0) shape.moveTo(px, py); else shape.lineTo(px, py);
    });
    shape.closePath();
    // a light bevel only: a heavy one rounds the muzzle away at small sizes
    const geo = new THREE.ExtrudeGeometry(shape, {
      depth: 0.30, bevelEnabled: true, bevelThickness: 0.025,
      bevelSize: 0.018, bevelSegments: 2, curveSegments: 6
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
      g.add(new THREE.Mesh(box(0.16, 0.13, 0.16,
        Math.cos(a) * 0.22, 0.93, Math.sin(a) * 0.22), null));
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
    for (let i = 0; i < 7; i++) {
      const a = (i / 7) * Math.PI * 2;
      g.add(new THREE.Mesh(cone(0.055, 0.12,
        Math.cos(a) * 0.19, 0.92, Math.sin(a) * 0.19), null));
    }
    g.add(new THREE.Mesh(sphere(0.06, 0, 0.97, 0), null));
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
let renderer = null, scene = null, camera = null;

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

  scene = new THREE.Scene();
  // framed tight, so the piece fills the picture and nothing is wasted
  camera = new THREE.PerspectiveCamera(26, 1, 0.1, 100);
  camera.position.set(0, 1.42, 2.62);
  camera.lookAt(0, 0.47, 0);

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
  w: () => new THREE.MeshStandardMaterial({
    color: 0xf6efdd, roughness: 0.34, metalness: 0.05,
    emissive: 0x241d10, emissiveIntensity: 0.30
  }),
  b: () => new THREE.MeshStandardMaterial({
    color: 0x2b3038, roughness: 0.34, metalness: 0.30,
    emissive: 0x06080b, emissiveIntensity: 0.35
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
