<template>
  <v-container
    grid-list-sm
    fill-height
  >
    <v-layout
      align-center
      row
      wrap
    >
      <v-flex
        v-if="isBasicAuth"
        xs12
        sm8
        offset-xs0
        offset-sm2
      >
        <v-alert
          :value="showLoggedOutBanner"
          type="success"
          outline
          class="mb-3"
        >
          {{ $t('LoggedOut') }}
        </v-alert>
        <p class="text-xs-center headline font-weight-medium">
          {{ $t('LoginToContinue') }}
        </p>
        <v-alert
          v-if="error"
          :value="true"
          type="error"
          outline
          class="mb-3"
        >
          {{ error }}
        </v-alert>
        <v-form @submit.prevent="login()">
          <v-text-field
            v-model.trim="username"
            name="login"
            type="text"
            :label="$t('Username')"
            prepend-inner-icon="alternate_email"
            outline
          />
          <v-text-field
            v-model="password"
            name="password"
            :type="showPassword ? 'text' : 'password'"
            :label="$t('Password')"
            :append-icon="showPassword ? 'visibility_off' : 'visibility'"
            outline
            @click:append="showPassword = !showPassword"
          />
          <v-btn
            block
            color="primary"
            type="submit"
            :disabled="!canSubmit || isLoading"
            :loading="isLoading"
          >
            {{ $t('LogIn') }}
          </v-btn>
        </v-form>
      </v-flex>

      <v-flex
        v-else-if="$config.provider == 'saml2'"
        xs12
        sm8
        offset-xs0
        offset-sm2
      >
        <div>
          <p class="text-xs-center headline font-weight-medium">
            SAML2 Authentication uses pop-up windows.
          </p>
          <p class="text-xs-center subheading font-weight-medium">
            Please allow pop-ups from <kbd>{{ host }}</kbd>
          </p>
        </div>
        <div v-show="message && !error">
          <p class="text-xs-center headline font-weight-medium">
            {{ message }}
          </p>
        </div>
        <div v-show="error">
          <p class="text-xs-center headline font-weight-medium">
            {{ $t('UnspecifiedProblem') }}
            <a
              href="#"
              @click="authenticateUsingSAML"
            >
              {{ $t('TryAgain') }}
            </a>
          </p>
          <p class="text-xs-center subheading font-weight-medium">
            {{ $t('Error') }}: {{ error }}
          </p>
        </div>
      </v-flex>

      <v-flex
        v-else
        xs12
        sm8
        offset-xs0
        offset-sm2
      >
        <div v-show="message && !error">
          <p class="text-xs-center headline font-weight-medium">
            {{ message }}
          </p>
        </div>
        <div v-show="error">
          <p class="text-xs-center headline font-weight-medium">
            {{ $t('UnspecifiedProblem') }}
            <a
              href="#"
              @click="authenticate"
            >
              {{ $t('TryAgain') }}
            </a>
          </p>
          <p class="text-xs-center subheading font-weight-medium">
            {{ $t('Error') }}: {{ error }}
          </p>
        </div>
      </v-flex>

      <v-flex
        xs12
        sm8
        offset-xs0
        offset-sm2
      />
    </v-layout>
  </v-container>
</template>

<script>
import i18n from '@/plugins/i18n'

export default {
  props: [],
  data: () => ({
    host: window.location.origin,
    username: null,
    password: null,
    showPassword: false,
    message: null,
    error: null,
    isLoading: false,
    showLoggedOutBanner: false,
    loggedOutTimer: null
  }),
  computed: {
    isBasicAuth() {
      return this.$config.provider == 'basic' || this.$config.provider == 'ldap'
    },
    authProvider() {
      let providers = this.$store.getters['auth/getOptions']['providers']
      return providers[this.$config.provider] ? providers[this.$config.provider].name : null
    },
    canSubmit() {
      return (this.username || '').trim().length >= 5 && (this.password || '').length >= 5
    }
  },
  watch: {
    '$route.query.loggedOut'(val) {
      if (val === '1') {
        this.triggerLoggedOutBanner()
      }
    }
  },
  created() {
    if (this.$route.query.loggedOut === '1') {
      this.triggerLoggedOutBanner()
    }
    if (this.$config.provider == 'saml2') {
      this.authenticateUsingSAML()
    } else if (this.authProvider) {
      this.authenticate()
    }
  },
  beforeDestroy() {
    if (this.loggedOutTimer) {
      clearTimeout(this.loggedOutTimer)
      this.loggedOutTimer = null
    }
  },
  methods: {
    triggerLoggedOutBanner() {
      this.showLoggedOutBanner = true
      if (this.loggedOutTimer) {
        clearTimeout(this.loggedOutTimer)
      }
      this.loggedOutTimer = setTimeout(() => {
        this.showLoggedOutBanner = false
        this.loggedOutTimer = null
      }, 3000)
      this.$router.replace({ path: '/login', query: {} }).catch(() => {})
    },
    redirectAfterLogin() {
      const target = this.$route.query.redirect
      const isAdmin = this.$store.getters['auth/isAdmin']
      if (target && typeof target === 'string') {
        if (!isAdmin && (target === '/' || target.startsWith('/dashboard'))) {
          return '/alerts'
        }
        return target
      }
      return '/alerts'
    },
    login() {
      if (!this.canSubmit || this.isLoading) {
        return
      }
      this.error = null
      this.isLoading = true
      let credentials = {
        username: this.username,
        password: this.password
      }
      this.$store
        .dispatch('auth/login', credentials)
        .then(() => this.$router.push({ path: this.redirectAfterLogin() }))
        .catch(error => {
          this.error = (error.response && error.response.data && error.response.data.message)
            ? error.response.data.message
            : 'Authentication failed. Please check your credentials.'
        })
        .finally(() => {
          this.isLoading = false
        })
    },
    authenticate() {
      if (this.authProvider) {
        this.message = `Authenticating with ${this.authProvider} ...`
        this.$store
          .dispatch('auth/authenticate', this.$config.provider)
          .then(() => this.$router.push({ path: this.redirectAfterLogin() }))
          .catch(error => {
            this.error = (error.response && error.response.data && error.response.data.message)
              ? error.response.data.message
              : 'Authentication failed.'
          })
      } else {
        this.message = i18n.t('AuthNotPossible')
        this.error = `Unknown authentication provider (${this.$config.provider})`
      }
    },
    authenticateUsingSAML() {
      let auth_win
      window.addEventListener('message', event => {
        if (event.source === auth_win) {
          if (event.data && event.data.status && event.data.status === 'ok' && event.data.token) {
            this.$store
              .dispatch('auth/setToken', event.data)
              .then(() => this.$router.push({ path: this.redirectAfterLogin() }))
              .catch(error => {
                this.error = (error.response && error.response.data && error.response.data.message)
                  ? error.response.data.message
                  : 'Authentication failed.'
              })
          } else {
            this.message = i18n.t('AuthNotPossible')
            this.error = event.data.message ? event.data.message : JSON.stringify(event)
          }
        }
        return
      })
      auth_win = window.open(this.$config.endpoint + '/auth/saml', i18n.t('AuthInProgress'))
    }
  }
}
</script>

<style></style>
