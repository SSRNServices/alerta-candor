<template>
  <div
    class="tags-page pa-3"
    :class="isDark ? 'tags-page--dark' : 'tags-page--light'"
  >
    <!-- Header -->
    <v-layout
      row
      wrap
      align-center
      justify-space-between
      class="mb-3"
    >
      <v-flex
        xs12
        md4
        class="mb-2 mb-md-0"
      >
        <div style="display: flex; align-items: center;">
          <v-icon
            color="#0F1E36"
            size="28"
            class="mr-2 candor-tags-icon"
          >
            mdi-tag-multiple
          </v-icon>
          <h1 class="headline font-weight-bold mb-0 candor-tags-title">
            Tags
          </h1>
        </div>
      </v-flex>

      <v-flex
        xs12
        md8
        class="tags-header-actions"
      >
        <v-text-field
          v-model.trim="search"
          placeholder="Search tags, descriptions, or patterns..."
          prepend-inner-icon="search"
          clearable
          hide-details
          single-line
          outline
          class="tags-search-input"
        />
        <v-btn
          v-has-perms="'write:alerts'"
          outline
          :loading="reapplying"
          color="#1E3A8A"
          class="candor-reapply-btn ma-0"
          @click="reapplyAllRules"
        >
          <v-icon
            left
            small
          >
            mdi-refresh
          </v-icon>
          RE-APPLY RULES
        </v-btn>
        <v-btn
          v-has-perms="'write:alerts'"
          dark
          class="candor-create-btn ma-0"
          @click="openCreateDialog"
        >
          <v-icon
            left
            small
          >
            add
          </v-icon>
          CREATE TAG
        </v-btn>
      </v-flex>
    </v-layout>

    <!-- Helper Banner -->
    <v-card
      flat
      class="tags-info-banner pa-3 mb-3"
    >
      <v-layout
        row
        align-center
      >
        <v-icon
          color="#0284C7"
          class="mr-2"
        >
          info
        </v-icon>
        <span class="body-1 tags-info-text">
          Organize and filter alerts by region, POP cluster, or circle (e.g., <strong>Bihar North 1</strong>, <strong>Delhi South 1</strong>). Tags attached to incoming alerts automatically match these definitions.
        </span>
      </v-layout>
    </v-card>

    <!-- Error Alert -->
    <v-alert
      v-if="loadError"
      :value="true"
      type="error"
      outline
      class="mb-3"
    >
      {{ loadError }}
    </v-alert>

    <!-- Tags Data Table -->
    <v-card class="elevation-1 tags-table-card">
      <v-data-table
        :headers="headers"
        :items="filteredTags"
        :loading="isLoading"
        :rows-per-page-items="[15, 30, 50, { text: 'All', value: -1 }]"
        item-key="name"
        class="tags-table"
      >
        <template
          slot="items"
          slot-scope="props"
        >
          <tr>
            <td class="text-no-wrap">
              <span
                class="candor-tag-badge"
                :style="{ backgroundColor: props.item.color || '#64748B' }"
              >
                {{ props.item.name }}
              </span>
              <span
                v-if="!props.item.managed"
                class="tag-auto-label ml-2"
                title="Discovered automatically from live alerts — click edit to add a description or color"
              >
                Auto
              </span>
            </td>
            <td class="tags-desc-cell">
              <span v-if="props.item.description">
                {{ props.item.description }}
              </span>
              <span
                v-else
                class="grey--text font-italic"
              >
                No description yet
              </span>
            </td>
            <td class="tags-rules-cell">
              <template v-if="props.item.matchPatterns && props.item.matchPatterns.length">
                <v-chip
                  v-for="pattern in props.item.matchPatterns"
                  :key="pattern"
                  small
                  outline
                  color="#1E3A8A"
                  class="pattern-chip ma-0 mr-1 my-1"
                >
                  {{ pattern }}
                </v-chip>
              </template>
              <span
                v-else
                class="caption grey--text font-italic"
              >
                Manual only
              </span>
            </td>
            <td class="text-xs-center">
              <router-link
                :to="alertsLink(props.item.name)"
                class="tag-count-link"
                :title="`View alerts tagged '${props.item.name}'`"
              >
                <span
                  class="tag-count-badge"
                  :class="{ 'tag-count-badge--active': props.item.count > 0 }"
                >
                  {{ props.item.count || 0 }}
                </span>
              </router-link>
            </td>
            <td class="text-xs-right text-no-wrap">
              <v-tooltip top>
                <template #activator="{ on }">
                  <v-btn
                    v-has-perms="'write:alerts'"
                    icon
                    small
                    flat
                    class="ma-0 mr-1"
                    v-on="on"
                    @click="openEditDialog(props.item)"
                  >
                    <v-icon
                      small
                      color="#1E3A8A"
                    >
                      mdi-pencil
                    </v-icon>
                  </v-btn>
                </template>
                <span>Edit tag</span>
              </v-tooltip>
              <v-tooltip top>
                <template #activator="{ on }">
                  <v-btn
                    v-has-perms="'write:alerts'"
                    icon
                    small
                    flat
                    class="ma-0"
                    v-on="on"
                    @click="openDeleteDialog(props.item)"
                  >
                    <v-icon
                      small
                      color="#DC2626"
                    >
                      mdi-delete
                    </v-icon>
                  </v-btn>
                </template>
                <span>Delete tag</span>
              </v-tooltip>
            </td>
          </tr>
        </template>
        <template slot="no-data">
          <div class="text-xs-center py-4 grey--text">
            <span v-if="isLoading">Loading tags...</span>
            <span v-else-if="search">No tags match "{{ search }}".</span>
            <span v-else>No tags yet. Click <strong>+ CREATE TAG</strong> to add regional or zone tags.</span>
          </div>
        </template>
      </v-data-table>
    </v-card>

    <!-- Create / Edit Tag Dialog -->
    <v-dialog
      v-model="dialog"
      max-width="520px"
      @keydown.esc="closeDialog"
    >
      <v-card>
        <v-card-title class="candor-dialog-header white--text">
          <v-icon
            dark
            class="mr-2"
          >
            {{ isEditing ? 'mdi-tag-edit' : 'mdi-tag-plus' }}
          </v-icon>
          <span class="title font-weight-medium">
            {{ isEditing ? 'Edit Tag' : 'Create Tag' }}
          </span>
          <v-spacer />
          <v-btn
            icon
            dark
            small
            @click="closeDialog"
          >
            <v-icon>close</v-icon>
          </v-btn>
        </v-card-title>

        <v-card-text class="pt-4">
          <v-alert
            v-if="formError"
            :value="true"
            type="error"
            outline
            class="mb-3"
          >
            {{ formError }}
          </v-alert>

          <v-form
            ref="tagForm"
            @submit.prevent="saveTag"
          >
            <v-text-field
              v-model.trim="form.name"
              label="Tag Name"
              placeholder="e.g., Bihar North 1, Delhi South 1"
              outline
              color="#0284C7"
              maxlength="100"
              counter="100"
              autofocus
            />

            <v-textarea
              v-model="form.description"
              label="Description"
              placeholder="e.g., North Bihar LCO & OLT aggregation ring (Muzaffarpur, Darbhanga, Purnia)"
              outline
              color="#0284C7"
              rows="2"
              maxlength="500"
              counter="500"
            />

            <v-combobox
              v-model="form.matchPatterns"
              label="Device / Hostname / IP Match Rules"
              placeholder="e.g. BIHAR-*, MANGOLPURI-*, 103.18.72.*"
              hint="Press Enter or paste comma/newline-separated lists. Wildcards (*) match existing and future devices automatically."
              persistent-hint
              chips
              multiple
              deletable-chips
              small-chips
              outline
              color="#0284C7"
              append-icon=""
              :delimiters="[',', ';', '\n']"
              class="mb-2"
              @input="onPatternsInput"
              @paste.native="onPatternsPaste"
            />

            <v-checkbox
              v-model="form.applyToExisting"
              color="#0284C7"
              hide-details
              label="Apply rules to existing alerts now"
              class="mt-1 mb-3"
            />

            <div class="mb-2">
              <div class="caption font-weight-bold mb-2 grey--text text--darken-2">
                Badge Color
              </div>
              <div class="swatch-row mb-3">
                <button
                  v-for="swatch in colorSwatches"
                  :key="swatch.hex"
                  type="button"
                  class="color-swatch"
                  :class="{ 'color-swatch--selected': normalizedColor === swatch.hex }"
                  :style="{ backgroundColor: swatch.hex }"
                  :title="`${swatch.label} (${swatch.hex})`"
                  @click="form.color = swatch.hex"
                >
                  <v-icon
                    v-if="normalizedColor === swatch.hex"
                    dark
                    small
                  >
                    check
                  </v-icon>
                </button>
              </div>
              <div class="custom-color-row">
                <input
                  v-model="colorPickerValue"
                  type="color"
                  title="Pick any custom badge color"
                  class="color-wheel-input mr-2"
                >
                <v-text-field
                  v-model="form.color"
                  label="Custom Hex"
                  placeholder="#1E3A8A"
                  color="#0284C7"
                  outline
                  hide-details
                  maxlength="7"
                  class="hex-color-input"
                  @blur="onHexBlur"
                />
              </div>
            </div>

            <div class="preview-box pa-3 mt-3">
              <span class="caption grey--text text--darken-1 mr-3">Live Preview:</span>
              <span
                class="candor-tag-badge"
                :style="{ backgroundColor: normalizedColor }"
              >
                {{ form.name || 'Bihar North 1' }}
              </span>
            </div>
          </v-form>
        </v-card-text>

        <v-divider />
        <v-card-actions class="pa-3">
          <v-spacer />
          <v-btn
            flat
            :disabled="saving"
            @click="closeDialog"
          >
            Cancel
          </v-btn>
          <v-btn
            dark
            :loading="saving"
            class="candor-create-btn"
            @click="saveTag"
          >
            {{ isEditing ? 'Save Changes' : 'Create Tag' }}
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <!-- Delete Confirmation Dialog -->
    <v-dialog
      v-model="deleteDialog"
      max-width="460px"
      @keydown.esc="deleteDialog = false"
    >
      <v-card>
        <v-card-title class="title font-weight-medium">
          Delete Tag
        </v-card-title>
        <v-card-text>
          <v-alert
            v-if="deleteError"
            :value="true"
            type="error"
            outline
            class="mb-3"
          >
            {{ deleteError }}
          </v-alert>
          <p class="body-1 mb-2">
            Delete tag metadata for
            <span
              v-if="deleteTarget"
              class="candor-tag-badge mx-1"
              :style="{ backgroundColor: deleteTarget.color || '#64748B' }"
            >
              {{ deleteTarget.name }}
            </span>?
          </p>
          <v-checkbox
            v-model="removeFromAlerts"
            color="#DC2626"
            hide-details
            :label="`Also remove this tag from existing alerts${deleteTarget && deleteTarget.count ? ' (' + deleteTarget.count + ')' : ''}`"
          />
        </v-card-text>
        <v-divider />
        <v-card-actions class="pa-3">
          <v-spacer />
          <v-btn
            flat
            :disabled="deleting"
            @click="deleteDialog = false"
          >
            Cancel
          </v-btn>
          <v-btn
            color="#DC2626"
            dark
            :loading="deleting"
            @click="confirmDelete"
          >
            Delete
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<script>
const HEX_COLOR_RE = /^#[0-9A-F]{6}$/
const DEFAULT_TAG_COLOR = '#64748B'

