<template>
  <svg
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 24 24"
    :width="size"
    :height="size"
    fill="currentColor"
    class="incident-svg-icon"
    aria-hidden="true"
  >
    <path
      d="M6 2C4.9 2 4 2.9 4 4V20C4 21.1 4.9 22 6 22H18C19.1 22 20 21.1 20 20V8L14 2H6ZM6 4H13V9H18V20H6V4ZM11 11V15H13V11H11ZM11 17V19H13V17H11Z"
    />
  </svg>
</template>

<script>
export default {
  name: 'IncidentIcon',
  props: {
    size: {
      type: [Number, String],
      default: 24
    }
  }
}
</script>

<style scoped>
.incident-svg-icon {
  display: inline-block;
  vertical-align: middle;
  flex-shrink: 0;
}
</style>
