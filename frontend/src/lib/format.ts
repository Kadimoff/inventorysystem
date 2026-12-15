// Browsers ship incomplete az-AZ month data ("M12"), so months are spelled here.
const MONTHS = [
  "yanvar",
  "fevral",
  "mart",
  "aprel",
  "may",
  "iyun",
  "iyul",
  "avqust",
  "sentyabr",
  "oktyabr",
  "noyabr",
  "dekabr",
];
const MONTHS_SHORT = [
  "yan",
  "fev",
  "mar",
  "apr",
  "may",
  "iyn",
  "iyl",
  "avq",
  "sen",
  "okt",
  "noy",
  "dek",
];
const pad = (n: number) => String(n).padStart(2, "0");

function parse(value?: string | null) {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** 16 dekabr 2026 */
export function formatDate(value?: string | null, fallback = "—") {
  const date = parse(value);
  return date
    ? `${date.getDate()} ${MONTHS[date.getMonth()]} ${date.getFullYear()}`
    : fallback;
}

/** 16.12.2026 */
export function formatShortDate(value?: string | null, fallback = "—") {
  const date = parse(value);
  return date
    ? `${pad(date.getDate())}.${pad(date.getMonth() + 1)}.${date.getFullYear()}`
    : fallback;
}

/** 16.12.2026, 14:05 */
export function formatDateTime(value?: string | null, fallback = "—") {
  const date = parse(value);
  return date
    ? `${pad(date.getDate())}.${pad(date.getMonth() + 1)}.${date.getFullYear()}, ${pad(date.getHours())}:${pad(date.getMinutes())}`
    : fallback;
}

/** 14:05 */
export function formatTime(value?: string | null, fallback = "—") {
  const date = parse(value);
  return date ? `${pad(date.getHours())}:${pad(date.getMinutes())}` : fallback;
}

/** "Bu gün", "Dünən" or "16 dekabr 2026": a heading for records of one day */
export function dayHeading(value?: string | null) {
  const days = daysUntil(value);
  if (days === 0) return "Bu gün";
  if (days === -1) return "Dünən";
  return formatDate(value);
}

/** Whole days from today until the date; negative when past. */
export function daysUntil(value?: string | null) {
  const date = parse(value);
  if (!date) return null;
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  const end = new Date(date);
  end.setHours(0, 0, 0, 0);
  return Math.round((end.getTime() - start.getTime()) / 86_400_000);
}

export function deadlineLabel(value?: string | null) {
  const days = daysUntil(value);
  if (days === null) return "Son tarix yoxdur";
  if (days < 0) return "Qəbul bitib";
  if (days === 0) return "Bu gün son gündür";
  if (days === 1) return "Sabah son gündür";
  return `${days} gün qalıb`;
}

/** "dek" — short month for date blocks */
export function monthShort(value?: string | null) {
  const date = parse(value);
  return date ? MONTHS_SHORT[date.getMonth()] : "";
}

/** day of month, or "—" */
export function dayOfMonth(value?: string | null) {
  const date = parse(value);
  return date ? String(date.getDate()) : "—";
}