const COLOR_SWATCHES = [
  { label: 'Slate Grey', hex: '#64748B' },
  { label: 'Charcoal', hex: '#334155' },
  { label: 'Corporate Navy', hex: '#1E3A8A' },
  { label: 'Royal Blue', hex: '#2563EB' },
  { label: 'Sky Blue', hex: '#0284C7' },
  { label: 'Cyan', hex: '#0891B2' },
  { label: 'Teal', hex: '#0D9488' },
  { label: 'Emerald', hex: '#059669' },
  { label: 'Forest Green', hex: '#15803D' },
  { label: 'Lime', hex: '#65A30D' },
  { label: 'Amber', hex: '#D97706' },
  { label: 'Burnt Orange', hex: '#EA580C' },
  { label: 'Crimson', hex: '#DC2626' },
  { label: 'Rose', hex: '#E11D48' },
  { label: 'Magenta', hex: '#C026D3' },
  { label: 'Purple', hex: '#9333EA' },
  { label: 'Indigo', hex: '#4F46E5' },
  { label: 'Brown', hex: '#78350F' }
]

export default {
  name: 'TagsView',
  data: () => ({
    search: '',
    loadError: '',
    dialog: false,
    isEditing: false,
    editingOriginalName: '',
    saving: false,
    reapplying: false,
    formError: '',
    form: {
      name: '',
      description: '',
      color: '#64748B',
      matchPatterns: [],
      applyToExisting: true
    },
    deleteDialog: false,
    deleteTarget: null,
    removeFromAlerts: false,
    deleting: false,
    deleteError: '',
    colorSwatches: COLOR_SWATCHES,
    headers: [
      { text: 'Tag', value: 'name', width: '210px' },
      { text: 'Description', value: 'description' },
      { text: 'Device Rules', value: 'matchPatterns', sortable: false },
      { text: 'Alerts', value: 'count', align: 'center', width: '95px' },
      { text: 'Actions', value: 'actions', align: 'right', sortable: false, width: '100px' }
    ]
  }),
  computed: {
    isDark() {
      return this.$store.getters.getPreference('isDark')
    },
    isLoading() {
      return this.$store.state.tags.isLoading
    },
    tags() {
      return this.$store.getters['tags/tags'] || []
    },
    filteredTags() {
      const q = (this.search || '').trim().toLowerCase()
      if (!q) return this.tags
      return this.tags.filter(t =>
        (t.name && t.name.toLowerCase().includes(q)) ||
        (t.description && t.description.toLowerCase().includes(q)) ||
        (Array.isArray(t.matchPatterns) && t.matchPatterns.some(p => String(p).toLowerCase().includes(q)))
      )
    },
    refresh() {
      return this.$store.state.refresh
    },
    normalizedColor() {
      const candidate = String(this.form.color || '').trim().toUpperCase()
      return HEX_COLOR_RE.test(candidate) ? candidate : DEFAULT_TAG_COLOR
    },
    colorPickerValue: {
      get() {
        return this.normalizedColor.toLowerCase()
      },
      set(val) {
        if (val) {
          this.form.color = String(val).toUpperCase()
        }
      }
    }
  },
  watch: {
    refresh(val) {
      if (!val) this.fetchTags()
    }
  },
  created() {
    this.fetchTags()
    window.addEventListener('keydown', this.handleEscape)
  },
  beforeDestroy() {
    window.removeEventListener('keydown', this.handleEscape)
  },
  methods: {
    handleEscape(e) {
      if (e.key !== 'Escape') return
      if (this.deleteDialog) {
        this.deleteDialog = false
      } else if (this.dialog) {
        this.closeDialog()
      }
    },
    fetchTags() {
      this.loadError = ''
      this.$store.dispatch('tags/getTags').catch(err => {
        this.loadError = this.extractError(err, 'Failed to load tags.')
      })
    },
    alertsLink(tagName) {
      return `/alerts#tags:${encodeURIComponent(tagName)}`
    },
    openCreateDialog() {
      this.isEditing = false
      this.editingOriginalName = ''
      this.formError = ''
      this.form = {
        name: '',
        description: '',
        color: '#64748B',
        matchPatterns: [],
        applyToExisting: true
      }
      this.dialog = true
    },
    openEditDialog(tag) {
      this.isEditing = true
      this.editingOriginalName = tag.name
      this.formError = ''
      this.form = {
        name: tag.name,
        description: tag.description || '',
        color: (tag.color || '#64748B').toUpperCase(),
        matchPatterns: Array.isArray(tag.matchPatterns) ? [...tag.matchPatterns] : [],
        applyToExisting: true
      }
      this.dialog = true
    },
    closeDialog() {
      this.dialog = false
      this.formError = ''
    },
    onHexBlur() {
      let raw = String(this.form.color || '').trim().toUpperCase()
      if (raw && !raw.startsWith('#') && /^[0-9A-F]{6}$/.test(raw)) {
        raw = '#' + raw
      }
      this.form.color = HEX_COLOR_RE.test(raw) ? raw : DEFAULT_TAG_COLOR
    },
    normalizePatterns(patterns) {
      if (!Array.isArray(patterns)) return []
      const seen = new Set()
      const cleaned = []
      for (const raw of patterns) {
        const parts = String(raw || '').split(/[,;\r\n]+/)
        for (const part of parts) {
          const pat = part.trim()
          if (!pat) continue
          const key = pat.toLowerCase()
          if (!seen.has(key)) {
            seen.add(key)
            cleaned.push(pat)
          }
        }
      }
      return cleaned
    },
    onPatternsInput(values) {
      const normalized = this.normalizePatterns(values)
      const changed =
        !Array.isArray(values) ||
        normalized.length !== values.length ||
        normalized.some((v, idx) => v !== values[idx])
      if (changed) {
        this.$nextTick(() => {
          this.form.matchPatterns = normalized
        })
      }
    },
    onPatternsPaste(event) {
      const clipboard = event.clipboardData || window.clipboardData
      if (!clipboard) return
      const text = clipboard.getData('text') || ''
      if (!/[,;\r\n]/.test(text)) return
      event.preventDefault()
      const merged = this.normalizePatterns([...(this.form.matchPatterns || []), text])
      this.form.matchPatterns = merged
      if (event.target && typeof event.target.value === 'string') {
        event.target.value = ''
      }
    },
    saveTag() {
      const name = (this.form.name || '').trim()
      if (!name) {
        this.formError = 'Tag name is required.'
        return
      }
      this.saving = true
      this.formError = ''
      const matchPatterns = this.normalizePatterns(this.form.matchPatterns)
      const payload = {
        name,
        description: (this.form.description || '').trim(),
        color: this.normalizedColor,
        matchPatterns,
        applyToExisting: !!this.form.applyToExisting
      }
      const action = this.isEditing
        ? this.$store.dispatch('tags/updateTag', [this.editingOriginalName, payload])
        : this.$store.dispatch('tags/createTag', payload)

      action
        .then(res => {
          this.dialog = false
          const updatedCount = res && typeof res.updatedAlerts === 'number' ? res.updatedAlerts : 0
          const suffix = updatedCount > 0
            ? ` (applied to ${updatedCount} existing alert${updatedCount === 1 ? '' : 's'})`
            : ''
          this.$store.dispatch(
            'notifications/success',
            (this.isEditing ? `Tag '${name}' updated` : `Tag '${name}' created`) + suffix + '.',
            { root: true }
          )
        })
        .catch(err => {
          this.formError = this.extractError(err, 'Failed to save tag.')
        })
        .finally(() => {
          this.saving = false
        })
    },
    reapplyAllRules() {
      this.reapplying = true
      this.$store
        .dispatch('tags/reapplyRules')
        .then(res => {
          const count = res && typeof res.updatedAlerts === 'number' ? res.updatedAlerts : 0
          this.$store.dispatch(
            'notifications/success',
            `Updated ${count} existing alerts with matching regional tags.`,
            { root: true }
          )
        })
        .catch(err => {
          this.$store.dispatch(
            'notifications/showSnackbar',
            {
              type: 'error',
              text: this.extractError(err, 'Failed to re-apply tag rules.'),
              action: 'CLOSE',
              timeout: 5000
            },
            { root: true }
          )
        })
        .finally(() => {
          this.reapplying = false
        })
    },
    openDeleteDialog(tag) {
      this.deleteTarget = tag
      this.removeFromAlerts = false
      this.deleteError = ''
      this.deleteDialog = true
    },
    confirmDelete() {
      if (!this.deleteTarget) return
      this.deleting = true
      this.deleteError = ''
      const tagName = this.deleteTarget.name
      this.$store
        .dispatch('tags/deleteTag', [tagName, this.removeFromAlerts])
        .then(() => {
          this.deleteDialog = false
          this.$store.dispatch('notifications/success', `Tag '${tagName}' deleted.`, { root: true })
        })
        .catch(err => {
          this.deleteError = this.extractError(err, 'Failed to delete tag.')
        })
        .finally(() => {
          this.deleting = false
        })
    },
    extractError(err, fallback) {
      return (err && err.response && err.response.data && err.response.data.message)
        ? err.response.data.message
        : fallback
    }
  }
}
</script>

