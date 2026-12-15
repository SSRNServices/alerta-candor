<template>
  <div
    class="plugins-page"
    :class="isDark ? 'plugins-page--dark' : 'plugins-page--light'"
  >
    <!-- Page Header -->
    <div class="plugins-header">
      <div class="plugins-header__inner">
        <div class="plugins-header-icon">
          <v-icon
            color="primary"
            size="26"
          >
            mdi-puzzle
          </v-icon>
        </div>
        <div>
          <h1 class="headline font-weight-medium mb-0">
            Plugins
          </h1>
          <div class="body-1 grey--text text--darken-1">
            Manage notification integrations and runtime settings
          </div>
        </div>
      </div>
    </div>

    <div class="plugins-content">
      <v-progress-linear
        v-if="loading"
        indeterminate
        color="primary"
        class="mb-4 mt-0"
      />

      <v-alert
        v-if="permissionDenied"
        :value="true"
        type="warning"
        outline
        class="mb-4"
      >
        Administrator privileges are required to view and manage plugin configurations.
      </v-alert>

      <!-- Responsive Horizontal Plugin Card Grid -->
      <div
        v-if="!permissionDenied"
        class="plugins-grid"
      >
        <div
          v-for="plugin in plugins"
          :key="plugin.name"
          class="plugin-tile"
          :class="isDark ? 'plugin-tile--dark' : 'plugin-tile--light'"
          role="button"
          tabindex="0"
          @click="openConfigModal(plugin)"
          @keydown.enter="openConfigModal(plugin)"
        >
          <!-- Top Row: Icon Badge + Title + Status Pill + Quick Toggle -->
          <div class="plugin-tile__top">
            <div class="plugin-tile__identity">
              <div
                class="plugin-tile__badge"
                :style="{ backgroundColor: getPluginMeta(plugin.name).badgeBg }"
              >
                <v-icon
                  :color="getPluginMeta(plugin.name).iconColor"
                  size="22"
                >
                  {{ getPluginMeta(plugin.name).icon }}
                </v-icon>
              </div>
              <div class="plugin-tile__title-wrap">
                <div class="plugin-tile__title-row">
                  <span class="subheading font-weight-medium plugin-tile__title">
                    {{ getPluginMeta(plugin.name).shortTitle }}
                  </span>
                  <span
                    class="plugin-status-pill"
                    :class="plugin.enabled ? 'plugin-status-pill--enabled' : 'plugin-status-pill--disabled'"
                  >
                    {{ plugin.enabled ? 'Enabled' : 'Disabled' }}
                  </span>
                </div>
              </div>
            </div>

            <div
              class="plugin-tile__switch"
              @click.stop
            >
              <v-switch
                :input-value="plugin.enabled"
                color="#16A34A"
                hide-details
                class="mt-0 pt-0"
                :disabled="loading || togglingPlugin === plugin.name"
                :aria-label="'Toggle ' + getPluginMeta(plugin.name).shortTitle"
                @change="togglePluginEnabled(plugin, $event)"
              />
            </div>
          </div>

          <!-- Middle: 2-line Description + Active Summary -->
          <div class="plugin-tile__body">
            <p class="plugin-tile__desc">
              {{ plugin.description || getPluginMeta(plugin.name).defaultDescription }}
            </p>
            <div class="plugin-tile__summary">
              <span
                class="plugin-summary-chip"
                :class="isDark ? 'plugin-summary-chip--dark' : 'plugin-summary-chip--light'"
              >
                {{ getPluginSummary(plugin) }}
              </span>
            </div>
          </div>

          <!-- Bottom Footer: Updated Caption + Configure Button -->
          <div
            class="plugin-tile__footer"
            :class="isDark ? 'plugin-tile__footer--dark' : 'plugin-tile__footer--light'"
          >
            <span class="plugin-tile__updated">
              {{ formatShortUpdated(plugin) }}
            </span>
            <v-btn
              flat
              small
              color="primary"
              class="ma-0 px-2 plugin-tile__configure-btn"
              @click.stop="openConfigModal(plugin)"
            >
              <v-icon
                left
                small
              >
                mdi-cog-outline
              </v-icon>
              CONFIGURE
            </v-btn>
          </div>
        </div>
      </div>
    </div>

    <!-- Click-to-Open Plugin Configuration Modal -->
    <v-dialog
      v-model="configDialog"
      max-width="540"
    >
      <v-card
        v-if="activePlugin"
        class="plugin-modal"
      >
        <v-card-title class="px-4 pt-4 pb-2">
          <span class="title font-weight-medium">
            Configure {{ activeMeta.shortTitle }}
          </span>
        </v-card-title>

        <!-- Modal Header: Brand Icon + Display Name + Enable Switch -->
        <div
          class="px-4 pb-3 plugin-modal__subhead"
          :class="isDark ? 'plugin-modal__subhead--dark' : 'plugin-modal__subhead--light'"
        >
          <div class="plugin-modal__identity">
            <div
              class="plugin-tile__badge mr-3"
              :style="{ backgroundColor: activeMeta.badgeBg }"
            >
              <v-icon
                :color="activeMeta.iconColor"
                size="22"
              >
                {{ activeMeta.icon }}
              </v-icon>
            </div>
            <div>
              <div class="subheading font-weight-medium">
                {{ activePlugin.displayName || activeMeta.displayName }}
              </div>
              <div class="caption grey--text text--darken-1">
                {{ activePlugin.description || activeMeta.defaultDescription }}
              </div>
            </div>
          </div>
          <div class="mt-3 plugin-modal__enable-row">
            <span class="body-2 font-weight-medium">
              Enable {{ activeMeta.shortTitle }} Notifications
            </span>
            <v-switch
              v-model="activeForm.enabled"
              color="#16A34A"
              hide-details
              class="mt-0 pt-0"
              :disabled="saving || testing"
            />
          </div>
        </div>

        <v-divider />

        <!-- Dynamic Plugin Schema Form -->
        <v-card-text class="px-4 pt-4 pb-3">
          <v-form
            ref="configFormRef"
            v-model="formValid"
            @submit.prevent="saveActivePlugin"
          >
            <template v-for="field in activeMeta.fields">
              <v-text-field
                :key="field.key"
                v-model.trim="activeForm.config[field.key]"
                :label="field.label"
                :placeholder="field.placeholder"
                :hint="field.hint || ''"
                :persistent-hint="Boolean(field.hint)"
                :type="field.secret && !revealedFields[field.key] ? 'password' : 'text'"
                :append-icon="field.secret ? (revealedFields[field.key] ? 'visibility_off' : 'visibility') : undefined"
                :rules="field.rules || []"
                :disabled="saving"
                :autocomplete="field.secret ? 'off' : undefined"
                outline
                class="mb-3"
                @click:append="toggleFieldReveal(field.key)"
              />
            </template>
          </v-form>

          <div
            v-if="activePlugin.updatedAt"
            class="caption grey--text text--darken-1 mt-1 plugin-modal__audit"
          >
            <v-icon
              small
              class="mr-1"
            >
              schedule
            </v-icon>
            <span>
              Last updated by <strong>{{ activePlugin.updatedBy || 'system' }}</strong> on
              <date-time
                :value="activePlugin.updatedAt"
                format="longDate"
              />
            </span>
          </div>
        </v-card-text>

        <v-divider />

        <!-- Modal Footer Actions -->
        <v-card-actions class="px-4 py-3">
          <v-btn
            v-if="activeMeta.supportsTest"
            outline
            color="primary"
            :loading="testing"
            :disabled="saving || !canSendTest"
            @click="sendTestForActivePlugin"
          >
            <v-icon
              left
              small
            >
              mdi-send
            </v-icon>
            SEND TEST
          </v-btn>

          <v-spacer />

          <v-btn
            flat
            :disabled="saving || testing"
            @click="closeConfigModal"
          >
            CANCEL
          </v-btn>

          <v-btn
            color="primary"
            depressed
            :loading="saving"
            :disabled="testing"
            @click="saveActivePlugin"
          >
            SAVE CONFIGURATION
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<script lang="ts">
import moment from 'moment'
import { Component, Vue } from 'vue-property-decorator'
import DateTime from '@/components/lib/DateTime.vue'
import PluginService from '@/services/api/plugin.service'

