<template>
  <div class="account-panel">
    <v-alert v-if="error" type="error" variant="tonal" density="compact" class="mb-4">
      {{ error }}
    </v-alert>

    <v-alert type="info" variant="tonal" density="compact" class="mb-4">
      {{ tm('account.hint') }}
    </v-alert>

    <v-form v-if="editing" @submit.prevent="save">
      <v-text-field
        v-model="form.username"
        :label="tm('account.username')"
        :disabled="editing.is_default"
        variant="outlined"
        density="compact"
        hide-details
        class="mb-3"
      />

      <v-text-field
        v-model="form.password"
        :label="tm('account.password')"
        :placeholder="editing.username ? tm('account.passwordKeep') : tm('account.passwordHint')"
        :type="showPassword ? 'text' : 'password'"
        variant="outlined"
        density="compact"
        hide-details
        class="mb-3"
        :append-inner-icon="showPassword ? 'mdi-eye-off-outline' : 'mdi-eye-outline'"
        @click:append-inner="showPassword = !showPassword"
      />

      <v-select
        v-model="form.role"
        :items="roleOptions"
        :label="tm('account.role')"
        variant="outlined"
        density="compact"
        hide-details
        class="mb-3"
      />

      <v-switch
        v-model="customScopes"
        :label="tm('account.customScopes')"
        :hint="tm('account.customScopesHint')"
        color="primary"
        density="compact"
        hide-details
        class="mb-3"
      />

      <v-select
        v-if="customScopes"
        v-model="form.scopes"
        :items="scopeOptions"
        :label="tm('account.permissions')"
        multiple
        chips
        variant="outlined"
        density="compact"
        class="mb-3"
      />

      <v-switch
        v-if="!editing.is_default"
        v-model="form.enabled"
        :label="tm('account.enabled')"
        :hint="tm('account.enabledHint')"
        color="primary"
        density="compact"
        hide-details
        class="mb-3"
      />

      <div class="d-flex ga-2">
        <v-btn variant="text" @click="editing = null">{{ tm('account.cancel') }}</v-btn>
        <v-btn
          variant="tonal"
          color="primary"
          type="submit"
          :loading="saving"
          :disabled="!canSave"
        >
          {{ tm('account.save') }}
        </v-btn>
      </div>
    </v-form>

    <v-btn v-else variant="tonal" class="mb-4" @click="startCreate">
      <v-icon class="mr-2">mdi-account-plus</v-icon>
      {{ tm('account.create') }}
    </v-btn>

    <div class="settings-table-wrap">
      <v-table density="compact">
        <thead>
          <tr>
            <th>{{ tm('account.username') }}</th>
            <th>{{ tm('account.role') }}</th>
            <th>{{ tm('account.permissions') }}</th>
            <th>{{ tm('account.statusTitle') }}</th>
            <th>{{ tm('account.lastLogin') }}</th>
            <th>{{ tm('account.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in accounts" :key="item.username">
            <td>
              <div class="d-flex align-center ga-2">
                <span>{{ item.username }}</span>
                <v-chip v-if="item.is_default" size="x-small" variant="tonal" color="primary">
                  {{ tm('account.isDefault') }}
                </v-chip>
              </div>
            </td>
            <td>{{ tm(`account.roles.${item.role}`) }}</td>
            <td>
              <div class="account-scope-cell">
                <span v-for="scope in item.scopes" :key="scope" class="account-scope">
                  {{ scope === '*' ? tm('account.allPermissions') : tm(`account.scopes.${scope}`) }}
                </span>
              </div>
            </td>
            <td>
              <v-chip
                size="small"
                :color="item.enabled ? 'success' : 'error'"
                variant="tonal"
              >
                {{ item.enabled ? tm('account.status.active') : tm('account.status.disabled') }}
              </v-chip>
            </td>
            <td>{{ formatDate(item.last_login_at) }}</td>
            <td>
              <div class="d-flex ga-2">
                <v-btn size="x-small" variant="tonal" @click="startEdit(item)">
                  {{ tm('account.edit') }}
                </v-btn>
                <v-btn
                  v-if="!item.is_default"
                  size="x-small"
                  color="error"
                  variant="tonal"
                  @click="removeAccount(item)"
                >
                  {{ tm('account.delete') }}
                </v-btn>
              </div>
            </td>
          </tr>
          <tr v-if="accounts.length === 0">
            <td colspan="6" class="text-center text-medium-emphasis">
              {{ tm('account.empty') }}
            </td>
          </tr>
        </tbody>
      </v-table>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import {
  accountApi,
  type DashboardAccountInfo,
} from '@/api/v1';
import { useModuleI18n } from '@/i18n/composables';
import { askForConfirmation, useConfirmDialog } from '@/utils/confirmDialog';

const { tm } = useModuleI18n('features/settings');
const confirmDialog = useConfirmDialog();

const accounts = ref<DashboardAccountInfo[]>([]);
const scopeCatalog = ref<string[]>([]);
const editing = ref<any>(null);
const form = ref({ username: '', password: '', role: 'member', scopes: [] as string[], enabled: true });
const customScopes = ref(false);
const showPassword = ref(false);
const saving = ref(false);
const error = ref('');

const roleOptions = computed(() =>
  ['member', 'admin'].map((role) => ({
    title: tm(`account.roles.${role}`),
    value: role,
  })),
);

const scopeOptions = computed(() =>
  scopeCatalog.value.map((scope) => ({
    title: tm(`account.scopes.${scope}`),
    value: scope,
  })),
);

const canSave = computed(
  () => form.value.username.trim().length >= 3 && (form.value.password.length > 0 || !!editing.value?.username),
);

function formatDate(value: string | null) {
  if (!value) return '-';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '-' : date.toLocaleString();
}

async function loadAccounts() {
  const response = await accountApi.list();
  if (response.data.status !== 'ok') {
    throw new Error(response.data.message || tm('account.messages.loadFailed'));
  }
  accounts.value = response.data.data.accounts;
  scopeCatalog.value = response.data.data.scopes;
}

function startCreate() {
  error.value = '';
  editing.value = { username: '' };
  form.value = { username: '', password: '', role: 'member', scopes: [], enabled: true };
  customScopes.value = false;
  showPassword.value = false;
}

function startEdit(item: DashboardAccountInfo) {
  error.value = '';
  editing.value = { ...item };
  form.value = {
    username: item.username,
    password: '',
    role: item.role === 'root' ? 'root' : item.role,
    scopes: item.custom_scopes ? [...item.custom_scopes] : [],
    enabled: item.enabled,
  };
  customScopes.value = Array.isArray(item.custom_scopes);
  showPassword.value = false;
}

async function save() {
  saving.value = true;
  error.value = '';
  try {
    const isCreate = !editing.value.username;
    const payload: any = {
      role: form.value.role,
      enabled: form.value.enabled,
    };
    if (customScopes.value) {
      payload.scopes = form.value.scopes;
    }
    if (form.value.password) {
      payload.password = form.value.password;
    }
    const response = isCreate
      ? await accountApi.create({
          username: form.value.username.trim(),
          password: form.value.password,
          role: form.value.role as 'member' | 'admin',
          scopes: customScopes.value ? form.value.scopes : undefined,
          enabled: form.value.enabled,
        })
      : await accountApi.update(editing.value.username, payload);
    if (response.data.status !== 'ok') {
      throw new Error(response.data.message || tm('account.messages.saveFailed'));
    }
    await loadAccounts();
    editing.value = null;
  } catch (err: any) {
    error.value = err?.response?.data?.message || err.message || tm('account.messages.saveFailed');
  } finally {
    saving.value = false;
  }
}

async function removeAccount(item: DashboardAccountInfo) {
  if (
    !(await askForConfirmation(
      tm('account.messages.deleteConfirm', { username: item.username }),
      confirmDialog,
    ))
  ) {
    return;
  }
  error.value = '';
  try {
    const response = await accountApi.remove(item.username);
    if (response.data.status !== 'ok') {
      throw new Error(response.data.message || tm('account.messages.deleteFailed'));
    }
    await loadAccounts();
  } catch (err: any) {
    error.value = err?.response?.data?.message || err.message || tm('account.messages.deleteFailed');
  }
}

defineExpose({ loadAccounts });

onMounted(async () => {
  try {
    await loadAccounts();
  } catch (err: any) {
    error.value = err?.response?.data?.message || err.message || tm('account.messages.loadFailed');
  }
});
</script>

<style scoped>
.account-scope-cell {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.account-scope {
  font-size: 12px;
  padding: 1px 6px;
  border-radius: 10px;
  background: rgba(var(--v-theme-on-surface), 0.08);
  white-space: nowrap;
}
</style>
