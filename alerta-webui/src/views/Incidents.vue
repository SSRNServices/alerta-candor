<template>
  <div class="incidents">
    <!-- Add Incident Dialog -->
    <v-dialog
      v-model="createDialog"
      max-width="580px"
      @keydown.esc="createDialog = false"
    >
      <v-form ref="createForm">
        <v-card>
          <v-card-title>
            <span class="headline">{{ $t('AddIncident') }}</span>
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
                    label="Title *"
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
                    :items="ownerOptions"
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
                    label="Initial Note"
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
              @click="createDialog = false"
            >
              {{ $t('Cancel') }}
            </v-btn>
            <v-btn
              color="primary"
              :disabled="!newIncident.title"
              :loading="saving"
              @click="createIncident"
            >
              {{ $t('Save') }}
            </v-btn>
          </v-card-actions>
        </v-card>
      </v-form>
    </v-dialog>

    <!-- Close Incident Dialog -->
    <v-dialog
      v-model="closeDialog"
      max-width="460px"
      @keydown.esc="closeDialog = false"
    >
      <v-card>
        <v-card-title class="headline">
          Close Incident
        </v-card-title>
        <v-card-text>
          <div class="mb-2">
            Are you sure you want to close <strong>{{ closeTarget && closeTarget.title }}</strong>?
          </div>
          <v-text-field
            v-model.trim="closeNote"
            label="Resolution note (optional)"
          />
          <v-checkbox
            v-model="closeLinkedAlerts"
            label="Also close all linked alerts"
            hide-details
          />
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn
            flat
            @click="closeDialog = false"
          >
            {{ $t('Cancel') }}
          </v-btn>
          <v-btn
            color="primary"
            @click="confirmCloseIncident"
          >
            Close Incident
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <!-- Linked Alerts Quick Drawer/Dialog -->
    <v-dialog
      v-model="alertsDrawer"
      max-width="860px"
      @keydown.esc="alertsDrawer = false"
    >
      <v-card v-if="drawerIncident">
        <v-card-title class="title">
          Linked Alerts: {{ drawerIncident.title }}
          <v-spacer />
          <v-btn
            flat
            color="primary"
            :to="'/incidents/' + drawerIncident.id"
          >
            Open Full Detail
          </v-btn>
          <v-btn
            icon
            @click="alertsDrawer = false"
          >
            <v-icon>close</v-icon>
          </v-btn>
        </v-card-title>
        <v-card-text>
          <v-data-table
            :headers="drawerAlertHeaders"
            :items="drawerAlerts"
            :loading="drawerLoading"
            hide-actions
          >
            <template
              slot="items"
              slot-scope="props"
            >
              <tr
                style="cursor: pointer"
                @click="$router.push('/alert/' + props.item.id)"
              >
                <td>
                  <span :class="['label', 'label-' + props.item.severity.toLowerCase()]">
                    {{ props.item.severity | capitalize }}
                  </span>
                </td>
                <td>{{ props.item.status | capitalize }}</td>
                <td>{{ props.item.environment }}</td>
                <td>{{ props.item.resource }}</td>
                <td>{{ props.item.event }}</td>
                <td>{{ props.item.text }}</td>
              </tr>
            </template>
          </v-data-table>
        </v-card-text>
      </v-card>
    </v-dialog>

    <v-card>
      <!-- Top Bar -->
      <v-card-title class="pb-2">
        <span class="title mr-4 d-flex align-center">
          <v-icon class="mr-2">mdi-group</v-icon>
          {{ $t('Incidents') }}
        </span>

        <v-btn
          color="primary"
          class="mr-3"
          @click="openCreateDialog"
        >
          <v-icon left>
            add
          </v-icon>
          ADD INCIDENT
        </v-btn>

        <v-btn-toggle
          v-model="statusFilter"
          multiple
          class="mr-3"
        >
          <v-btn
            value="open"
            flat
            small
          >
            OPEN
          </v-btn>
          <v-btn
            value="ack"
            flat
            small
          >
            ACK
          </v-btn>
          <v-btn
            value="shelved"
            flat
            small
          >
            SHELVED
          </v-btn>
          <v-btn
            value="closed"
            flat
            small
          >
            CLOSED
          </v-btn>
        </v-btn-toggle>

        <v-spacer />

        <v-select
          v-model="ownerFilter"
          :items="ownerFilterItems"
          :label="$t('IncidentOwner')"
          clearable
          hide-details
          style="max-width: 220px"
          class="mr-3"
        />

        <v-text-field
          v-model="searchText"
          append-icon="search"
          label="Search incidents..."
          single-line
          hide-details
          clearable
          style="max-width: 280px"
          @keyup.enter="applySearch"
          @click:clear="clearSearch"
        />
      </v-card-title>

      <!-- Incidents Table -->
      <v-data-table
        :headers="headers"
        :items="incidents"
        :pagination.sync="pagination"
        :total-items="total"
        :rows-per-page-items="pagination.rowsPerPageItems"
        :loading="isLoading"
        class="incident-table"
      >
        <template
          slot="items"
          slot-scope="props"
        >
          <tr
            :style="{ 'background-color': severityColor(props.item.severity), color: '#1A1A1A' }"
            class="hover-lighten"
            style="cursor: pointer"
            @click="openDetail(props.item.id)"
          >
            <td>
              <v-chip
                small
                label
                :color="statusColor(props.item.status)"
                text-color="white"
              >
                {{ props.item.status | capitalize }}
              </v-chip>
            </td>

            <td>
              <span :class="['label', 'label-' + (props.item.severity || 'indeterminate').toLowerCase()]">
                {{ props.item.severity | capitalize }}
              </span>
            </td>

            <td class="text-no-wrap">
              <v-tooltip bottom>
                <span slot="activator">
                  {{ props.item.lastReceiveTime | timeago }}
                </span>
                <span>{{ props.item.lastReceiveTime }}</span>
              </v-tooltip>
            </td>

            <td class="text-no-wrap font-weight-medium">
              {{ formatLiveDuration(props.item.createTime) }}
            </td>

            <td class="text-no-wrap">
              <v-tooltip bottom>
                <span slot="activator">
                  {{ props.item.updateTime | timeago }}
                </span>
                <span>{{ props.item.updateTime }}</span>
              </v-tooltip>
            </td>

            <td class="py-2">
              <div class="font-weight-medium body-2">
                <v-chip
                  v-if="props.item.incidentCode"
                  small
                  label
                  color="blue-grey darken-3"
                  text-color="white"
                  class="mr-2 my-0 font-weight-bold"
                >
                  {{ props.item.incidentCode }}
                </v-chip>
                {{ props.item.title }}
                <v-chip
                  v-if="props.item.attributes && props.item.attributes.allAlertsClosed && props.item.status !== 'closed'"
                  x-small
                  small
                  color="teal lighten-4"
                  text-color="teal darken-3"
                  class="ml-1 my-0"
                >
                  All alerts closed
                </v-chip>
              </div>
              <div
                v-if="latestNote(props.item)"
                class="caption text-truncate"
                style="max-width: 360px; color: #374151"
              >
                <v-icon
                  x-small
                  small
                  class="mr-1"
                >
                  notes
                </v-icon>
                {{ latestNote(props.item) }}
              </div>
              <div
                v-if="props.item.tags && props.item.tags.length"
                class="mt-1"
              >
                <v-chip
                  v-for="tag in props.item.tags"
                  :key="tag"
                  small
                  label
                  class="mr-1 my-0"
                >
                  {{ tag }}
                </v-chip>
              </div>
            </td>

            <td class="text-no-wrap">
              <v-chip
                small
                color="primary"
                text-color="white"
                style="cursor: pointer"
                @click.stop="openAlertsDrawer(props.item)"
              >
                {{ props.item.alertCount || 0 }} {{ (props.item.alertCount || 0) === 1 ? 'alert' : 'alerts' }}
              </v-chip>
            </td>

            <td class="text-no-wrap">
              {{ props.item.assignee || 'Unassigned' }}
            </td>

            <td
              class="text-no-wrap"
              @click.stop
            >
              <v-tooltip bottom>
                <v-btn
                  v-if="props.item.status === 'open'"
                  slot="activator"
                  flat
                  icon
                  small
                  style="color: #1A1A1A"
                  @click="quickAction(props.item.id, 'ack')"
                >
                  <v-icon small>
                    check
                  </v-icon>
                </v-btn>
                <span>Acknowledge</span>
              </v-tooltip>

              <v-tooltip bottom>
                <v-btn
                  v-if="props.item.status !== 'closed'"
                  slot="activator"
                  flat
                  icon
                  small
                  style="color: #1A1A1A"
                  @click="openCloseDialog(props.item)"
                >
                  <v-icon small>
                    highlight_off
                  </v-icon>
                </v-btn>
                <span>Close</span>
              </v-tooltip>

              <v-tooltip bottom>
                <v-btn
                  slot="activator"
                  flat
                  icon
                  small
                  style="color: #1A1A1A"
                  @click="openDetail(props.item.id)"
                >
                  <v-icon small>
                    open_in_new
                  </v-icon>
                </v-btn>
                <span>Open Detail</span>
              </v-tooltip>

              <v-tooltip bottom>
                <v-btn
                  slot="activator"
                  flat
                  icon
                  small
                  style="color: #1A1A1A"
                  @click="deleteIncident(props.item)"
                >
                  <v-icon small>
                    delete
                  </v-icon>
                </v-btn>
                <span>Delete</span>
              </v-tooltip>
            </td>
          </tr>
        </template>

        <template slot="no-data">
          <div class="text-xs-center pa-3">
            <span v-if="isLoading">{{ $t('Loading') }}...</span>
            <span v-else>No incidents found</span>
          </div>
        </template>
      </v-data-table>
    </v-card>
  </div>
