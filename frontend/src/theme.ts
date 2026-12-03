export type Theme = 'system' | 'light' | 'dark';
export const THEMES: Theme[] = ['system', 'light', 'dark'];
const KEY = 'theme'; // also read by the inline script in index.html (no light flash)

export function readTheme(): Theme {
  try {
    const t = localStorage.getItem(KEY);
    return THEMES.includes(t as Theme) ? (t as Theme) : 'system';
  } catch {
    return 'system';
  }
}

export function saveTheme(theme: Theme) {
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // private mode or blocked storage: the choice lasts for this page only
  }
}

/** HeroUI themes key off the `dark` class on <html>; System follows the OS setting. */
export function applyTheme(theme: Theme) {
  const os = window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false;
  document.documentElement.classList.toggle('dark', theme === 'dark' || (theme === 'system' && os));
}
