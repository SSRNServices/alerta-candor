<template>
  <div
    class="plugins-page pa-3"
    :class="{ 'plugins-page--light': !isDark }"
  >
    <v-container
      fluid
      grid-list-lg
      class="pa-0"
    >
      <!-- Page Header -->
      <v-layout
        row
        wrap
        align-center
        class="mb-3"
      >
        <v-flex xs12>
          <div class="d-flex align-center">
            <v-icon
              color="primary"
              size="28"
              class="mr-2"
            >
              mdi-puzzle
            </v-icon>
            <div>
              <h1 class="headline font-weight-medium mb-0">
                Plugins
              </h1>
              <div class="body-1 grey--text text--darken-1">
                Manage notification integrations and runtime settings
              </div>
            </div>
          </div>
        </v-flex>
      </v-layout>

      <v-progress-linear
        v-if="loading"
        indeterminate
        color="primary"
        class="mb-3"
      />

      <v-alert
        v-if="permissionDenied"
        :value="true"
        type="warning"
        outline
        class="mb-3"
      >
        Administrator privileges are required to view and manage plugin configurations.
      </v-alert>

      <!-- Modular Plugin Card Grid -->
      <v-layout
        v-if="!permissionDenied"
        row
        wrap
      >
        <v-flex
          xs12
          md8
          lg6
        >
          <v-card
            class="plugin-card"
            :class="{ 'plugin-card--light': !isDark }"
          >
            <!-- Card Header -->
            <v-card-title class="pb-2 pt-3 px-3">
              <v-layout
                row
                align-center
                justify-space-between
                style="width: 100%;"
              >
                <v-flex class="py-0">
                  <v-layout
                    row
                    align-center
                  >
                    <v-icon
                      color="#4A154B"
                      size="30"
                      class="mr-3"
                    >
                      mdi-slack
                    </v-icon>
                    <div>
                      <div class="d-flex align-center">
                        <span class="title font-weight-medium">Slack</span>
                        <v-chip
                          small
                          label
                          :color="slackForm.enabled ? 'success' : 'grey'"
                          text-color="white"
                          class="ml-2 my-0"
                        >
                          {{ slackForm.enabled ? 'Enabled' : 'Disabled' }}
                        </v-chip>
                      </div>
                      <div class="caption grey--text text--darken-1 mt-1">
                        {{
                          slackPlugin && slackPlugin.description
                            ? slackPlugin.description
                            : 'Send real-time outage and recovery cards to a Slack channel via Incoming Webhook.'
                        }}
                      </div>
                    </div>
                  </v-layout>
                </v-flex>

                <v-flex
                  shrink
                  class="py-0 pl-3"
                >
                  <v-switch
                    v-model="slackForm.enabled"
                    color="success"
                    hide-details
                    class="mt-0 pt-0"
                    :disabled="loading || toggling"
                    aria-label="Enable or disable Slack notifications"
                    @change="toggleSlackEnabled"
                  />
                </v-flex>
              </v-layout>
            </v-card-title>

            <v-divider />

            <!-- Configuration Form -->
            <v-card-text class="px-3 pt-4 pb-2">
              <v-form
                ref="slackFormRef"
                v-model="formValid"
                @submit.prevent="saveSlackConfig"
              >
                <v-text-field
                  v-model.trim="slackForm.channel"
                  label="Slack Channel"
                  placeholder="#alerts"
                  hint="Enter channel name with # (e.g., #alerts) or channel ID"
                  persistent-hint
                  outline
                  :rules="channelRules"
                  :disabled="loading || saving"
                  class="mb-3"
                />

                <v-text-field
                  v-model.trim="slackForm.webhook_url"
                  label="Incoming Webhook URL"
                  placeholder="https://hooks.slack.com/services/..."
                  :type="showWebhookUrl ? 'text' : 'password'"
                  :append-icon="showWebhookUrl ? 'visibility_off' : 'visibility'"
                  outline
                  :rules="webhookRules"
                  :disabled="loading || saving"
                  autocomplete="off"
                  class="mb-2"
                  @click:append="showWebhookUrl = !showWebhookUrl"
                />
              </v-form>

              <div
                v-if="slackPlugin && slackPlugin.updatedAt"
                class="caption grey--text text--darken-1 mt-2 d-flex align-center"
              >
                <v-icon
                  small
                  class="mr-1"
                >
                  schedule
                </v-icon>
                <span>
                  Updated by <strong>{{ slackPlugin.updatedBy || 'system' }}</strong> at
                  <date-time
                    :value="slackPlugin.updatedAt"
                    format="longDate"
                  />
                </span>
              </div>
            </v-card-text>

            <v-divider />

            <!-- Card Footer Actions -->
            <v-card-actions class="px-3 py-3">
              <v-btn
                outline
                color="primary"
                :loading="testing"
                :disabled="loading || saving || toggling || !slackForm.webhook_url"
                @click="sendTestNotification"
              >
                <v-icon
                  left
                  small
                >
                  send
                </v-icon>
                SEND TEST
              </v-btn>

              <v-spacer />

              <v-btn
                color="primary"
                depressed
                :loading="saving"
                :disabled="loading || testing || toggling"
                @click="saveSlackConfig"
              >
                <v-icon
                  left
                  small
                >
                  save
                </v-icon>
                SAVE CONFIGURATION
              </v-btn>
            </v-card-actions>
          </v-card>
        </v-flex>
      </v-layout>
    </v-container>
  </div>
