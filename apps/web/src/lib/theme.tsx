import React, { createContext, useContext, useEffect, useState } from "react";

export type UIThemeId = "midnight" | "obsidian" | "nord" | "daylight";

export interface UIThemeMeta {
  id: UIThemeId;
  name: string;
  mode: "dark" | "light";
  description: string;
  swatches: [string, string, string];
}

export const UI_THEMES: UIThemeMeta[] = [
  {
    id: "midnight",
    name: "Midnight Slate",
    mode: "dark",
    description: "Deep charcoal slate with indigo accent (default).",
    swatches: ["#020617", "#0f172a", "#6366f1"],
  },
  {
    id: "obsidian",
    name: "Obsidian Carbon",
    mode: "dark",
    description: "Pure neutral carbon surfaces with electric blue accent.",
    swatches: ["#09090b", "#18181b", "#3b82f6"],
  },
  {
    id: "nord",
    name: "Nord Frost",
    mode: "dark",
    description: "Cool Arctic slate surfaces with sky frost accent.",
    swatches: ["#1a202c", "#242c3a", "#0ea5e9"],
  },
  {
    id: "daylight",
    name: "Daylight Paper",
    mode: "light",
    description: "High-contrast crisp light workspace with indigo accent.",
    swatches: ["#f1f5f9", "#ffffff", "#4f46e5"],
  },
];

const STORAGE_KEY = "codemind-ui-theme";

interface ThemeContextValue {
  theme: UIThemeId;
  setTheme: (theme: UIThemeId) => void;
  cycleTheme: () => void;
  currentMeta: UIThemeMeta;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

function readInitialTheme(): UIThemeId {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved && UI_THEMES.some((t) => t.id === saved)) {
      return saved as UIThemeId;
    }
  } catch {
    // ignore storage errors in restricted environments
  }
  return "midnight";
}

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setThemeState] = useState<UIThemeId>(readInitialTheme);

  const currentMeta = UI_THEMES.find((t) => t.id === theme) ?? UI_THEMES[0];

  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute("data-theme", theme);
    if (currentMeta.mode === "light") {
      root.classList.remove("dark");
      root.classList.add("light");
    } else {
      root.classList.remove("light");
      root.classList.add("dark");
    }
    try {
      window.localStorage.setItem(STORAGE_KEY, theme);
    } catch {
      // ignore storage errors
    }
  }, [theme, currentMeta.mode]);

  const setTheme = (next: UIThemeId) => setThemeState(next);

  const cycleTheme = () => {
    const idx = UI_THEMES.findIndex((t) => t.id === theme);
    setThemeState(UI_THEMES[(idx + 1) % UI_THEMES.length].id);
  };

  return (
    <ThemeContext.Provider value={{ theme, setTheme, cycleTheme, currentMeta }}>
      {children}
    </ThemeContext.Provider>
  );
};

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error("useTheme must be used inside ThemeProvider");
  }
  return ctx;
}