<style scoped>
.candor-tags-title {
  color: #0F1E36;
  font-family: 'Segoe UI', Roboto, sans-serif;
}

.tags-page--dark .candor-tags-title,
.tags-page--dark .candor-tags-icon {
  color: #F8FAFC !important;
}

.tags-header-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}

.tags-search-input {
  min-width: 220px;
  max-width: 300px;
}

.candor-reapply-btn {
  font-weight: 600;
  letter-spacing: 0.4px;
  white-space: nowrap;
  height: 40px;
}

.tags-page--dark .candor-reapply-btn {
  color: #93C5FD !important;
  border-color: #93C5FD !important;
}

.tags-rules-cell {
  max-width: 320px;
}

.pattern-chip {
  font-family: SFMono-Regular, Consolas, Liberation Mono, Menlo, monospace;
  font-size: 11px !important;
  font-weight: 600;
  height: 22px !important;
}

.tags-page--dark .pattern-chip {
  color: #93C5FD !important;
  border-color: #60A5FA !important;
}

.candor-create-btn {
  background-color: #0F1E36 !important;
  color: #FFFFFF !important;
  font-weight: 600;
  letter-spacing: 0.4px;
  white-space: nowrap;
  height: 40px;
}

.candor-create-btn:hover {
  background-color: #1E3A8A !important;
}