</template>

<script lang="ts">
import { Component, Vue } from 'vue-property-decorator'
import DateTime from '@/components/lib/DateTime.vue'
import PluginService from '@/services/api/plugin.service'

interface SlackConfig {
  channel: string
  webhookUrlMasked?: string
  hasWebhookUrl?: boolean
  webhook_url?: string
}

interface PluginItem {
  name: string
  displayName: string
  description: string
  enabled: boolean
  config: SlackConfig
  updatedAt: string | null
  updatedBy: string | null
}

@Component({
  components: {
    DateTime
  }
})
export default class Plugins extends Vue {
  loading = false
  saving = false
  toggling = false
  testing = false
  permissionDenied = false
  formValid = true
  showWebhookUrl = false

  slackPlugin: PluginItem | null = null
  slackForm = {
    enabled: false,
    channel: '#alerts',
    webhook_url: ''
  }

  channelRules = [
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

  webhookRules = [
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

  get isDark(): boolean {
    return this.$store.getters.getPreference('isDark')
  }

  mounted() {
    this.fetchPlugins()
  }

  applySlackPlugin(plugin: PluginItem) {
    this.slackPlugin = plugin
    this.slackForm.enabled = Boolean(plugin.enabled)
    this.slackForm.channel = (plugin.config && plugin.config.channel) || '#alerts'
    this.slackForm.webhook_url = (plugin.config && plugin.config.webhook_url) || ''
  }

  async fetchPlugins() {
    this.loading = true
    this.permissionDenied = false
    try {
      const resp = await PluginService.getPlugins(true)
      const plugins: PluginItem[] = resp.plugins || []
      const slack = plugins.find(p => p.name === 'slack')
      if (slack) {
        this.applySlackPlugin(slack)
      }
    } catch (err: any) {
      if (err && err.response && err.response.status === 403) {
        this.permissionDenied = true
      }
    } finally {
      this.loading = false
    }
  }

  async toggleSlackEnabled(newVal: boolean) {
    this.toggling = true
    try {
      const resp = await PluginService.updatePlugin(
        'slack',
        { enabled: Boolean(newVal) },
        true
      )
      if (resp && resp.plugin) {
        this.applySlackPlugin(resp.plugin)
      }
      this.$store.dispatch(
        'notifications/success',
        newVal ? 'Slack notifications enabled.' : 'Slack notifications disabled.'
      )
    } catch (err) {
      this.slackForm.enabled = !newVal
    } finally {
      this.toggling = false
    }
  }

  async saveSlackConfig() {
    const form: any = this.$refs.slackFormRef
    if (form && !form.validate()) {
      return
    }
    this.saving = true
    try {
      const payload = {
        enabled: Boolean(this.slackForm.enabled),
        config: {
          channel: (this.slackForm.channel || '').trim(),
          webhook_url: (this.slackForm.webhook_url || '').trim()
        }
      }
      const resp = await PluginService.updatePlugin('slack', payload, true)
      if (resp && resp.plugin) {
        this.applySlackPlugin(resp.plugin)
      }
      this.$store.dispatch('notifications/success', 'Slack configuration saved.')
    } catch (err) {
      // Error snackbar handled by axios interceptor
    } finally {
      this.saving = false
    }
  }

  async sendTestNotification() {
    const form: any = this.$refs.slackFormRef
    if (form && !form.validate()) {
      return
    }
    this.testing = true
    try {
      const resp = await PluginService.testSlackPlugin({
        config: {
          channel: (this.slackForm.channel || '').trim(),
          webhook_url: (this.slackForm.webhook_url || '').trim()
        }
      })
      this.$store.dispatch(
        'notifications/success',
        (resp && resp.message) || 'Test notification sent to Slack.'
      )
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

.plugin-card {
  border-radius: 8px;
}

.plugin-card--light {
  background-color: #ffffff;
  border: 1px solid #e5e7eb;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04);
}
</style>
