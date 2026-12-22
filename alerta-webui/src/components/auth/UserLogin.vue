<template>
  <div class="candor-login-bg">
    <v-container
      fill-height
      class="candor-login-container"
    >
      <v-layout
        align-center
        justify-center
      >
        <v-card class="candor-login-card elevation-12">
          <div class="text-xs-center candor-login-header">
            <img
              src="/Logo.png"
              alt="Candor Solution"
              class="candor-login-logo"
            >
            <h2 class="candor-login-title">
              Alerta Monitoring Portal
            </h2>
            <p class="caption candor-login-tagline">
              Network Operations Center • Candor Solution
            </p>
            <div class="candor-accent-bar" />
          </div>

          <div v-if="isBasicAuth">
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
                color="#0284C7"
                :label="$t('Username')"
                prepend-inner-icon="alternate_email"
                outline
                light
              />
              <v-text-field
                v-model="password"
                name="password"
                color="#0284C7"
                :type="showPassword ? 'text' : 'password'"
                :label="$t('Password')"
                prepend-inner-icon="lock"
                :append-icon="showPassword ? 'visibility_off' : 'visibility'"
                outline
                light
                @click:append="showPassword = !showPassword"
              />
              <v-btn
                block
                dark
                large
                type="submit"
                class="candor-signin-btn mt-1"
              >
                Sign In
              </v-btn>
            </v-form>

            <div class="text-xs-center mt-2">
              <v-btn
                v-if="signupEnabled"
                flat
                small
                color="#0284C7"
                to="/signup"
              >
                {{ $t('CreateAccount') }}
              </v-btn>
              <v-btn
                flat
                small
                color="#0284C7"
                to="/forgot"
              >
                {{ $t('ForgotPassword') }}
              </v-btn>
            </div>
          </div>

          <div v-else-if="$config.provider == 'saml2'">
            <div class="mb-3">
              <p class="text-xs-center subheading font-weight-medium candor-login-text">
                SAML2 Authentication uses pop-up windows.
              </p>
              <p class="text-xs-center body-1 candor-login-tagline">
                Please allow pop-ups from <kbd>{{ host }}</kbd>
              </p>
            </div>
            <div v-show="message && !error">
              <p class="text-xs-center subheading font-weight-medium candor-login-text">
                {{ message }}
              </p>
            </div>
            <v-alert
              v-if="error"
              :value="true"
              type="error"
              outline
            >
              <div>
                {{ $t('UnspecifiedProblem') }}
                <a
                  href="#"
                  @click.prevent="authenticateUsingSAML"
                >
                  {{ $t('TryAgain') }}
                </a>
              </div>
              <div class="caption mt-1">
                {{ $t('Error') }}: {{ error }}
              </div>
            </v-alert>
          </div>

          <div v-else>
            <div v-show="message && !error">
              <p class="text-xs-center subheading font-weight-medium candor-login-text">
                {{ message }}
              </p>
            </div>
            <v-alert
              v-if="error"
              :value="true"
              type="error"
              outline
            >
              <div>
                {{ $t('UnspecifiedProblem') }}
                <a
                  href="#"
                  @click.prevent="authenticate"
                >
                  {{ $t('TryAgain') }}
                </a>
              </div>
              <div class="caption mt-1">
                {{ $t('Error') }}: {{ error }}
              </div>
            </v-alert>
          </div>

          <div class="text-xs-center caption mt-4 candor-login-footer">
            Authorized personnel only • Contact
            <a
              href="mailto:noc@candorsolution.com"
              class="candor-login-footer-link"
            >noc@candorsolution.com</a>
            for access
          </div>
        </v-card>
      </v-layout>
    </v-container>
  </div>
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
    error: null
  }),
  computed: {
    isBasicAuth() {
      return this.$config.provider == 'basic' || this.$config.provider == 'ldap'
    },
    authProvider() {
      let providers = this.$store.getters['auth/getOptions']['providers']
      return providers[this.$config.provider] ? providers[this.$config.provider].name : null
    },
    signupEnabled() {
      return this.$store.getters.getConfig('signup_enabled')
    }
  },
  created() {
    if (this.$config.provider == 'saml2') {
      this.authenticateUsingSAML()
    } else if (this.authProvider) {
      this.authenticate()
    }
  },
  methods: {
    login() {
      this.error = null
      let credentials = {
        username: this.username,
        password: this.password
      }
      this.$store
        .dispatch('auth/login', credentials)
        .then(() => this.$router.push({ path: this.$route.query.redirect || '/' }))
        .catch(error => {
          this.error = (error.response && error.response.data && error.response.data.message)
            ? error.response.data.message
            : 'Authentication failed. Please check your credentials.'
        })
    },
    authenticate() {
      if (this.authProvider) {
        this.message = `Authenticating with ${this.authProvider} ...`
        this.$store
          .dispatch('auth/authenticate', this.$config.provider)
          .then(() => this.$router.push({ path: this.$route.query.redirect || '/' }))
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
              .then(() => this.$router.push({ path: this.$route.query.redirect || '/' }))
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

<style scoped>
.candor-login-bg {
  min-height: calc(100vh - 64px);
  width: 100%;
  background: linear-gradient(135deg, #0B1528 0%, #162A4A 100%);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px 16px;
}

.candor-login-container {
  max-width: 100%;
}

.candor-login-card {
  width: 100%;
  max-width: 440px;
  border-radius: 12px;
  padding: 32px;
  background-color: #FFFFFF !important;
  color: #1E293B !important;
  border: 1px solid rgba(148, 163, 184, 0.25);
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.4) !important;
}

.candor-login-header {
  margin-bottom: 24px;
}

.candor-login-logo {
  max-height: 64px;
  max-width: 260px;
  width: auto;
  object-fit: contain;
  margin-bottom: 16px;
}

.candor-login-title {
  color: #1E293B;
  font-size: 22px;
  font-weight: 700;
  line-height: 1.3;
  margin-bottom: 4px;
  font-family: 'Segoe UI', Roboto, sans-serif;
}

.candor-login-tagline {
  color: #64748B;
  font-weight: 500;
  margin-bottom: 14px;
}

.candor-login-text {
  color: #1E293B;
}

.candor-accent-bar {
  width: 64px;
  height: 3px;
  margin: 0 auto;
  border-radius: 2px;
  background: linear-gradient(90deg, #0284C7 0%, #F59E0B 100%);
}

.candor-signin-btn {
  background: linear-gradient(90deg, #0F1E36 0%, #1E3A8A 100%) !important;
  color: #FFFFFF !important;
  font-weight: 600;
  letter-spacing: 0.4px;
  border-radius: 6px;
  height: 44px;
  text-transform: none;
  font-size: 15px;
}

.candor-signin-btn:hover {
  background: linear-gradient(90deg, #162A4A 0%, #0284C7 100%) !important;
}

.candor-login-footer {
  color: #64748B;
  border-top: 1px solid #E2E8F0;
  padding-top: 14px;
}

.candor-login-footer-link {
  color: #0284C7;
  text-decoration: none;
  font-weight: 500;
}

.candor-login-footer-link:hover {
  text-decoration: underline;
}
</style>
