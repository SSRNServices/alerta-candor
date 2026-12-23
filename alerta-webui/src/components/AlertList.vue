<template>
  <div>
    <v-data-table
      v-model="selected"
      :headers="customHeaders"
      :items="alerts"
      item-key="id"
      :pagination.sync="pagination"
      :total-items="pagination.totalItems"
      :rows-per-page-items="pagination.rowsPerPageItems"
      :loading="isSearching"
      class="alert-table"
      :class="[ displayDensity ]"
      :style="columnWidths"
      sort-icon="arrow_drop_down"
      select-all
    >
      <template
        slot="items"
        slot-scope="props"
      >
        <tr
          :style="{ 'background-color': rowColor(props.item), color: rowTextColor(props.item) }"
          :class="['hover-lighten', rowClass(props.item)]"
          @click="selectItem(props.item)"
        >
          <td
            class="text-no-wrap select-cell"
            :style="fontStyle"
            @click.stop
          >
            <v-checkbox
              v-model="props.selected"
              hide-details
              :dark="isDarkRowBg(props.item)"
              :color="isDarkRowBg(props.item) ? 'white' : 'grey darken-4'"
              :class="[
                'select-box',
                isDarkRowBg(props.item) ? 'select-box--dark-bg' : 'select-box--light-bg'
              ]"
              :ripple="false"
              @click.stop
            />
          </td>
          <td
            v-for="col in displayColumns"
            :key="col"
            :class="['text-no-wrap', textColor(props.item)]"
            :style="[fontStyle, { color: rowTextColor(props.item) }]"
          >
            <span
              v-if="col == 'id'"
            >
              {{ props.item.id | shortId }}
            </span>
            <span
              v-if="col == 'resource'"
            >
              {{ props.item.resource }}
            </span>
            <span
              v-if="col == 'event'"
            >
              {{ props.item.event }}
            </span>
            <span
              v-if="col == 'environment'"
            >
              {{ props.item.environment }}
            </span>
            <span
              v-if="col == 'severity'"
            >
              <span
                :class="['label', 'label-' + props.item.severity.toLowerCase()]"
              >
                {{ props.item.severity | capitalize }}
              </span>
            </span>
            <span
              v-if="col == 'incident'"
              class="incident-cell"
            >
              <v-tooltip
                v-if="props.item.incidentId || props.item.incident"
                top
                :open-delay="0"
                :close-delay="0"
              >
                <template #activator="{ on }">
                  <button
                    type="button"
                    class="incident-badge-btn"
                    v-on="on"
                    @click.stop="$router.push('/incidents/' + (props.item.incidentId || props.item.incident))"
                  >
                    <v-icon class="incident-badge-icon">
                      mdi-group
                    </v-icon>
                    <span class="incident-badge-code">
                      {{ props.item.incidentCode || String(props.item.incidentId || props.item.incident).slice(0, 8).toLowerCase() }}
                    </span>
                  </button>
                </template>
                <span>{{ props.item.incidentTitle || props.item.incidentCode || props.item.incidentId || props.item.incident }}</span>
              </v-tooltip>
            </span>
            <span
              v-if="col == 'correlate'"
            >
              {{ props.item.correlate.join(', ') }}
            </span>
            <span
              v-if="col == 'status'"
            >
              <span
                class="label label-status"
              >
                {{ props.item.status | capitalize }}
              </span>
              <span
                v-if="showNotesIcon"
              >
                <span
                  v-if="lastNote(props.item)"
                  class="pl-2"
                >
                  <v-tooltip
                    bottom
                    :open-delay="0"
                    :close-delay="0"
                  >
                    <template #activator="{ on, attrs }">
                      <v-icon
                        v-bind="attrs"
                        small
                        v-on="on"
                      >text_snippet</v-icon>
                    </template>
                    <span>{{ lastNote(props.item) }}</span>
                  </v-tooltip>
                </span>
              </span>
            </span>
            <span
              v-if="col == 'service'"
            >
              {{ props.item.service.join(', ') }}
            </span>
            <span
              v-if="col == 'group'"
            >
              {{ props.item.group }}
            </span>
            <span
              v-if="col == 'value'"
            >
              <div class="fixed-table">
                <div class="text-truncate">
                  <span v-html="props.item.value" />
                </div>
              </div>
            </span>
            <span
              v-if="col == 'text'"
            >
              <div class="fixed-table">
                <div class="text-truncate">
                  <span v-html="props.item.text" />
                </div>
              </div>
            </span>
            <span
              v-if="col == 'tags'"
              class="candor-tags-cell"
            >
              <v-tooltip
                v-for="tag in props.item.tags"
                :key="tag"
                top
                :open-delay="100"
                :close-delay="0"
              >
                <template #activator="{ on }">
                  <span
                    class="candor-tag-pill"
                    :style="{ backgroundColor: getTagColor(tag) }"
                    v-on="on"
                    @click.stop="filterByTag(tag)"
                  >{{ tag }}</span>
                </template>
                <span>{{ getTagTooltip(tag) }}</span>
              </v-tooltip>
            </span>
            <span
              v-if="props.item.attributes.hasOwnProperty(col)"
            >
              <span v-html="props.item.attributes[col]" />
            </span>
            <span
              v-if="col == 'origin'"
            >
              {{ props.item.origin }}
            </span>
            <span
              v-if="col == 'type'"
            >
              <span
                class="label"
                :style="fontStyle"
              >
                {{ props.item.type | splitCaps }}
              </span>
            </span>
            <span
              v-if="col == 'createTime'"
            >
              <date-time
                :value="props.item.createTime"
                format="mediumDate"
              />
            </span>
            <span
              v-if="col == 'timeout'"
            >
              {{ props.item.timeout | hhmmss }}
            </span>
            <span
              v-if="col == 'timeoutLeft'"
              class="text-xs-right"
            >
              {{ timeoutLeft(props.item) | hhmmss }}
            </span>
            <!-- rawData not supported -->
            <span
              v-if="col == 'customer' && $config.customer_views"
            >
              {{ props.item.customer }}
            </span>
            <span
              v-if="col == 'duplicateCount'"
            >
              {{ props.item.duplicateCount }}
            </span>
            <span
              v-if="col == 'repeat'"
            >
              <span
                class="label"
                :style="fontStyle"
              >
                {{ props.item.repeat | capitalize }}
              </span>
            </span>
            <span
              v-if="col == 'previousSeverity'"
            >
              <span
                :class="['label', 'label-' + props.item.previousSeverity.toLowerCase()]"
                :style="fontStyle"
              >
                {{ props.item.previousSeverity | capitalize }}
              </span>
            </span>
            <!-- trendIndication not supported -->
            <span
              v-if="col == 'receiveTime'"
            >
              <date-time
                :value="props.item.receiveTime"
                format="mediumDate"
              />
            </span>
            <span
              v-if="col == 'duration'"
              class="text-xs-right"
            >
              {{ duration(props.item) | hhmmss }}
            </span>
            <span
              v-if="col == 'lastReceiveId'"
            >
              {{ props.item.lastReceiveId | shortId }}
            </span>
            <span
              v-if="col == 'lastReceiveTime'"
            >
              <date-time
                :value="props.item.lastReceiveTime"
                format="mediumDate"
              />
            </span>
            <!-- only history supported is most recent note -->
            <span
              v-if="col == 'note'"
            >
              {{ lastNote(props.item) }}
            </span>
          </td>
          <td
            :class="['text-no-wrap', textColor(props.item)]"
            :style="{ color: rowTextColor(props.item) }"
          >
            <div
              class="action-buttons"
              :style="{ 'background-color': rowColor(props.item) }"
            >
              ...&nbsp;
              <v-btn
                v-if="isAcked(props.item.status) || isClosed(props.item.status)"
                flat
                icon
                small
                class="btn--plain pa-0 ma-0"
                @click.stop="takeAction(props.item.id, 'open')"
              >
                <v-icon
                  :size="fontSize"
                >
                  refresh
                </v-icon>
              </v-btn>

              <v-btn
                v-if="!isWatched(props.item.tags)"
                flat
                icon
                small
                class="btn--plain pa-0 ma-0"
                @click.stop="watchAlert(props.item.id)"
              >
                <v-icon
                  :size="fontSize"
                >
                  visibility
                </v-icon>
              </v-btn>
              <v-btn
                v-if="isWatched(props.item.tags)"
                flat
                icon
                small
                class="btn--plain pa-0 ma-0"
                @click.stop="unwatchAlert(props.item.id)"
              >
                <v-icon
                  :size="fontSize"
                >
                  visibility_off
                </v-icon>
              </v-btn>

              <v-btn
                v-if="isOpen(props.item.status)"
                flat
                icon
                small
                class="btn--plain pa-0 ma-0"
                @click.stop="ackAlert(props.item.id)"
              >
                <v-icon
                  :size="fontSize"
                >
                  check
                </v-icon>
              </v-btn>
              <v-btn
                v-if="isAcked(props.item.status)"
                flat
                icon
                small
                class="btn--plain pa-0 ma-0"
                @click.stop="takeAction(props.item.id, 'unack')"
              >
                <v-icon
                  :size="fontSize"
                >
                  undo
                </v-icon>
              </v-btn>

              <v-btn
                v-if="isOpen(props.item.status) || isAcked(props.item.status)"
                flat
                icon
                small
                class="btn--plain pa-0 ma-0"
                @click.stop="shelveAlert(props.item.id)"
              >
                <v-icon
                  :size="fontSize"
                >
                  schedule
                </v-icon>
              </v-btn>
              <v-btn
                v-if="isShelved(props.item.status)"
                flat
                icon
                small
                class="btn--plain pa-0 ma-0"
                @click.stop="takeAction(props.item.id, 'unshelve')"
              >
                <v-icon
                  :size="fontSize"
                >
                  restore
                </v-icon>
              </v-btn>

              <v-btn
                v-if="!isClosed(props.item.status)"
                flat
                icon
                small
                class="btn--plain pa-0 ma-0"
                @click.stop="takeAction(props.item.id, 'close')"
              >
                <v-icon
                  :size="fontSize"
                >
                  highlight_off
                </v-icon>
              </v-btn>
              <v-btn
                flat
                icon
                small
                class="btn--plain pa-0 ma-0"
                @click.stop="deleteAlert(props.item.id)"
              >
                <v-icon
                  :size="fontSize"
                >
                  delete
                </v-icon>
              </v-btn>
              <!-- <v-btn
                flat
                icon
                small
                class="btn--plain pa-0 ma-0"
                @click.stop="clipboardCopy(JSON.stringify(props.item, null, 4))"
              >
                <v-icon
                  :size="fontSize"
                >
                  content_copy
                </v-icon>
              </v-btn> -->

              <v-menu
                bottom
                left
              >
                <v-btn
                  slot="activator"
                  flat
                  icon
                  small
                  class="btn--plain pa-0 ma-0"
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
                    @click.stop="takeAction(props.item.id, action)"
                  >
                    <v-list-tile-title>{{ action | splitCaps }}</v-list-tile-title>
                  </v-list-tile>
                </v-list>
              </v-menu>
            </div>
          </td>
        </tr>
      </template>
      <template slot="no-data">
        <div class="text-xs-center">
          <span v-if="isLoading">{{ $t('Loading') }}...</span>
          <span v-if="!isLoading">{{ $t('NoDataAvailable') }}</span>
        </div>
      </template>
    </v-data-table>
  </div>