.tags-info-banner {
  background-color: #F0F9FF !important;
  border: 1px solid #BAE6FD;
  border-left: 4px solid #0284C7;
  border-radius: 6px;
}

.tags-page--dark .tags-info-banner {
  background-color: #1E293B !important;
  border-color: #334155;
  border-left-color: #0EA5E9;
}

.tags-info-text {
  color: #1E293B;
}

.tags-page--dark .tags-info-text {
  color: #E2E8F0;
}

.tags-table-card {
  border-radius: 8px;
  overflow: hidden;
}

.candor-tag-badge {
  display: inline-block;
  padding: 3px 9px;
  border-radius: 3px;
  font-size: 11px;
  font-weight: 700;
  line-height: 15px;
  color: #FFFFFF;
  letter-spacing: 0.2px;
  white-space: nowrap;
}

.tag-auto-label {
  display: inline-block;
  padding: 1px 6px;
  border-radius: 3px;
  font-size: 10px;
  font-weight: 600;
  color: #475569;
  background-color: #E2E8F0;
  vertical-align: middle;
}

.tags-desc-cell {
  max-width: 480px;
  line-height: 1.4;
}

.tag-count-link {
  text-decoration: none;
}

.tag-count-badge {
  display: inline-block;
  min-width: 30px;
  padding: 2px 8px;
  border-radius: 12px;
  font-size: 12px;
  font-weight: 600;
  color: #475569;
  background-color: #E2E8F0;
  transition: all 0.15s ease;
}

