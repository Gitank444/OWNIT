import { useState } from "react";

export function ThemeButton() {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
  const next = theme === "dark" ? "light" : "dark";
  return (
    <button className="btn btn-quiet btn-small" onClick={() => {
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem("ownit-theme", next); } catch { /* storage blocked: the choice lasts until reload */ }
      setTheme(next);
    }}>{next === "dark" ? "Dark theme" : "Light theme"}</button>
  );
}