</template>

<script>
import debounce from 'lodash/debounce'
import get from 'lodash/get'
import DateTime from './lib/DateTime'
import moment from 'moment'
import i18n from '@/plugins/i18n'

export default {
  components: {
    DateTime
  },
  props: {
    alerts: {
      type: Array,
      default: () => []
    }
  },
  data: vm => ({
    search: '',
    headersMap: {
      id: { text: i18n.t('AlertId'), value: 'id' },
      resource: { text: i18n.t('Resource'), value: 'resource' },
      event: { text: i18n.t('Event'), value: 'event' },
      environment: { text: i18n.t('Environment'), value: 'environment' },
      severity: { text: i18n.t('Severity'), value: 'severity' },
      incident: { text: i18n.t('Incident'), value: 'incident', sortable: false, align: 'center', width: '108px', class: 'incident-header' },
      correlate: { text: i18n.t('Correlate'), value: 'correlate' },
      status: { text: i18n.t('Status'), value: 'status' },
      service: { text: i18n.t('Service'), value: 'service' },
      group: { text: i18n.t('Group'), value: 'group' },
      value: { text: i18n.t('Value'), value: 'value', class: 'value-header' },
      text: { text: i18n.t('Description'), value: 'text', class: 'text-header' },
      tags: { text: i18n.t('Tags'), value: 'tags' },
      attributes: { text: i18n.t('Attribute'), value: 'attributes' },
      origin: { text: i18n.t('Origin'), value: 'origin' },
      type: { text: i18n.t('Type'), value: 'type' },
      createTime: { text: i18n.t('CreateTime'), value: 'createTime' },
      timeout: { text: i18n.t('Timeout'), value: 'timeout' },
      timeoutLeft: { text: i18n.t('TimeoutLeft'), value: 'timeoutLeft' },
      customer: { text: i18n.t('Customer'), value: 'customer' },
      duplicateCount: { text: i18n.t('Dupl'), value: 'duplicateCount' },
      repeat: { text: i18n.t('Repeat'), value: 'repeat' },
      previousSeverity: { text: i18n.t('PrevSeverity'), value: 'previousSeverity' },
      trendIndication: { text: i18n.t('TrendIndication'), value: 'trendIndication' },
      receiveTime: { text: i18n.t('ReceiveTime'), value: 'receiveTime' },
      duration: { text: i18n.t('Duration'), value: 'duration' },
      lastReceiveId: { text: i18n.t('LastReceiveId'), value: 'lastReceiveId' },
      lastReceiveTime: { text: i18n.t('LastReceiveTime'), value: 'lastReceiveTime' },
      note: { text: i18n.t('LastNote'), value: 'note', sortable: false }
    },
    details: false,
    selectedId: null,
    multiselect: false,
    timer: null
  }),
  computed: {
    displayDensity() {
      return (
        this.$store.getters.getPreference('displayDensity') ||
        this.$store.state.alerts.displayDensity
      )
    },
    fontStyle() {
      return {
        'font-family': 'Roboto, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
        'font-size': '13px',
        'font-weight': 400
      }
    },
    fontSize() {
      return this.$store.getters.getPreference('font')['font-size']
    },
    columnWidths() {
      return {
        '--value-width': this.valueWidth() + 'px',
        '--text-width': this.textWidth() + 'px'
      }
    },
    isLoading() {
      return this.$store.state.alerts.isLoading
    },
    isSearching() {
      return this.$store.state.alerts.isSearching ? 'primary' : false
    },
    showNotesIcon() {
      return this.$store.getters.getPreference('showNotesIcon')
    },
    rowsPerPage() {
      return this.$store.getters.getPreference('rowsPerPage')
    },
    pagination: {
      get() {
        return this.$store.state.alerts.pagination
      },
      set(value) {
        this.$store.dispatch('alerts/setPagination', value)
      }
    },
    actions() {
      return this.$config.actions
    },
    displayColumns() {
      const cols = Array.isArray(this.$config.columns) ? [...this.$config.columns] : []
      if (!cols.includes('incident')) {
        cols.unshift('incident')
      }
      return cols
    },
    customHeaders() {
      return this.displayColumns.map(c =>
        this.headersMap[c] || { text: this.$options.filters.capitalize(c), value: 'attributes.' + c }
      )
    },
    selectedItem() {
      return this.alerts.filter(a => a.id == this.selectedId)[0]
    },
    selectableRows() {
      return this.selected.length > 0
    },
    selected: {
      get() {
        return this.$store.state.alerts.selected
      },
      set(value) {
        this.$store.dispatch('alerts/updateSelected', value)
      }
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
    tagMap() {
      return this.$store.getters['tags/tagMap'] || {}
    }
  },
  watch: {
    rowsPerPage(val) {
      this.pagination = Object.assign({}, this.pagination, {rowsPerPage: val})
    }
  },
  created() {
    this.$store.dispatch('tags/getTags').catch(() => {})
  },
  beforeDestroy() {
    this.$store.dispatch('alerts/updateSelected', [])
  },
  methods: {
    getTagMeta(tag) {
      if (!tag) return null
      return this.tagMap[String(tag).toLowerCase()] || null
    },
    getTagColor(tag) {
      const meta = this.getTagMeta(tag)
      return (meta && meta.color) ? meta.color : '#9E9E9E'
    },
    getTagTooltip(tag) {
      const meta = this.getTagMeta(tag)
      if (meta && meta.description) {
        return meta.description
      }
      return `Click to filter by tag: ${tag}`
    },
    filterByTag(tag) {
      const current = this.$store.state.alerts.filter.tags || []
      if (current.length === 1 && current[0] === tag) {
        this.$store.dispatch('alerts/setFilter', { tags: null })
      } else {
        this.$store.dispatch('alerts/setFilter', { tags: [tag] })
      }
    },
    duration(item) {
      return moment.duration(moment().diff(moment(item.receiveTime)))
    },
    timeoutLeft(item) {
      let ackedOrShelved = this.isShelved(item.status) || this.isAcked(item.status)
      let lastModified = ackedOrShelved && item.updateTime ? item.updateTime : item.lastReceiveTime
      let expireTime = moment(lastModified).add(item.timeout, 'seconds')
      return expireTime.isAfter() ? expireTime.diff(moment(), 'seconds') : moment.duration()
    },
    lastNote(item) {
      const note = item.history.filter(h => h.type == 'note' || h.type == 'dismiss').pop()
      return note && note.type == 'note' ? note.text : ''
    },
    valueWidth() {
      return this.$store.getters.getPreference('valueWidth')
    },
    textWidth() {
      return this.$store.getters.getPreference('textWidth')
    },
    textColor(item) {
      if (this.isDarkRowBg(item)) {
        return 'white--text'
      }
      const cfgText = this.$store.getters.getConfig('colors').text
      if (cfgText && !cfgText.startsWith('#')) {
        return `${cfgText}--text`
      }
      return ''
    },
    rowTextColor(item) {
      if (this.isDarkRowBg(item)) {
        return '#FFFFFF'
      }
      return this.$store.getters.getConfig('colors').text || '#1A1A1A'
    },
    severityColor(severity) {
      const colors = this.$store.getters.getConfig('colors') || {}
      return (colors.severity && colors.severity[severity]) || '#FFFFFF'
    },
    isLastMileRow(item) {
      if (!item || typeof item !== 'object') return false
      return item.environment === 'Last Mile' || item.event === 'PonStatus'
    },
    rowColor(item) {
      if (!item || typeof item === 'string') {
        return this.severityColor(item)
      }
      const sev = (item.severity || '').toLowerCase()
      const status = (item.status || '').toLowerCase()
      if (status === 'closed' || ['normal', 'ok', 'cleared', 'informational'].includes(sev)) {
        return '#E8F5E9'
      }
      if (this.isLastMileRow(item) && sev === 'major') {
        return '#FFFFFF'
      }
      if (sev === 'critical') {
        return this.severityColor('critical') || '#F78122'
      }
      if (sev === 'major') {
        return this.severityColor('major') || '#FAD2B4'
      }
      return this.severityColor(item.severity)
    },
    rowClass(item) {
      if (!item || typeof item !== 'object') return ''
      const sev = (item.severity || '').toLowerCase()
      const status = (item.status || '').toLowerCase()
      if (this.isLastMileRow(item) && sev === 'major' && status !== 'closed') {
        return 'row-last-mile'
      }
      return ''
    },
    isDarkRowBg(item) {
      const bg = (this.rowColor(item) || '').toLowerCase()
      return bg === 'black' || bg === '#000000' || bg === '#ff0000' || bg === '#e65100'
    },
    selectItem(item) {
      if (!this.selected.length) {
        this.$emit('set-alert', item)
      }
    },
    isOpen(status) {
      return status == 'open' || status == 'NORM' || status == 'UNACK' || status == 'RTNUN'
    },
    isWatched(tags) {
      return tags ? tags.indexOf(`watch:${this.username}`) > -1 : false
    },
    isAcked(status) {
      return status == 'ack' || status == 'ACKED'
    },
    isShelved(status) {
      return status == 'shelved' || status == 'SHLVD'
    },
    isClosed(status) {
      return status == 'closed'
    },
    takeAction: debounce(function(id, action) {
      this.$store
        .dispatch('alerts/takeAction', [id, action, ''])
        .then(() => this.$store.dispatch('alerts/getAlerts'))
    }, 200, {leading: true, trailing: false}),
    ackAlert: debounce(function(id) {
      this.$store
        .dispatch('alerts/takeAction', [id, 'ack', '', this.ackTimeout])
        .then(() => this.$store.dispatch('alerts/getAlerts'))
    }, 200, {leading: true, trailing: false}),
    shelveAlert: debounce(function(id) {
      this.$store
        .dispatch('alerts/takeAction', [id, 'shelve', '', this.shelveTimeout])
        .then(() => this.$store.dispatch('alerts/getAlerts'))
    }, 200, {leading: true, trailing: false}),
    watchAlert: debounce(function(id) {
      this.$store
        .dispatch('alerts/watchAlert', id)
        .then(() => this.$store.dispatch('alerts/getAlerts'))
    }, 200, {leading: true, trailing: false}),
    unwatchAlert: debounce(function(id) {
      this.$store
        .dispatch('alerts/unwatchAlert', id)
        .then(() => this.$store.dispatch('alerts/getAlerts'))
    }, 200, {leading: true, trailing: false}),
    deleteAlert: debounce(function(id) {
      confirm(i18n.t('ConfirmDelete')) &&
        this.$store.dispatch('alerts/deleteAlert', id)
          .then(() => this.$store.dispatch('alerts/getAlerts'))
    }, 200, {leading: true, trailing: false}),
    clipboardCopy(text) {
      let textarea = document.createElement('textarea')
      textarea.textContent = text
      document.body.appendChild(textarea)
      textarea.select()
      document.execCommand('copy')
      document.body.removeChild(textarea)
    }
  }
}
</script>

<style>
.alert-table .v-table th, td {
  padding: 0px 5px !important;
}

.value-header {
  width: var(--value-width);
  min-width: var(--value-width);
}

.text-header {
  width: var(--text-width);
  min-width: var(--text-width);
}

.incident-header {
  width: 108px;
  min-width: 108px;
  max-width: 108px;
  text-align: center !important;
  padding: 0 6px !important;
}

.incident-cell {
  display: flex;
  justify-content: center;
  align-items: center;
  min-width: 92px;
  margin: 0 auto;
}

.incident-badge-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 3px 8px;
  border-radius: 3px;
  cursor: pointer;
  text-decoration: none;
  background-color: #1E3A8A;
  border: none;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.15);
  transition: background-color 0.15s ease;
  white-space: nowrap;
}

