<template>
  <div
    class="plugins-page"
    :class="isDark ? 'plugins-page--dark' : 'plugins-page--light'"
  >
    <!-- Top Header & Search / Filter Bar -->
    <div class="plugins-header">
      <div class="plugins-header__left">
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

      <div class="plugins-header__controls">
        <div class="plugins-search-wrap">
          <v-text-field
            v-model.trim="searchQuery"
            placeholder="Search plugins..."
            prepend-inner-icon="search"
            clearable
            hide-details
            single-line
            solo
            flat
            class="plugins-search-input"
            :class="isDark ? 'plugins-search-input--dark' : 'plugins-search-input--light'"
          />
        </div>

        <div
          class="plugin-filter-pills"
          :class="isDark ? 'plugin-filter-pills--dark' : 'plugin-filter-pills--light'"
          role="tablist"
          aria-label="Filter plugins by status"
        >
          <button
            v-for="opt in statusFilterOptions"
            :key="opt.value"
            type="button"
            class="plugin-filter-pill"
            :class="{
              'plugin-filter-pill--active': statusFilter === opt.value,
              'plugin-filter-pill--dark': isDark
            }"
            @click="statusFilter = opt.value"
          >
            {{ opt.label }}
          </button>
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

      <!-- Empty Filter State -->
      <div
        v-if="!permissionDenied && !loading && filteredPlugins.length === 0"
        class="plugins-empty-state"
        :class="isDark ? 'plugins-empty-state--dark' : 'plugins-empty-state--light'"
      >
        <v-icon
          size="36"
          color="grey"
          class="mb-2"
        >
          mdi-puzzle-outline
        </v-icon>
        <div class="subheading font-weight-medium mb-1">
          No matching plugins
        </div>
        <div class="body-1 grey--text text--darken-1 mb-3">
          Try clearing your search or status filter.
        </div>
        <v-btn
          flat
          small
          color="primary"
          @click="resetListFilters"
        >
          Clear filters
        </v-btn>
      </div>

      <!-- Horizontal Responsive Card Grid with Staggered Entrance -->
      <transition-group
        v-if="!permissionDenied && filteredPlugins.length > 0"
        name="plugin-card-stagger"
        tag="div"
        class="plugins-grid"
        appear
      >
        <div
          v-for="(plugin, index) in filteredPlugins"
          :key="plugin.name"
          class="plugin-tile"
          :class="isDark ? 'plugin-tile--dark' : 'plugin-tile--light'"
          :style="{ '--stagger-delay': `${Math.min(index, 12) * 50}ms` }"
          role="button"
          tabindex="0"
          @click="openConfigModal(plugin)"
          @keydown.enter="openConfigModal(plugin)"
        >
          <!-- Header Row -->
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
                    <span
                      class="plugin-status-dot"
                      :class="plugin.enabled ? 'plugin-status-dot--live' : 'plugin-status-dot--muted'"
                    />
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

          <!-- Body: 2-line Description + Compact Metadata Chips -->
          <div class="plugin-tile__body">
            <p class="plugin-tile__desc">
              {{ plugin.description || getPluginMeta(plugin.name).defaultDescription }}
            </p>
            <div class="plugin-tile__meta-chips">
              <span
                class="plugin-meta-chip"
                :class="isDark ? 'plugin-meta-chip--dark' : 'plugin-meta-chip--light'"
              >
                {{ getTargetSummary(plugin) }}
              </span>
              <span
                class="plugin-meta-chip"
                :class="isDark ? 'plugin-meta-chip--dark' : 'plugin-meta-chip--light'"
              >
                {{ getSeveritySummary(plugin) }}
              </span>
              <span
                v-if="getEnvironmentSummary(plugin)"
                class="plugin-meta-chip"
                :class="isDark ? 'plugin-meta-chip--dark' : 'plugin-meta-chip--light'"
              >
                {{ getEnvironmentSummary(plugin) }}
              </span>
            </div>
          </div>

          <!-- Footer: Delivery Health + Configure Button -->
          <div
            class="plugin-tile__footer"
            :class="isDark ? 'plugin-tile__footer--dark' : 'plugin-tile__footer--light'"
          >
            <div class="plugin-tile__health">
              <v-tooltip
                v-if="plugin.lastError"
                top
                max-width="320"
              >
                <span
                  slot="activator"
                  class="plugin-health plugin-health--error"
                >
                  <v-icon
                    small
                    color="#DC2626"
                    class="mr-1"
                  >
                    mdi-alert-circle
                  </v-icon>
                  <span>Delivery error</span>
                </span>
                <span>{{ plugin.lastError }}</span>
              </v-tooltip>

              <span
                v-else-if="plugin.lastSentAt"
                class="plugin-health plugin-health--ok"
              >
                <v-icon
                  small
                  color="#16A34A"
                  class="mr-1"
                >
                  mdi-check-circle
                </v-icon>
                <span>Last sent {{ formatRelativeTime(plugin.lastSentAt) }}</span>
              </span>

              <span
                v-else
                class="plugin-health plugin-health--ready"
              >
                <span class="plugin-ready-dot mr-1" />
                <span>Ready</span>
              </span>
            </div>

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
      </transition-group>
    </div>

    <!-- Click-to-Open Configuration Modal -->
    <v-dialog
      v-model="configDialog"
      max-width="600"
      transition="dialog-bottom-transition"
      @keydown.esc="closeConfigModal"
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

        <!-- Modal Header: Icon + Display Name + Synced Switch -->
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

        <!-- Connection Settings & Alert Routing Filters -->
        <v-card-text class="px-4 pt-4 pb-3">
          <v-form
            ref="configFormRef"
            v-model="formValid"
            @submit.prevent="saveActivePlugin"
          >
            <div class="plugin-section-label mb-2">
              Connection Settings
            </div>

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

            <div class="plugin-section-label mt-2 mb-2">
              Alert Routing Filters
            </div>

            <div class="mb-3">
              <div class="caption grey--text text--darken-1 mb-2">
                Severities (recoveries like normal/cleared/ok are always delivered when enabled)
              </div>
              <div class="plugin-severity-chips">
                <v-chip
                  v-for="sev in severityOptions"
                  :key="sev.value"
                  small
                  :selected="isSeveritySelected(sev.value)"
                  :color="isSeveritySelected(sev.value) ? sev.color : (isDark ? 'grey darken-2' : 'grey lighten-3')"
                  :text-color="isSeveritySelected(sev.value) ? sev.textColor : (isDark ? 'grey lighten-2' : 'grey darken-2')"
                  class="plugin-severity-chip"
                  @click="toggleSeverity(sev.value)"
                >
                  <v-icon
                    v-if="isSeveritySelected(sev.value)"
                    left
                    small
                  >
                    check
                  </v-icon>
                  {{ sev.label }}
                </v-chip>
              </div>
            </div>

            <v-combobox
              v-model="activeForm.environments"
              :items="availableEnvironments"
              label="Environment Filter"
              placeholder="All environments"
              hint="Leave blank to deliver alerts from all environments"
              persistent-hint
              multiple
              chips
              deletable-chips
              clearable
              outline
              :disabled="saving"
              class="mb-2"
            />

            <div
              v-if="activeMeta.supportsTemplate"
              class="mt-3 mb-2"
            >
              <div class="plugin-template-header mb-1">
                <span class="plugin-section-label">
                  Message Template (HTML)
                </span>
                <v-btn
                  flat
                  small
                  color="primary"
                  class="ma-0 px-2 plugin-template-reset-btn"
                  :disabled="saving || testing || isDefaultTemplate"
                  @click="resetMessageTemplate"
                >
                  Reset to Default
                </v-btn>
              </div>
              <v-textarea
                v-model="activeForm.message_template"
                rows="7"
                outline
                hide-details
                :disabled="saving"
                class="plugin-template-textarea"
              />
              <div class="caption grey--text text--darken-1 mt-1 plugin-template-vars">
                Variables:
                <code>{status_emoji}</code>,
                <code>{state_title}</code>,
                <code>{end_emoji}</code>,
                <code>{host}</code>,
                <code>{status}</code>,
                <code>{severity}</code>,
                <code>{interface}</code>,
                <code>{details}</code>,
                <code>{url}</code>
              </div>
            </div>
          </v-form>

          <!-- Audit & Health Line -->
          <div class="plugin-modal__audit-box mt-2">
            <div
              v-if="activePlugin.updatedAt"
              class="caption grey--text text--darken-1 plugin-modal__audit"
            >
              <v-icon
                small
                class="mr-1"
              >
                schedule
              </v-icon>
              <span>
                Updated by <strong>{{ activePlugin.updatedBy || 'system' }}</strong> on
                <date-time
                  :value="activePlugin.updatedAt"
                  format="longDate"
                />
              </span>
            </div>

            <div
              v-if="activePlugin.lastError"
              class="caption mt-1 plugin-modal__audit plugin-health--error"
            >
              <v-icon
                small
                color="#DC2626"
                class="mr-1"
              >
                mdi-alert-circle
              </v-icon>
              <span>Last delivery failed: {{ activePlugin.lastError }}</span>
            </div>
            <div
              v-else-if="activePlugin.lastSentAt"
              class="caption mt-1 plugin-modal__audit plugin-health--ok"
            >
              <v-icon
                small
                color="#16A34A"
                class="mr-1"
              >
                mdi-check-circle
              </v-icon>
              <span>
                Last delivery succeeded {{ formatRelativeTime(activePlugin.lastSentAt) }}
                (<date-time
                  :value="activePlugin.lastSentAt"
                  format="mediumDate"
                />)
              </span>
            </div>
          </div>
        </v-card-text>

        <v-divider />

        <!-- Animated Modal Footer Actions -->
        <v-card-actions class="px-4 py-3">
          <v-btn
            v-if="activeMeta.supportsTest"
            :outline="!testSuccess"
            :depressed="testSuccess"
            :color="testSuccess ? 'success' : 'primary'"
            :loading="testing"
            :disabled="saving || !canSendTest"
            class="plugin-test-btn"
            @click="sendTestForActivePlugin"
          >
            <v-icon
              v-if="!testSuccess"
              left
              small
            >
              mdi-send
            </v-icon>
            {{ testSuccess ? 'TEST SENT ✓' : 'SEND TEST' }}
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
  lastSentAt?: string | null
  lastError?: string | null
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
  supportsTemplate?: boolean
  defaultTemplate?: string
  fields: PluginFieldSchema[]
}