interface PluginConfigMap {
  [key: string]: any
}

interface PluginItem {
  name: string
  displayName: string
  description: string
  enabled: boolean
  config: PluginConfigMap
  updatedAt: string | null
  updatedBy: string | null
}

interface PluginFieldSchema {
  key: string
  label: string
  placeholder: string
  hint?: string
  secret?: boolean
  defaultValue?: string
  rules?: Array<(v: string) => boolean | string>
}

interface PluginSchemaMeta {
  shortTitle: string
  displayName: string
  defaultDescription: string
  icon: string
  iconColor: string
  badgeBg: string
  supportsTest: boolean
  fields: PluginFieldSchema[]
}

const SLACK_CHANNEL_RULES = [
  (v: string) => !!(v && v.trim()) || 'Slack channel is required.',
  (v: string) => {
    const val = (v || '').trim()
    if (/^https?:\/\//i.test(val) || val.toLowerCase().includes('slack.com')) {
      return 'Enter a channel name like #alerts or ID like C01234567, not a URL.'
    }
    return (
      /^#[A-Za-z0-9._-]+$/.test(val) ||
      /^[CGD][A-Za-z0-9]{4,}$/.test(val) ||
      'Channel must start with # (e.g., #alerts) or be a Slack channel ID (e.g., C01234567).'
    )
  }
]