.incident-badge-btn:hover {
  background-color: #0F1E36;
}

.incident-badge-icon {
  font-size: 13px !important;
  line-height: 1 !important;
  color: #FFFFFF !important;
}

.incident-badge-code {
  font-family: SFMono-Regular, Consolas, Liberation Mono, Menlo, monospace;
  font-size: 11px;
  line-height: 1.2;
  font-weight: 700;
  letter-spacing: 0.3px;
  color: #FFFFFF;
  text-transform: lowercase;
}

.incident-badge-btn:hover .incident-badge-icon,
.incident-badge-btn:hover .incident-badge-code {
  color: #FFFFFF !important;
}

.comfortable table.v-table tbody td, table.v-table tbody th {
  height: 42px !important;
}

.compact table.v-table tbody td, table.v-table tbody th {
  height: 34px !important;
}

.alert-table .v-table thead th,
.alert-table .v-data-table-header th {
  color: #111827 !important;
  font-size: 13.5px !important;
  font-weight: 700 !important;
  letter-spacing: 0.01em !important;
  text-transform: none !important;
}

.alert-table .v-table thead th.column.sortable:hover .v-icon,
.alert-table .v-table thead th.column.sortable.active .v-icon,
.alert-table .v-table thead th.column.sortable.asc .v-icon,
.alert-table .v-table thead th.column.sortable.desc .v-icon,
.alert-table .v-data-table-header th.sortable:hover .v-icon,
.alert-table .v-data-table-header th.sortable.active .v-icon {
  color: #111827 !important;
  opacity: 1 !important;
}