.tag-count-badge--active {
  color: #FFFFFF;
  background-color: #0284C7;
}

.tag-count-link:hover .tag-count-badge {
  background-color: #0F1E36;
  color: #FFFFFF;
}

.candor-dialog-header {
  background: linear-gradient(90deg, #0F1E36 0%, #1E3A8A 100%);
}

.swatch-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.color-swatch {
  width: 30px;
  height: 30px;
  border-radius: 6px;
  border: 2px solid transparent;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: transform 0.12s ease, box-shadow 0.12s ease;
}

.color-swatch:hover {
  transform: scale(1.08);
}

.color-swatch--selected {
  border-color: #0F1E36;
  box-shadow: 0 0 0 2px #FFFFFF inset;
}

.custom-color-row {
  display: flex;
  align-items: center;
}

.color-wheel-input {
  width: 38px;
  height: 34px;
  border: 1px solid #CBD5E1;
  border-radius: 6px;
  cursor: pointer;
  padding: 2px;
  background: #FFFFFF;
}

.hex-color-input {
  max-width: 135px;
}

.hex-color-input .v-input__slot {
  min-height: 38px !important;
}

.preview-box {
  background-color: #F8FAFC;
  border: 1px dashed #CBD5E1;
  border-radius: 6px;
  display: flex;
  align-items: center;
}
</style>
