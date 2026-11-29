/**
 * Material Design 3 baseline palette for the AstrBot-Next dashboard.
 *
 * This module is the single source of truth for every dashboard color. The
 * light and dark schemes are the official Material Design 3 baseline (purple)
 * palette; the legacy theme keys that the rest of the app still reads are
 * remapped onto the closest M3 color role so nothing regresses visually.
 */
import type { ThemeTypes } from '@/types/themeTypes/ThemeType';

/** The two color schemes the dashboard ships. */
export type M3Scheme = 'light' | 'dark';

/** M3 baseline (purple) light scheme color roles. */
export const M3_LIGHT_ROLES = {
  primary: '#6750A4',
  'on-primary': '#FFFFFF',
  'primary-container': '#EADDFF',
  'on-primary-container': '#21005D',
  secondary: '#625B71',
  'on-secondary': '#FFFFFF',
  'secondary-container': '#E8DEF8',
  'on-secondary-container': '#1D192B',
  tertiary: '#7D5260',
  'on-tertiary': '#FFFFFF',
  'tertiary-container': '#FFD8E4',
  'on-tertiary-container': '#31111D',
  error: '#B3261E',
  'on-error': '#FFFFFF',
  'error-container': '#F9DEDC',
  'on-error-container': '#410E0B',
  success: '#2E6C39',
  'on-success': '#FFFFFF',
  'success-container': '#B4F1C1',
  'on-success-container': '#00210A',
  info: '#00639B',
  'on-info': '#FFFFFF',
  'info-container': '#CFE5FF',
  'on-info-container': '#001D36',
  warning: '#8A5100',
  'on-warning': '#FFFFFF',
  'warning-container': '#FFDEA6',
  'on-warning-container': '#2A1800',
  background: '#FFFBFE',
  'on-background': '#1C1B1F',
  surface: '#FFFBFE',
  'on-surface': '#1C1B1F',
  'surface-variant': '#E7E0EC',
  'on-surface-variant': '#49454F',
  'surface-container-lowest': '#FFFFFF',
  'surface-container-low': '#F7F2FA',
  'surface-container': '#F3EDF7',
  'surface-container-high': '#ECE6F0',
  'surface-container-highest': '#E6E0E9',
  outline: '#79747E',
  'outline-variant': '#CAC4D0',
  'inverse-surface': '#313033',
  'inverse-on-surface': '#F4EFF4',
  'inverse-primary': '#D0BCFF',
  scrim: '#000000',
} as const;

/** M3 baseline (purple) dark scheme color roles. */
export const M3_DARK_ROLES = {
  primary: '#D0BCFF',
  'on-primary': '#381E72',
  'primary-container': '#4F378B',
  'on-primary-container': '#EADDFF',
  secondary: '#CCC2DC',
  'on-secondary': '#332D41',
  'secondary-container': '#4A4458',
  'on-secondary-container': '#E8DEF8',
  tertiary: '#EFB8C8',
  'on-tertiary': '#492532',
  'tertiary-container': '#633B48',
  'on-tertiary-container': '#FFD8E4',
  error: '#F2B8B5',
  'on-error': '#601410',
  'error-container': '#8C1D18',
  'on-error-container': '#F9DEDC',
  success: '#99D5A0',
  'on-success': '#003919',
  'success-container': '#0F5123',
  'on-success-container': '#B4F1C1',
  info: '#96CCFF',
  'on-info': '#003353',
  'info-container': '#004A77',
  'on-info-container': '#CFE5FF',
  warning: '#F7BD6B',
  'on-warning': '#482900',
  'warning-container': '#693C00',
  'on-warning-container': '#FFDEA6',
  background: '#141218',
  'on-background': '#E6E0E9',
  surface: '#141218',
  'on-surface': '#E6E0E9',
  'surface-variant': '#49454F',
  'on-surface-variant': '#CAC4D0',
  'surface-container-lowest': '#0F0D13',
  'surface-container-low': '#1D1B20',
  'surface-container': '#211F26',
  'surface-container-high': '#2B2930',
  'surface-container-highest': '#36343B',
  outline: '#938F99',
  'outline-variant': '#49454F',
  'inverse-surface': '#E6E0E9',
  'inverse-on-surface': '#313033',
  'inverse-primary': '#6750A4',
  scrim: '#000000',
} as const;

/**
 * Legacy theme keys and the M3 color role each one resolves to.
 *
 * The keys below are still read by markup and stylesheets that live outside
 * the theme module, so they must keep existing. Mapping them here keeps a
 * single palette definition instead of duplicated hex values.
 */
const LEGACY_ROLE_MAP = {
  lightprimary: 'primary-container',
  lightsecondary: 'secondary-container',
  lightsuccess: 'success-container',
  lighterror: 'error-container',
  lightwarning: 'warning-container',
  primaryText: 'on-surface',
  secondaryText: 'on-surface-variant',
  darkprimary: 'primary-container',
  darksecondary: 'secondary-container',
  borderLight: 'outline-variant',
  border: 'outline-variant',
  inputBorder: 'outline',
  accent: 'tertiary',
  gray100: 'surface-container-low',
  primary200: 'primary-container',
  secondary200: 'secondary-container',
  overlay: 'background',
  code: 'on-surface',
  codeBg: 'surface-container-high',
  preBg: 'surface-container',
  chatMessageBubble: 'secondary-container',
  mcpCardBg: 'surface-container-low',
} as const;

