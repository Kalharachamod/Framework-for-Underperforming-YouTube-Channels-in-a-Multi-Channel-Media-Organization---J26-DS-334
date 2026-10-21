/**
 * Dependency-free SVG trend line. Each line is scaled to its own minimum and maximum, so it shows
 * the shape of one channel's series only; lines are not comparable with each other. Missing days
 * are skipped, never drawn as zero.
 */
export function TrendLine({ values, label, width = 96, height = 28 }: {
  values: (number | null)[];
  label: string;
  width?: number;
  height?: number;
}) {
  const points = values.flatMap((v, i) => (v === null || !Number.isFinite(v) ? [] : [[i, v] as const]));
  if (points.length < 2) return <span className="muted c1-trend-empty">Needs two days</span>;
  const min = Math.min(...points.map(([, v]) => v));
  const max = Math.max(...points.map(([, v]) => v));
  const last = values.length - 1;
  const pad = 3;
  const y = (v: number) => (max === min ? height / 2 : height - pad - ((v - min) / (max - min)) * (height - 2 * pad));
  const d = points.map(([i, v]) => `${((i / last) * (width - 2 * pad) + pad).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  return (
    <svg className="c1-trend" viewBox={`0 0 ${width} ${height}`} width={width} height={height} role="img" aria-label={label}>
      <polyline points={d} fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}
