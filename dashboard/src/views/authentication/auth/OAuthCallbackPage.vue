<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { useAuthStore } from '@/stores/auth';
import { useModuleI18n } from '@/i18n/composables';
import { oauthApi } from '@/api/v1';
import { getPluginInstallReturnUrl } from '@/utils/pluginInstallLink.mjs';

const { tm: t } = useModuleI18n('features/auth');
const route = useRoute();
const router = useRouter();
const authStore = useAuthStore();

const errorMessage = ref('');

onMounted(async () => {
  const handoff = String(route.query.handoff || '');
  if (!handoff) {
    errorMessage.value = t('oauth.missingHandoff');
    return;
  }

  try {
    const res = await oauthApi.exchange(handoff);
    const session = res.data?.data;
    if (!session?.token) {
      errorMessage.value = t('oauth.exchangeFailed');
      return;
    }

    const redirect = String(session.redirect || '');
    if (redirect) {
      authStore.returnUrl = redirect;
    }
    await authStore.finishAuthenticatedSession({
      token: session.token,
      username: session.username,
    });

    // A redirect that is not a plugin install link is applied after the
    // default post-login routing.
    if (redirect && !getPluginInstallReturnUrl(router, redirect)) {
      router.replace(redirect);
    }
  } catch (error) {
    errorMessage.value =
      (error as { response?: { data?: { message?: string } } })?.response?.data
        ?.message ||
      t('oauth.exchangeFailed');
  }
});

function backToLogin() {
  router.replace('/auth/login');
}
</script>

<template>
  <div class="oauth-callback-page">
    <v-card class="oauth-callback-card" elevation="1">
      <v-card-text class="text-center pa-8">
        <template v-if="!errorMessage">
          <v-progress-circular indeterminate color="primary" size="36" width="3" />
          <div class="mt-4 text-body-2 text-medium-emphasis">
            {{ t('oauth.signingIn') }}
          </div>
        </template>
        <template v-else>
          <v-icon size="36" color="error">mdi-alert-circle-outline</v-icon>
          <div class="mt-4 text-body-2 text-error">{{ errorMessage }}</div>
          <v-btn class="mt-6" color="primary" variant="tonal" @click="backToLogin">
            {{ t('oauth.backToLogin') }}
          </v-btn>
        </template>
      </v-card-text>
    </v-card>
  </div>
</template>

<style lang="scss">
.oauth-callback-page {
  align-items: center;
  background-color: rgb(var(--v-theme-containerBg));
  display: flex;
  height: 100vh;
  justify-content: center;
  width: 100vw;
}

.oauth-callback-card {
  box-shadow: var(--md-sys-elevation-1);
  min-width: 320px;
  padding: 8px;
}
</style>
