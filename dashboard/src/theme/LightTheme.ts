import type { ThemeTypes } from '@/types/themeTypes/ThemeType';
import { buildM3Colors } from '@/theme/m3Palette';

/**
 * Material Design 3 light scheme.
 *
 * The theme name is kept as `PurpleTheme` because a large part of the app
 * (and the persisted `uiTheme` preference) refers to it by name.
 */
const PurpleTheme: ThemeTypes = {
  name: 'PurpleTheme',
  dark: false,
  variables: {
    'border-color': '#6750A4',
    'carousel-control-size': 10,
    // Material 3 state layer opacities, shared by every Vuetify component.
    'hover-opacity': 'var(--md-sys-state-hover-opacity)',
    'focus-opacity': 'var(--md-sys-state-focus-opacity)',
    'selected-opacity': 'var(--md-sys-state-selected-opacity)',
    'activated-opacity': 'var(--md-sys-state-activated-opacity)',
    'pressed-opacity': 'var(--md-sys-state-pressed-opacity)',
    'dragged-opacity': 'var(--md-sys-state-dragged-opacity)',
    'disabled-opacity': 'var(--md-sys-state-disabled-opacity)'
  },
  colors: buildM3Colors('light')
};

export { PurpleTheme };
