<template>
  <v-app
    id="alerta"
    :dark="isDark"
  >
    <div v-if="!isKiosk">
      <v-navigation-drawer
        v-if="isLoggedIn || !isAuthRequired || isAllowReadonly"
        v-model="drawer"
        :clipped="$vuetify.breakpoint.lgAndUp"
        disable-resize-watcher
        fixed
        app
      >
        <v-toolbar
          color="white"
          flat
          class="alerta-toolbar"
        >
          <v-toolbar-side-icon
            class="alerta-toolbar-icon"
            @click.stop="drawer = !drawer"
          />

          <router-link
            to="/alerts"
            class="toolbar-title alerta-brand-link"
          >
            <v-toolbar-title class="alerta-wordmark">
              Alerta
            </v-toolbar-title>
          </router-link>
        </v-toolbar>

        <v-divider />
        <v-list dense>
          <template v-for="(item, index) in items">
            <v-list-tile
              v-if="item.icon && item.show"
              :key="item.text"
              v-has-perms="item.perms"
              :to="item.path"
            >
              <v-list-tile-action>
                <v-icon>{{ item.icon }}</v-icon>
              </v-list-tile-action>
              <v-list-tile-content>
                <v-list-tile-title>
                  {{ item.text }}
                  <v-icon
                    v-if="item.appendIcon"
                    small
                  >
                    {{ item.appendIcon }}
                  </v-icon>
                </v-list-tile-title>
              </v-list-tile-content>
            </v-list-tile>

            <v-list-group
              v-else-if="item.queries && item.queries.length > 0"
              :key="item.text"
              :prepend-icon="item.model ? item.icon : item['icon-alt']"
              sub-group
              no-action
            >
              <template #activator>
                <v-list-tile>
                  <v-list-tile-title>
                    {{ item.text }}
                  </v-list-tile-title>
                </v-list-tile>
              </template>
              <v-list-tile
                v-for="(q, i) in item.queries"
                :key="i"
                @click="submitSearch(q.query)"
              >
                <v-list-tile-title v-text="q.text" />
                <v-list-tile-action>
                  <v-icon
                    small
                    @click.stop="deleteSearch(q)"
                    v-text="q.icon"
                  />
                </v-list-tile-action>
              </v-list-tile>
            </v-list-group>

            <v-divider
              v-else-if="item.divider"
              :key="index"
            />
          </template>
        </v-list>
      </v-navigation-drawer>

      <v-toolbar
        v-if="$route.name !== 'alerts' || selected.length == 0"
        color="white"
        flat
        class="alerta-toolbar mb-1"
      >
        <v-toolbar-side-icon
          class="alerta-toolbar-icon"
          @click.stop="drawer = !drawer"
        />

        <router-link
          to="/alerts"
          class="toolbar-title alerta-brand-link"
        >
          <v-toolbar-title class="alerta-wordmark">
            Alerta
          </v-toolbar-title>
        </router-link>

        <v-spacer />

        <v-text-field
          v-if="$route.name === 'alerts'"
          v-model="query"
          flat
          :label="$t('Search')"
          prepend-inner-icon="search"
          solo
          light
          clearable
          height="40"
          background-color="#F3F4F6"
          class="pt-2 mr-3 hidden-sm-and-down alerta-search"
          @focus="hasFocus = true"
          @blur="hasFocus = false"
          @change="submitSearch"
          @click:clear="clearSearch"
        >
          <template #append-outer>
            <v-tooltip
              bottom
              :open-delay="0"
              :close-delay="0"
            >
              <template #activator="{ on, attrs }">
                <v-icon
                  color="#374151"
                  v-bind="attrs"
                  v-on="on"
                  @click="saveSearch"
                >
                  push_pin
                </v-icon>
              </template>
              <span>{{ $t('Save') }}</span>
            </v-tooltip>
          </template>
        </v-text-field>

        <div
          v-if="$route.name === 'alerts'"
          v-show="isLoggedIn"
        >
          <v-tooltip
            bottom
            :open-delay="0"
            :close-delay="0"
          >
            <template #activator="{ on, attrs }">
              <div
                v-bind="attrs"
                v-on="on"
              >
                <v-switch
                  :input-value="isWatch"
                  hide-details
                  @change="toggle('isWatch', $event)"
                />
              </div>
            </template>
            <span>{{ $t('Watch') }}</span>
          </v-tooltip>
        </div>

        <v-spacer class="hidden-sm-and-down" />

        <v-tooltip
          bottom
          :open-delay="0"
          :close-delay="0"
        >
          <template #activator="{ on, attrs }">
            <v-btn
              v-show="isLoggedIn || !isAuthRequired || isAllowReadonly"
              icon
              v-bind="attrs"
              v-on="on"
              @click="toggleFullScreen"
            >
              <v-icon>{{ isFullscreen() ? 'fullscreen_exit' : 'fullscreen' }}</v-icon>
            </v-btn>
          </template>
          <span>{{ $t('FullScreen') }}</span>
        </v-tooltip>

        <v-tooltip
          bottom
          :open-delay="0"
          :close-delay="0"
        >
          <template #activator="{ on, attrs }">
            <v-btn
              v-show="isLoggedIn || !isAuthRequired || isAllowReadonly"
              icon
              v-bind="attrs"
              v-on="on"
              @click="refresh"
            >
              <v-icon>
                refresh
              </v-icon>
            </v-btn>
          </template>
          <span>{{ $t('Refresh') }}</span>
        </v-tooltip>

        <v-menu
          v-show="isLoggedIn"
          v-model="menu"
          :close-on-content-click="false"
          :nudge-width="200"
          offset-x
        >
          <v-btn
            slot="activator"
            icon
          >
            <v-avatar
              size="32px"
            >
              <img
                v-if="avatar && !error"
                :src="avatar"
                @error="error = true"
              >
              <v-icon
                v-else
                v-text="navbar.signin.icon"
              />
            </v-avatar>
          </v-btn>

          <profile-me
            v-if="profile"
            :profile="profile"
            @close="menu = false"
          />
        </v-menu>

        <span class="hidden-xs-only">
          <v-btn
            v-show="!isLoggedIn && isSignupEnabled"
            round
            outline
            color="#1E3A8A"
            to="/signup"
          >
            {{ $t('SignUp') }}
          </v-btn>
          <v-btn
            v-show="!isLoggedIn"
            round
            color="#0284C7"
            dark
            to="/login"
          >
            {{ $t('LogIn') }}
          </v-btn>
        </span>
      </v-toolbar>

      <v-toolbar
        v-if="$route.name === 'alerts' && selected.length > 0"
        color="white"
        flat
        class="alerta-toolbar mb-1"
      >
        <v-btn
          icon
          class="alerta-toolbar-icon"
          @click="clearSelected"
        >
          <v-icon>arrow_back</v-icon>
        </v-btn>
        <span class="hidden-sm-and-down">
          <v-toolbar-title class="alerta-selection-title">
            Back
          </v-toolbar-title>
        </span>
        <v-spacer />

        <span class="subheading alerta-selection-count">
          {{ selected.length }}<span class="hidden-sm-and-down"> {{ $t('selected') }}</span>
        </span>

        <v-spacer />

        <v-tooltip
          bottom
          :open-delay="0"
          :close-delay="0"
        >
          <template #activator="{ on, attrs }">
            <v-btn
              icon
              class="btn--plain"
              v-bind="attrs"
              v-on="on"
              @click="toggleWatch()"
            >
              <v-icon>
                visibility
              </v-icon>
            </v-btn>
          </template>
          <span>{{ $t('Watch') }}</span>
        </v-tooltip>

        <v-tooltip
          bottom
          :open-delay="0"
          :close-delay="0"
        >
          <template #activator="{ on, attrs }">
            <v-btn
              icon
              class="btn--plain"
              v-bind="attrs"
              v-on="on"
              @click="bulkAckAlert()"
            >
              <v-icon>
                check
              </v-icon>
            </v-btn>
          </template>
          <span>{{ $t('Ack') }}</span>
        </v-tooltip>

        <v-tooltip
          bottom
          :open-delay="0"
          :close-delay="0"
        >
          <template #activator="{ on, attrs }">
            <v-btn
              icon
              class="btn--plain"
              v-bind="attrs"
              v-on="on"
              @click="bulkShelveAlert()"
            >
              <v-icon>
                schedule
              </v-icon>
            </v-btn>
          </template>
          <span>{{ $t('Shelve') }}</span>
        </v-tooltip>

        <v-tooltip
          bottom
          :open-delay="0"
          :close-delay="0"
        >
          <template #activator="{ on, attrs }">
            <v-btn
              icon
              class="btn--plain"
              v-bind="attrs"
              v-on="on"
              @click="takeBulkAction('close')"
            >
              <v-icon>
                highlight_off
              </v-icon>
            </v-btn>
          </template>
          <span>{{ $t('Close') }}</span>
        </v-tooltip>

        <v-tooltip
          bottom
          :open-delay="0"
          :close-delay="0"
        >
          <template #activator="{ on, attrs }">
            <v-btn
              icon
              class="btn--plain"
              v-bind="attrs"
              v-on="on"
              @click="incidentDialog = true"
            >
              <v-icon>
                mdi-group
              </v-icon>
            </v-btn>
          </template>
          <span>{{ $t('AddToIncident') }}</span>
        </v-tooltip>

        <v-menu
          bottom
          left
        >
          <v-btn
            slot="activator"
            flat
            icon
            small
            class="btn--plain px-1 mx-0"
          >
            <v-icon small>
              more_vert
            </v-icon>
          </v-btn>

          <v-list
            subheader
          >
            <v-subheader>Actions</v-subheader>
            <v-divider />
            <v-list-tile
              v-for="(action, i) in actions"
              :key="i"
              @click="takeBulkAction(action)"
            >
              <v-list-tile-title>{{ action | splitCaps }}</v-list-tile-title>
            </v-list-tile>
          </v-list>
        </v-menu>

        <v-spacer />

        <v-tooltip
          bottom
          :open-delay="0"
          :close-delay="0"
        >
          <template #activator="{ on, attrs }">
            <v-btn
              v-show="isLoggedIn || !isAuthRequired || isAllowReadonly"
              icon
              v-bind="attrs"
              v-on="on"
              @click="toggleFullScreen"
            >
              <v-icon>{{ isFullscreen() ? 'fullscreen_exit' : 'fullscreen' }}</v-icon>
            </v-btn>
          </template>
          <span>{{ $t('FullScreen') }}</span>
        </v-tooltip>

        <v-tooltip
          bottom
          :open-delay="0"
          :close-delay="0"
        >
          <template #activator="{ on, attrs }">
            <v-btn
              v-show="isLoggedIn || !isAuthRequired || isAllowReadonly"
              icon
              v-bind="attrs"
              v-on="on"
              @click="refresh"
            >
              <v-icon>
                refresh
              </v-icon>
            </v-btn>
          </template>
          <span>{{ $t('Refresh') }}</span>
        </v-tooltip>

        <v-menu
          v-show="isLoggedIn"
          v-model="menu"
          :close-on-content-click="false"
          :nudge-width="200"
          offset-x
        >
          <v-btn
            slot="activator"
            icon
          >
            <v-avatar
              size="32px"
            >
              <img
                v-if="avatar && !error"
                :src="avatar"
                @error="error = true"
              >
              <v-icon
                v-else
                v-text="navbar.signin.icon"
              />
            </v-avatar>
          </v-btn>

          <profile-me
            v-if="profile"
            :profile="profile"
            @close="menu = false"
          />
        </v-menu>

        <span class="hidden-xs-only">
          <v-btn
            v-show="!isLoggedIn && isSignupEnabled"
            round
            outline
            color="#1E3A8A"
            disabled
          >
            {{ $t('SignUp') }}
          </v-btn>
          <v-btn
            v-show="!isLoggedIn"
            round
            color="#0284C7"
            dark
            disabled
          >
            {{ $t('LogIn') }}
          </v-btn>
        </span>
      </v-toolbar>
    </div>

    <v-content>
      <banner />
      <router-view />
      <incident-assign-dialog
        v-model="incidentDialog"
        :alerts="selected"
        @assigned="onIncidentAssigned"
      />
      <snackbar />
    </v-content>

    <div v-if="!isKiosk">
      <span class="hidden-sm-and-up">
        <v-btn
          v-show="!isLoggedIn && isSignupEnabled"
          block
          round
          outline
          color="primary"
          to="/signup"
          :disabled="selected.length > 0"
        >
          {{ $t('SignUp') }}
        </v-btn>
        <v-btn
          v-show="!isLoggedIn"
          block
          round
          color="primary"
          to="/login"
          :disabled="selected.length > 0"
        >
          {{ $t('LogIn') }}
        </v-btn>
      </span>
    </div>
  </v-app>