.alert-table .v-table tbody td {
  border-top: 1px solid #EEEEEE;
  color: #212121;
  font-size: 13px;
  font-weight: 400;
  line-height: 1.4;
}

.alert-table .v-table tbody tr.row-last-mile td {
  border-bottom: 1px solid #E5E7EB !important;
}

.fixed-table {
  display: table;
  table-layout: fixed;
  width: 100%;
}

i.trend-arrow {
  width: 24px !important;
}

div.select-box {
  width: 28px !important;
  margin-top: 0 !important;
  padding-top: 0 !important;
}

.select-cell {
  width: 36px;
}

.select-box--dark-bg .v-input--selection-controls__input .v-icon {
  color: rgba(255, 255, 255, 0.95) !important;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.35);
}

.select-box--light-bg .v-input--selection-controls__input .v-icon {
  color: rgba(26, 26, 26, 0.85) !important;
}

.candor-tags-cell {
  display: inline-flex;
  flex-wrap: nowrap;
  align-items: center;
}

.candor-tag-pill {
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
  cursor: pointer;
  transition: filter 0.12s ease;
}

.candor-tag-pill:hover {
  filter: brightness(0.88);
}

.label {
  font-size: 11px;
  font-weight: 700 !important;
  letter-spacing: 0.02em;
  height: 20px;
  line-height: 20px;
  color: #FFFFFF !important;
  text-shadow: none;
  white-space: nowrap;
  vertical-align: middle;
  background-color: #9E9E9E;
  padding: 0 8px;
  border-radius: 3px;
  display: inline-block;
}

.label-status {
  background-color: #9E9E9E;
  color: #FFFFFF !important;
  font-weight: 700 !important;
  letter-spacing: 0.02em;
}

.label-critical {
  background-color: #D32F2F;
  color: #FFFFFF !important;
}

.label-major {
  background-color: #F59E0B;
  color: #FFFFFF !important;
}

.label-minor {
  background-color: #EAB308;
  color: #111827 !important;
}

.label-warning {
  background-color: #3B82F6;
  color: #FFFFFF !important;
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

.label-inverse {
  background-color: #333333;
}

.hover-lighten:hover {
  filter: brightness(0.87);
}

.btn--plain {
  height: auto;
  width: auto;
  margin: 0;
  padding: 8px;
  min-width: 0;
  font-size: 24px;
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

div.action-buttons {
  position: absolute;
  opacity: 0;
  right: 0;
  top: 0.5em;
  height: 2em;
}

tr:hover div.action-buttons {
  opacity: 1;
}
</style>
