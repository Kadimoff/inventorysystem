"use client";

import { useEffect, useRef, useState } from "react";
import { goelKnots, type Ink } from "@/lib/motif";
import { KnotTrack } from "@/components/ui/knot-track";

/**
 * The loom: the carpet cartoon made live.
 *
 * Squared paper, göls and the visitor's cursor share one grid. Moving the
 * pointer lights the cells it crosses, knot by knot, and the trail fades
 * behind it. Sweeping the pointer around a göl spins it like a wheel; when it
 * slows down it settles on the nearest quarter turn, where (being four-fold
 * symmetric) every knot lands back in its own cell, so the registration holds
 * at rest. Knots stay square while they travel, the way a pixel would.
 *
 * Two geometries:
 * - `span`: the field shows `span` cells across its longer side and crops the
 *   rest, exactly like the SVG CartoonField (`xMidYMid slice`), so a canvas
 *   drawn over that SVG lines up knot for knot.
 * - `cell` + `anchor`: fixed cell size in px; one göl is centred on the
 *   element matched by `anchor` (inside the same host), sized to fit it.
 *
 * Honours prefers-reduced-motion (static drawing, no trail, no spin) and stops
 * its animation loop whenever nothing is moving.
 */

export type LoomGoel = {
  seed: string;
  k: number;
  /** top-left cell of the göl's box */
  x: number;
  y: number;
  hollow?: boolean;
};

type Tone = "paper" | "night";

type LiveGoel = LoomGoel & {
  half: number;
  knots: Array<{ x: number; y: number; ink: Ink; delay: number }>;
  theta: number;
  omega: number;
};

type Palette = {
  paper: string;
  minor: string;
  major: string;
  indigo: string;
  madder: string;
  trail: string;
  trailAccent: string;
  cursor: string;
};

const QUARTER = Math.PI / 2;
const SPIN_FRICTION = 1 / 650; // per ms, while spinning freely
const SETTLE_FRICTION = 0.009; // per ms, while settling on a quarter turn
const SETTLE_STIFFNESS = 0.00003; // per ms², spring to the nearest quarter turn
const SETTLE_BELOW = 0.0015; // rad/ms: slower than this, the spring takes over
const MAX_SPIN = 0.02; // rad/ms
const TRAIL_LIFE = 380; // ms for a lit cell to fade
const WEAVE_MS = 260;
const WEAVE_RING_MS = 24; // per ring, centre outwards
const WEAVE_GOEL_MS = 90; // per göl

/** The page's cell size in px (the `--cell` token the paper is ruled with). */
function cssCell() {
  const value = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--cell"));
  return Number.isFinite(value) && value > 4 ? value : 16;
}

/**
 * Lay göls out inside a `cols` × `rows` slot, one per seed (max four), sized to
 * the slot. Positions are whole cells, so every knot fills one cell.
 */
export function arrangeGoels(seeds: string[], cols: number, rows: number): LoomGoel[] {
  const m = Math.min(cols, rows);
  const kFor = (frac: number, lo: number, hi: number) =>
    Math.max(lo, Math.min(hi, Math.floor((m * frac - 1) / 2) - 2));
  const cx = Math.floor(cols / 2);
  const cy = Math.floor(rows / 2);
  const at = (seed: string, k: number, x: number, y: number, hollow?: boolean): LoomGoel => {
    const half = k + 2;
    const n = 2 * half + 1;
    return {
      seed,
      k,
      x: Math.max(0, Math.min(cols - n, Math.round(x) - half)),
      y: Math.max(0, Math.min(rows - n, Math.round(y) - half)),
      hollow,
    };
  };
  const items = seeds.slice(0, 4);
  if (!items.length) return [at("innovation-hub", kFor(0.55, 4, 9), cx, cy, true)];
  if (items.length === 1) return [at(items[0], kFor(0.72, 4, 12), cx, cy)];
  const k = kFor(0.44, 3, 9);
  const off = k + 3; // half a göl plus a cell of air
  if (items.length === 2) {
    return [at(items[0], k, cx - off, cy - off), at(items[1], k, cx + off, cy + off)];
  }
  if (items.length === 3) {
    return [
      at(items[0], k, cx, cy - off),
      at(items[1], k, cx - off, cy + off),
      at(items[2], k, cx + off, cy + off),
    ];
  }
  return [
    at(items[0], k, cx - off, cy - off),
    at(items[1], k, cx + off, cy - off),
    at(items[2], k, cx - off, cy + off),
    at(items[3], k, cx + off, cy + off),
  ];
}

