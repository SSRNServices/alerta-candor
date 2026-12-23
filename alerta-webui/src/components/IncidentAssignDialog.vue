<template>
  <v-dialog
    :value="value"
    max-width="580px"
    @keydown.esc="close"
    @input="$emit('input', $event)"
  >
    <v-card>
      <v-card-title class="headline">
        Create Incident ({{ alerts.length }} {{ $t('selected') }})
      </v-card-title>

      <v-card-text>
        <v-container
          grid-list-md
          class="pa-0"
        >
          <v-layout wrap>
            <v-flex xs12>
              <v-text-field
                v-model.trim="newIncident.title"
                label="Incident Title *"
                required
              />
            </v-flex>
            <v-flex
              xs12
              sm6
            >
              <v-select
                v-model="newIncident.severity"
                :items="severities"
                label="Severity"
              />
            </v-flex>
            <v-flex
              xs12
              sm6
            >
              <v-combobox
                v-model="newIncident.assignee"
                :items="userEmails"
                label="Assignee (user or custom owner)"
                clearable
              />
            </v-flex>
            <v-flex xs12>
              <v-combobox
                v-model="newIncident.tags"
                label="Tags"
                multiple
                chips
                deletable-chips
              />
            </v-flex>
            <v-flex xs12>
              <v-textarea
                v-model.trim="newIncident.note"
                label="Initial Note (optional)"
                rows="3"
              />
            </v-flex>
          </v-layout>
        </v-container>
      </v-card-text>

      <v-card-actions>
        <v-spacer />
        <v-btn
          flat
          @click="close"
        >
          CANCEL
        </v-btn>
        <v-btn
          color="primary"
          :loading="submitting"
          :disabled="!canSubmit"
          @click="submit"
        >
          CREATE INCIDENT
        </v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script>
export default {
  name: 'IncidentAssignDialog',
  props: {
    value: {
      type: Boolean,
      default: false
    },
    alerts: {
      type: Array,
      default: () => []
    }
  },
  data: () => ({
    submitting: false,
    newIncident: {
      title: '',
      severity: 'major',
      assignee: null,
      tags: [],
      note: ''
    },
    severities: [
      'critical',
      'major',
      'minor',
      'warning',
      'indeterminate'
    ]
  }),
  computed: {
    userEmails() {
      const users = (this.$store.state.users && this.$store.state.users.users) || []
      const current = this.$store.getters['auth/getUsername']
      const list = users.map(u => u.email || u.login).filter(Boolean)
      if (current && !list.includes(current)) {
        list.unshift(current)
      }
      return list
    },
    canSubmit() {
      return Boolean(this.newIncident.title && this.newIncident.title.trim())
    }
  },
  watch: {
    value(open) {
      if (open) {
        this.initDialog()
      }
    }
  },
  mounted() {
    window.addEventListener('keydown', this.handleEscape)
  },
  beforeDestroy() {
    window.removeEventListener('keydown', this.handleEscape)
  },
  methods: {
    handleEscape(e) {
      if (e.key === 'Escape' && this.value) {
        this.close()
      }
    },
    initDialog() {
      if (this.alerts && this.alerts.length > 0) {
        const first = this.alerts[0]
        const host = (first.attributes && first.attributes.cactiHost) || first.resource || ''
        const desc = first.text || first.event || ''
        this.newIncident.title = host && desc ? `${host}: ${desc}` : (host || desc)
        this.newIncident.severity = this.severities.includes(first.severity) ? first.severity : 'major'
        const allTags = new Set()
        this.alerts.forEach(a => (a.tags || []).forEach(t => allTags.add(t)))
        this.newIncident.tags = Array.from(allTags)
        this.newIncident.assignee = this.$store.getters['auth/getUsername'] || null
        this.newIncident.note = ''
      }
      if (this.$store.getters['auth/isAdmin']) {
        this.$store.dispatch('users/getUsers').catch(() => {})
      }
    },
    close() {
      this.$emit('input', false)
    },
    submit() {
      if (!this.alerts.length || !this.canSubmit) return
      this.submitting = true
      const alertIds = this.alerts.map(a => a.id)
      const payload = {
        alertIds,
        title: this.newIncident.title,
        severity: this.newIncident.severity,
        assignee: this.newIncident.assignee,
        tags: this.newIncident.tags,
        note: this.newIncident.note
      }
      this.$store
        .dispatch('incidents/assignAlertsToIncident', payload)
        .then(data => {
          this.$emit('assigned', data.incident)
          this.close()
        })
        .finally(() => {
          this.submitting = false
        })
    }
  }
}
</script>
