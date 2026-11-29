/**
 * Theme shape consumed by Vuetify.
 *
 * The color map carries the Material Design 3 color roles plus the legacy
 * keys that the rest of the dashboard still reads. See `src/theme/m3Palette.ts`
 * for the palette values themselves.
 */
export type ThemeTypes = {
  name: string;
  dark: boolean;
  variables?: Record<string, string | number>;
  colors: {
    // ── M3 primary roles ────────────────────────────────────────────────
    primary: string;
    'on-primary': string;
    'primary-container': string;
    'on-primary-container': string;
    // ── M3 secondary roles ──────────────────────────────────────────────
    secondary: string;
    'on-secondary': string;
    'secondary-container': string;
    'on-secondary-container': string;
    // ── M3 tertiary roles ───────────────────────────────────────────────
    tertiary: string;
    'on-tertiary': string;
    'tertiary-container': string;
    'on-tertiary-container': string;
    // ── M3 error roles ───────────────────────────────────────────────────
    error: string;
    'on-error': string;
    'error-container': string;
    'on-error-container': string;
    // ── Extended status roles ───────────────────────────────────────────
    success: string;
    'on-success': string;
    'success-container': string;
    'on-success-container': string;
    info: string;
    'on-info': string;
    'info-container': string;
    'on-info-container': string;
    warning: string;
    'on-warning': string;
    'warning-container': string;
    'on-warning-container': string;
    // ── M3 surface roles ────────────────────────────────────────────────
    background: string;
    'on-background': string;
    surface: string;
    'on-surface': string;
    'surface-variant': string;
    'on-surface-variant': string;
    'surface-container-lowest': string;
    'surface-container-low': string;
    'surface-container': string;
    'surface-container-high': string;
    'surface-container-highest': string;
    // ── M3 outline and inverse roles ────────────────────────────────────
    outline: string;
    'outline-variant': string;
    'inverse-surface': string;
    'inverse-on-surface': string;
    'inverse-primary': string;
    scrim: string;
    // ── Legacy keys kept for backwards compatibility ────────────────────
    accent?: string;
    lightprimary?: string;
    lightsecondary?: string;
    lightsuccess?: string;
    lighterror?: string;
    lightwarning?: string;
    primaryText?: string;
    secondaryText?: string;
    darkprimary?: string;
    darksecondary?: string;
    borderLight?: string;
    border?: string;
    inputBorder?: string;
    containerBg?: string;
    overlay?: string;
    facebook?: string;
    twitter?: string;
    linkedin?: string;
    gray100?: string;
    primary200?: string;
    secondary200?: string;
    codeBg?: string;
    preBg?: string;
    code?: string;
    chatMessageBubble?: string;
    mcpCardBg?: string;
    // Vuetify built-in aliases, remapped onto Material 3 tones
    'surface-bright'?: string;
    'surface-light'?: string;
    'primary-darken-1'?: string;
    'secondary-darken-1'?: string;
  };
};
