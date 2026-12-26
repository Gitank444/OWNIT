/** The colours an island can have. The values live in styles.css. */
export const HUES = ["teal", "orange", "blue", "pink", "violet", "moss"] as const;
export type Hue = (typeof HUES)[number] | "none";