function readPalette(el: Element): Palette {
  const css = getComputedStyle(el);
  const get = (name: string, fallback: string) =>
    css.getPropertyValue(name).trim() || fallback;
  return {
    paper: get("--loom-paper", "transparent"),
    minor: get("--loom-minor", "rgba(35, 48, 107, 0.1)"),
    major: get("--loom-major", "rgba(35, 48, 107, 0.22)"),
    indigo: get("--loom-indigo", "#1d2858"),
    madder: get("--loom-madder", "#9e1b32"),
    trail: get("--loom-trail", "#3e4f9a"),
    trailAccent: get("--loom-trail-accent", "#9e1b32"),
    cursor: get("--loom-cursor", "#9e1b32"),
  };
}

function liveGoel(place: LoomGoel, index: number, previous?: LiveGoel): LiveGoel {
  const knots = goelKnots(place.seed, place.k)
    .filter((knot) => !place.hollow || knot.d === place.k || knot.d === 0)
    .map((knot) => ({
      x: knot.x,
      y: knot.y,
      ink: knot.ink,
      delay: index * WEAVE_GOEL_MS + knot.d * WEAVE_RING_MS,
    }));
  return {
    ...place,
    half: place.k + 2,
    knots,
    theta: previous?.theta ?? 0,
    omega: previous?.omega ?? 0,
  };
}

/** Cells on the straight line between two cells (Bresenham), both ends included. */
function cellsBetween(a: [number, number], b: [number, number]) {
  const out: Array<[number, number]> = [];
  let [x0, y0] = a;
  const [x1, y1] = b;
  const dx = Math.abs(x1 - x0);
  const dy = -Math.abs(y1 - y0);
  const sx = x0 < x1 ? 1 : -1;
  const sy = y0 < y1 ? 1 : -1;
  let err = dx + dy;
  for (let guard = 0; guard < 400; guard++) {
    out.push([x0, y0]);
    if (x0 === x1 && y0 === y1) break;
    const e2 = 2 * err;
    if (e2 >= dy) {
      err += dy;
      x0 += sx;
    }
    if (e2 <= dx) {
      err += dx;
      y0 += sy;
    }
  }
  return out;
}