const SLACK_WEBHOOK_RULES = [
  (v: string) => {
    const val = (v || '').trim()
    if (!val) {
      return true
    }
    return (
      val.startsWith('https://hooks.slack.com/') ||
      'Webhook URL must start with https://hooks.slack.com/'
    )
  }
]

const PLUGIN_REGISTRY: { [name: string]: PluginSchemaMeta } = {
  slack: {
    shortTitle: 'Slack',
    displayName: 'Slack Notifications',
    defaultDescription: 'Send real-time outage and recovery cards to a Slack channel via Incoming Webhook.',
    icon: 'mdi-slack',
    iconColor: '#4A154B',
    badgeBg: 'rgba(74, 21, 75, 0.10)',
    supportsTest: true,
    fields: [
      {
        key: 'channel',
        label: 'Slack Channel',
        placeholder: '#alerts',
        hint: 'Enter channel name with # (e.g., #alerts) or channel ID',
        defaultValue: '#alerts',
        rules: SLACK_CHANNEL_RULES
      },
      {
        key: 'webhook_url',
        label: 'Incoming Webhook URL',
        placeholder: 'https://hooks.slack.com/services/...',
        secret: true,
        defaultValue: '',
        rules: SLACK_WEBHOOK_RULES
      }
    ]
  }
}

const DEFAULT_PLUGIN_META: PluginSchemaMeta = {
  shortTitle: 'Plugin',
  displayName: 'Plugin Integration',
  defaultDescription: 'Manage runtime integration settings.',
  icon: 'mdi-puzzle',
  iconColor: '#3f51b5',
  badgeBg: 'rgba(63, 81, 181, 0.10)',
  supportsTest: false,
  fields: []
}

@Component({
  components: {
    DateTime
  }
})
export default class Plugins extends Vue {
  loading = false
  permissionDenied = false
  togglingPlugin: string | null = null

  plugins: PluginItem[] = []

  configDialog = false
  activePlugin: PluginItem | null = null
  activeForm: { enabled: boolean; config: PluginConfigMap } = {
    enabled: false,
    config: {}
  }
  revealedFields: { [key: string]: boolean } = {}
  formValid = true
  saving = false
  testing = false

  get isDark(): boolean {
    return this.$store.getters.getPreference('isDark')
  }

  get activeMeta(): PluginSchemaMeta {
    if (!this.activePlugin) {
      return DEFAULT_PLUGIN_META
    }
    return this.getPluginMeta(this.activePlugin.name)
  }

  get canSendTest(): boolean {
    if (!this.activePlugin) {
      return false
    }
    if (this.activePlugin.name === 'slack') {
      return Boolean((this.activeForm.config.webhook_url || '').trim())
    }
    return true
  }

  mounted() {
    this.fetchPlugins()
  }

  getPluginMeta(name: string): PluginSchemaMeta {
    if (PLUGIN_REGISTRY[name]) {
      return PLUGIN_REGISTRY[name]
    }
    return {
      ...DEFAULT_PLUGIN_META,
      shortTitle: name.charAt(0).toUpperCase() + name.slice(1)
    }
  }

  getPluginSummary(plugin: PluginItem): string {
    const cfg = plugin.config || {}
    if (plugin.name === 'slack') {
      const channel = (cfg.channel || '').trim()
      if (channel && cfg.hasWebhookUrl) {
        return `Channel: ${channel}`
      }
      if (channel) {
        return `Channel: ${channel} (No webhook)`
      }
      return 'Not configured'
    }
    return plugin.enabled ? 'Active' : 'Inactive'
  }

