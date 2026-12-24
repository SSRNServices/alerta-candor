<template>
  <div class="incident-detail">
    <!-- Add Note Dialog -->
    <v-dialog
      v-model="noteDialog"
      max-width="500px"
      @keydown.esc="noteDialog = false"
    >
      <v-card>
        <v-card-title class="headline">
          Add Note
        </v-card-title>
        <v-card-text>
          <v-textarea
            v-model.trim="newNoteText"
            label="Note *"
            rows="3"
            outline
            autofocus
          />
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn
            flat
            @click="noteDialog = false"
          >
            {{ $t('Cancel') }}
          </v-btn>
          <v-btn
            color="primary"
            :disabled="!newNoteText"
            :loading="noteSaving"
            @click="submitNote"
          >
            SAVE NOTE
          </v-btn>
        </v-card-actions>
      </v-card>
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
            @click="confirmClose"
          >
            Close Incident
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <!-- Custom Time Range Dialog -->
    <v-dialog
      v-model="customTimeDialog"
      max-width="420px"
      @keydown.esc="customTimeDialog = false"
    >
      <v-card>
        <v-card-title class="headline">
          Custom Time Filter
        </v-card-title>
        <v-card-text>
          <v-text-field
            v-model="customFrom"
            label="From (YYYY-MM-DD HH:mm)"
            placeholder="2026-12-14 10:00"
          />
          <v-text-field
            v-model="customTo"
            label="To (YYYY-MM-DD HH:mm)"
            placeholder="2026-12-14 18:00"
          />
        </v-card-text>
        <v-card-actions>
          <v-btn
            flat
            @click="clearTimeFilter"
          >
            Reset
          </v-btn>
          <v-spacer />
          <v-btn
            flat
            @click="customTimeDialog = false"
          >
            {{ $t('Cancel') }}
          </v-btn>
          <v-btn
            color="primary"
            @click="applyCustomTime"
          >
            Apply
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <v-card flat>
      <!-- Top Action & Filter Toolbar -->
      <v-toolbar
        :color="isDark ? '#616161' : '#eeeeee'"
        dense
        flat
      >
        <v-tooltip
          bottom
          :open-delay="0"
          :close-delay="0"
        >
          <template #activator="{ on, attrs }">
            <v-btn
              icon
              v-bind="attrs"
              v-on="on"
              @click="$router.push('/incidents')"
            >
              <v-icon>arrow_back</v-icon>
            </v-btn>
          </template>
          <span>Back to Incidents</span>
        </v-tooltip>

        <v-tooltip
          bottom
          :open-delay="0"
          :close-delay="0"
        >
          <template #activator="{ on, attrs }">
            <v-btn
              icon
              v-bind="attrs"
              v-on="on"
              @click="loadIncident"
            >
              <v-icon>refresh</v-icon>
            </v-btn>
          </template>
          <span>{{ $t('Refresh') }}</span>
        </v-tooltip>

        <template v-if="incident">
          <v-tooltip
            v-if="incident.status !== 'ack'"
            bottom
            :open-delay="0"
            :close-delay="0"
          >
            <template #activator="{ on, attrs }">
              <v-btn
                icon
                v-bind="attrs"
                v-on="on"
                @click="runAction('ack', { syncAlerts: true })"
              >
                <v-icon>check</v-icon>
              </v-btn>
            </template>
            <span>{{ $t('Ack') }}</span>
          </v-tooltip>

          <v-tooltip
            v-else
            bottom
            :open-delay="0"
            :close-delay="0"
          >
            <template #activator="{ on, attrs }">
              <v-btn
                icon
                v-bind="attrs"
                v-on="on"
                @click="runAction('unack', { syncAlerts: true })"
              >
                <v-icon>undo</v-icon>
              </v-btn>
            </template>
            <span>{{ $t('Unack') }}</span>
          </v-tooltip>

          <v-tooltip
            v-if="incident.status !== 'shelved'"
            bottom
            :open-delay="0"
            :close-delay="0"
          >
            <template #activator="{ on, attrs }">
              <v-btn
                icon
                v-bind="attrs"
                v-on="on"
                @click="runAction('shelve', { syncAlerts: true })"
              >
                <v-icon>schedule</v-icon>
              </v-btn>
            </template>
            <span>{{ $t('Shelve') }}</span>
          </v-tooltip>

          <v-tooltip
            v-else
            bottom
            :open-delay="0"
            :close-delay="0"
          >
            <template #activator="{ on, attrs }">
              <v-btn
                icon
                v-bind="attrs"
                v-on="on"
                @click="runAction('unshelve', { syncAlerts: true })"
              >
                <v-icon>restore</v-icon>
              </v-btn>
            </template>
            <span>{{ $t('Unshelve') }}</span>
          </v-tooltip>

          <v-tooltip
            v-if="incident.status !== 'closed'"
            bottom
            :open-delay="0"
            :close-delay="0"
          >
            <template #activator="{ on, attrs }">
              <v-btn
                icon
                v-bind="attrs"
                v-on="on"
                @click="openCloseModal"
              >
                <v-icon>highlight_off</v-icon>
              </v-btn>
            </template>
            <span>{{ $t('Close') }}</span>
          </v-tooltip>

          <v-tooltip
            v-else
            bottom
            :open-delay="0"
            :close-delay="0"
          >
            <template #activator="{ on, attrs }">
              <v-btn
                icon
                v-bind="attrs"
                v-on="on"
                @click="runAction('open', { syncAlerts: false })"
              >
                <v-icon>lock_open</v-icon>
              </v-btn>
            </template>
            <span>Reopen</span>
          </v-tooltip>

          <v-tooltip
            bottom
            :open-delay="0"
            :close-delay="0"
          >
            <template #activator="{ on, attrs }">
              <v-btn
                icon
                v-bind="attrs"
                v-on="on"
                @click="deleteCurrent"
              >
                <v-icon>delete</v-icon>
              </v-btn>
            </template>
            <span>{{ $t('Delete') }}</span>
          </v-tooltip>

          <v-tooltip
            bottom
            :open-delay="0"
            :close-delay="0"
          >
            <template #activator="{ on, attrs }">
              <v-btn
                icon
                v-bind="attrs"
                v-on="on"
                @click="noteDialog = true"
              >
                <v-icon>mdi-note-plus-outline</v-icon>
              </v-btn>
            </template>
            <span>{{ $t('AddNote') }}</span>
          </v-tooltip>

          <v-tooltip
            bottom
            :open-delay="0"
            :close-delay="0"
          >
            <template #activator="{ on, attrs }">
              <v-btn
                icon
                v-bind="attrs"
                v-on="on"
                @click="copyIncidentCode"
              >
                <v-icon>mdi-content-copy</v-icon>
              </v-btn>
            </template>
            <span>Copy Incident ID</span>
          </v-tooltip>
        </template>

        <v-spacer />

        <!-- Time Filter Pills -->
        <div class="d-flex align-center mr-3">
          <v-btn
            v-for="pill in ['1H', '6H', '24H']"
            :key="pill"
            small
            depressed
            :color="timeRange === pill ? 'primary' : 'white'"
            :class="['time-pill-btn', timeRange === pill ? 'white--text' : 'grey--text text--darken-2']"
            @click="toggleTimePill(pill)"
          >
            {{ pill }}
          </v-btn>
          <v-btn
            small
            depressed
            :color="timeRange === 'CUSTOM' ? 'primary' : 'white'"
            :class="['time-pill-btn', timeRange === 'CUSTOM' ? 'white--text' : 'grey--text text--darken-2']"
            @click="customTimeDialog = true"
          >
            CUSTOM
          </v-btn>
        </div>

        <v-btn
          v-if="incident"
          outline
          small
          color="primary"
          @click="toggleEdit"
        >
          {{ editing ? 'CANCEL' : 'EDIT' }}
        </v-btn>
      </v-toolbar>

      <!-- DETAILS & HISTORY Tabs -->
      <v-tabs
        v-model="activeTab"
        color="white"
        slider-color="primary"
        grow
      >
        <v-tab href="#details">
          DETAILS
        </v-tab>
        <v-tab href="#history">
          HISTORY
        </v-tab>
      </v-tabs>

      <v-progress-linear
        v-if="isLoading"
        indeterminate
        height="3"
        class="my-0"
      />

      <v-tabs-items
        v-if="incident"
        v-model="activeTab"
      >
        <!-- DETAILS TAB -->
        <v-tab-item value="details">
          <!-- Dismissible Latest Note Blue Banner -->
          <div
            v-if="latestNote && !noteBannerDismissed"
            class="latest-note-banner pa-3 d-flex align-center justify-space-between"
          >
            <div class="d-flex align-start">
              <v-icon
                dark
                class="mr-3 mt-1"
              >
                info
              </v-icon>
              <div>
                <div class="body-2 font-weight-medium">
                  {{ latestNote.user || 'system' }} added note on {{ formatMediumDate(latestNote.createTime) }} ({{ latestNote.createTime | timeago }})
                </div>
                <div class="body-1 mt-1">
                  {{ latestNote.text }}
                </div>
              </div>
            </div>
            <div class="d-flex align-center">
              <v-btn
                outline
                small
                color="white"
                class="mr-2"
                @click="noteDialog = true"
              >
                + Add Note
              </v-btn>
              <v-tooltip
                bottom
                :open-delay="0"
                :close-delay="0"
              >
                <template #activator="{ on, attrs }">
                  <v-btn
                    icon
                    dark
                    small
                    v-bind="attrs"
                    v-on="on"
                    @click="noteBannerDismissed = true"
                  >
                    <v-icon small>
                      close
                    </v-icon>
                  </v-btn>
                </template>
                <span>Dismiss banner</span>
              </v-tooltip>
            </div>
          </div>

          <v-container
            fluid
            grid-list-md
            class="pa-3"
          >
            <!-- Incident Metadata Card -->
            <v-card class="mb-4 elevation-1">
              <v-card-text class="pa-4">
                <template v-if="!editing">
                  <v-layout
                    align-center
                    justify-space-between
                    wrap
                  >
                    <v-flex
                      xs12
                      md8
                    >
                      <div class="incident-detail-title">
                        {{ incident.title }}
                      </div>
                    </v-flex>
                    <v-flex
                      xs12
                      md4
                      class="text-md-right"
                    >
                      <span class="assignee-meta body-2 font-weight-medium grey--text text--darken-2">
                        <span
                          v-if="incident.incidentCode"
                          class="incident-code-tag"
                        >
                          {{ incident.incidentCode }}
                        </span>
                        <v-avatar
                          size="24"
                          color="indigo"
                          class="white--text caption font-weight-bold"
                        >
                          {{ assigneeInitials }}
                        </v-avatar>
                        <span>{{ incident.assignee || 'Unassigned' }}</span>
                      </span>
                    </v-flex>
                  </v-layout>

                  <div class="incident-badges-row mb-3">
                    <span :class="['incident-pill', 'incident-pill--status', 'incident-pill--status-' + (incident.status || 'open').toLowerCase()]">
                      {{ incident.status | capitalize }}
                    </span>
                    <span :class="['incident-pill', 'incident-pill--sev-' + (incident.severity || 'indeterminate').toLowerCase()]">
                      {{ incident.severity | capitalize }}
                    </span>
                  </div>

                  <div class="timestamp-stack body-2 grey--text text--darken-2 mb-3">
                    <div>
                      <strong>Created at:</strong> {{ formatMediumDate(incident.createTime) }}
                    </div>
                    <div>
                      <strong>Updated at:</strong> {{ formatMediumDate(incident.updateTime) }}
                    </div>
                    <div>
                      <strong>Last Receive Time:</strong> {{ formatMediumDate(incident.lastReceiveTime) }}
                    </div>
                  </div>

                  <div class="tags-outlined-box pa-2">
                    <div class="caption grey--text text--darken-1 mb-1">
                      Tags
                    </div>
                    <div v-if="incident.tags && incident.tags.length">
                      <v-chip
                        v-for="tag in incident.tags"
                        :key="tag"
                        small
                        label
                        class="mr-1 my-1"
                      >
                        <v-icon
                          left
                          small
                        >
                          label
                        </v-icon>
                        {{ tag }}
                      </v-chip>
                    </div>
                    <div
                      v-else
                      class="caption grey--text"
                    >
                      No tags assigned
                    </div>
                  </div>
                </template>

                <!-- Inline Edit Mode -->
                <template v-else>
                  <v-layout
                    row
                    wrap
                  >
                    <v-flex xs12>
                      <v-text-field
                        v-model.trim="editTitle"
                        label="Incident Title *"
                        required
                      />
                    </v-flex>
                    <v-flex
                      xs12
                      sm6
                    >
                      <v-select
                        v-model="editSeverity"
                        :items="editSeverities"
                        label="Severity"
                      />
                    </v-flex>
                    <v-flex
                      xs12
                      sm6
                    >
                      <v-combobox
                        v-model="editAssignee"
                        :items="ownerOptions"
                        label="Assignee"
                        clearable
                      />
                    </v-flex>
                    <v-flex xs12>
                      <v-combobox
                        v-model="editTags"
                        label="Tags"
                        multiple
                        chips
                        deletable-chips
                      />
                    </v-flex>
                    <v-flex
                      xs12
                      class="text-xs-right"
                    >
                      <v-btn
                        flat
                        @click="cancelEdit"
                      >
                        CANCEL
                      </v-btn>
                      <v-btn
                        color="primary"
                        :disabled="!editTitle"
                        :loading="savingEdit"
                        @click="saveEdit"
                      >
                        SAVE
                      </v-btn>
                    </v-flex>
                  </v-layout>
                </template>
              </v-card-text>
            </v-card>

            <!-- Linked Alerts Sub-Table -->
            <v-card class="elevation-1">
              <v-data-table
                v-model="selectedAlerts"
                :headers="alertHeaders"
                :items="filteredLinkedAlerts"
                item-key="id"
                select-all
                hide-actions
                class="alert-table comfortable"
              >
                <template
                  slot="items"
                  slot-scope="props"
                >
                  <tr
                    :style="{ 'background-color': severityColor(props.item.severity), color: '#1A1A1A' }"
                    class="hover-lighten"
                    style="cursor: pointer"
                    @click="openAlert(props.item)"
                  >
                    <td
                      class="text-no-wrap select-cell"
                      @click.stop
                    >
                      <v-checkbox
                        v-model="props.selected"
                        hide-details
                        color="primary"
                        class="select-box select-box--light-bg"
                        :ripple="false"
                        @click.stop
                      />
                    </td>
                    <td class="text-no-wrap">
                      <span :class="['alerta-severity-badge', 'alerta-severity-' + (props.item.severity || 'indeterminate').toLowerCase()]">
                        {{ props.item.severity | capitalize }}
                      </span>
                    </td>
                    <td class="text-no-wrap">
                      <span :class="['alerta-status-badge', 'alerta-status-' + (props.item.status || 'open').toLowerCase()]">
                        {{ props.item.status | capitalize }}
                      </span>
                    </td>
                    <td class="text-no-wrap">
                      {{ formatMediumDate(props.item.createTime) }}
                    </td>
                    <td class="text-no-wrap">
                      {{ formatAlertDuration(props.item) }}
                    </td>
                    <td class="text-no-wrap">
                      {{ props.item.duplicateCount || 0 }}
                    </td>
                    <td class="text-no-wrap">
                      <span
                        v-for="tag in (props.item.tags || [])"
                        :key="tag"
                        class="alert-tag-pill"
                        :style="{ backgroundColor: getTagColor(tag) }"
                      >{{ tag }}</span>
                    </td>
                    <td class="text-no-wrap">
                      {{ props.item.environment }}
                    </td>
                    <td class="text-no-wrap">
                      {{ (props.item.service || []).join(', ') }}
                    </td>
                    <td class="text-no-wrap">
                      {{ props.item.resource }}
                    </td>
                    <td class="text-no-wrap">
                      {{ props.item.event }}
                    </td>
                    <td style="max-width: 280px">
                      <div class="text-truncate">
                        {{ props.item.text }}
                      </div>
                    </td>
                    <td class="text-no-wrap">
                      {{ props.item.value }}
                    </td>
                  </tr>
                </template>
                <template slot="no-data">
                  <div class="text-xs-center pa-4">
                    No alerts linked to this incident{{ timeRange ? ' in the selected time window' : '' }}.
                  </div>
                </template>
              </v-data-table>

              <v-divider />
              <v-card-actions class="pa-3">
                <v-btn
                  color="error"
                  depressed
                  :disabled="selectedAlerts.length === 0"
                  :loading="removingAlerts"
                  @click="removeSelectedAlerts"
                >
                  REMOVE
                </v-btn>
                <span
                  v-if="selectedAlerts.length > 0"
                  class="caption grey--text text--darken-1 ml-3"
                >
                  {{ selectedAlerts.length }} alert(s) selected
                </span>
              </v-card-actions>
            </v-card>
          </v-container>
        </v-tab-item>

        <!-- HISTORY TAB -->
        <v-tab-item value="history">
          <v-container
            fluid
            class="pa-3"
          >
            <v-card class="elevation-1">
              <v-data-table
                :headers="historyHeaders"
                :items="reversedHistory"
                hide-actions
              >
                <template
                  slot="items"
                  slot-scope="props"
                >
                  <tr>
                    <td class="text-no-wrap">
                      {{ formatMediumDate(props.item.updateTime) }}
                    </td>
                    <td class="text-no-wrap">
                      <v-chip
                        small
                        label
                      >
                        {{ props.item.type | capitalize }}
                      </v-chip>
                    </td>
                    <td class="text-no-wrap">
                      <span
                        v-if="props.item.severity"
                        :class="['alerta-severity-badge', 'alerta-severity-' + props.item.severity.toLowerCase()]"
                      >
                        {{ props.item.severity | capitalize }}
                      </span>
                    </td>
                    <td class="text-no-wrap">
                      {{ props.item.status | capitalize }}
                    </td>
                    <td class="text-no-wrap">
                      {{ props.item.user || 'system' }}
                    </td>
                    <td>{{ props.item.text }}</td>
                  </tr>
                </template>
                <template slot="no-data">
                  <div class="text-xs-center pa-4">
                    No history events recorded.
                  </div>
                </template>
              </v-data-table>
            </v-card>
          </v-container>
        </v-tab-item>
      </v-tabs-items>
    </v-card>
  </div>
