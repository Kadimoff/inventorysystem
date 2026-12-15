import { useId } from "react";
import { goelKnots, goelSize, type Ink } from "@/lib/motif";

const INK: Record<Ink, string> = {
  indigo: "var(--indigo-800)",
  madder: "var(--madder-700)",
};

type GoelProps = {
  seed: string;
  /** diamond radius in knots */
  k?: number;
  /** fill knots in from the centre on mount */
  animate?: boolean;
  /** draw outline only (no live content yet) */
  hollow?: boolean;
  title?: string;
  className?: string;
};

/** One carpet medallion (göl), drawn knot by knot from a seed. */
export function Goel({
  seed,
  k = 6,
  animate = false,
  hollow = false,
  title,
  className,
}: GoelProps) {
  const n = goelSize(k);
  const knots = goelKnots(seed, k).filter(
    (knot) => !hollow || knot.d === k || knot.d === 0,
  );
  return (
    <svg
      className={`motif ${className || ""}`}
      viewBox={`0 0 ${n} ${n}`}
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
      aria-label={title}
    >
      {knots.map((knot) => (
        <rect
          key={`${knot.x}-${knot.y}`}
          x={knot.x + 0.06}
          y={knot.y + 0.06}
          width={0.88}
          height={0.88}
          fill={hollow ? "none" : INK[knot.ink]}
          stroke={hollow ? INK[knot.ink] : undefined}
          strokeWidth={hollow ? 0.12 : undefined}
          data-knot={animate ? "" : undefined}
          style={
            animate
              ? ({ "--d": knot.d * 70 } as React.CSSProperties)
              : undefined
          }
        />
      ))}
    </svg>
  );
}

/** The portal's mark: a small fixed göl. */
export function BrandMark({ className }: { className?: string }) {
  const cells: Array<[number, number, Ink]> = [];
  const half = 3;
  for (let u = -half; u <= half; u++) {
    for (let v = -half; v <= half; v++) {
      const d = Math.abs(u) + Math.abs(v);
      if (d === 3) cells.push([u + half, v + half, "indigo"]);
      if (d === 0) cells.push([u + half, v + half, "madder"]);
      if (d === 1 && (u === 0 || v === 0)) cells.push([u + half, v + half, "indigo"]);
    }
  }
  return (
    <svg
      className={`brand-mark ${className || ""}`}
      viewBox="0 0 7 7"
      aria-hidden="true"
      shapeRendering="crispEdges"
    >
      {cells.map(([x, y, ink]) => (
        <rect
          key={`${x}-${y}`}
          x={x}
          y={y}
          width={1}
          height={1}
          fill={ink === "indigo" ? "currentColor" : INK.madder}
        />
      ))}
    </svg>
  );
}

/** Haşiyə: the stepped border band that closes and opens regions. */
export function Band({
  id,
  accent = "var(--madder-700)",
  className,
}: {
  id: string;
  accent?: string;
  className?: string;
}) {
  const pid = `band-${id}`;
  return (
    <svg
      className={`band ${className || ""}`}
      aria-hidden="true"
      preserveAspectRatio="none"
      shapeRendering="crispEdges"
    >
      <defs>
        <pattern
          id={pid}
          width="32"
          height="24"
          patternUnits="userSpaceOnUse"
        >
          <rect x="0" y="0" width="32" height="2" fill="currentColor" />
          <path
            d="M0 24 V20 H4 V16 H8 V12 H12 V8 H20 V12 H24 V16 H28 V20 H32 V24 Z"
            fill="currentColor"
          />
          <rect x="14" y="2" width="4" height="4" fill={accent} />
          <rect x="0" y="12" width="2" height="4" fill={accent} />
          <rect x="30" y="12" width="2" height="4" fill={accent} />
        </pattern>
      </defs>
      <rect width="100%" height="24" fill={`url(#${pid})`} />
    </svg>
  );
}

type FieldProgram = { slug: string; name: string };

/**
 * The home medallion: a carpet field with one göl per open program.
 * With no open program it draws a single hollow göl.
 */
