/** One small icon set: 20 by 20, round 1.8 lines. Always next to a word or inside a named button. */
const PATHS = {
  map: "M2.5 5.5 7.5 3l5 2.5 5-2.5v11.5l-5 2.5-5-2.5-5 2.5zM7.5 3v11.5M12.5 5.5V17",
  watch: "M3 15.5c3.5 0 3.5-5 7-5s3.5-5 7-5M13.8 2.8 17 5.5l-2.6 3.2M3 15.5h.01",
  break: "M11.5 2.5 5 11h5l-1.5 6.5L15 9h-5z",
  practice: "M10 2.5a7.5 7.5 0 1 0 7.5 7.5M10 6.5a3.5 3.5 0 1 0 3.5 3.5M10 10l7-7M14 3v3h3",
  learn: "M10 5c-2-1.6-4.6-2-7.5-2v12c2.9 0 5.5.4 7.5 2 2-1.6 4.6-2 7.5-2V3C14.6 3 12 3.4 10 5zM10 5v12",
  interview: "M3 3.5h14v10H9.5L5.5 17v-3.5H3zM6.5 7h7M6.5 10h4.5",
  report: "M4.5 2.5h7.5l4 4v11h-11.5zM12 2.5v4h4M7.5 14v-2.5M10 14V9.5M12.5 14v-3.5",
  check: "M4 10.5 8.2 14.5 16 5.8",
  cross: "M5 5l10 10M15 5 5 15",
  maybe: "M7 7.2a3 3 0 1 1 4.3 2.7c-.9.5-1.3 1-1.3 2.1M10 15.2v.01",
  code: "M7 5.5 2.5 10 7 14.5M13 5.5l4.5 4.5-4.5 4.5",
  speech: "M3 4h14v9H10l-4 3.5V13H3zM7 8.5h.01M10 8.5h.01M13 8.5h.01",
  plus: "M10 4v12M4 10h12", minus: "M4 10h12",
  whole: "M3 7V3h4M13 3h4v4M17 13v4h-4M7 17H3v-4",
  next: "M4 10h12M11 5l5 5-5 5", back: "M16 10H4M9 5l-5 5 5 5", down: "M10 4v12M5 11l5 5 5-5", up: "M10 16V4M5 9l5-5 5 5",
  play: "M6 4l10 6-10 6z", pause: "M7 4v12M13 4v12", skip: "M4 4l8 6-8 6zM15.5 4v12",
  database: "M3.5 5c0-1.4 2.9-2.5 6.5-2.5s6.5 1.1 6.5 2.5-2.9 2.5-6.5 2.5S3.5 6.4 3.5 5zM3.5 5v10c0 1.4 2.9 2.5 6.5 2.5s6.5-1.1 6.5-2.5V5M3.5 10c0 1.4 2.9 2.5 6.5 2.5s6.5-1.1 6.5-2.5",
  globe: "M10 2.5a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15zM2.5 10h15M10 2.5c-4.5 4.5-4.5 10.5 0 15 4.5-4.5 4.5-10.5 0-15",
  model: "M6 6h8v8H6zM8.5 2.5V6M11.5 2.5V6M8.5 14v3.5M11.5 14v3.5M2.5 8.5H6M2.5 11.5H6M14 8.5h3.5M14 11.5h3.5",
  flag: "M5 17.5v-15M5 3.5h10.5l-2.5 3.5 2.5 3.5H5",
  menu: "M3 5.5h14M3 10h14M3 14.5h14", search: "M8.5 3a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11zM12.6 12.6 17 17",
  sun: "M10 6.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM10 1.8v1.7M10 16.5v1.7M1.8 10h1.7M16.5 10h1.7M4.2 4.2l1.2 1.2M14.6 14.6l1.2 1.2M4.2 15.8l1.2-1.2M14.6 5.4l1.2-1.2",
  moon: "M16.5 12.2A7 7 0 0 1 7.8 3.5a7 7 0 1 0 8.7 8.7z", list: "M7 5h10M7 10h10M7 15h10M3 5h.01M3 10h.01M3 15h.01",
  secret: "M4.5 9h11v8h-11zM7 9V6.5a3 3 0 0 1 6 0V9M10 12.5v1.5", save: "M10 3v9M6 8.5l4 4 4-4M3.5 16.5h13",
} as const;
export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 18, className = "", weight = 1.8 }: { name: IconName; size?: number; className?: string; weight?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" aria-hidden className={`flex-none ${className}`} fill="none" stroke="currentColor" strokeWidth={weight} strokeLinecap="round" strokeLinejoin="round">
      <path d={PATHS[name]} />
    </svg>
  );
}

export const serviceIcon = (service: string): IconName => (/data|vector|sql|cache/i.test(service) ? "database" : /llm|model/i.test(service) ? "model" : "globe");