</template>

<script>
import Banner from '@/components/lib/Banner.vue'
import IncidentAssignDialog from '@/components/IncidentAssignDialog.vue'
import ProfileMe from '@/components/auth/ProfileMe.vue'
import Snackbar from '@/components/lib/Snackbar.vue'

import i18n from '@/plugins/i18n'

export default {
  name: 'App',
  components: {
    Banner,
    IncidentAssignDialog,
    ProfileMe,
    Snackbar
  },
  props: [],
  data: () => ({
    hasFocus: false,
    menu: false,
    message: false,
    hints: true,
    dialog: false,
    incidentDialog: false,
    drawer: false,
    navbar: {
      signin: { icon: 'account_circle', text: i18n.t('SignIn'), path: '/login' }
    },
    error: false
  }),
  computed: {
    items() {
      const adminOnly = this.isAdmin
      return [
        {
          icon: 'mdi-view-dashboard-outline',
          text: i18n.t('Dashboard'),
          path: '/dashboard',
          perms: 'read:alerts',
          show: true
        },
        {
          icon: 'list',
          text: i18n.t('Alerts'),
          path: '/alerts',
          perms: 'read:alerts',
          show: true
        },
        {
          icon: 'mdi-group',
          text: i18n.t('Incidents'),
          path: '/incidents',
          perms: 'read:incidents',
          show: true
        },
        {
          icon: 'expand_less',
          'icon-alt': 'expand_more',
          text: i18n.t('Searches'),
          model: false,
          queries: this.queries
        },
        {
          icon: 'timer',
          text: i18n.t('Heartbeats'),
          path: '/heartbeats',
          perms: 'admin',
          show: adminOnly
        },
        {
          icon: 'person',
          text: i18n.t('Users'),
          path: '/users',
          perms: 'admin:users',
          show: adminOnly
        },
        {
          icon: 'people',
          text: i18n.t('Groups'),
          path: '/groups',
          perms: 'admin',
          show: adminOnly && this.$config.provider == 'basic'
        },
        {
          icon: 'mdi-tag-multiple',
          text: i18n.t('Tags'),
          path: '/tags',
          perms: 'admin',
          show: adminOnly
        },
        {
          icon: 'domain',
          text: i18n.t('Customers'),
          path: '/customers',
          perms: 'admin',
          show: adminOnly && this.$config.customer_views
        },
        {
          icon: 'notifications_off',
          text: i18n.t('Blackouts'),
          path: '/blackouts',
          perms: 'admin',
          show: adminOnly
        },
        {
          icon: 'security',
          text: i18n.t('Permissions'),
          path: '/perms',
          perms: 'admin',
          show: adminOnly
        },
        {
          icon: 'vpn_key',
          text: i18n.t('APIKeys'),
          path: '/keys',
          perms: 'admin',
          show: adminOnly
        },
        {
          icon: 'assessment',
          text: i18n.t('Reports'),
          path: '/reports',
          perms: 'admin',
          show: adminOnly
        },
        {
          icon: 'mdi-puzzle',
          text: i18n.t('Plugins'),
          path: '/plugins',
          perms: 'admin',
          show: adminOnly
        },
        { divider: true},
        {
          icon: 'account_circle',
          text: i18n.t('Profile'),
          path: '/profile',
          perms: null,
          show: this.isLoggedIn
        },
        {
          icon: 'settings',
          text: i18n.t('Settings'),
          path: '/settings',
          perms: null,
          show: this.isLoggedIn
        },
        // { icon: 'chat_bubble', text: 'Send feedback' },
        {
          icon: 'help',
          text: i18n.t('Help'),
          path: '/help',
          appendIcon: 'open_in_new',
          perms: null,
          show: true
        },
        {
          icon: 'info',
          text: i18n.t('About'),
          path: '/about',
          perms: 'read:management',
          show: true
        }
      ]
    },
    isDark() {
      return this.$store.getters.getPreference('isDark')
    },
    isWatch() {
      return this.$store.state.alerts.isWatch
    },
    languagePref() {
      return this.$store.getters.getPreference('languagePref')
    },
    isKiosk() {
      return this.$store.state.alerts.isKiosk
    },
    isLoggedIn() {
      return this.$store.getters['auth/isLoggedIn']
    },
    isAdmin() {
      return this.$store.getters['auth/isAdmin']
    },
    isAuthRequired() {
      return this.$config.auth_required
    },
    isAllowReadonly() {
      return this.$config.allow_readonly
    },
    isSignupEnabled() {
      return this.$config.signup_enabled
    },
    profile() {
      return this.$store.state.auth.payload || {}
    },
    query: {
      get() {
        return this.$store.state.alerts.query
          ? this.$store.state.alerts.query.q
          : null
      },
      set(value) {
        // FIXME: offer query suggestions to user here, in future
      }
    },
    queries() {
      return this.$store.getters.getUserQueries.map(query => (
        {
          icon: 'remove_circle_outline',
          text: query.text,
          path: '/alerts',
          query: query.q,
          perms: 'read:alerts',
          show: true
        }))
    },
    actions() {
      return this.$config.actions
    },
    selected() {
      return this.$store.state.alerts.selected
    },
    ackTimeout() {
      return this.$store.getters.getPreference('ackTimeout')
    },
    shelveTimeout() {
      return this.$store.getters.getPreference('shelveTimeout')
    },
    username() {
      return this.$store.getters['auth/getUsername']
    },
    avatar() {
      return this.$store.getters['auth/getAvatar']
    }
  },
  watch: {
    isKiosk(val) {
      if (val) {
        this.toggleFullScreen()
      }
    },
    languagePref(val) {
      i18n.locale = val
    }
  },
  mounted() {
    if (this.isLoggedIn) {
      this.$store.dispatch('getUserPrefs')
      this.$store.dispatch('getUserQueries')
    }
    window.addEventListener('keydown', this.handleGlobalEscape)
  },
  beforeDestroy() {
    window.removeEventListener('keydown', this.handleGlobalEscape)
  },
  methods: {
    handleGlobalEscape(e) {
      if (e.key === 'Escape' && this.incidentDialog) {
        this.incidentDialog = false
      }
    },
    submitSearch(query) {
      this.$store.dispatch('alerts/updateQuery', { q: query })
      this.$router.push({
        query: { ...this.$router.query, q: query },
        hash: this.$store.getters['alerts/getHash']
      })
      this.refresh()
    },
    clearSearch() {
      this.query = null
      this.$store.dispatch('alerts/updateQuery', {})
      this.$router.push({
        query: { ...this.$router.query, q: undefined },
        hash: this.$store.getters['alerts/getHash']
      })
      this.refresh()
    },
    clearSelected() {
      this.$store.dispatch('alerts/updateSelected', [])
    },
    saveSearch() {
      if (this.query) {
        this.$store.dispatch('addUserQuery', {
          text: this.query,
          q: this.query
        })
      }
    },
    deleteSearch(query) {
      this.$store.dispatch('removeUserQuery', query)
    },
    takeBulkAction(action) {
      Promise.all(this.selected.map(a => this.$store.dispatch('alerts/takeAction', [a.id, action, '']))).then(() => {
        this.clearSelected()
        this.$store.dispatch('alerts/getAlerts')
      })
    },
    bulkAckAlert() {
      this.selected.map(a => {
        this.$store
          .dispatch('alerts/takeAction', [
            a.id,
            'ack',
            '',
            this.ackTimeout
          ])
      })
        .reduce(() => this.clearSelected())
    },
    bulkShelveAlert() {
      Promise.all(this.selected.map(a => {
        this.$store
          .dispatch('alerts/takeAction', [
            a.id,
            'shelve',
            '',
            this.shelveTimeout
          ])
      })).then(() => {
        this.clearSelected()
        this.$store.dispatch('alerts/getAlerts')
      })
    },
    isWatched(tags) {
      const tag = `watch:${this.username}`
      return tags ? tags.indexOf(tag) > -1 : false
    },
    toggleWatch() {
      var map
      if (this.selected.some(x => !this.isWatched(x.tags))) {
        map = this.selected.map(a => this.watchAlert(a.id))
      } else {
        map = this.selected.map(a => this.unwatchAlert(a.id))
      }
    
      Promise.all(map).then(() => {
        this.clearSelected()
        this.$store.dispatch('alerts/getAlerts')
      })
    },
    watchAlert(id) {
      this.$store.dispatch('alerts/watchAlert', id)
    },
    unwatchAlert(id) {
      this.$store.dispatch('alerts/unwatchAlert', id)
    },
    toggle(sw, value) {
      this.$store.dispatch('alerts/toggle', [sw, value])
    },
    toggleFullScreen() {
      let elem = document.getElementById('alerta')
      if (!this.isFullscreen()) {
        elem.requestFullscreen()
      } else {
        document.exitFullscreen()
      }
    },
    isFullscreen() {
      return document.fullscreenElement
    },
    refresh() {
      this.$store.dispatch('set', ['refresh', true])
      setTimeout(() => {
        this.$store.dispatch('set', ['refresh', false])
      }, 300)
    },
    onIncidentAssigned() {
      this.clearSelected()
      this.$store.dispatch('alerts/getAlerts')
      this.$store.dispatch('incidents/getIncidents').catch(() => {})
    }
  }
}
</script>

