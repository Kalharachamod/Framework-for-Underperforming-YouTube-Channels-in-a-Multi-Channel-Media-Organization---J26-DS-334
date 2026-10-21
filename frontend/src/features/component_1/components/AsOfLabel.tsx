import { DASH } from "../../../utils/format";

const COLOMBO = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Colombo",
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

const COLOMBO_DAY = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Colombo", day: "numeric", month: "short" });

/** "21 Oct 2026, 02:14" in Asia/Colombo; missing or invalid values are "—". */
export function colomboTime(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? DASH : COLOMBO.format(d);
}

/** "21 Oct" in Asia/Colombo. */
export function colomboDay(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? DASH : COLOMBO_DAY.format(d);
}

/** Provenance shown next to every number: observation time, data source and cadence. */
export function AsOfLabel({ asOf, source }: { asOf: string | null; source: string }) {
  return (
    <p className="c1-asof">
      As of {asOf ? `${colomboTime(asOf)} Asia/Colombo` : DASH} · {source}
    </p>
  );
}
