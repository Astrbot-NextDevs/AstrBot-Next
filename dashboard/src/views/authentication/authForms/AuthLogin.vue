<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { useRoute } from 'vue-router';
import { useAuthStore } from '@/stores/auth';
import { useModuleI18n } from '@/i18n/composables';
import { oauthApi, type OAuthProvider } from '@/api/v1';
import AuthStageAccount from './stages/AuthStageAccount.vue';
import AuthStageTotp from './stages/AuthStageTotp.vue';
import AuthStageRecovery from './stages/AuthStageRecovery.vue';

const { tm: t } = useModuleI18n('features/auth');
const authStore = useAuthStore();
const route = useRoute();

const username = ref('');
const password = ref('');
const totpCode = ref('');
const trustTotpDevice = ref(false);
const recoveryCode = ref('');
const loading = ref(false);
const apiError = ref('');
const stage = ref<'account' | 'totp' | 'recovery'>('account');
const oauthProviders = ref<OAuthProvider[]>([]);

const OAUTH_PROVIDER_ICONS: Record<string, string> = {
  github: 'mdi-github',
  google: 'mdi-google',
  discord: 'mdi-discord',
  oidc: 'mdi-shield-key-outline',
};

onMounted(async () => {
  try {
    const res = await oauthApi.providers();
    oauthProviders.value = res.data?.data?.providers || [];
  } catch {
    // The password login stays available when the provider list is unavailable.
    oauthProviders.value = [];
  }
});

function providerIcon(providerId: string): string {
  return OAUTH_PROVIDER_ICONS[providerId] || 'mdi-openid';
}

function startOAuth(provider: OAuthProvider) {
  const target = new URL(provider.authorize_url, window.location.origin);
  const redirect = String(route.query.redirect || '');
  if (redirect) {
    target.searchParams.set('redirect', redirect);
  }
  window.location.assign(target.toString());
}

function resetTotpStage() {
  totpCode.value = '';
  trustTotpDevice.value = false;
}

function goToAccountStage() {
  stage.value = 'account';
  apiError.value = '';
  resetTotpStage();
}

function goToTotpStage() {
  stage.value = 'totp';
  apiError.value = '';
}

function goToRecoveryStage() {
  stage.value = 'recovery';
  apiError.value = '';
  recoveryCode.value = '';
}

async function submitAccountStage() {
  if (!username.value || !password.value) {
    return;
  }
  loading.value = true;
  apiError.value = '';
  try {
    const res = await authStore.login(username.value, password.value);
    if (res === 'totp_required') {
      goToTotpStage();
    } else if (res === 'upgrade_recovery_required') {
      return;
    }
  } catch (err) {
    apiError.value = String(err || '') || 'Login failed';
  } finally {
    loading.value = false;
  }
}

async function submitTotpStage() {
  if (!totpCode.value) {
    return;
  }
  loading.value = true;
  apiError.value = '';
  try {
    await authStore.login(
      username.value,
      password.value,
      totpCode.value,
      trustTotpDevice.value,
    );
  } catch (err) {
    apiError.value = String(err || '') || 'Verification failed';
  } finally {
    loading.value = false;
  }
}

defineExpose({ stage });

async function submitRecoveryStage() {
  if (!recoveryCode.value) {
    return;
  }
  loading.value = true;
  apiError.value = '';
  try {
    await authStore.login(username.value, password.value, recoveryCode.value);
  } catch (err) {
    apiError.value = String(err || '') || 'Recovery login failed';
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <div class="mt-4 login-form">
    <AuthStageAccount
      v-if="stage === 'account'"
      :username="username"
      :password="password"
      :loading="loading"
      @update:username="(value) => (username = value)"
      @update:password="(value) => (password = value)"
      @submit="submitAccountStage"
    />

    <div
      v-if="stage === 'account' && oauthProviders.length"
      class="oauth-section"
    >
      <v-divider class="my-6">
        <span class="text-caption text-medium-emphasis">{{ t('oauth.divider') }}</span>
      </v-divider>
      <v-btn
        v-for="provider in oauthProviders"
        :key="provider.id"
        class="oauth-btn mb-3"
        block
        variant="outlined"
        size="large"
        :prepend-icon="providerIcon(provider.id)"
        @click="startOAuth(provider)"
      >
        {{ provider.label }}
      </v-btn>
    </div>

    <AuthStageTotp
      v-else-if="stage === 'totp'"
      :username="username"
      :code="totpCode"
      :trust-device="trustTotpDevice"
      :loading="loading"
      @update:code="(value) => (totpCode = value)"
      @update:trust-device="(value) => (trustTotpDevice = value)"
      @submit="submitTotpStage"
      @back="goToAccountStage"
      @use-recovery="goToRecoveryStage"
    />

    <AuthStageRecovery
      v-else
      :code="recoveryCode"
      :loading="loading"
      @update:code="(value) => (recoveryCode = value)"
      @submit="submitRecoveryStage"
      @back="goToTotpStage"
    />

    <div v-if="apiError" class="mt-4 error-container">
      <v-alert color="error" variant="tonal" icon="mdi-alert-circle" border="start">
        {{ apiError }}
      </v-alert>
    </div>
  </div>
</template>

<style lang="scss">
.login-form {
  .default-hint {
    color: rgba(var(--v-theme-on-surface), 0.6);
  }

  .v-text-field .v-field--active input {
    font-weight: 500;
  }

  .input-field,
  .pwd-input {
    .v-field__field {
      padding-top: 5px;
      padding-bottom: 5px;
    }

    .v-field__outline {
      opacity: 0.7;
    }

    &:hover .v-field__outline {
      opacity: 0.9;
    }

    .v-field--focused .v-field__outline {
      opacity: 1;
    }

    .v-field__prepend-inner {
      padding-right: 8px;
      opacity: 0.7;
    }
  }

  .pwd-input {
    position: relative;

    .v-input__append {
      position: absolute;
      right: 10px;
      top: 50%;
      transform: translateY(-50%);
      opacity: 0.7;

      &:hover {
        opacity: 1;
      }
    }
  }

  .login-btn {
    margin-top: 12px;
    height: 48px;
    transition: box-shadow var(--md-sys-motion-duration-short4)
      var(--md-sys-motion-easing-standard);
    letter-spacing: 0.5px;
    border-radius: var(--md-sys-shape-corner-full) !important;
    box-shadow: var(--md-sys-elevation-0);

    &:hover {
      box-shadow: var(--md-sys-elevation-1) !important;
    }

    .login-btn-text {
      font-size: 1.05rem;
      font-weight: 500;
    }
  }

  .oauth-btn {
    border-radius: var(--md-sys-shape-corner-full) !important;
    letter-spacing: 0.1px;
  }

  .error-container {
    .v-alert {
      border-left-width: 4px !important;
    }
  }

  .account-stage-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 6px 0 4px;
  }

  .account-stage-user {
    font-size: 0.95rem;
    font-weight: 600;
    color: rgba(var(--v-theme-on-surface), 0.85);
  }

}
</style>
