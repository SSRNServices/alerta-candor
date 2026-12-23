<template>
  <div class="incidents-page">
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

    <!-- Linked Alerts Quick Dialog -->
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
                  <span :class="['label', 'label-' + (props.item.severity || 'indeterminate').toLowerCase()]">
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

    <v-card
      flat
      class="incidents-card"
    >
      <!-- Top Action Bar (Excitel-style) -->
      <div class="incidents-topbar px-3 py-2">
        <v-btn
          depressed
          class="add-incident-btn ma-0"
          @click="openCreateDialog"
        >
          <v-icon
            left
            small
          >
            add
          </v-icon>
          ADD INCIDENT
        </v-btn>

        <v-spacer />

        <v-autocomplete
          v-model="ownerFilter"
          :items="ownerFilterItems"
          label="Incident Owner"
          clearable
          hide-details
          single-line
          class="owner-select mr-2"
        />

        <v-btn
          flat
          icon
          :class="{ 'filter-active': hasActiveFilter }"
          title="Filters"
          @click="sidesheet = !sidesheet"
        >
          <v-icon>mdi-filter-variant</v-icon>
        </v-btn>
      </div>

      <v-divider />

      <!-- Incidents Table (Clean All-White Rows) -->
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
            class="incident-row"
            @click="openDetail(props.item.id)"
          >
            <td class="text-no-wrap status-sev-cell">
              <div class="badge-stack">
                <span :class="['inc-status-pill', 'inc-status-' + (props.item.status || 'open').toLowerCase()]">
                  {{ props.item.status | capitalize }}
                </span>
                <div
                  v-if="latestNoteObj(props.item)"
                  class="latest-note-line"
                  :title="latestNoteText(props.item)"
                >
                  <v-icon
                    size="12"
                    class="mr-1"
                    color="#9E9E9E"
                  >
                    mdi-text-short
                  </v-icon>
                  <span class="latest-note-body">{{ latestNoteBody(props.item) }}</span>
                  <span
                    v-if="latestNoteAgo(props.item)"
                    class="latest-note-ago ml-1"
                  >({{ latestNoteAgo(props.item) }})</span>
                </div>
              </div>
            </td>

            <td class="text-no-wrap">
              <span :class="['label', 'label-' + (props.item.severity || 'indeterminate').toLowerCase()]">
                {{ props.item.severity | capitalize }}
              </span>
            </td>

            <td class="text-no-wrap inc-meta-cell">
              <v-tooltip bottom>
                <span slot="activator">
                  {{ props.item.lastReceiveTime | timeago }}
                </span>
                <span>{{ props.item.lastReceiveTime }}</span>
              </v-tooltip>
            </td>

            <td class="text-no-wrap inc-meta-cell">
              {{ formatLiveDuration(props.item.createTime) }}
            </td>

            <td class="text-no-wrap inc-meta-cell">
              <v-tooltip bottom>
                <span slot="activator">
                  {{ props.item.updateTime | timeago }}
                </span>
                <span>{{ props.item.updateTime }}</span>
              </v-tooltip>
            </td>

            <td class="py-2 title-cell">
              <div class="incident-title-line">
                <span class="incident-title-text">{{ props.item.title }}</span>
                <v-chip
                  v-if="props.item.attributes && props.item.attributes.allAlertsClosed && props.item.status !== 'closed'"
                  small
                  color="teal lighten-4"
                  text-color="teal darken-3"
                  class="ml-2 my-0"
                >
                  All alerts closed
                </v-chip>
              </div>
              <div
                v-if="props.item.tags && props.item.tags.length"
                class="incident-tags-line mt-1"
              >
                <v-icon
                  size="14"
                  color="#9E9E9E"
                  class="mr-1"
                >
                  mdi-tag-outline
                </v-icon>
                <span class="incident-tags-label mr-1">Tags:</span>
                <span
                  v-for="tag in props.item.tags"
                  :key="tag"
                  class="incident-tag-chip"
                >
                  {{ tag }}
                </span>
              </div>
            </td>

            <td class="text-no-wrap">
              <a
                href="#"
                class="alerts-count-link"
                @click.stop.prevent="openAlertsDrawer(props.item)"
              >
                {{ props.item.alertCount || 0 }} {{ (props.item.alertCount || 0) === 1 ? 'alert' : 'alerts' }}
              </a>
            </td>

            <td class="text-no-wrap assignee-cell">
              {{ props.item.assignee || 'Unassigned' }}
            </td>

            <td
              class="text-no-wrap actions-cell"
              @click.stop
            >
              <v-tooltip bottom>
                <v-btn
                  slot="activator"
                  flat
                  icon
                  small
                  class="action-icon-btn"
                  @click="props.item.status === 'closed' ? quickAction(props.item.id, 'open') : fetchIncidents()"
                >
                  <v-icon small>
                    refresh
                  </v-icon>
                </v-btn>
                <span>{{ props.item.status === 'closed' ? 'Reopen' : 'Refresh' }}</span>
              </v-tooltip>

              <v-tooltip
                v-if="props.item.status === 'open'"
                bottom
              >
                <v-btn
                  slot="activator"
                  flat
                  icon
                  small
                  class="action-icon-btn"
                  @click="quickAction(props.item.id, 'ack')"
                >
                  <v-icon small>
                    check
                  </v-icon>
                </v-btn>
                <span>Acknowledge</span>
              </v-tooltip>

              <v-tooltip
                v-if="props.item.status !== 'closed'"
                bottom
              >
                <v-btn
                  slot="activator"
                  flat
                  icon
                  small
                  class="action-icon-btn"
                  @click="openCloseDialog(props.item)"
                >
                  <v-icon small>
                    highlight_off
                  </v-icon>
                </v-btn>
                <span>Close</span>
              </v-tooltip>
            </td>
          </tr>
        </template>

        <template slot="no-data">
          <div class="text-xs-center pa-4 grey--text">
            <span v-if="isLoading">{{ $t('Loading') }}...</span>
            <span v-else>No incidents found</span>
          </div>
        </template>
      </v-data-table>
    </v-card>

    <!-- Right-Side Filters Drawer -->
    <v-navigation-drawer
      v-model="sidesheet"
      absolute
      right
      temporary
      hide-overlay
      width="300"
      class="elevation-4 incidents-filter-drawer"
    >
      <v-card
        tile
        flat
      >
        <v-toolbar
          color="#EEEEEE"
          card
          dense
        >
          <v-toolbar-title class="body-2 font-weight-bold">
            Filters
          </v-toolbar-title>
          <v-spacer />
          <v-btn
            icon
            small
            @click="sidesheet = false"
          >
            <v-icon>close</v-icon>
          </v-btn>
        </v-toolbar>

        <v-container
          fluid
          grid-list-lg
        >
          <v-layout wrap>
            <v-flex
              xs12
              class="pb-0"
            >
              <v-text-field
                v-model="searchText"
                label="Search"
                prepend-inner-icon="search"
                outline
                clearable
                hint="Filter results by text search"
                persistent-hint
                @keyup.enter="applySearch"
                @click:clear="clearSearch"
              />
            </v-flex>

            <v-flex
              xs12
              class="pb-0"
            >
              <v-select
                v-model="statusFilter"
                :items="statusItems"
                label="Status"
                multiple
                outline
                hint="Choose one or more status"
                persistent-hint
              >
                <template #selection="{ item }">
                  <v-chip
                    small
                    close
                    class="ma-0 mr-1 my-1"
                    @input="removeStatusChip(item)"
                  >
                    {{ item }}
                  </v-chip>
                </template>
              </v-select>
            </v-flex>

            <v-flex
              xs12
              class="pb-0"
            >
              <div class="caption font-weight-medium grey--text text--darken-2 mb-1">
                Date/Time
              </div>
              <v-select
                v-model="selectedDatePreset"
                :items="dateRanges"
                item-text="text"
                item-value="value"
                prepend-inner-icon="schedule"
                solo
                flat
                hide-details
                class="date-select-box"
                @change="onDatePresetChange"
              />
            </v-flex>

            <template v-if="showCustomDateRange">
              <v-flex
                xs7
                class="pb-0 pr-1"
              >
                <v-text-field
                  v-model="period.startDate"
                  label="Start Date"
                  type="date"
                  outline
                  hide-details
                />
              </v-flex>
              <v-flex
                xs5
                class="pb-0 pl-1"
              >
                <v-text-field
                  v-model="period.startTime"
                  label="Time"
                  type="time"
                  outline
                  hide-details
                />
              </v-flex>
              <v-flex
                xs7
                class="pb-0 pr-1"
              >
                <v-text-field
                  v-model="period.endDate"
                  label="End Date"
                  type="date"
                  outline
                  hide-details
                />
              </v-flex>
              <v-flex
                xs5
                class="pb-0 pl-1"
              >
                <v-text-field
                  v-model="period.endTime"
                  label="Time"
                  type="time"
                  outline
                  hide-details
                />
              </v-flex>
            </template>
          </v-layout>
        </v-container>

        <v-card-actions class="px-3 pt-1 pb-3">
          <v-btn
            v-if="showCustomDateRange"
            small
            color="primary"
            depressed
            @click="applyCustomDateRange"
          >
            APPLY
          </v-btn>
          <v-spacer />
          <v-btn
            flat
            color="#1976D2"
            class="font-weight-bold"
            @click="resetFilters"
          >
            RESET
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-navigation-drawer>
  </div>