const DEFAULT_SEVERITIES = ['critical', 'major', 'warning', 'minor', 'normal']

const DEFAULT_TELEGRAM_TEMPLATE = [
  '{status_emoji} <b>{state_title} — {host}</b> {end_emoji}',
  '',
  '<b>🖥 Host:</b> <code>{host}</code>',
  '<b>📊 Status:</b> {status} ({severity})',
  '<b>🔌 Interface:</b> <code>{interface}</code>',
  '<b>📝 Details:</b> {details}',
  '',
  '🔗 <a href="{url}">Open in Alerta</a>'
].join('\n')

const SEVERITY_OPTIONS = [
  { value: 'critical', label: 'Critical', color: '#F78122', textColor: 'white' },
  { value: 'major', label: 'Major', color: '#EA580C', textColor: 'white' },
  { value: 'warning', label: 'Warning', color: '#D97706', textColor: 'white' },
  { value: 'minor', label: 'Minor', color: '#CA8A04', textColor: 'white' },
  { value: 'normal', label: 'Normal', color: '#16A34A', textColor: 'white' }
]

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

const TELEGRAM_BOT_TOKEN_RULES = [
  (v: string) => {
    const val = (v || '').trim()
    if (!val) {
      return true
    }
    if (/\s/.test(val) || !val.includes(':')) {
      return 'Bot token must contain \':\' without spaces (e.g., 123456789:ABC...)'
    }
    const [botId, secret] = val.split(':', 2)
    return (
      (Boolean(botId) && Boolean(secret)) ||
      'Bot token must be in <bot_id>:<secret> format.'
    )
  }
]

