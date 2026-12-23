<template>
  <v-snackbar
    v-model="show"
    auto-height
    :color="snackbar.type"
    :timeout="snackbar.timeout"
  >
    <div
      :class="['snackbar-body', { 'snackbar-body--clickable': hasRoute }]"
      @click="hasRoute && openRoute()"
    >
      <span class="snackbar-text">{{ snackbar.text | capitalize }}</span>
      <v-btn
        flat
        class="snackbar-action-btn"
        @click.stop="hasRoute ? openRoute() : close()"
      >
        {{ buttonLabel }}
      </v-btn>
    </div>
  </v-snackbar>
</template>

<script>
export default {
  data: () => ({
    show: false
  }),
  computed: {
    snackbar() {
      return this.$store.state.notifications.snackbars[0] || {}
    },
    hasRoute() {
      return Boolean(this.snackbar && this.snackbar.route)
    },
    buttonLabel() {
      if (this.hasRoute) {
        return this.snackbar.action || 'OPEN'
      }
      return this.snackbar.action || 'OK'
    }
  },
  watch: {
    snackbar() {
      if (this.$store.getters['notifications/hasSnackbar']) {
        this.$nextTick(() => (this.show = true))
      }
    },
    show(val) {
      val || this.close()
    }
  },
  methods: {
    openRoute() {
      const target = this.snackbar && this.snackbar.route
      this.close()
      if (target && this.$route.path !== target) {
        this.$router.push(target).catch(() => {})
      }
    },
    close() {
      this.show = false
      this.$store.dispatch('notifications/closeSnackbar')
    }
  }
}
</script>

<style scoped>
.snackbar-body {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  gap: 12px;
}

.snackbar-body--clickable {
  cursor: pointer;
}

.snackbar-text {
  flex: 1 1 auto;
}

.snackbar-action-btn {
  margin: 0 !important;
  flex: 0 0 auto;
}
</style>
