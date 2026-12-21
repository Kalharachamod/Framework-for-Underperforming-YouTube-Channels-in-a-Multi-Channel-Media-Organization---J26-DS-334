import type { Reason } from "../api";

export const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

/** "18:00–18:59" */
export function hourText(hour: number): string {
  const h = String(hour).padStart(2, "0");
  return `${h}:00–${h}:59`;
}

/** "18 min 52 s", the same form as in the API's reasons. */
export function lengthText(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  if (minutes >= 60) return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
  return minutes ? `${minutes} min ${seconds % 60} s` : `${seconds} s`;
}

/** Plain-word reasons, strongest first. An arrow repeats the direction that the text already says. */
export function ReasonList({ reasons }: { reasons: Reason[] }) {
  return (
    <ul className="c1-reasons">
      {reasons.map((r) => (
        <li key={r.reason}>
          <span className={r.push > 0 ? "c1-change--up" : "c1-change--down"} aria-hidden="true">{r.push > 0 ? "▲" : "▼"}</span> {r.text}
        </li>
      ))}
    </ul>
  );
}
