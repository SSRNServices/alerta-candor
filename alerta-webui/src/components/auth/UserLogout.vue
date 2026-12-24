<template>
  <div />
</template>

<script>
export default {
  name: 'UserLogout',
  created() {
    if (this.$store.getters['auth/isLoggedIn']) {
      this.$store.dispatch('clearUserPrefs')
      this.$store
        .dispatch('auth/logout')
        .catch(() => {})
        .finally(() => {
          this.$router.replace({ path: '/login', query: { loggedOut: '1' } }).catch(() => {})
        })
    } else {
      this.$router.replace({ path: '/login', query: { loggedOut: '1' } }).catch(() => {})
    }
  }
}
</script>