</template>

<script>
import moment from 'moment'
import utils from '@/common/utils'
import IncidentsApi from '@/services/api/incident.service'

const DEFAULT_STATUSES = ['open', 'ack']

export default {
  name: 'Incidents',
  data: () => ({
    nowTick: Date.now(),
    tickTimer: null,
    searchDebounce: null,
    searchText: '',
    sidesheet: false,
    selectedDatePreset: 'latest',
    showCustomDateRange: false,
    period: {
      startDate: '',
      startTime: '00:00',
      endDate: '',
      endTime: '23:59'
    },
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
    statusItems: ['open', 'ack', 'shelved', 'closed'],
    dateRanges: [
      { text: 'Latest', value: 'latest', range: [null, null] },
      { text: 'Last 1 hour', value: '1h', range: [-3600, null] },
      { text: 'Last 6 hours', value: '6h', range: [-21600, null] },
      { text: 'Last 24 hours', value: '24h', range: [-86400, null] },
      { text: 'Last 7 days', value: '7d', range: [-604800, null] },
      { text: 'Custom', value: 'custom', range: [0, 0] }
    ],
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
      { text: 'Status', value: 'status', width: '130px' },
      { text: 'Severity', value: 'severity', width: '100px' },
      { text: 'Last Received', value: 'lastReceiveTime', width: '125px' },
      { text: 'Duration', value: 'createTime', width: '95px' },
      { text: 'Last Updated', value: 'updateTime', width: '125px' },
      { text: 'Title', value: 'title' },
      { text: 'Alerts', value: 'alertCount', width: '85px' },
      { text: 'Assignee', value: 'assignee', width: '140px' },
      { text: 'Actions', value: 'actions', sortable: false, width: '120px' }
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
    hasActiveFilter() {
      const f = this.$store.state.incidents.filter
      const st = Array.isArray(f.status) ? f.status.slice().sort().join(',') : ''
      const def = DEFAULT_STATUSES.slice().sort().join(',')
      const hasDate = f.dateRange && (f.dateRange[0] !== null || f.dateRange[1] !== null)
      return Boolean(f.q || f.assignee || hasDate || st !== def)
    },
    statusFilter: {
      get() {
        return this.$store.state.incidents.filter.status || []
      },
      set(val) {
        this.$store.dispatch('incidents/setFilter', { status: val })
        this.$store.dispatch('incidents/setPagination', { page: 1 })
        this.syncHash()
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
        this.syncHash()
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
        { text: 'All', value: null },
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
        const cleaned = (val || '').trim() || null
        if (cleaned !== this.$store.state.incidents.filter.q) {
          this.$store.dispatch('incidents/setFilter', { q: cleaned })
          this.$store.dispatch('incidents/setPagination', { page: 1 })
          this.syncHash()
          this.fetchIncidents()
        }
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
    this.loadFilterFromHash()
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
      } else if (this.sidesheet) {
        this.sidesheet = false
      }
    },
    loadFilterFromHash() {
      const rawHash = this.$route.hash || ''
      if (!rawHash || rawHash === '#') return
      const parsed = utils.fromHash(rawHash)
      const update = {}
      if (parsed.text !== undefined) {
        update.q = parsed.text || null
      }
      if (parsed.status !== undefined) {
        update.status = parsed.status ? parsed.status.split(',').filter(Boolean) : []
      }
      if (parsed.assignee !== undefined) {
        update.assignee = parsed.assignee || null
      }
      if (parsed.dateRange) {
        const parts = parsed.dateRange.split(',').map(n => (n ? parseInt(n, 10) : null))
        update.dateRange = [parts[0] || null, parts[1] || null]
        const preset = this.dateRanges.find(d => d.range[0] === update.dateRange[0] && d.range[1] === update.dateRange[1])
        if (preset) {
          this.selectedDatePreset = preset.value
          this.showCustomDateRange = preset.value === 'custom'
        } else if (update.dateRange[0] > 0) {
          this.selectedDatePreset = 'custom'
          this.showCustomDateRange = true
          const t1 = moment.unix(update.dateRange[0])
          const t2 = update.dateRange[1] ? moment.unix(update.dateRange[1]) : moment()
          this.period = {
            startDate: t1.format('YYYY-MM-DD'),
            startTime: t1.format('HH:mm'),
            endDate: t2.format('YYYY-MM-DD'),
            endTime: t2.format('HH:mm')
          }
        }
      }
      if (Object.keys(update).length) {
        this.$store.dispatch('incidents/setFilter', update)
      }
    },
    syncHash() {
      const f = this.$store.state.incidents.filter
      const obj = {
        text: f.q || null,
        status: f.status && f.status.length ? f.status.join(',') : null,
        assignee: f.assignee || null,
        dateRange: f.dateRange && (f.dateRange[0] !== null || f.dateRange[1] !== null)
          ? f.dateRange.map(v => (v === null ? '' : v)).join(',')
          : null
      }
      const hashStr = utils.toHash(obj)
      const target = hashStr ? `#${hashStr}` : this.$route.path
      if (window.location.hash !== (hashStr ? `#${hashStr}` : '')) {
        window.history.replaceState(null, null, hashStr ? `${this.$route.path}#${hashStr}` : this.$route.path)
      }
      return target
    },
    fetchIncidents() {
      return this.$store.dispatch('incidents/getIncidents').catch(() => {})
    },
    applySearch() {
      if (this.searchDebounce) clearTimeout(this.searchDebounce)
      this.$store.dispatch('incidents/setFilter', { q: (this.searchText || '').trim() || null })
      this.$store.dispatch('incidents/setPagination', { page: 1 })
      this.syncHash()
      this.fetchIncidents()
    },
    clearSearch() {
      this.searchText = ''
      this.applySearch()
    },
    removeStatusChip(item) {
      this.statusFilter = (this.statusFilter || []).filter(s => s !== item)
    },
    onDatePresetChange(val) {
      const opt = this.dateRanges.find(d => d.value === val)
      if (!opt) return
      if (val === 'custom') {
        const now = moment()
        const dayAgo = moment().subtract(1, 'day')
        this.period = {
          startDate: dayAgo.format('YYYY-MM-DD'),
          startTime: dayAgo.format('HH:mm'),
          endDate: now.format('YYYY-MM-DD'),
          endTime: now.format('HH:mm')
        }
        this.showCustomDateRange = true
      } else {
        this.showCustomDateRange = false
        this.$store.dispatch('incidents/setFilter', { dateRange: [...opt.range] })
        this.$store.dispatch('incidents/setPagination', { page: 1 })
        this.syncHash()
        this.fetchIncidents()
      }
    },
    applyCustomDateRange() {
      const fromTs = this.period.startDate
        ? Math.floor(new Date(`${this.period.startDate} ${this.period.startTime || '00:00'}`).getTime() / 1000)
        : null
      const toTs = this.period.endDate
        ? Math.floor(new Date(`${this.period.endDate} ${this.period.endTime || '23:59'}`).getTime() / 1000)
        : null
      this.$store.dispatch('incidents/setFilter', { dateRange: [fromTs, toTs] })
      this.$store.dispatch('incidents/setPagination', { page: 1 })
      this.syncHash()
      this.fetchIncidents()
    },
    resetFilters() {
      if (this.searchDebounce) clearTimeout(this.searchDebounce)
      this.searchText = ''
      this.selectedDatePreset = 'latest'
      this.showCustomDateRange = false
      this.$store.dispatch('incidents/resetFilter')
      this.$store.dispatch('incidents/setPagination', { page: 1 })
      this.syncHash()
      this.fetchIncidents()
    },
    latestNoteObj(incident) {
      if (!incident.notes || !incident.notes.length) return null
      return incident.notes[incident.notes.length - 1]
    },
    latestNoteBody(incident) {
      const last = this.latestNoteObj(incident)
      if (!last) return ''
      const user = last.user ? `${last.user}: ` : ''
      return `${user}${last.text}`
    },
    latestNoteAgo(incident) {
      const last = this.latestNoteObj(incident)
      if (!last || !last.createTime) return ''
      return moment.utc(last.createTime).fromNow()
    },
    latestNoteText(incident) {
      const body = this.latestNoteBody(incident)
      const ago = this.latestNoteAgo(incident)
      return ago ? `${body} (${ago})` : body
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
.incidents-page {
  position: relative;
  min-height: calc(100vh - 70px);
}

.incidents-card {
  background-color: #FFFFFF;
}

.incidents-topbar {
  display: flex;
  align-items: center;
  background-color: #FFFFFF;
}

.add-incident-btn {
  background-color: #1976D2 !important;
  color: #FFFFFF !important;
  font-size: 13px !important;
  font-weight: 500 !important;
  letter-spacing: 0.04em !important;
}

.owner-select {
  max-width: 220px;
  font-size: 13px;
  color: #424242;
}

.owner-select >>> input,
.owner-select >>> .v-select__selection,
.owner-select >>> .v-label {
  font-size: 13px !important;
  color: #424242 !important;
}

.incident-table >>> .v-table {
  background-color: #FFFFFF;
}

.incident-table >>> .v-table thead th,
.incident-table >>> .v-data-table-header th {
  color: #111827 !important;
  font-size: 13.5px !important;
  font-weight: 700 !important;
  letter-spacing: 0.01em !important;
  text-transform: none !important;
}

.incident-table >>> .v-table thead th.column.sortable .v-icon,
.incident-table >>> .v-table thead th.column.sortable:hover .v-icon,
.incident-table >>> .v-table thead th.column.sortable.active .v-icon,
.incident-table >>> .v-table thead th.column.sortable.asc .v-icon,
.incident-table >>> .v-table thead th.column.sortable.desc .v-icon,
.incident-table >>> .v-data-table-header th.sortable .v-icon {
  color: #111827 !important;
  opacity: 1 !important;
}

.incident-table >>> .v-table tbody tr.incident-row {
  background-color: #FFFFFF !important;
  color: #212121 !important;
  cursor: pointer;
}

.incident-table >>> .v-table tbody tr.incident-row:hover {
  background-color: #F9FAFB !important;
}

.incident-table >>> .v-table tbody td {
  vertical-align: middle;
  border-bottom: 1px solid #E5E7EB !important;
  color: #212121;
  font-size: 13px;
  font-weight: 400;
}

.inc-meta-cell {
  font-size: 13px;
  font-weight: 400;
  color: #212121;
}

.status-sev-cell {
  vertical-align: top !important;
  padding-top: 10px !important;
  padding-bottom: 10px !important;
}

.badge-stack {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
}

.inc-status-pill {
  display: inline-block;
  height: 20px;
  line-height: 20px;
  padding: 0 8px;
  border-radius: 3px;
  font-size: 11px;
  font-weight: 700 !important;
  letter-spacing: 0.02em;
  color: #FFFFFF !important;
  text-transform: capitalize;
}

.inc-status-open {
  background-color: #DC2626;
}

.inc-status-ack {
  background-color: #D97706;
}

.inc-status-shelved {
  background-color: #0284C7;
}

.inc-status-closed {
  background-color: #16A34A;
}

.latest-note-line {
  display: inline-flex;
  align-items: center;
  max-width: 260px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.latest-note-body {
  font-size: 12.5px;
  font-weight: 400;
  color: #424242;
}

.latest-note-ago {
  font-size: 12px;
  font-weight: 400;
  color: #9E9E9E;
}

.incident-title-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
}

.incident-title-text {
  color: #212121;
  font-weight: 400;
  font-size: 13.5px;
  line-height: 1.45;
}

.incident-tags-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
}

.incident-tags-label {
  font-size: 12px;
  color: #757575;
  font-weight: 400;
}

.incident-tag-chip {
  display: inline-block;
  background-color: #E0E0E0;
  color: #424242;
  font-size: 11px;
  font-weight: 500;
  line-height: 16px;
  padding: 1px 8px;
  border-radius: 10px;
  white-space: nowrap;
}

.alerts-count-link {
  color: #212121;
  font-size: 13px;
  font-weight: 400;
  text-decoration: none;
}

.alerts-count-link:hover {
  text-decoration: underline;
  color: #1976D2;
}

.assignee-cell {
  color: #212121;
  font-size: 13px;
  font-weight: 400;
}

.action-icon-btn {
  color: #9E9E9E !important;
  margin: 0 !important;
}

.action-icon-btn .v-icon {
  font-size: 18px !important;
}

.action-icon-btn:hover {
  color: #424242 !important;
}

.date-select-box >>> .v-input__slot {
  background-color: #F3F4F6 !important;
  border-radius: 4px;
}

.filter-active::after {
  background-color: rgb(255, 82, 82);
  border-radius: 50%;
  box-sizing: border-box;
  content: " ";
  height: 8px;
  position: absolute;
  right: 7px;
  top: 9px;
  width: 8px;
}
</style>