export function Loom({
  goels = [],
  seeds,
  span,
  cell = 16,
  anchor,
  anchorSeed = "innovation-hub",
  tone = "paper",
  grid = true,
  trail: ownTrail = true,
  weave = true,
  idleTurn = false,
  className,
}: {
  goels?: LoomGoel[];
  /**
   * Göls laid out by `arrangeGoels` inside the host, registered to the page's
   * own ruled paper (`--cell`, document origin). Pass `null` to draw nothing
   * yet (data still loading).
   */
  seeds?: string[] | null;
  span?: number;
  cell?: number;
  anchor?: string;
  anchorSeed?: string;
  tone?: Tone;
  /** rule the paper on the canvas (off when the page itself is ruled) */
  grid?: boolean;
  /** draw the pointer trail here (off when PageTrail draws it) */
  trail?: boolean;
  weave?: boolean;
  idleTurn?: boolean;
  className?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const goelsKey = JSON.stringify(goels);
  const seedsKey = seeds === undefined ? "" : JSON.stringify(seeds);

  useEffect(() => {
    const canvas = canvasRef.current;
    const host = canvas?.parentElement;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !host || !ctx) return;

    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    // a phone has no hover to sweep with: there the göl turns by itself, and a tap spins it
    const coarse = window.matchMedia("(pointer: coarse)").matches;
    const autoTurn = idleTurn || coarse;
    const places: LoomGoel[] = JSON.parse(goelsKey);
    let palette = readPalette(canvas);
    let W = 0;
    let H = 0;
    let c = cell;
    let ox = 0;
    let oy = 0;
    let live: LiveGoel[] = [];
    const trail = new Map<string, number>();
    let cursor: [number, number] | null = null;
    let lastPointer: { x: number; y: number; t: number } | null = null;
    let lastActivity = performance.now();
    let idleSign = 1;
    const born = performance.now();
    let raf = 0;
    let lastFrame = 0;
    let visible = true;
    let idleTimer: number | undefined;

    const layout = () => {
      const rect = host.getBoundingClientRect();
      W = rect.width;
      H = rect.height;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, Math.round(W * dpr));
      canvas.height = Math.max(1, Math.round(H * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      palette = readPalette(canvas);
      const previous = new Map(live.map((g) => [g.seed, g]));

      if (seedsKey) {
        // registered to the page's ruled paper: grid lines sit at multiples
        // of --cell from the document origin
        const list: string[] | null = JSON.parse(seedsKey);
        c = cssCell();
        const docLeft = rect.left + window.scrollX;
        const docTop = rect.top + window.scrollY;
        ox = -(((docLeft % c) + c) % c);
        oy = -(((docTop % c) + c) % c);
        const cols = Math.floor((W - ox) / c);
        const rows = Math.floor((H - oy) / c);
        live = list
          ? arrangeGoels(list, cols, rows).map((p, i) => liveGoel(p, i, previous.get(p.seed)))
          : [];
        return;
      }

      if (span) {
        c = Math.max(W, H) / span;
        ox = (W - span * c) / 2;
        oy = (H - span * c) / 2;
        live = places.map((p, i) => liveGoel(p, i, previous.get(p.seed)));
        return;
      }

      c = cell;
      ox = 0;
      oy = 0;
      live = [];
      const target = anchor ? host.querySelector<HTMLElement>(anchor) : null;
      const box = target?.getBoundingClientRect();
      if (!target || !box || box.width < c * 11 || box.height < c * 11) return;
      const k = Math.max(5, Math.min(10, Math.floor((Math.min(box.width, box.height) / c - 1) / 2) - 2));
      const half = k + 2;
      const cx = box.left - rect.left + box.width / 2;
      const cy = box.top - rect.top + box.height / 2;
      // put the grid where the göl's centre cell is centred on the anchor
      const baseX = cx - (half + 0.5) * c;
      const baseY = cy - (half + 0.5) * c;
      const gx = Math.ceil(baseX / c);
      const gy = Math.ceil(baseY / c);
      ox = baseX - gx * c;
      oy = baseY - gy * c;
      live = [liveGoel({ seed: anchorSeed, k, x: gx, y: gy }, 0, previous.get(anchorSeed))];
    };

    const draw = (now: number) => {
      ctx.clearRect(0, 0, W, H);
      // on the page's own ruled paper the canvas stays transparent
      if (grid && palette.paper && palette.paper !== "transparent" && palette.paper !== "rgba(0, 0, 0, 0)") {
        ctx.fillStyle = palette.paper;
        ctx.fillRect(0, 0, W, H);
      }

      // squared paper: minor line every cell, major every ten
      for (const major of grid ? [false, true] : []) {
        ctx.beginPath();
        const i0 = Math.ceil(-ox / c);
        for (let i = i0; ox + i * c <= W; i++) {
          if ((((i % 10) + 10) % 10 === 0) !== major) continue;
          const x = Math.round(ox + i * c) + 0.5;
          ctx.moveTo(x, 0);
          ctx.lineTo(x, H);
        }
        const j0 = Math.ceil(-oy / c);
        for (let j = j0; oy + j * c <= H; j++) {
          if ((((j % 10) + 10) % 10 === 0) !== major) continue;
          const y = Math.round(oy + j * c) + 0.5;
          ctx.moveTo(0, y);
          ctx.lineTo(W, y);
        }
        ctx.strokeStyle = major ? palette.major : palette.minor;
        ctx.lineWidth = 1;
        ctx.stroke();
      }

      // the cursor's trail, one knot per cell
      const inset = 0.08 * c;
      const size = 0.84 * c;
      for (const [key, value] of ownTrail ? trail : []) {
        const [col, row] = key.split(",").map(Number);
        ctx.globalAlpha = Math.max(0, value) * 0.55;
        ctx.fillStyle = (col * 7 + row * 3) % 11 === 0 ? palette.trailAccent : palette.trail;
        ctx.fillRect(ox + col * c + inset, oy + row * c + inset, size, size);
      }
      ctx.globalAlpha = 1;

      // göls: knots travel on circles around the centre and stay square
      for (const g of live) {
        const cx = ox + (g.x + g.half + 0.5) * c;
        const cy = oy + (g.y + g.half + 0.5) * c;
        const cos = Math.cos(g.theta);
        const sin = Math.sin(g.theta);
        for (const knot of g.knots) {
          let s = 1;
          if (weave && !reduce) {
            const t = (now - born - knot.delay) / WEAVE_MS;
            if (t <= 0) continue;
            s = t >= 1 ? 1 : 1 - Math.pow(1 - t, 3);
          }
          const px = (knot.x - g.half) * c;
          const py = (knot.y - g.half) * c;
          const qx = cx + px * cos - py * sin;
          const qy = cy + px * sin + py * cos;
          const side = size * s;
          const ink = knot.ink === "madder" ? palette.madder : palette.indigo;
          if (g.hollow) {
            ctx.strokeStyle = ink;
            ctx.lineWidth = Math.max(1, 0.12 * c);
            ctx.strokeRect(qx - side / 2, qy - side / 2, side, side);
          } else {
            ctx.fillStyle = ink;
            ctx.fillRect(qx - side / 2, qy - side / 2, side, side);
          }
        }
      }

      if (cursor && ownTrail) {
        ctx.strokeStyle = palette.cursor;
        ctx.lineWidth = 1.5;
        ctx.strokeRect(ox + cursor[0] * c + inset, oy + cursor[1] * c + inset, size, size);
      }
    };

    const step = (dt: number) => {
      let moving = false;
      for (const g of live) {
        const target = Math.round(g.theta / QUARTER) * QUARTER;
        const settling = Math.abs(g.omega) < SETTLE_BELOW;
        let accel = -g.omega * (settling ? SETTLE_FRICTION : SPIN_FRICTION);
        if (settling) accel += (target - g.theta) * SETTLE_STIFFNESS;
        g.omega += accel * dt;
        g.theta += g.omega * dt;
        if (settling && Math.abs(target - g.theta) < 0.002 && Math.abs(g.omega) < 0.00002) {
          // at rest on a quarter turn: every knot is back in a cell
          g.theta = target % (Math.PI * 2);
          g.omega = 0;
        } else {
          moving = true;
        }
      }
      for (const [key, value] of trail) {
        const next = value - dt / TRAIL_LIFE;
        if (next <= 0) trail.delete(key);
        else trail.set(key, next);
      }
      return moving;
    };

    const scheduleIdleTurn = () => {
      window.clearTimeout(idleTimer);
      if (!autoTurn || reduce || !live.length) return;
      idleTimer = window.setTimeout(() => {
        if (performance.now() - lastActivity < 5000) {
          scheduleIdleTurn();
          return;
        }
        for (const g of live) g.omega = 0.0024 * idleSign;
        idleSign = -idleSign;
        wake();
      }, 6500);
    };

    const frame = (now: number) => {
      raf = 0;
      const dt = Math.min(50, lastFrame ? now - lastFrame : 16);
      lastFrame = now;
      const moving = step(dt);
      draw(now);
      const weaving =
        weave && !reduce && now - born < live.length * WEAVE_GOEL_MS + 16 * WEAVE_RING_MS + WEAVE_MS;
      if (visible && (moving || weaving || trail.size > 0 || (cursor && ownTrail))) {
        raf = requestAnimationFrame(frame);
      } else {
        lastFrame = 0;
        scheduleIdleTurn();
      }
    };

    const wake = () => {
      if (!raf && visible) raf = requestAnimationFrame(frame);
    };

    const toCell = (x: number, y: number): [number, number] => [
      Math.floor((x - ox) / c),
      Math.floor((y - oy) / c),
    ];

    const onMove = (event: PointerEvent) => {
      const rect = host.getBoundingClientRect();
      const x = event.clientX - rect.left;
      const y = event.clientY - rect.top;
      const now = performance.now();
      const here = toCell(x, y);
      if (ownTrail) {
        const path = cursor ? cellsBetween(cursor, here) : [here];
        for (const [col, row] of path) trail.set(`${col},${row}`, 1);
        if (trail.size > 480) {
          const oldest = trail.keys().next().value;
          if (oldest) trail.delete(oldest);
        }
      }
      cursor = here;

      if (lastPointer) {
        const dt = Math.max(8, now - lastPointer.t);
        const dx = x - lastPointer.x;
        const dy = y - lastPointer.y;
        for (const g of live) {
          const gx = ox + (g.x + g.half + 0.5) * c;
          const gy = oy + (g.y + g.half + 0.5) * c;
          const rx = x - gx;
          const ry = y - gy;
          const reach = (g.half + 4) * c * 1.5;
          const dist2 = rx * rx + ry * ry;
          if (dist2 > reach * reach) continue;
          // the angle the pointer swept around the centre, as a push on the wheel
          const swept = (rx * dy - ry * dx) / (dist2 + 4 * c * c);
          g.omega = Math.max(-MAX_SPIN, Math.min(MAX_SPIN, g.omega + (swept / dt) * 0.45));
        }
      }
      lastPointer = { x, y, t: now };
      lastActivity = now;
      wake();
    };

    const onDown = (event: PointerEvent) => {
      if (event.pointerType === "mouse") return;
      const rect = host.getBoundingClientRect();
      const x = event.clientX - rect.left;
      const y = event.clientY - rect.top;
      for (const g of live) {
        const gx = ox + (g.x + g.half + 0.5) * c;
        const gy = oy + (g.y + g.half + 0.5) * c;
        const reach = (g.half + 2) * c;
        if (Math.abs(x - gx) > reach || Math.abs(y - gy) > reach) continue;
        // a quarter turn, clockwise when tapped on the right half
        g.omega = Math.max(-MAX_SPIN, Math.min(MAX_SPIN, g.omega + 0.0024 * (x >= gx ? 1 : -1)));
      }
      lastActivity = performance.now();
      wake();
    };

    const onLeave = () => {
      cursor = null;
      lastPointer = null;
      wake();
    };

    layout();
    draw(reduce || !weave ? born + 1e6 : performance.now());
    host.dataset.loom = "live";

    const resize = new ResizeObserver(() => {
      layout();
      draw(performance.now());
      wake();
    });
    resize.observe(host);
    // registered göls must follow the host when content above it moves
    if (seedsKey) resize.observe(document.body);
    // ...and when the host itself is sticky, its offset to the page grid
    // changes as the page scrolls
    let scrollQueued = 0;
    const onScroll = () => {
      if (scrollQueued) return;
      scrollQueued = requestAnimationFrame(() => {
        scrollQueued = 0;
        const rect = host.getBoundingClientRect();
        const nx = -((((rect.left + window.scrollX) % c) + c) % c);
        const ny = -((((rect.top + window.scrollY) % c) + c) % c);
        if (Math.abs(nx - ox) < 0.5 && Math.abs(ny - oy) < 0.5) return;
        layout();
        draw(performance.now());
      });
    };
    if (seedsKey) window.addEventListener("scroll", onScroll, { passive: true });

    if (reduce) {
      return () => {
        resize.disconnect();
        window.removeEventListener("scroll", onScroll);
        cancelAnimationFrame(scrollQueued);
        delete host.dataset.loom;
      };
    }

    const seen = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      if (visible) wake();
    });
    seen.observe(canvas);
    host.addEventListener("pointermove", onMove);
    host.addEventListener("pointerleave", onLeave);
    host.addEventListener("pointerdown", onDown);
    wake();

    return () => {
      cancelAnimationFrame(raf);
      cancelAnimationFrame(scrollQueued);
      window.clearTimeout(idleTimer);
      window.removeEventListener("scroll", onScroll);
      resize.disconnect();
      seen.disconnect();
      host.removeEventListener("pointermove", onMove);
      host.removeEventListener("pointerleave", onLeave);
      host.removeEventListener("pointerdown", onDown);
      delete host.dataset.loom;
    };
  }, [goelsKey, seedsKey, span, cell, anchor, anchorSeed, grid, ownTrail, weave, idleTurn]);

  return (
    <canvas
      ref={canvasRef}
      className={`loom ${className || ""}`}
      data-tone={tone}
      aria-hidden="true"
    />
  );
}