  formatShortUpdated(plugin: PluginItem): string {
    if (plugin.updatedAt) {
      return `Updated ${moment.utc(plugin.updatedAt).local().format('D MMM')}`
    }
    return plugin.config && plugin.config.hasWebhookUrl ? 'Configured' : 'Default'
  }

  async fetchPlugins() {
    this.loading = true
    this.permissionDenied = false
    try {
      const resp = await PluginService.getPlugins(true)
      this.plugins = resp.plugins || []
    } catch (err: any) {
      if (err && err.response && err.response.status === 403) {
        this.permissionDenied = true
      }
    } finally {
      this.loading = false
    }
  }

  replacePluginInList(updated: PluginItem) {
    const idx = this.plugins.findIndex(p => p.name === updated.name)
    if (idx !== -1) {
      this.$set(this.plugins, idx, updated)
    } else {
      this.plugins.push(updated)
    }
    if (this.activePlugin && this.activePlugin.name === updated.name) {
      this.activePlugin = updated
    }
  }

  openConfigModal(plugin: PluginItem) {
    const meta = this.getPluginMeta(plugin.name)
    const cfgCopy: PluginConfigMap = {}
    meta.fields.forEach(field => {
      const val = plugin.config ? plugin.config[field.key] : undefined
      cfgCopy[field.key] = val !== undefined && val !== null ? String(val) : (field.defaultValue || '')
    })
    this.activePlugin = plugin
    this.activeForm = {
      enabled: Boolean(plugin.enabled),
      config: cfgCopy
    }
    this.revealedFields = {}
    this.configDialog = true
    this.$nextTick(() => {
      const form: any = this.$refs.configFormRef
      if (form && form.resetValidation) {
        form.resetValidation()
      }
    })
  }

  closeConfigModal() {
    this.configDialog = false
  }

  toggleFieldReveal(key: string) {
    this.$set(this.revealedFields, key, !this.revealedFields[key])
  }

  async togglePluginEnabled(plugin: PluginItem, newVal: boolean) {
    const targetVal = Boolean(newVal)
    const meta = this.getPluginMeta(plugin.name)
    this.togglingPlugin = plugin.name
    try {
      const resp = await PluginService.updatePlugin(
        plugin.name,
        { enabled: targetVal },
        true
      )
      if (resp && resp.plugin) {
        this.replacePluginInList(resp.plugin)
        if (this.configDialog && this.activePlugin && this.activePlugin.name === plugin.name) {
          this.activeForm.enabled = Boolean(resp.plugin.enabled)
        }
      }
      this.$store.dispatch(
        'notifications/success',
        `${meta.shortTitle} notifications ${targetVal ? 'enabled' : 'disabled'}.`
      )
    } catch (err) {
      // Error snackbar handled by axios interceptor; keep original state intact
    } finally {
      this.togglingPlugin = null
    }
  }

  async saveActivePlugin() {
    if (!this.activePlugin) {
      return
    }
    const form: any = this.$refs.configFormRef
    if (form && !form.validate()) {
      return
    }
    const pluginName = this.activePlugin.name
    const meta = this.getPluginMeta(pluginName)
    const cleanConfig: PluginConfigMap = {}
    meta.fields.forEach(field => {
      cleanConfig[field.key] = (this.activeForm.config[field.key] || '').trim()
    })

    this.saving = true
    try {
      const resp = await PluginService.updatePlugin(
        pluginName,
        {
          enabled: Boolean(this.activeForm.enabled),
          config: cleanConfig
        },
        true
      )
      if (resp && resp.plugin) {
        this.replacePluginInList(resp.plugin)
      }
      this.$store.dispatch('notifications/success', `${meta.shortTitle} configuration saved.`)
      this.configDialog = false
    } catch (err) {
      // Error snackbar handled by axios interceptor
    } finally {
      this.saving = false
    }
  }

  async sendTestForActivePlugin() {
    if (!this.activePlugin) {
      return
    }
    const form: any = this.$refs.configFormRef
    if (form && !form.validate()) {
      return
    }
    const pluginName = this.activePlugin.name
    const meta = this.getPluginMeta(pluginName)
    const cleanConfig: PluginConfigMap = {}
    meta.fields.forEach(field => {
      cleanConfig[field.key] = (this.activeForm.config[field.key] || '').trim()
    })

    this.testing = true
    try {
      if (pluginName === 'slack') {
        const resp = await PluginService.testSlackPlugin({ config: cleanConfig })
        this.$store.dispatch(
          'notifications/success',
          (resp && resp.message) || 'Test notification sent to Slack.'
        )
      }
    } catch (err) {
      // Error snackbar handled by axios interceptor
    } finally {
      this.testing = false
    }
  }
}
</script>