<style>

@import "./assets/css/fonts.css";

body,
.v-application,
.application,
table,
th,
td,
.v-data-table,
.v-chip,
.v-btn,
.v-tabs {
  font-family: 'Roboto', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

body,
.v-application,
.application {
  color: #212121;
}

table.v-table thead th,
.v-data-table table thead th,
.v-data-table-header th {
  color: #111827 !important;
  font-size: 13.5px !important;
  font-weight: 700 !important;
  letter-spacing: 0.01em !important;
  text-transform: none !important;
}

table.v-table thead th.column.sortable:hover .v-icon,
table.v-table thead th.column.sortable.active .v-icon,
table.v-table thead th.column.sortable.asc .v-icon,
table.v-table thead th.column.sortable.desc .v-icon,
.v-data-table table thead th.sortable:hover .v-icon,
.v-data-table table thead th.sortable.active .v-icon,
.v-data-table-header th.sortable:hover .v-icon,
.v-data-table-header th.sortable.active .v-icon {
  color: #111827 !important;
  opacity: 1 !important;
}

table.v-table tbody td,
.v-data-table table tbody td {
  color: #212121;
  font-size: 13px;
  font-weight: 400;
}

.toolbar-title {
  color: inherit;
  text-decoration: inherit;
}

.alerta-toolbar {
  background-color: #FFFFFF !important;
  border-bottom: 1px solid #E5E7EB;
  color: #1F2937 !important;
}

.alerta-toolbar .v-icon,
.alerta-toolbar-icon .v-icon {
  color: #374151 !important;
}

.alerta-selection-title,
.alerta-selection-count {
  color: #1F2937 !important;
  font-weight: 500;
}

.alerta-brand-link {
  display: flex;
  align-items: center;
  min-width: 0;
}

.alerta-wordmark {
  font-family: Georgia, 'Times New Roman', serif !important;
  font-weight: 700 !important;
  font-style: italic !important;
  font-size: 22px !important;
  letter-spacing: 0.5px;
  color: #1F2937;
  line-height: 1;
}

.alerta-search .v-input__slot {
  background-color: #F3F4F6 !important;
  border-radius: 6px;
}

.alerta-search input,
.alerta-search .v-label {
  color: #1F2937 !important;
}

.btn--plain {
  padding: 0;
  opacity: 0.6;
}
.btn--plain:before {
  background-color: transparent !important;
  transition: none !important;
}
.btn--plain:hover {
  opacity: 1;
}

/* Single-source-of-truth global badge stylesheet (immune to lazy-chunk CSS load order) */
#alerta .label,
.application .label,
.v-application .label,
#alerta .alerta-severity-badge,
.application .alerta-severity-badge,
.v-application .alerta-severity-badge,
#alerta .alerta-status-badge,
.application .alerta-status-badge,
.v-application .alerta-status-badge {
  font-family: 'Roboto', sans-serif !important;
  font-size: 11.5px !important;
  font-weight: 700 !important;
  letter-spacing: 0.02em !important;
  border-radius: 3px !important;
  height: 20px !important;
  line-height: 20px !important;
  padding: 0 8px !important;
  opacity: 1 !important;
  color: #FFFFFF !important;
  background-color: #9E9E9E !important;
  text-shadow: none !important;
  white-space: nowrap !important;
  vertical-align: middle !important;
  display: inline-block !important;
  text-transform: capitalize;
}

/* Severity Colors */
#alerta .label-critical,
.application .label-critical,
.v-application .label-critical,
#alerta .alerta-severity-critical,
.application .alerta-severity-critical,
.v-application .alerta-severity-critical {
  background-color: #D32F2F !important;
  color: #FFFFFF !important;
}

#alerta .label-major,
.application .label-major,
.v-application .label-major,
#alerta .alerta-severity-major,
.application .alerta-severity-major,
.v-application .alerta-severity-major {
  background-color: #F59E0B !important;
  color: #FFFFFF !important;
}

#alerta .label-warning,
.application .label-warning,
.v-application .label-warning,
#alerta .alerta-severity-warning,
.application .alerta-severity-warning,
.v-application .alerta-severity-warning {
  background-color: #3B82F6 !important;
  color: #FFFFFF !important;
}

#alerta .label-minor,
.application .label-minor,
.v-application .label-minor,
#alerta .alerta-severity-minor,
.application .alerta-severity-minor,
.v-application .alerta-severity-minor {
  background-color: #EAB308 !important;
  color: #111827 !important;
}

#alerta .label-normal,
#alerta .label-cleared,
#alerta .label-ok,
#alerta .label-informational,
.application .label-normal,
.application .label-cleared,
.application .label-ok,
.application .label-informational,
.v-application .label-normal,
.v-application .label-cleared,
.v-application .label-ok,
.v-application .label-informational,
#alerta .alerta-severity-normal,
#alerta .alerta-severity-cleared,
#alerta .alerta-severity-ok,
#alerta .alerta-severity-informational,
.application .alerta-severity-normal,
.application .alerta-severity-cleared,
.application .alerta-severity-ok,
.application .alerta-severity-informational,
.v-application .alerta-severity-normal,
.v-application .alerta-severity-cleared,
.v-application .alerta-severity-ok,
.v-application .alerta-severity-informational {
  background-color: #16A34A !important;
  color: #FFFFFF !important;
}

#alerta .label-indeterminate,
#alerta .label-unknown,
.application .label-indeterminate,
.application .label-unknown,
.v-application .label-indeterminate,
.v-application .label-unknown,
#alerta .alerta-severity-indeterminate,
#alerta .alerta-severity-unknown,
.application .alerta-severity-indeterminate,
.application .alerta-severity-unknown,
.v-application .alerta-severity-indeterminate,
.v-application .alerta-severity-unknown {
  background-color: #6B7280 !important;
  color: #FFFFFF !important;
}

#alerta .label-security,
.application .label-security,
.v-application .label-security,
#alerta .alerta-severity-security,
.application .alerta-severity-security,
.v-application .alerta-severity-security {
  background-color: #1976D2 !important;
  color: #FFFFFF !important;
}

#alerta .label-debug,
.application .label-debug,
.v-application .label-debug,
#alerta .alerta-severity-debug,
.application .alerta-severity-debug,
.v-application .alerta-severity-debug {
  background-color: #9D006D !important;
  color: #FFFFFF !important;
}

#alerta .label-trace,
.application .label-trace,
.v-application .label-trace,
#alerta .alerta-severity-trace,
.application .alerta-severity-trace,
.v-application .alerta-severity-trace {
  background-color: #7554BF !important;
  color: #FFFFFF !important;
}

#alerta .label-inverse,
.application .label-inverse,
.v-application .label-inverse {
  background-color: #333333 !important;
  color: #FFFFFF !important;
}

/* Heartbeat statuses */
#alerta .label-expired,
.application .label-expired,
.v-application .label-expired {
  background-color: #D32F2F !important;
  color: #FFFFFF !important;
}

#alerta .label-slow,
.application .label-slow,
.v-application .label-slow {
  background-color: #3B82F6 !important;
  color: #FFFFFF !important;
}

/* Alert & Incident Status Colors */
#alerta .label-status,
.application .label-status,
.v-application .label-status,
#alerta .alerta-status-badge,
.application .alerta-status-badge,
.v-application .alerta-status-badge {
  background-color: #8D8D8D !important;
  color: #FFFFFF !important;
}

#alerta .alerta-status-open,
.application .alerta-status-open,
.v-application .alerta-status-open {
  background-color: #8D8D8D !important;
  color: #FFFFFF !important;
}

#alerta .alerta-status-ack,
#alerta .alerta-status-assign,
.application .alerta-status-ack,
.application .alerta-status-assign,
.v-application .alerta-status-ack,
.v-application .alerta-status-assign {
  background-color: #757575 !important;
  color: #FFFFFF !important;
}

#alerta .alerta-status-shelved,
.application .alerta-status-shelved,
.v-application .alerta-status-shelved {
  background-color: #64748B !important;
  color: #FFFFFF !important;
}

#alerta .alerta-status-closed,
#alerta .alerta-status-expired,
.application .alerta-status-closed,
.application .alerta-status-expired,
.v-application .alerta-status-closed,
.v-application .alerta-status-expired {
  background-color: #9E9E9E !important;
  color: #FFFFFF !important;
}
</style>