export function MedallionField({
  programs,
  animate = true,
}: {
  programs: FieldProgram[];
  animate?: boolean;
}) {
  const items = programs.slice(0, 4);
  if (!items.length) {
    return (
      <Goel
        seed="innovation-hub"
        k={8}
        hollow
        title="Hazırda açıq proqram yoxdur"
      />
    );
  }
  if (items.length === 1) {
    return (
      <Goel
        seed={items[0].slug}
        k={9}
        animate={animate}
        title={items[0].name}
      />
    );
  }
  return (
    <div className="medallion-grid" data-count={items.length}>
      {items.map((program) => (
        <Goel
          key={program.slug}
          seed={program.slug}
          k={5}
          animate={animate}
          title={program.name}
        />
      ))}
    </div>
  );
}

type Placement = { seed: string; k: number; x: number; y: number; hollow?: boolean };

/** Where each göl sits on the cartoon, in whole knots, so every knot fills one cell. */
function placeGoels(seeds: string[], size: number): Placement[] {
  const centred = (k: number) => Math.floor((size - goelSize(k)) / 2);
  const items = seeds.slice(0, 4);
  if (!items.length) {
    const k = 8;
    return [{ seed: "innovation-hub", k, x: centred(k), y: centred(k), hollow: true }];
  }
  if (items.length === 1) {
    const k = 10;
    return [{ seed: items[0], k, x: centred(k), y: centred(k) }];
  }
  if (items.length === 2) {
    return [
      { seed: items[0], k: 6, x: 10, y: 10 },
      { seed: items[1], k: 6, x: 29, y: 29 },
    ];
  }
  if (items.length === 3) {
    return [
      { seed: items[0], k: 5, x: 20, y: 7 },
      { seed: items[1], k: 5, x: 9, y: 31 },
      { seed: items[2], k: 5, x: 31, y: 31 },
    ];
  }
  return [
    { seed: items[0], k: 5, x: 11, y: 11 },
    { seed: items[1], k: 5, x: 30, y: 11 },
    { seed: items[2], k: 5, x: 11, y: 30 },
    { seed: items[3], k: 5, x: 30, y: 30 },
  ];
}

/**
 * The carpet cartoon itself: squared paper and the göls drawn on the same grid,
 * one knot per cell. Paper and knots share one coordinate system, so the
 * registration holds at any size; the field crops (never stretches) to its box.
 */
export function CartoonField({
  seeds,
  tone = "paper",
  animate = true,
  title,
  className,
}: {
  seeds: string[];
  tone?: "paper" | "night";
  animate?: boolean;
  title?: string;
  className?: string;
}) {
  const size = 56;
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const placements = placeGoels(seeds, size);
  return (
    <svg
      className={`cartoon-svg ${className || ""}`}
      data-tone={tone}
      viewBox={`0 0 ${size} ${size}`}
      preserveAspectRatio="xMidYMid slice"
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
      aria-label={title}
    >
      <defs>
        <pattern id={`${uid}m`} width="1" height="1" patternUnits="userSpaceOnUse">
          <path d="M1 0V1H0" fill="none" className="cartoon-minor" strokeWidth="0.05" />
        </pattern>
        <pattern id={`${uid}M`} width="10" height="10" patternUnits="userSpaceOnUse">
          <path d="M10 0V10H0" fill="none" className="cartoon-major" strokeWidth="0.09" />
        </pattern>
      </defs>
      <rect x="-56" y="-56" width={size * 3} height={size * 3} className="cartoon-paper" />
      <rect x="-56" y="-56" width={size * 3} height={size * 3} fill={`url(#${uid}m)`} />
      <rect x="-56" y="-56" width={size * 3} height={size * 3} fill={`url(#${uid}M)`} />
      {placements.map((place, index) => (
        <g key={`${place.seed}-${index}`} transform={`translate(${place.x} ${place.y})`}>
          {goelKnots(place.seed, place.k)
            .filter((knot) => !place.hollow || knot.d === place.k || knot.d === 0)
            .map((knot) => (
              <rect
                key={`${knot.x}-${knot.y}`}
                x={knot.x + 0.08}
                y={knot.y + 0.08}
                width={0.84}
                height={0.84}
                className={`cartoon-knot cartoon-${knot.ink}${place.hollow ? " cartoon-hollow" : ""}`}
                data-knot={animate ? "" : undefined}
                style={
                  animate
                    ? ({ "--d": index * 160 + knot.d * 60 } as React.CSSProperties)
                    : undefined
                }
              />
            ))}
        </g>
      ))}
    </svg>
  );
}
