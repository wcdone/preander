import { useThemeStore } from './theme';

/** Кнопка переключения темы оформления (светлая / тёмная). */
export default function ThemeToggle() {
  const theme = useThemeStore((s) => s.theme);
  const toggle = useThemeStore((s) => s.toggle);

  return (
    <button className="btn" onClick={toggle} title="Переключить тему оформления">
      {theme === 'dark' ? '☀️ Светлая' : '🌙 Тёмная'}
    </button>
  );
}
