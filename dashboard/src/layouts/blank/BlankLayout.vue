<template>
  <v-app class="blank-layout">
    <RouterView />
  </v-app>
</template>
<script setup lang="ts">
import { RouterView } from 'vue-router';
</script>

<style>
/* Material Design 3 surface for the pages that do not use the app shell. */
.blank-layout {
  background: rgb(var(--v-theme-background));
}
</style>