</template>

<script>
import moment from 'moment'
import IncidentsApi from '@/services/api/incident.service'

export default {
  name: 'Incidents',
  data: () => ({
    nowTick: Date.now(),
    tickTimer: null,
    searchDebounce: null,
    searchText: '',
    createDialog: false,
    saving: false,
    newIncident: {
      title: '',
      severity: 'major',
      assignee: null,
      tags: [],
      note: ''
    },
    closeDialog: false,
    closeTarget: null,
    closeNote: '',
    closeLinkedAlerts: true,
    alertsDrawer: false,
    drawerIncident: null,
    drawerAlerts: [],
    drawerLoading: false,
    severities: [
      'critical',
      'major',
      'minor',
      'warning',
      'indeterminate',
      'cleared',
      'normal',
      'ok'
    ],
    headers: [
      { text: 'Status', value: 'status' },
      { text: 'Severity', value: 'severity' },
      { text: 'Last Received', value: 'lastReceiveTime' },
      { text: 'Duration', value: 'createTime' },
      { text: 'Last Updated', value: 'updateTime' },
      { text: 'Title', value: 'title' },
      { text: 'Alerts', value: 'alertCount' },
      { text: 'Assignee', value: 'assignee' },
      { text: 'Actions', value: 'actions', sortable: false }
    ],
    drawerAlertHeaders: [
      { text: 'Severity', value: 'severity', sortable: false },
      { text: 'Status', value: 'status', sortable: false },
      { text: 'Environment', value: 'environment', sortable: false },
      { text: 'Resource', value: 'resource', sortable: false },
      { text: 'Event', value: 'event', sortable: false },
      { text: 'Description', value: 'text', sortable: false }
    ]
  }),
  computed: {
    incidents() {
      return this.$store.state.incidents.incidents
    },
    total() {
      return this.$store.state.incidents.total
    },
    isLoading() {
      return this.$store.state.incidents.isLoading
    },
    refresh() {
      return this.$store.state.refresh
    },
    statusFilter: {
      get() {
        return this.$store.state.incidents.filter.status || []
      },
      set(val) {
        this.$store.dispatch('incidents/setFilter', { status: val })
        this.$store.dispatch('incidents/setPagination', { page: 1 })
        this.fetchIncidents()
      }
    },
    ownerFilter: {
      get() {
        return this.$store.state.incidents.filter.assignee
      },
      set(val) {
        this.$store.dispatch('incidents/setFilter', { assignee: val || null })
        this.$store.dispatch('incidents/setPagination', { page: 1 })
        this.fetchIncidents()
      }
    },
    pagination: {
      get() {
        return this.$store.state.incidents.pagination
      },
      set(val) {
        this.$store.dispatch('incidents/setPagination', val)
      }
    },
    ownerOptions() {
      const users = (this.$store.state.users && this.$store.state.users.users) || []
      const fromUsers = users.map(u => u.email || u.login).filter(Boolean)
      const fromIncidents = this.incidents.map(i => i.assignee).filter(Boolean)
      const current = this.$store.getters['auth/getUsername']
      return Array.from(new Set([...fromUsers, ...fromIncidents, ...(current ? [current] : [])]))
    },
    ownerFilterItems() {
      const items = [
        { text: 'Unassigned', value: '__unassigned__' }
      ]
      this.ownerOptions.forEach(o => items.push({ text: o, value: o }))
      return items
    }
  },
  watch: {
    searchText(val) {
      if (this.searchDebounce) clearTimeout(this.searchDebounce)
      this.searchDebounce = setTimeout(() => {
        this.$store.dispatch('incidents/setFilter', { q: val || null })
        this.$store.dispatch('incidents/setPagination', { page: 1 })
        this.fetchIncidents()
      }, 300)
    },
    pagination: {
      handler(newVal, oldVal) {
        if (
          oldVal.page !== newVal.page ||
          oldVal.rowsPerPage !== newVal.rowsPerPage ||
          oldVal.sortBy !== newVal.sortBy ||
          oldVal.descending !== newVal.descending
        ) {
          this.fetchIncidents()
        }
      }
    },
    refresh(val) {
      if (!val) {
        this.fetchIncidents()
      }
    }
  },
  created() {
    this.searchText = this.$store.state.incidents.filter.q || ''
    this.fetchIncidents()
    this.$store.dispatch('users/getUsers').catch(() => {})
    this.tickTimer = setInterval(() => {
      this.nowTick = Date.now()
    }, 1000)
    window.addEventListener('keydown', this.handleEscape)
  },
  beforeDestroy() {
    window.removeEventListener('keydown', this.handleEscape)
    if (this.tickTimer) {
      clearInterval(this.tickTimer)
      this.tickTimer = null
    }
    if (this.searchDebounce) {
      clearTimeout(this.searchDebounce)
    }
  },
  methods: {
    handleEscape(e) {
      if (e.key !== 'Escape') return
      if (this.alertsDrawer) {
        this.alertsDrawer = false
      } else if (this.closeDialog) {
        this.closeDialog = false
      } else if (this.createDialog) {
        this.createDialog = false
      }
    },
    fetchIncidents() {
      return this.$store.dispatch('incidents/getIncidents').catch(() => {})
    },
    applySearch() {
      if (this.searchDebounce) clearTimeout(this.searchDebounce)
      this.$store.dispatch('incidents/setFilter', { q: this.searchText || null })
      this.$store.dispatch('incidents/setPagination', { page: 1 })
      this.fetchIncidents()
    },
    clearSearch() {
      this.searchText = ''
      this.applySearch()
    },
    statusColor(status) {
      if (status === 'open') return 'red darken-1'
      if (status === 'ack') return 'amber darken-2'
      if (status === 'shelved') return 'blue darken-1'
      if (status === 'closed') return 'green darken-1'
      return 'grey'
    },
    severityColor(severity) {
      const colors = this.$store.getters.getConfig('colors')
      const sevMap = (colors && colors.severity) || {}
      const fallback = {
        critical: '#F78122',
        major: '#FCE5D2',
        minor: '#FEF9C3',
        warning: '#F9C295',
        normal: '#DCFCE7',
        cleared: '#DCFCE7',
        ok: '#DCFCE7',
        indeterminate: '#F3F4F6',
        unknown: '#F3F4F6'
      }
      return sevMap[severity] || fallback[severity] || '#FFFFFF'
    },
    latestNote(incident) {
      if (!incident.notes || !incident.notes.length) return ''
      const last = incident.notes[incident.notes.length - 1]
      return `${last.user ? last.user + ': ' : ''}${last.text}`
    },
    formatLiveDuration(createTime) {
      if (!createTime) return '00:00:00'
      const start = moment.utc(createTime).valueOf()
      const diffSec = Math.max(0, Math.floor((this.nowTick - start) / 1000))
      const hrs = String(Math.floor(diffSec / 3600)).padStart(2, '0')
      const mins = String(Math.floor((diffSec % 3600) / 60)).padStart(2, '0')
      const secs = String(diffSec % 60).padStart(2, '0')
      return `${hrs}:${mins}:${secs}`
    },
    openCreateDialog() {
      this.newIncident = {
        title: '',
        severity: 'major',
        assignee: this.$store.getters['auth/getUsername'] || null,
        tags: [],
        note: ''
      }
      this.createDialog = true
    },
    createIncident() {
      if (!this.newIncident.title) return
      this.saving = true
      this.$store
        .dispatch('incidents/createIncident', {
          title: this.newIncident.title,
          severity: this.newIncident.severity,
          assignee: this.newIncident.assignee,
          tags: this.newIncident.tags,
          note: this.newIncident.note
        })
        .then(() => {
          this.createDialog = false
          this.fetchIncidents()
        })
        .finally(() => {
          this.saving = false
        })
    },
    quickAction(id, action) {
      this.$store
        .dispatch('incidents/actionIncident', [id, { action, syncAlerts: true }])
        .then(() => this.fetchIncidents())
    },
    openCloseDialog(incident) {
      this.closeTarget = incident
      this.closeNote = ''
      this.closeLinkedAlerts = true
      this.closeDialog = true
    },
    confirmCloseIncident() {
      if (!this.closeTarget) return
      this.$store
        .dispatch('incidents/actionIncident', [
          this.closeTarget.id,
          'close',
          this.closeNote,
          this.closeLinkedAlerts
        ])
        .then(() => {
          this.closeDialog = false
          this.closeTarget = null
          this.fetchIncidents()
        })
    },
    deleteIncident(incident) {
      if (confirm(`Delete incident "${incident.title}"? Linked alerts will be unlinked, not deleted.`)) {
        this.$store
          .dispatch('incidents/deleteIncident', incident.id)
          .then(() => this.fetchIncidents())
      }
    },
    openDetail(id) {
      this.$router.push({ path: `/incidents/${id}` })
    },
    openAlertsDrawer(incident) {
      this.drawerIncident = incident
      this.drawerAlerts = []
      this.drawerLoading = true
      this.alertsDrawer = true
      IncidentsApi.getIncident(incident.id)
        .then(data => {
          this.drawerAlerts = data.alerts || []
        })
        .finally(() => {
          this.drawerLoading = false
        })
    }
  }
}
</script>

<style scoped>
.incident-table >>> .v-table tbody td {
  vertical-align: middle;
  border-top: 1px solid #EEEEEE;
}
.hover-lighten:hover {
  filter: brightness(0.95);
}
</style>