</template>

<script>
import moment from 'moment'

export default {
  name: 'IncidentDetail',
  props: {
    id: {
      type: String,
      required: true
    }
  },
  data: () => ({
    activeTab: 'details',
    editing: false,
    savingEdit: false,
    editTitle: '',
    editSeverity: 'major',
    editAssignee: null,
    editTags: [],
    noteDialog: false,
    newNoteText: '',
    noteSaving: false,
    noteBannerDismissed: false,
    closeDialog: false,
    closeNote: '',
    closeLinkedAlerts: true,
    timeRange: null,
    customTimeDialog: false,
    customFrom: '',
    customTo: '',
    selectedAlerts: [],
    removingAlerts: false,
    editSeverities: [
      'critical',
      'major',
      'minor',
      'warning',
      'normal'
    ],
    alertHeaders: [
      { text: 'Severity', value: 'severity' },
      { text: 'Status', value: 'status' },
      { text: 'Create Time', value: 'createTime' },
      { text: 'Duration', value: 'receiveTime' },
      { text: 'Dupl.', value: 'duplicateCount' },
      { text: 'Tags', value: 'tags', sortable: false },
      { text: 'Environment', value: 'environment' },
      { text: 'Service', value: 'service' },
      { text: 'Resource', value: 'resource' },
      { text: 'Event', value: 'event' },
      { text: 'Description', value: 'text' },
      { text: 'Value', value: 'value' }
    ],
    historyHeaders: [
      { text: 'Time', value: 'updateTime', sortable: false },
      { text: 'Event / Action', value: 'type', sortable: false },
      { text: 'Severity', value: 'severity', sortable: false },
      { text: 'Status', value: 'status', sortable: false },
      { text: 'User', value: 'user', sortable: false },
      { text: 'Details / Note', value: 'text', sortable: false }
    ]
  }),
  computed: {
    isDark() {
      return this.$store.getters.getPreference('isDark')
    },
    isLoading() {
      return this.$store.state.incidents.isLoading
    },
    incident() {
      return this.$store.state.incidents.incident
    },
    linkedAlerts() {
      return this.$store.state.incidents.incidentAlerts || []
    },
    filteredLinkedAlerts() {
      if (!this.timeRange) {
        return this.linkedAlerts
      }
      const now = moment()
      if (this.timeRange === '1H' || this.timeRange === '6H' || this.timeRange === '24H') {
        const hours = parseInt(this.timeRange.replace('H', ''), 10)
        const cutoff = now.clone().subtract(hours, 'hours')
        return this.linkedAlerts.filter(a => {
          const ts = a.lastReceiveTime || a.createTime
          return ts ? moment.utc(ts).local().isSameOrAfter(cutoff) : true
        })
      }
      if (this.timeRange === 'CUSTOM') {
        const fromM = this.customFrom ? moment(this.customFrom) : null
        const toM = this.customTo ? moment(this.customTo) : null
        return this.linkedAlerts.filter(a => {
          const ts = moment.utc(a.lastReceiveTime || a.createTime).local()
          if (fromM && fromM.isValid() && ts.isBefore(fromM)) return false
          if (toM && toM.isValid() && ts.isAfter(toM)) return false
          return true
        })
      }
      return this.linkedAlerts
    },
    latestNote() {
      const notes = (this.incident && this.incident.notes) || []
      return notes.length ? notes[notes.length - 1] : null
    },
    reversedHistory() {
      return [...((this.incident && this.incident.history) || [])].reverse()
    },
    ownerOptions() {
      const users = (this.$store.state.users && this.$store.state.users.users) || []
      const fromUsers = users.map(u => u.email || u.login).filter(Boolean)
      const current = this.$store.getters['auth/getUsername']
      return Array.from(new Set([...fromUsers, ...(current ? [current] : [])]))
    },
    assigneeInitials() {
      const name = (this.incident && this.incident.assignee) || 'U'
      return name.slice(0, 1).toUpperCase()
    }
  },
  watch: {
    incident: {
      handler(val) {
        if (val) {
          this.syncEditFields(val)
        }
      },
      immediate: true
    },
    id() {
      this.selectedAlerts = []
      this.noteBannerDismissed = false
      this.loadIncident()
    }
  },
  created() {
    this.loadIncident()
    if (this.$store.getters['auth/isAdmin']) {
      this.$store.dispatch('users/getUsers').catch(() => {})
      this.$store.dispatch('tags/getTags').catch(() => {})
    }
    window.addEventListener('keydown', this.handleEscape)
  },
  beforeDestroy() {
    window.removeEventListener('keydown', this.handleEscape)
  },
  methods: {
    handleEscape(e) {
      if (e.key !== 'Escape') return
      if (this.customTimeDialog) {
        this.customTimeDialog = false
      } else if (this.closeDialog) {
        this.closeDialog = false
      } else if (this.noteDialog) {
        this.noteDialog = false
      }
    },
    getTagColor(tag) {
      const map = this.$store.getters['tags/tagMap'] || {}
      const meta = tag ? map[String(tag).toLowerCase()] : null
      return (meta && meta.color) ? meta.color : '#9E9E9E'
    },
    loadIncident() {
      return this.$store.dispatch('incidents/getIncident', this.id).catch(() => {})
    },
    syncEditFields(val) {
      this.editTitle = val.title
      this.editSeverity = val.severity
      this.editAssignee = val.assignee
      this.editTags = [...(val.tags || [])]
    },
    toggleEdit() {
      if (this.editing) {
        this.cancelEdit()
      } else {
        if (this.incident) this.syncEditFields(this.incident)
        this.editing = true
      }
    },
    cancelEdit() {
      this.editing = false
      if (this.incident) this.syncEditFields(this.incident)
    },
    saveEdit() {
      if (!this.incident || !this.editTitle) return
      this.savingEdit = true
      this.$store
        .dispatch('incidents/updateIncident', [
          this.incident.id,
          {
            title: this.editTitle,
            severity: this.editSeverity,
            assignee: this.editAssignee || null,
            tags: this.editTags
          }
        ])
        .then(() => {
          this.editing = false
          this.$store.dispatch('notifications/success', 'Incident updated')
        })
        .finally(() => {
          this.savingEdit = false
        })
    },
    formatMediumDate(value) {
      if (!value) return '-'
      return moment.utc(String(value)).local().format('ddd D MMM HH:mm')
    },
    formatAlertDuration(alert) {
      const start = alert.receiveTime || alert.createTime
      if (!start) return '0:00:00'
      const diffSec = Math.max(0, moment().diff(moment.utc(start), 'seconds'))
      const hours = Math.floor(diffSec / 3600)
      const mins = String(Math.floor((diffSec % 3600) / 60)).padStart(2, '0')
      const secs = String(diffSec % 60).padStart(2, '0')
      return `${hours}:${mins}:${secs}`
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
    statusChipColor(status) {
      if (status === 'open') return 'red darken-1'
      if (status === 'ack') return 'amber darken-2'
      if (status === 'shelved') return 'blue darken-1'
      if (status === 'closed') return 'green darken-1'
      return 'grey'
    },
    runAction(action, extra = {}) {
      if (!this.incident) return
      this.$store.dispatch('incidents/actionIncident', [
        this.incident.id,
        { action, ...extra }
      ])
    },
    openCloseModal() {
      this.closeNote = ''
      this.closeLinkedAlerts = true
      this.closeDialog = true
    },
    confirmClose() {
      if (!this.incident) return
      this.$store
        .dispatch('incidents/actionIncident', [
          this.incident.id,
          {
            action: 'close',
            text: this.closeNote,
            closeAlerts: this.closeLinkedAlerts
          }
        ])
        .then(() => {
          this.closeDialog = false
          this.closeNote = ''
        })
    },
    submitNote() {
      if (!this.incident || !this.newNoteText) return
      this.noteSaving = true
      this.$store
        .dispatch('incidents/addNote', [this.incident.id, this.newNoteText])
        .then(() => {
          this.newNoteText = ''
          this.noteDialog = false
          this.noteBannerDismissed = false
        })
        .finally(() => {
          this.noteSaving = false
        })
    },
    copyIncidentCode() {
      if (!this.incident) return
      const text = this.incident.incidentCode || this.incident.id
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).catch(() => {})
      } else {
        const el = document.createElement('textarea')
        el.value = text
        document.body.appendChild(el)
        el.select()
        document.execCommand('copy')
        document.body.removeChild(el)
      }
      this.$store.dispatch('notifications/success', 'Copied')
    },
    deleteCurrent() {
      if (!this.incident) return
      if (confirm(`Delete incident "${this.incident.title}"? Linked alerts will be unlinked.`)) {
        this.$store.dispatch('incidents/deleteIncident', this.incident.id).then(() => {
          this.$router.push('/incidents')
        })
      }
    },
    toggleTimePill(pill) {
      this.timeRange = this.timeRange === pill ? null : pill
    },
    applyCustomTime() {
      this.timeRange = 'CUSTOM'
      this.customTimeDialog = false
    },
    clearTimeFilter() {
      this.timeRange = null
      this.customFrom = ''
      this.customTo = ''
      this.customTimeDialog = false
    },
    openAlert(alert) {
      if (!this.selectedAlerts.length) {
        this.$router.push({ path: `/alert/${alert.id}` })
      }
    },
    removeSelectedAlerts() {
      if (!this.incident || !this.selectedAlerts.length) return
      this.removingAlerts = true
      const alertIds = this.selectedAlerts.map(a => a.id)
      this.$store
        .dispatch('incidents/removeAlerts', [this.incident.id, alertIds])
        .then(() => {
          this.selectedAlerts = []
        })
        .finally(() => {
          this.removingAlerts = false
        })
    }
  }
}
</script>

