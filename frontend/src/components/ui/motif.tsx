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