const TELEGRAM_CHAT_ID_RULES = [
  (v: string) => {
    const val = (v || '').trim()
    if (!val) {
      return true
    }
    if (/^https?:\/\//i.test(val) || val.toLowerCase().includes('t.me/')) {
      return 'Enter a numeric ID (e.g., -1001234567890) or @channel_username, not a URL.'
    }
    return (
      /^-?\d+$/.test(val) ||
      /^@[A-Za-z0-9_]{3,}$/.test(val) ||
      'Must be a numeric group/channel ID (e.g., -1001234567890) or @channel_username.'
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
  },
  telegram: {
    shortTitle: 'Telegram',
    displayName: 'Telegram',
    defaultDescription: 'Send real-time outage and recovery alerts to a Telegram group or channel via Bot API.',
    icon: 'mdi-send',
    iconColor: '#26A5E4',
    badgeBg: '#E0F2FE',
    supportsTest: true,
    supportsTemplate: true,
    defaultTemplate: DEFAULT_TELEGRAM_TEMPLATE,
    fields: [
      {
        key: 'bot_token',
        label: 'Telegram Bot Token',
        placeholder: '123456789:ABCdefGHIjklMNOpqrsTUVwxyz',
        hint: 'Obtained from @BotFather',
        secret: true,
        defaultValue: '',
        rules: TELEGRAM_BOT_TOKEN_RULES
      },
      {
        key: 'chat_id',
        label: 'Chat / Group ID',
        placeholder: '-1001234567890',
        hint: 'Negative group/supergroup ID (e.g., -100...) or @channel_username',
        defaultValue: '',
        rules: TELEGRAM_CHAT_ID_RULES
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
  searchQuery = ''
  statusFilter: 'all' | 'enabled' | 'disabled' = 'all'
  statusFilterOptions = [
    { value: 'all', label: 'All' },
    { value: 'enabled', label: 'Enabled' },
    { value: 'disabled', label: 'Disabled' }
  ]

  severityOptions = SEVERITY_OPTIONS

  configDialog = false
  activePlugin: PluginItem | null = null
  activeForm: {
    enabled: boolean
    config: PluginConfigMap
    severities: string[]
    environments: string[]
    message_template: string
  } = {
    enabled: false,
    config: {},
    severities: [...DEFAULT_SEVERITIES],
    environments: [],
    message_template: ''
  }
  revealedFields: { [key: string]: boolean } = {}
  formValid = true
  saving = false
  testing = false
  testSuccess = false
  private testSuccessTimer: number | null = null

  get isDark(): boolean {
    return this.$store.getters.getPreference('isDark')
  }

  get availableEnvironments(): string[] {
    const envs = this.$store.getters.getConfig('environments')
    return Array.isArray(envs) && envs.length > 0
      ? envs
      : ['Production', 'Development']
  }

  get filteredPlugins(): PluginItem[] {
    const query = (this.searchQuery || '').trim().toLowerCase()
    return this.plugins.filter(plugin => {
      if (this.statusFilter === 'enabled' && !plugin.enabled) {
        return false
      }
      if (this.statusFilter === 'disabled' && plugin.enabled) {
        return false
      }
      if (!query) {
        return true
      }
      const meta = this.getPluginMeta(plugin.name)
      const haystack = [
        plugin.name,
        plugin.displayName,
        plugin.description,
        meta.shortTitle,
        (plugin.config && plugin.config.channel) || '',
        (plugin.config && plugin.config.chat_id) || ''
      ]
        .join(' ')
        .toLowerCase()
      return haystack.includes(query)
    })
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
    if (this.activePlugin.name === 'telegram') {
      return Boolean(
        (this.activeForm.config.bot_token || '').trim() &&
          (this.activeForm.config.chat_id || '').trim()
      )
    }
    return true
  }

  get isDefaultTemplate(): boolean {
    if (!this.activeMeta.supportsTemplate) {
      return true
    }
    return (
      (this.activeForm.message_template || '').trim() ===
      (this.activeMeta.defaultTemplate || '').trim()
    )
  }

  mounted() {
    this.fetchPlugins()
    window.addEventListener('keydown', this.handleEscape)
  }

  beforeDestroy() {
    window.removeEventListener('keydown', this.handleEscape)
    this.clearTestTimer()
  }

  handleEscape(e: KeyboardEvent) {
    if (e.key === 'Escape' && this.configDialog) {
      this.closeConfigModal()
    }
  }

  clearTestTimer() {
    if (this.testSuccessTimer !== null) {
      window.clearTimeout(this.testSuccessTimer)
      this.testSuccessTimer = null
    }
  }

  resetListFilters() {
    this.searchQuery = ''
    this.statusFilter = 'all'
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

  getTargetSummary(plugin: PluginItem): string {
    const cfg = plugin.config || {}
    if (plugin.name === 'slack') {
      const channel = (cfg.channel || '').trim()
      if (channel && cfg.hasWebhookUrl) {
        return channel
      }
      if (channel) {
        return `${channel} (No webhook)`
      }
      return 'No channel'
    }
    if (plugin.name === 'telegram') {
      const chatId = (cfg.chat_id || '').trim()
      if (chatId && cfg.hasBotToken) {
        return `Chat ID: ${chatId}`
      }
      if (chatId) {
        return `Chat ID: ${chatId} (No token)`
      }
      return 'Not configured'
    }
    return plugin.enabled ? 'Active' : 'Inactive'
  }

  getSeveritySummary(plugin: PluginItem): string {
    const cfg = plugin.config || {}
    const sevs: string[] = Array.isArray(cfg.severities) ? cfg.severities : DEFAULT_SEVERITIES
    if (sevs.length === 0) {
      return 'Recoveries only'
    }
    const normalized = sevs.map(s => s.toLowerCase())
    if (DEFAULT_SEVERITIES.every(s => normalized.includes(s))) {
      return 'All severities'
    }
    if (sevs.length <= 2) {
      return sevs.map(s => s.charAt(0).toUpperCase() + s.slice(1)).join(', ')
    }
    return `${sevs.length} severities`
  }

  getEnvironmentSummary(plugin: PluginItem): string {
    const cfg = plugin.config || {}
    const envs: string[] = Array.isArray(cfg.environments) ? cfg.environments : []
    if (envs.length === 0) {
      return ''
    }
    if (envs.length === 1) {
      return envs[0]
    }
    return `${envs.length} envs`
  }

  formatRelativeTime(isoDate: string | null | undefined): string {
    if (!isoDate) {
      return ''
    }
    return moment.utc(isoDate).fromNow()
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
    const cfg = plugin.config || {}
    const cfgCopy: PluginConfigMap = {}
    meta.fields.forEach(field => {
      const val = cfg[field.key]
      cfgCopy[field.key] = val !== undefined && val !== null ? String(val) : (field.defaultValue || '')
    })
    const severities = Array.isArray(cfg.severities) ? [...cfg.severities] : [...DEFAULT_SEVERITIES]
    const environments = Array.isArray(cfg.environments) ? [...cfg.environments] : []
    const messageTemplate = meta.supportsTemplate
      ? ((cfg.message_template || '').trim() || meta.defaultTemplate || '')
      : ''

    this.clearTestTimer()
    this.testSuccess = false
    this.activePlugin = plugin
    this.activeForm = {
      enabled: Boolean(plugin.enabled),
      config: cfgCopy,
      severities,
      environments,
      message_template: messageTemplate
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
    this.clearTestTimer()
    this.testSuccess = false
    this.configDialog = false
  }

  toggleFieldReveal(key: string) {
    this.$set(this.revealedFields, key, !this.revealedFields[key])
  }

  resetMessageTemplate() {
    if (this.activeMeta.supportsTemplate) {
      this.activeForm.message_template = this.activeMeta.defaultTemplate || ''
    }
  }

  isSeveritySelected(sev: string): boolean {
    return this.activeForm.severities.includes(sev)
  }

  toggleSeverity(sev: string) {
    const idx = this.activeForm.severities.indexOf(sev)
    if (idx === -1) {
      this.activeForm.severities.push(sev)
    } else {
      this.activeForm.severities.splice(idx, 1)
    }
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
      // Error snackbar handled by axios interceptor
    } finally {
      this.togglingPlugin = null
    }
  }

  buildActivePayloadConfig(): PluginConfigMap {
    const cleanConfig: PluginConfigMap = {}
    this.activeMeta.fields.forEach(field => {
      cleanConfig[field.key] = (this.activeForm.config[field.key] || '').trim()
    })
    cleanConfig.severities = [...this.activeForm.severities]
    cleanConfig.environments = (this.activeForm.environments || [])
      .map(e => String(e).trim())
      .filter(Boolean)
    if (this.activeMeta.supportsTemplate) {
      const tpl = (this.activeForm.message_template || '').trim()
      const defaultTpl = (this.activeMeta.defaultTemplate || '').trim()
      cleanConfig.message_template = tpl === defaultTpl ? '' : tpl
    }
    return cleanConfig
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

    this.saving = true
    try {
      const resp = await PluginService.updatePlugin(
        pluginName,
        {
          enabled: Boolean(this.activeForm.enabled),
          config: this.buildActivePayloadConfig()
        },
        true
      )
      if (resp && resp.plugin) {
        this.replacePluginInList(resp.plugin)
      }
      this.$store.dispatch('notifications/success', `${meta.shortTitle} configuration saved.`)
      this.closeConfigModal()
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
    const cleanConfig = this.buildActivePayloadConfig()

    this.testing = true
    this.clearTestTimer()
    this.testSuccess = false
    try {
      let resp: any = null
      if (pluginName === 'slack') {
        resp = await PluginService.testSlackPlugin({ config: cleanConfig })
      } else if (pluginName === 'telegram') {
        resp = await PluginService.testTelegramPlugin({ config: cleanConfig })
      }
      if (resp) {
        if (resp.plugin) {
          this.replacePluginInList(resp.plugin)
        } else {
          this.fetchPlugins()
        }
        this.testSuccess = true
        this.testSuccessTimer = window.setTimeout(() => {
          this.testSuccess = false
          this.testSuccessTimer = null
        }, 2500)
        this.$store.dispatch(
          'notifications/success',
          resp.message || `Test notification sent to ${this.activeMeta.shortTitle}.`
        )
      }
    } catch (err) {
      // Refresh delivery health metadata silently so lastError appears on the card/modal
      PluginService.getPlugins(true)
        .then(r => {
          if (r && r.plugins) {
            r.plugins.forEach((p: PluginItem) => this.replacePluginInList(p))
          }
        })
        .catch(() => {})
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
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 24px 28px 12px 28px;
}

.plugins-header__left {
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

.plugins-header__controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}

.plugins-search-wrap {
  width: 230px;
}

.plugins-search-input--light >>> .v-input__slot {
  background-color: #ffffff !important;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  min-height: 36px !important;
}

.plugins-search-input--dark >>> .v-input__slot {
  background-color: #424242 !important;
  border: 1px solid #555555;
  border-radius: 8px;
  min-height: 36px !important;
}

.plugin-filter-pills {
  display: inline-flex;
  padding: 3px;
  border-radius: 8px;
}

.plugin-filter-pills--light {
  background-color: #f3f4f6;
  border: 1px solid #e5e7eb;
}

.plugin-filter-pills--dark {
  background-color: #303030;
  border: 1px solid #555555;
}

.plugin-filter-pill {
  border: none;
  background: transparent;
  padding: 5px 12px;
  font-size: 12px;
  font-weight: 600;
  color: #6b7280;
  border-radius: 6px;
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease, box-shadow 0.15s ease;
}

.plugin-filter-pill--dark {
  color: #bdbdbd;
}

.plugin-filter-pill--active {
  background-color: #ffffff;
  color: #111827;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}

.plugin-filter-pill--active.plugin-filter-pill--dark {
  background-color: #525252;
  color: #ffffff;
}

.plugins-content {
  padding: 12px 28px 28px 28px;
}

.plugins-empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 48px 24px;
  border-radius: 10px;
  text-align: center;
}

.plugins-empty-state--light {
  background-color: #ffffff;
  border: 1px dashed #d1d5db;
}

.plugins-empty-state--dark {
  background-color: #424242;
  border: 1px dashed #616161;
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

/* Staggered Entrance Micro-Animation */
.plugin-card-stagger-enter {
  opacity: 0;
  transform: translateY(12px);
}

.plugin-card-stagger-enter-active {
  transition: opacity 320ms cubic-bezier(0.22, 1, 0.36, 1),
    transform 320ms cubic-bezier(0.22, 1, 0.36, 1);
  transition-delay: var(--stagger-delay, 0ms);
}

.plugin-card-stagger-enter-to {
  opacity: 1;
  transform: translateY(0);
}

.plugin-card-stagger-leave-active {
  transition: opacity 180ms ease, transform 180ms ease;
}

.plugin-card-stagger-leave-to {
  opacity: 0;
  transform: translateY(8px);
}

/* Tactile Hover Lift */
.plugin-tile {
  display: flex;
  flex-direction: column;
  height: 100%;
  border-radius: 8px;
  cursor: pointer;
  transition: transform 0.2s cubic-bezier(0.4, 0, 0.2, 1),
    box-shadow 0.2s ease,
    border-color 0.2s ease;
  outline: none;
}

.plugin-tile--light {
  background-color: #ffffff;
  border: 1px solid #e5e7eb;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}

.plugin-tile--light:hover,
.plugin-tile--light:focus-visible {
  transform: translateY(-2px);
  border-color: #cbd5e1;
  box-shadow: 0 6px 16px rgba(15, 23, 42, 0.08);
}

.plugin-tile--dark {
  background-color: #424242;
  border: 1px solid #555555;
}

.plugin-tile--dark:hover,
.plugin-tile--dark:focus-visible {
  transform: translateY(-2px);
  border-color: #757575;
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.28);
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
  gap: 6px;
  padding: 2px 9px;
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

.plugin-status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  display: inline-block;
  flex-shrink: 0;
}

.plugin-status-dot--live {
  background-color: #16a34a;
  box-shadow: 0 0 0 0 rgba(22, 163, 74, 0.55);
  animation: pulse-live 2.2s infinite;
}

.plugin-status-dot--muted {
  background-color: #9ca3af;
}

@keyframes pulse-live {
  0% {
    box-shadow: 0 0 0 0 rgba(22, 163, 74, 0.55);
  }
  70% {
    box-shadow: 0 0 0 6px rgba(22, 163, 74, 0);
  }
  100% {
    box-shadow: 0 0 0 0 rgba(22, 163, 74, 0);
  }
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

.plugin-tile__meta-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.plugin-meta-chip {
  display: inline-block;
  padding: 3px 8px;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 500;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.plugin-meta-chip--light {
  background-color: #f3f4f6;
  color: #374151;
}

.plugin-meta-chip--dark {
  background-color: #303030;
  color: #e0e0e0;
}

.plugin-tile__footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px 10px 16px;
  gap: 8px;
}

.plugin-tile__footer--light {
  border-top: 1px solid #f3f4f6;
}

.plugin-tile__footer--dark {
  border-top: 1px solid #555555;
}

.plugin-tile__health {
  min-width: 0;
  flex: 1;
}

.plugin-health {
  display: inline-flex;
  align-items: center;
  font-size: 12px;
  font-weight: 500;
  max-width: 100%;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.plugin-health--ok {
  color: #15803d;
}

.plugin-health--error {
  color: #dc2626;
}

.plugin-health--ready {
  color: #6b7280;
}

.plugin-ready-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background-color: #9ca3af;
  display: inline-block;
}

.plugin-tile__configure-btn {
  font-weight: 600;
  letter-spacing: 0.03em;
  flex-shrink: 0;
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

.plugin-section-label {
  font-size: 12px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #6b7280;
}

.plugin-severity-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.plugin-severity-chip {
  cursor: pointer;
  margin: 0 !important;
  transition: transform 0.12s ease;
}

.plugin-severity-chip:hover {
  transform: translateY(-1px);
}

.plugin-modal__audit-box {
  padding-top: 4px;
}

.plugin-modal__audit {
  display: flex;
  align-items: center;
}

.plugin-test-btn {
  transition: background-color 0.25s ease, color 0.25s ease, border-color 0.25s ease;
}

.plugin-template-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.plugin-template-reset-btn {
  font-size: 11px;
  font-weight: 600;
  text-transform: none;
  letter-spacing: 0.01em;
}

.plugin-template-textarea >>> textarea {
  font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace !important;
  font-size: 12px !important;
  line-height: 1.45 !important;
}

.plugin-template-vars code {
  font-size: 11px;
  padding: 1px 4px;
  border-radius: 3px;
}
</style>