<style scoped>
.latest-note-banner {
  background-color: #1976D2;
  color: #FFFFFF;
}

.incident-detail-title {
  font-size: 18px;
  font-weight: 400;
  color: #1F2937;
  line-height: 1.35;
}

.assignee-meta {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.incident-code-tag {
  display: inline-block;
  font-family: monospace;
  font-size: 12px;
  font-weight: 600;
  background-color: #E5E7EB;
  color: #4B5563;
  padding: 2px 6px;
  border-radius: 3px;
  vertical-align: middle;
}

.incident-badges-row {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-top: 6px;
  width: auto;
}

.incident-pill {
  display: inline-flex !important;
  align-items: center;
  flex: 0 0 auto !important;
  width: auto !important;
  height: 20px;
  line-height: 20px;
  padding: 0 8px;
  font-size: 11px;
  font-weight: 600;
  border-radius: 3px;
  text-transform: capitalize;
  letter-spacing: 0.2px;
  white-space: nowrap;
}

.incident-pill--status {
  background-color: #9CA3AF !important;
  color: #FFFFFF !important;
}

.incident-pill--status-closed {
  background-color: #6B7280 !important;
  color: #FFFFFF !important;
}

.incident-pill--sev-critical {
  background-color: #D32F2F !important;
  color: #FFFFFF !important;
}

.incident-pill--sev-major {
  background-color: #F59E0B !important;
  color: #FFFFFF !important;
}

.incident-pill--sev-warning {
  background-color: #3B82F6 !important;
  color: #FFFFFF !important;
}

.incident-pill--sev-minor {
  background-color: #EAB308 !important;
  color: #1A1A1A !important;
}

.incident-pill--sev-normal,
.incident-pill--sev-cleared,
.incident-pill--sev-ok {
  background-color: #16A34A !important;
  color: #FFFFFF !important;
}

.incident-pill--sev-indeterminate,
.incident-pill--sev-unknown {
  background-color: #9E9E9E !important;
  color: #FFFFFF !important;
}

.timestamp-stack > div {
  line-height: 1.6;
}

.tags-outlined-box {
  border: 1px solid #D1D5DB;
  border-radius: 4px;
}

.alert-tag-pill {
  display: inline-block;
  height: 20px;
  line-height: 20px;
  padding: 0 7px;
  margin: 1px 3px 1px 0;
  border-radius: 3px;
  font-size: 11px;
  font-weight: 500;
  color: #FFFFFF;
  background-color: #9E9E9E;
  white-space: nowrap;
}

.time-pill-btn {
  min-width: 44px;
  margin: 0 2px;
  font-size: 12px;
  font-weight: 600;
}
</style>
