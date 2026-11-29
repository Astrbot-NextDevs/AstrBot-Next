import { createVuetify } from 'vuetify';
import { md3 } from 'vuetify/blueprints';
import '@/assets/mdi-subset/materialdesignicons-subset.css';
import * as components from 'vuetify/components';
import * as directives from 'vuetify/directives';
import { PurpleTheme } from '@/theme/LightTheme';
import { PurpleThemeDark } from '@/theme/DarkTheme';

/**
 * Material Design 3 component defaults.
 *
 * The official Vuetify `md3` blueprint is the base: it fills the inputs,
 * rounds the chips, insets the checkboxes and colors the sliders and tabs.
 * The dashboard keeps its own deliberate choices on top of it.
 */
const blueprintDefaults = md3.defaults ?? {};

export default createVuetify({
  // Spread the blueprint first so every dashboard specific value below wins.
  ...md3,
  components,
  directives,

  theme: {
    defaultTheme: 'PurpleTheme',
    themes: {
      PurpleTheme,
      PurpleThemeDark
    }
  },
  defaults: {
    ...blueprintDefaults,
    VBtn: {
      ...blueprintDefaults.VBtn,
      // The blueprint paints every button with the primary role. The
      // dashboard keeps the neutral default so the deliberate per component
      // colors (toolbar actions, sidebar entries, dialog actions) keep
      // working.
      color: undefined,
    },
    VBtnGroup: {
      ...blueprintDefaults.VBtnGroup,
      rounded: 'pill',
      VBtn: {
        rounded: 'pill'
      }
    },
    VBtnToggle: {
      ...blueprintDefaults.VBtnToggle,
      rounded: 'pill',
      VBtn: {
        rounded: 'pill'
      }
    },
    VCard: {
      ...blueprintDefaults.VCard,
      rounded: 'card'
    },
    VCheckbox: {
      ...blueprintDefaults.VCheckbox,
      // Material 3 marks the selected check box with the primary role.
      color: 'primary'
    },
    VSnackbar: {
      ...blueprintDefaults.VSnackbar,
      elevation: 6,
      rounded: 'lg'
    },
    VTextField: {
      ...blueprintDefaults.VTextField,
      // Material 3 text fields use the extra small corner shape.
      rounded: 'sm'
    },
    VTextarea: {
      ...blueprintDefaults.VTextarea,
      rounded: 'sm'
    },
    VSelect: {
      ...blueprintDefaults.VSelect,
      rounded: 'sm'
    },
    VAutocomplete: {
      ...blueprintDefaults.VAutocomplete,
      rounded: 'sm'
    },
    VCombobox: {
      ...blueprintDefaults.VCombobox,
      rounded: 'sm'
    },
    VTooltip: {
      ...blueprintDefaults.VTooltip,
      // set v-tooltip default location to top
      location: 'top'
    }
  }
});
