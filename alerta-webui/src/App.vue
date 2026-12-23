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
          dark
          flat
          class="candor-toolbar"
        >
          <v-toolbar-side-icon @click.stop="drawer = !drawer" />

          <router-link
            to="/"
            class="toolbar-title candor-brand-link"
          >
            <span class="candor-logo-badge mr-2">
              <img
                src="/Logo.png"
                alt="Candor Solution Logo"
                class="candor-drawer-logo"
              >
            </span>
            <span class="candor-brand-title">Candor Alerta</span>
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
        dark
        flat
        :class="['candor-toolbar', { 'mb-1': $route.name !== 'login' }]"
      >
        <v-toolbar-side-icon
          @click.stop="drawer = !drawer"
        />

        <router-link
          to="/"
          class="toolbar-title candor-brand-link"
        >
          <span class="candor-logo-badge mr-3">
            <img
              src="/Logo.png"
              alt="Candor Solution Logo"
              class="candor-toolbar-logo"
            >
          </span>
          <span class="candor-brand-title font-weight-bold white--text">Candor Alerta</span>
          <span class="caption ml-2 hidden-xs-only candor-brand-subtext">NOC Monitoring</span>
        </router-link>

        <v-spacer />

        <v-text-field
          v-if="$route.name === 'alerts'"
          v-model="query"
          :flat="!hasFocus"
          :label="$t('Search')"
          prepend-inner-icon="search"
          solo
          light
          clearable
          height="40"
          class="pt-2 mr-3 hidden-sm-and-down candor-search"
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
                  color="white"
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
            color="white"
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
        color="#1E3A8A"
        dark
        class="mb-1"
      >
        <v-btn
          icon
          @click="clearSelected"
        >
          <v-icon>arrow_back</v-icon>
        </v-btn>
        <span class="hidden-sm-and-down">
          <v-toolbar-title>
            Back
          </v-toolbar-title>
        </span>
        <v-spacer />

        <span class="subheading">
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
            color="white"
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
      <v-footer
        v-if="$route.name !== 'login'"
        height="auto"
        dark
        class="candor-footer"
      >
        <v-layout
          justify-center
          row
          wrap
          class="py-2 px-3"
        >
          <span class="caption candor-footer-text">
            © 2026 Candor Solution. All rights reserved. | NOC Support:
            <a
              href="mailto:noc@candorsolution.com"
              class="candor-footer-link"
            >noc@candorsolution.com</a>
          </span>
        </v-layout>
      </v-footer>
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
      return [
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
          perms: 'read:heartbeats',
          show: true
        },
        {
          icon: 'person',
          text: i18n.t('Users'),
          path: '/users',
          perms: 'admin:users',
          show: true
        },
        {
          icon: 'people',
          text: i18n.t('Groups'),
          path: '/groups',
          perms: 'read:groups',
          show: this.$config.provider == 'basic'
        },
        {
          icon: 'mdi-tag-multiple',
          text: i18n.t('Tags'),
          path: '/tags',
          perms: 'read:alerts',
          show: true
        },
        {
          icon: 'domain',
          text: i18n.t('Customers'),
          path: '/customers',
          perms: 'read:customers',
          show: this.$config.customer_views
        },
        {
          icon: 'notifications_off',
          text: i18n.t('Blackouts'),
          path: '/blackouts',
          perms: 'read:blackouts',
          show: true
        },
        {
          icon: 'security',
          text: i18n.t('Permissions'),
          path: '/perms',
          perms: 'read:perms',
          show: true
        },
        {
          icon: 'vpn_key',
          text: i18n.t('APIKeys'),
          path: '/keys',
          perms: 'read:keys',
          show: this.isLoggedIn || !this.isAuthRequired
        },
        {
          icon: 'assessment',
          text: i18n.t('Reports'),
          path: '/reports',
          perms: 'read:alerts',
          show: true
        },
        {
          icon: 'mdi-puzzle',
          text: i18n.t('Plugins'),
          path: '/plugins',
          perms: 'admin',
          show: true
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
  },
  methods: {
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
    }
  }
}
</script>

<style>

@import "./assets/css/fonts.css";

.toolbar-title {
  color: inherit;
  text-decoration: inherit;
}

.candor-toolbar {
  background: linear-gradient(90deg, #0F1E36 0%, #1E3A8A 100%) !important;
  border-bottom: 1px solid rgba(14, 165, 233, 0.3);
}

.candor-brand-link {
  display: flex;
  align-items: center;
  min-width: 0;
}

.candor-logo-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background-color: #FFFFFF;
  border-radius: 6px;
  padding: 2px 6px;
  line-height: 1;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.2);
}

.candor-toolbar-logo {
  max-height: 34px;
  max-width: 160px;
  width: auto;
  display: block;
  object-fit: contain;
}

.candor-drawer-logo {
  max-height: 30px;
  max-width: 110px;
  width: auto;
  display: block;
  object-fit: contain;
}

.candor-brand-title {
  color: #FFFFFF;
  font-family: 'Segoe UI', Roboto, sans-serif;
  font-size: 19px;
  font-weight: 700;
  letter-spacing: 0.5px;
  white-space: nowrap;
}

.candor-brand-subtext {
  color: #93C5FD;
  font-weight: 500;
  white-space: nowrap;
}

.candor-footer {
  background-color: #0F1E36 !important;
  border-top: 1px solid rgba(14, 165, 233, 0.25);
}

.candor-footer-text {
  color: #CBD5E1;
  text-align: center;
}

.candor-footer-link {
  color: #38BDF8;
  text-decoration: none;
  font-weight: 500;
}

.candor-footer-link:hover {
  text-decoration: underline;
  color: #7DD3FC;
}

.candor-search .v-input__slot {
  border-radius: 6px;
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

.label {
  font-weight: bold;
  line-height: 14px;
  color: #ffffff;
  text-shadow: none;
  white-space: nowrap;
  vertical-align: baseline;
  background-color: #6B7280;
  padding: 2px 6px 2px;
  border-radius: 3px;
  display: inline-block;
}
.label-critical {
  background-color: #D32F2F;
  color: #FFFFFF;
}
.label-major {
  background-color: #F59E0B;
  color: #FFFFFF;
}
.label-minor {
  background-color: #EAB308;
  color: #1A1A1A;
}
.label-warning {
  background-color: #3B82F6;
  color: #FFFFFF;
}
.label-normal,
.label-cleared,
.label-ok,
.label-informational {
  background-color: #16A34A;
  color: #FFFFFF;
}
.label-indeterminate,
.label-unknown {
  background-color: #6B7280;
  color: #FFFFFF;
}
.label-security {
  background-color: #1976D2;
  color: #FFFFFF;
}
.label-debug {
  background-color: #9D006D;
  color: #FFFFFF;
}
.label-trace {
  background-color: #7554BF;
  color: #FFFFFF;
}
</style>