/**
 * Legacy keys whose value cannot be expressed as a plain role lookup.
 *
 * `surface` is the notable one: the M3 baseline `surface` role is tone 6,
 * but Vuetify surfaces (cards, sheets, panels) must stay one tonal step above
 * the app background to keep their elevation readable in the dark scheme, so
 * the dark scheme resolves `surface` to the `surface-container-low` tone.
 */
const LEGACY_SCHEME_OVERRIDES = {
  light: {
    surface: M3_LIGHT_ROLES.surface,
    containerBg: M3_LIGHT_ROLES['surface-container-low'],
    darkprimary: '#4F378B',
    darksecondary: '#4A4458',
  },
  dark: {
    surface: M3_DARK_ROLES['surface-container-low'],
    containerBg: M3_DARK_ROLES.surface,
    darkprimary: M3_DARK_ROLES['primary-container'],
    darksecondary: M3_DARK_ROLES['secondary-container'],
  },
} as const;

/**
 * Vuetify injects a few Material 2 leftovers into every theme it creates.
 * They are remapped here so the whole palette stays on Material 3 tones.
 */
const VUITETIFY_BUILTIN_ALIASES = {
  light: {
    'surface-bright': M3_LIGHT_ROLES['surface-container-lowest'],
    'surface-light': M3_LIGHT_ROLES['surface-container-low'],
    'primary-darken-1': '#4F378B',
    'secondary-darken-1': '#4A4458',
  },
  dark: {
    'surface-bright': M3_DARK_ROLES['surface-container-highest'],
    'surface-light': M3_DARK_ROLES['surface-container-high'],
    'primary-darken-1': M3_DARK_ROLES.primary,
    'secondary-darken-1': M3_DARK_ROLES.secondary,
  },
} as const;

/**
 * Build the full color map of one scheme.
 *
 * Args:
 *   scheme: The color scheme to build, either `light` or `dark`.
 *
 * Returns:
 *   The M3 color roles of the scheme merged with the remapped legacy keys.
 */
export function buildM3Colors(scheme: M3Scheme): ThemeTypes['colors'] {
  const roles = scheme === 'light' ? M3_LIGHT_ROLES : M3_DARK_ROLES;
  const colors: Record<string, string> = { ...roles };

  for (const [legacyKey, roleKey] of Object.entries(LEGACY_ROLE_MAP)) {
    colors[legacyKey] = roles[roleKey as keyof typeof M3_LIGHT_ROLES] as string;
  }
  Object.assign(colors, LEGACY_SCHEME_OVERRIDES[scheme]);
  Object.assign(colors, VUITETIFY_BUILTIN_ALIASES[scheme]);

  return colors as ThemeTypes['colors'];
}

/** The Material 3 roles that a custom accent color has to provide. */
export type AccentRoles = {
  /** The accent color itself. */
  accent: string;
  /** The container role of the accent. */
  container: string;
  /** The label color of the container role. */
  onContainer: string;
  /** The label color of the accent role. */
  onAccent: string;
};

/**
 * Blend two hex colors.
 *
 * Args:
 *   base: The base color as a hex string.
 *   overlay: The color blended on top of the base.
 *   amount: The share of the overlay, between 0 and 1.
 *
 * Returns:
 *   The blended color as a hex string.
 */
function blend(base: string, overlay: string, amount: number): string {
  const parse = (hex: string): [number, number, number] => {
    const value = hex.replace('#', '');
    const full =
      value.length === 3
        ? value
            .split('')
            .map((char) => char + char)
            .join('')
        : value;
    return [
      parseInt(full.slice(0, 2), 16),
      parseInt(full.slice(2, 4), 16),
      parseInt(full.slice(4, 6), 16),
    ];
  };
  const baseRgb = parse(base);
  const overlayRgb = parse(overlay);
  const channels = baseRgb.map(
    (channel, index) => channel + (overlayRgb[index] - channel) * amount
  );
  return `#${channels
    .map((channel) => Math.round(channel).toString(16).padStart(2, '0'))
    .join('')}`;
}

/**
 * Derive the Material 3 roles of a custom accent color.
 *
 * Material Design 3 splits a color into a role, a container role and the
 * label colors of both. A custom accent therefore has to bring its own
 * tonal values, otherwise the palette mixes the custom accent with the
 * default tonal palette.
 *
 * Args:
 *   accent: The custom accent color as a hex string.
 *   scheme: The color scheme the roles are derived for.
 *
 * Returns:
 *   The accent, container and label colors of the accent role.
 */
export function deriveAccentRoles(accent: string, scheme: M3Scheme): AccentRoles {
  const roles = scheme === 'light' ? M3_LIGHT_ROLES : M3_DARK_ROLES;
  const surface = roles.surface;

  // A color that is not a plain hex value cannot be turned into tonal values.
  if (!/^#[0-9a-fA-F]{6}$/.test(accent)) {
    return {
      accent,
      container: roles['primary-container'],
      onContainer: roles['on-primary-container'],
      onAccent: roles['on-primary'],
    };
  }

  const brightness =
    (parseInt(accent.slice(1, 3), 16) * 299 +
      parseInt(accent.slice(3, 5), 16) * 587 +
      parseInt(accent.slice(5, 7), 16) * 114) /
    1000;

  return {
    accent,
    container:
      scheme === 'light'
        ? blend(accent, surface, 0.12)
        : blend(accent, '#000000', 0.3),
    onContainer:
      scheme === 'light'
        ? blend(accent, '#000000', 0.88)
        : blend(accent, '#FFFFFF', 0.8),
    onAccent: brightness > 150 ? '#000000' : '#FFFFFF',
  };
}
