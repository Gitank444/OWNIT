import { useState } from "react";
import { Icon } from "./Icon";

export function ThemeButton() {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
  const next = theme === "dark" ? "light" : "dark";
  return (
    <button className="btn btn-quiet btn-small px-2!" aria-label={next === "dark" ? "Dark theme" : "Light theme"} title={next === "dark" ? "Dark theme" : "Light theme"} onClick={() => {
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem("ownit-theme", next); } catch { /* storage blocked: the choice lasts until reload */ }
      setTheme(next);
    }}><Icon name={next === "dark" ? "moon" : "sun"} size={20} /></button>
  );
}
