import { deriveAccentRoles } from '@/theme/m3Palette';

/** The minimal shape of a Vuetify theme the accent helper needs. */
type AccentTheme = {
  colors?: Record<string, string>;
};

/**
 * Apply a custom primary and secondary color to the dashboard themes.
 *
 * Material Design 3 derives a container role and two label colors from every
 * accent color. A custom accent therefore updates the whole role set, so the
 * tonal buttons, the filled buttons and the labels stay on the same hue.
 *
 * Args:
 *   themes: The themes of the Vuetify instance, keyed by theme name.
 *   primary: The custom primary color, or a falsy value to keep the default.
 *   secondary: The custom secondary color, or a falsy value to keep the default.
 */
export function applyCustomAccent(
  themes: Record<string, AccentTheme | undefined> | null | undefined,
  primary?: string | null,
  secondary?: string | null,
): void {
  if (!themes) return;

  for (const [name, theme] of Object.entries(themes)) {
    const colors = theme?.colors;
    if (!colors) continue;
    const scheme = name.endsWith('Dark') ? 'dark' : 'light';

    if (primary) {
      const roles = deriveAccentRoles(primary, scheme);
      colors.primary = roles.accent;
      colors['on-primary'] = roles.onAccent;
      colors['primary-container'] = roles.container;
      colors['on-primary-container'] = roles.onContainer;
      colors.darkprimary = roles.accent;
    }

    if (secondary) {
      const roles = deriveAccentRoles(secondary, scheme);
      colors.secondary = roles.accent;
      colors['on-secondary'] = roles.onAccent;
      colors['secondary-container'] = roles.container;
      colors['on-secondary-container'] = roles.onContainer;
      colors.darksecondary = roles.accent;
    }
  }
}
