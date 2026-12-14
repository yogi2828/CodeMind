import React, { createContext, useContext, useEffect, useState } from "react";

export type UIThemeId = "system" | "google-light" | "google-dark" | "nord";

export interface UIThemeMeta {
  id: UIThemeId;
  name: string;
  mode: "auto" | "dark" | "light";
  description: string;
  swatches: [string, string, string];
}

export const UI_THEMES: UIThemeMeta[] = [
  {
    id: "system",
    name: "System Auto (Google)",
    mode: "auto",
    description: "Follows your OS light or dark preference automatically with Google Material surfaces.",
    swatches: ["#ffffff", "#131314", "#1a73e8"],
  },
  {
    id: "google-light",
    name: "Google Sites Light",
    mode: "light",
    description: "Clean Google Material light canvas with crisp elevation borders and Google Blue.",
    swatches: ["#f8f9fa", "#ffffff", "#1a73e8"],
  },
  {
    id: "google-dark",
    name: "Google Dark Carbon",
    mode: "dark",
    description: "Material You dark neutral surfaces (#131314) with luminous Google Blue accents.",
    swatches: ["#131314", "#1e1f20", "#8ab4f8"],
  },
  {
    id: "nord",
    name: "Nord Frost",
    mode: "dark",
    description: "Cool Arctic slate surfaces with sky frost accent.",
    swatches: ["#171d28", "#212938", "#0ea5e9"],
  },
];

const STORAGE_KEY = "codemind-ui-theme";

interface ThemeContextValue {
  theme: UIThemeId;
  resolvedMode: "dark" | "light";
  setTheme: (theme: UIThemeId) => void;
  cycleTheme: () => void;
  currentMeta: UIThemeMeta;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

function getSystemMode(): "dark" | "light" {
  try {
    if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
      return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    }
  } catch {
    // ignore in JSDOM/restricted tests
  }
  return "dark";
}

function readInitialTheme(): UIThemeId {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved && UI_THEMES.some((t) => t.id === saved)) {
      return saved as UIThemeId;
    }
  } catch {
    // ignore storage errors
  }
  return "system";
}

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setThemeState] = useState<UIThemeId>(readInitialTheme);
  const [systemMode, setSystemMode] = useState<"dark" | "light">(getSystemMode);

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const listener = (e: MediaQueryListEvent) => setSystemMode(e.matches ? "dark" : "light");
    setSystemMode(mq.matches ? "dark" : "light");
    mq.addEventListener("change", listener);
    return () => mq.removeEventListener("change", listener);
  }, []);

  const currentMeta = UI_THEMES.find((t) => t.id === theme) ?? UI_THEMES[0];
  const resolvedMode: "dark" | "light" =
    theme === "system" ? systemMode : currentMeta.mode === "light" ? "light" : "dark";
  const appliedDataTheme =
    theme === "system" ? (systemMode === "light" ? "google-light" : "google-dark") : theme;

  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute("data-theme", appliedDataTheme);
    root.setAttribute("data-theme-pref", theme);
    if (resolvedMode === "light") {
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
  }, [theme, appliedDataTheme, resolvedMode]);

  const setTheme = (next: UIThemeId) => setThemeState(next);

  const cycleTheme = () => {
    const idx = UI_THEMES.findIndex((t) => t.id === theme);
    setThemeState(UI_THEMES[(idx + 1) % UI_THEMES.length].id);
  };

  return (
    <ThemeContext.Provider value={{ theme, resolvedMode, setTheme, cycleTheme, currentMeta }}>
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