<style scoped>
.plugins-page--light {
  background-color: #f9fafb;
  min-height: calc(100vh - 64px);
}

.plugins-page--dark {
  min-height: calc(100vh - 64px);
}

.plugins-header {
  padding: 24px 28px 12px 28px;
}

.plugins-header__inner {
  display: flex;
  align-items: center;
}

.plugins-header-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 42px;
  height: 42px;
  margin-right: 12px;
  border-radius: 10px;
  background-color: rgba(63, 81, 181, 0.1);
}

.plugins-content {
  padding: 12px 28px 28px 28px;
}

.plugins-grid {
  display: grid;
  grid-template-columns: repeat(1, minmax(0, 1fr));
  gap: 16px;
  align-items: stretch;
}

@media (min-width: 600px) {
  .plugins-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (min-width: 960px) {
  .plugins-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (min-width: 1264px) {
  .plugins-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}

.plugin-tile {
  display: flex;
  flex-direction: column;
  height: 100%;
  border-radius: 8px;
  cursor: pointer;
  transition: border-color 0.15s ease, box-shadow 0.15s ease, transform 0.15s ease;
  outline: none;
}

.plugin-tile--light {
  background-color: #ffffff;
  border: 1px solid #e5e7eb;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}

.plugin-tile--light:hover,
.plugin-tile--light:focus-visible {
  border-color: #cbd5e1;
  box-shadow: 0 6px 16px rgba(15, 23, 42, 0.07);
}

.plugin-tile--dark {
  background-color: #424242;
  border: 1px solid #555555;
}

.plugin-tile--dark:hover,
.plugin-tile--dark:focus-visible {
  border-color: #757575;
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.25);
}

.plugin-tile__top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  padding: 16px 16px 10px 16px;
}

.plugin-tile__identity {
  display: flex;
  align-items: center;
  min-width: 0;
  flex: 1;
}

.plugin-tile__badge {
  width: 40px;
  height: 40px;
  min-width: 40px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 12px;
}

.plugin-tile__title-wrap {
  min-width: 0;
  flex: 1;
}

.plugin-tile__title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.plugin-tile__title {
  line-height: 1.25;
}

.plugin-status-pill {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.4;
  letter-spacing: 0.02em;
}

.plugin-status-pill--enabled {
  background-color: rgba(22, 163, 74, 0.12);
  color: #16a34a;
}

.plugin-status-pill--disabled {
  background-color: rgba(156, 163, 175, 0.18);
  color: #6b7280;
}

.plugin-tile__switch {
  margin-left: 8px;
  flex-shrink: 0;
}

.plugin-tile__body {
  padding: 0 16px 14px 16px;
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}

.plugin-tile__desc {
  margin: 0 0 12px 0;
  font-size: 13px;
  line-height: 1.45;
  color: #6b7280;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.plugin-tile--dark .plugin-tile__desc {
  color: #bdbdbd;
}

.plugin-tile__summary {
  display: flex;
  align-items: center;
}

.plugin-summary-chip {
  display: inline-block;
  padding: 3px 9px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.plugin-summary-chip--light {
  background-color: #f3f4f6;
  color: #374151;
}

.plugin-summary-chip--dark {
  background-color: #303030;
  color: #e0e0e0;
}

.plugin-tile__footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px 10px 16px;
}

.plugin-tile__footer--light {
  border-top: 1px solid #f3f4f6;
}

.plugin-tile__footer--dark {
  border-top: 1px solid #555555;
}

.plugin-tile__updated {
  font-size: 12px;
  color: #9ca3af;
}

.plugin-tile__configure-btn {
  font-weight: 600;
  letter-spacing: 0.03em;
}

.plugin-modal__subhead--light {
  background-color: #f9fafb;
}

.plugin-modal__subhead--dark {
  background-color: #363636;
}

.plugin-modal__identity {
  display: flex;
  align-items: center;
}

.plugin-modal__enable-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 8px;
}

.plugin-modal__audit {
  display: flex;
  align-items: center;
}
</style>
