<template>
  <section class="noc-card">
    <header class="noc-card__header">
      <div class="noc-card__titles">
        <h2 class="noc-card__title">
          {{ title }}
        </h2>
        <p
          v-if="subtitle"
          class="noc-card__subtitle"
        >
          {{ subtitle }}
        </p>
      </div>
      <div class="noc-card__actions">
        <slot name="controls" />
        <button
          v-if="showCsv"
          type="button"
          class="noc-icon-btn"
          title="Export CSV"
          @click="$emit('export-csv')"
        >
          <v-icon size="15">
            mdi-file-delimited-outline
          </v-icon>
        </button>
        <button
          v-if="showPng"
          type="button"
          class="noc-icon-btn"
          title="Export PNG"
          @click="$emit('export-png')"
        >
          <v-icon size="15">
            mdi-download-outline
          </v-icon>
        </button>
      </div>
    </header>

    <div
      class="noc-card__body"
      :style="bodyStyle"
    >
      <div
        v-if="loading"
        class="noc-card__skeleton"
      >
        <div class="noc-skel-bar" />
        <div class="noc-skel-bar noc-skel-bar--short" />
        <div class="noc-skel-area" />
      </div>

      <div
        v-else-if="empty"
        class="noc-card__empty"
      >
        <v-icon
          size="24"
          color="#94A3B8"
          class="mb-1"
        >
          {{ emptyIcon }}
        </v-icon>
        <div class="noc-card__empty-title">
          {{ emptyText }}
        </div>
        <div
          v-if="emptyHint"
          class="noc-card__empty-hint"
        >
          {{ emptyHint }}
        </div>
      </div>

      <slot v-else />
    </div>
  </section>
</template>

<script lang="ts">
import Vue from 'vue'

export default Vue.extend({
  name: 'ChartCard',
  props: {
    title: {type: String, required: true},
    subtitle: {type: String, default: ''},
    height: {type: Number, default: 280},
    loading: {type: Boolean, default: false},
    empty: {type: Boolean, default: false},
    emptyText: {type: String, default: 'No telemetry in selected window'},
    emptyHint: {type: String, default: 'Try expanding the time range or clearing filters.'},
    emptyIcon: {type: String, default: 'mdi-chart-timeline-variant'},
    showCsv: {type: Boolean, default: false},
    showPng: {type: Boolean, default: false}
  },
  computed: {
    bodyStyle(): object {
      return {
        minHeight: `${this.height}px`
      }
    }
  }
})
</script>

<style scoped>
.noc-card {
  background: #FFFFFF;
  border: 1px solid #E2E8F0;
  border-radius: 6px;
  display: flex;
  flex-direction: column;
  min-width: 0;
  width: 100%;
  box-sizing: border-box;
}

.noc-card__header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px 12px;
  padding: 12px 16px;
  border-bottom: 1px solid #F1F5F9;
}

.noc-card__titles {
  flex: 1 1 180px;
  min-width: 0;
}

.noc-card__title {
  margin: 0;
  font-size: 13.5px;
  font-weight: 600;
  color: #0F172A;
  line-height: 1.35;
  letter-spacing: -0.01em;
  white-space: normal;
  overflow-wrap: break-word;
}

.noc-card__subtitle {
  margin: 2px 0 0;
  font-size: 11.5px;
  color: #64748B;
  line-height: 1.35;
  white-space: normal;
  overflow-wrap: break-word;
}

.noc-card__actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  flex-shrink: 0;
}

.noc-icon-btn {
  width: 26px;
  height: 26px;
  border-radius: 4px;
  border: 1px solid #E2E8F0;
  background: #FFFFFF;
  color: #64748B;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  padding: 0;
  transition: background-color 0.12s ease, color 0.12s ease, border-color 0.12s ease;
}

.noc-icon-btn:hover {
  background: #F8FAFC;
  border-color: #CBD5E1;
  color: #0F172A;
}

.noc-card__body {
  padding: 12px 16px 14px;
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  position: relative;
}

.noc-card__empty {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 20px;
  background: #F8FAFC;
  border: 1px dashed #E2E8F0;
  border-radius: 4px;
}

.noc-card__empty-title {
  font-size: 12.5px;
  font-weight: 500;
  color: #475569;
}

.noc-card__empty-hint {
  font-size: 11px;
  color: #94A3B8;
  margin-top: 2px;
}

.noc-card__skeleton {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 8px 0;
}

.noc-skel-bar,
.noc-skel-area {
  border-radius: 4px;
  background: linear-gradient(90deg, #F1F5F9 25%, #E2E8F0 50%, #F1F5F9 75%);
  background-size: 200% 100%;
  animation: noc-shimmer 1.4s ease-in-out infinite;
}

.noc-skel-bar {
  height: 12px;
  width: 45%;
}

.noc-skel-bar--short {
  width: 28%;
}

.noc-skel-area {
  flex: 1;
  min-height: 160px;
}

@keyframes noc-shimmer {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}
</style>
