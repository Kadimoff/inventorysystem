/**
 * Göl generator: a carpet medallion laid knot by knot on a square grid.
 * Deterministic from a seed string, four-fold symmetric, crisp geometry only.
 */

export type Ink = "indigo" | "madder";
export type Knot = { x: number; y: number; ink: Ink; d: number };

function hash(seed: string) {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function rng(seed: string) {
  let a = hash(seed) || 1;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Grid edge length for a göl of radius k (diamond radius + hooks). */
export function goelSize(k: number) {
  return 2 * (k + 2) + 1;
}

export function goelKnots(seed: string, k = 6): Knot[] {
  const rand = rng(seed || "innovation-hub");
  const half = k + 2;
  // Identity first, so one record keeps one face at every size: the
  // features are drawn before anything that depends on k, and the inner
  // rings come from a fixed ten-step table that is sampled to the radius
  // (the pattern scales instead of changing).
  const cross = rand() > 0.35;
  const hooks = rand() > 0.25;
  const corners = rand() > 0.4;
  const RING_STEPS = 10;
  const table: Array<Ink | null> = ["madder"];
  for (let i = 1; i < RING_STEPS; i++) {
    const r = rand();
    const ink: Ink | null = r < 0.42 ? null : r < 0.78 ? "indigo" : "madder";
    table.push(ink && ink === table[i - 1] ? null : ink);
  }
  const rings: Array<Ink | null> = Array.from({ length: k + 1 }, () => null);
  rings[k] = "indigo";
  rings[0] = "madder";
  let previousStep = 0;
  for (let d = 1; d <= k - 2; d++) {
    const step = Math.min(RING_STEPS - 1, Math.max(1, Math.round((d / k) * (RING_STEPS - 1))));
    // a step already used by the ring inside leaves a gap, so rings never fuse
    rings[d] = step === previousStep ? null : table[step];
    if (rings[d] && rings[d] === rings[d - 1]) rings[d] = null;
    previousStep = step;
  }

  const cells = new Map<string, Knot>();
  const put = (u: number, v: number, ink: Ink) => {
    const d = Math.abs(u) + Math.abs(v);
    for (const [su, sv] of [
      [u, v],
      [-u, v],
      [u, -v],
      [-u, -v],
      [v, u],
      [-v, u],
      [v, -u],
      [-v, -u],
    ]) {
      cells.set(`${su},${sv}`, { x: su + half, y: sv + half, ink, d });
    }
  };

  for (let u = 0; u <= k; u++) {
    for (let v = 0; v <= u; v++) {
      const d = u + v;
      if (d > k) continue;
      const ink = rings[d];
      if (ink) put(u, v, ink);
      else if (cross && v === 0 && d < k - 1 && d % 2 === 0) put(u, v, "indigo");
    }
  }

  if (hooks) {
    put(k + 1, 0, "madder");
    put(k + 2, 0, "madder");
    put(k + 2, 1, "madder");
  }

  if (corners) {
    const c = Math.ceil(k / 2) + 1;
    put(c, c, "madder");
    put(c + 1, c, "indigo");
  }

  return Array.from(cells.values());
}