/**
 * The pointer's trail over the whole page. The page itself is ruled with
 * squared paper (html background, `--cell`); this fixed canvas sits under the
 * content and lights the cells the pointer crosses, knot by knot, in document
 * coordinates so the trail stays on the paper while the page scrolls.
 * Fine pointers only; nothing at all under reduced motion.
 */
export function PageTrail() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    if (!window.matchMedia("(pointer: fine)").matches) return;

    let palette = readPalette(canvas);
    let c = cssCell();
    let W = 0;
    let H = 0;
    const trail = new Map<string, number>();
    let cursor: [number, number] | null = null;
    let client: { x: number; y: number } | null = null;
    let raf = 0;
    let lastFrame = 0;

    const size = () => {
      W = window.innerWidth;
      H = window.innerHeight;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(W * dpr);
      canvas.height = Math.round(H * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      palette = readPalette(canvas);
      c = cssCell();
    };

    const draw = () => {
      ctx.clearRect(0, 0, W, H);
      const sx = window.scrollX;
      const sy = window.scrollY;
      const inset = 0.08 * c;
      const side = 0.84 * c;
      for (const [key, value] of trail) {
        const [col, row] = key.split(",").map(Number);
        const x = col * c - sx;
        const y = row * c - sy;
        if (x < -c || y < -c || x > W || y > H) continue;
        ctx.globalAlpha = value * 0.5;
        ctx.fillStyle = (col * 7 + row * 3) % 11 === 0 ? palette.trailAccent : palette.trail;
        ctx.fillRect(x + inset, y + inset, side, side);
      }
      ctx.globalAlpha = 1;
      if (cursor) {
        ctx.strokeStyle = palette.cursor;
        ctx.lineWidth = 1.5;
        ctx.strokeRect(cursor[0] * c - sx + inset, cursor[1] * c - sy + inset, side, side);
      }
    };

    const frame = (now: number) => {
      raf = 0;
      const dt = Math.min(50, lastFrame ? now - lastFrame : 16);
      lastFrame = now;
      for (const [key, value] of trail) {
        const next = value - dt / TRAIL_LIFE;
        if (next <= 0) trail.delete(key);
        else trail.set(key, next);
      }
      draw();
      if (trail.size > 0) raf = requestAnimationFrame(frame);
      else lastFrame = 0;
    };
    const wake = () => {
      if (!raf) raf = requestAnimationFrame(frame);
    };

    const cellAt = (x: number, y: number): [number, number] => [
      Math.floor((x + window.scrollX) / c),
      Math.floor((y + window.scrollY) / c),
    ];

    const onMove = (event: PointerEvent) => {
      if (event.pointerType !== "mouse" && event.pointerType !== "pen") return;
      client = { x: event.clientX, y: event.clientY };
      const here = cellAt(event.clientX, event.clientY);
      if (cursor && here[0] === cursor[0] && here[1] === cursor[1]) return;
      const path = cursor ? cellsBetween(cursor, here) : [here];
      for (const [col, row] of path) trail.set(`${col},${row}`, 1);
      if (trail.size > 360) {
        const oldest = trail.keys().next().value;
        if (oldest) trail.delete(oldest);
      }
      cursor = here;
      wake();
    };
    const onScroll = () => {
      if (client) cursor = cellAt(client.x, client.y);
      if (trail.size || cursor) {
        draw();
        wake();
      }
    };
    const onLeave = (event: MouseEvent) => {
      if (event.relatedTarget) return;
      cursor = null;
      client = null;
      draw();
    };

    size();
    window.addEventListener("resize", size);
    window.addEventListener("pointermove", onMove, { passive: true });
    window.addEventListener("scroll", onScroll, { passive: true });
    document.addEventListener("mouseout", onLeave);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", size);
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("scroll", onScroll);
      document.removeEventListener("mouseout", onLeave);
    };
  }, []);
  return <canvas ref={canvasRef} className="page-trail" aria-hidden="true" />;
}

const DEMO_FLOW = ["draft", "submitted", "in_review", "approved"];

/**
 * A request travelling the knot track on a loop: says what "a knot" means
 * next to the göl. Decorative (the copy beside it says the same in words).
 */
export function KnotTrackDemo({ label }: { label: string }) {
  const [index, setIndex] = useState(0);
  useEffect(() => {
    // reduced motion: hold one meaningful frame instead of looping
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const hold = window.setTimeout(() => setIndex(2), 0);
      return () => window.clearTimeout(hold);
    }
    const timer = window.setInterval(
      () => setIndex((value) => (value + 1) % (DEMO_FLOW.length + 1)),
      1500,
    );
    return () => window.clearInterval(timer);
  }, []);
  const status = DEMO_FLOW[Math.min(index, DEMO_FLOW.length - 1)];
  return (
    <div className="knot-demo on-night" aria-hidden="true">
      <span className="knot-demo-label">{label}</span>
      <KnotTrack status={status} />
    </div>
  );
}
