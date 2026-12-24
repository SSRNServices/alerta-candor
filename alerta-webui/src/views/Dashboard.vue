<template>
  <div class="noc-dashboard">
    <!-- Sticky Top Control Header -->
    <header class="noc-header">
      <div class="noc-header__left">
        <div class="noc-header__title-row">
          <h1 class="noc-header__title">
            Operations Overview
          </h1>
          <span
            v-if="lastUpdatedIST"
            class="noc-updated-pill"
          >
            <span
              class="noc-live-dot"
              :class="{'noc-live-dot--active': autoRefresh && !loading}"
            />
            Updated {{ lastUpdatedIST }} IST
          </span>
        </div>

        <div
          v-if="hasActiveFilters"
          class="noc-active-filters"
        >
          <button
            v-if="selectedEnv !== 'ALL'"
            type="button"
            class="noc-filter-chip"
            @click="setEnv('ALL')"
          >
            Env: {{ selectedEnv }}
            <span class="noc-chip-x">×</span>
          </button>
          <button
            v-if="selectedTag"
            type="button"
            class="noc-filter-chip"
            @click="setTag(null)"
          >
            Region: {{ selectedTag }}
            <span class="noc-chip-x">×</span>
          </button>
          <button
            type="button"
            class="noc-clear-link"
            @click="resetFilters"
          >
            Reset filters
          </button>
        </div>
      </div>

      <div class="noc-header__controls">
        <!-- Environment Segmented Control -->
        <div
          class="noc-segmented"
          role="group"
          aria-label="Filter by environment"
        >
          <button
            v-for="env in environmentOptions"
            :key="env"
            type="button"
            class="noc-seg-btn"
            :class="{'noc-seg-btn--active': selectedEnv === env}"
            @click="setEnv(env)"
          >
            {{ env }}
          </button>
        </div>

        <!-- Regional Tag Selector -->
        <select
          v-model="selectedTagModel"
          class="noc-select"
          aria-label="Filter by regional tag"
        >
          <option value="">
            All Regions
          </option>
          <option
            v-for="tag in availableTags"
            :key="tag"
            :value="tag"
          >
            {{ tag }}
          </option>
        </select>

        <!-- Time Range Segmented Control -->
        <div
          class="noc-segmented"
          role="group"
          aria-label="Select time range"
        >
          <button
            v-for="opt in rangeOptions"
            :key="opt.value"
            type="button"
            class="noc-seg-btn"
            :class="{'noc-seg-btn--active': selectedRange === opt.value}"
            @click="selectRange(opt.value)"
          >
            {{ opt.label }}
          </button>

          <v-menu
            v-model="customMenu"
            :close-on-content-click="false"
            offset-y
            left
            nudge-bottom="6"
          >
            <template #activator="{on}">
              <button
                type="button"
                class="noc-seg-btn"
                :class="{'noc-seg-btn--active': selectedRange === 'custom'}"
                v-on="on"
              >
                Custom
              </button>
            </template>

            <div class="noc-custom-popover">
              <div class="noc-custom-popover__title">
                Custom UTC Range
              </div>
              <label class="noc-custom-label">
                From
                <input
                  v-model="customFromInput"
                  type="datetime-local"
                  class="noc-custom-input"
                >
              </label>
              <label class="noc-custom-label">
                To
                <input
                  v-model="customToInput"
                  type="datetime-local"
                  class="noc-custom-input"
                >
              </label>
              <div
                v-if="customError"
                class="noc-custom-error"
              >
                {{ customError }}
              </div>
              <div class="noc-custom-actions">
                <button
                  type="button"
                  class="noc-btn-ghost"
                  @click="customMenu = false"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  class="noc-btn-primary"
                  @click="applyCustomRange"
                >
                  Apply
                </button>
              </div>
            </div>
          </v-menu>
        </div>

        <!-- Auto-refresh Switch + Manual Refresh -->
        <div class="noc-refresh-group">
          <button
            type="button"
            class="noc-auto-toggle"
            :class="{'noc-auto-toggle--on': autoRefresh}"
            :title="autoRefresh ? 'Auto-refresh every 60s enabled' : 'Auto-refresh paused'"
            @click="autoRefresh = !autoRefresh"
          >
            <span class="noc-auto-track">
              <span class="noc-auto-thumb" />
            </span>
            <span>60s</span>
          </button>

          <button
            type="button"
            class="noc-refresh-btn"
            :class="{'noc-refresh-btn--spin': loading && !initialLoading}"
            title="Refresh metrics"
            :disabled="loading"
            @click="fetchMetrics()"
          >
            <v-icon size="17">
              mdi-refresh
            </v-icon>
          </button>
        </div>
      </div>
    </header>

    <!-- Error Banner -->
    <div
      v-if="errorMessage"
      class="noc-error-banner"
    >
      <v-icon
        size="16"
        color="#B91C1C"
      >
        mdi-alert-circle-outline
      </v-icon>
      <span>{{ errorMessage }}</span>
      <button
        type="button"
        class="noc-clear-link"
        @click="fetchMetrics()"
      >
        Retry
      </button>
    </div>

    <div class="noc-grid-container">
      <!-- Row 1: 5 Sparkline KPI Cards -->
      <div class="noc-kpi-row">
        <kpi-sparkline-card
          label="Active Outages"
          :value="kpis.activeOutages.value"
          :previous="kpis.activeOutages.previous"
          :delta="kpis.activeOutages.delta"
          :delta-pct="kpis.activeOutages.deltaPct"
          :sparkline="kpis.activeOutages.sparkline"
          :timestamps="volumeTrend.timestamps"
          :range="selectedRange"
          :loading="initialLoading"
          :color="colors.critical"
          badge="Open + Ack"
          clickable
          @click="goToAlerts({status: 'open,ack'})"
        />

        <kpi-sparkline-card
          label="Avg Ingestion Delay"
          :value="kpis.avgPollingDelaySec.value"
          :previous="kpis.avgPollingDelaySec.previous"
          :delta="kpis.avgPollingDelaySec.delta"
          :delta-pct="kpis.avgPollingDelaySec.deltaPct"
          :sparkline="kpis.avgPollingDelaySec.sparkline"
          :timestamps="volumeTrend.timestamps"
          :range="selectedRange"
          :loading="initialLoading"
          :decimals="1"
          unit="s"
          :color="colors.major"
          :badge="`P95: ${Number(kpis.avgPollingDelaySec.p95 || 0).toFixed(1)}s`"
        />

        <kpi-sparkline-card
          label="Mean Time to Ack"
          :value="kpis.avgMttaMin.value"
          :previous="kpis.avgMttaMin.previous"
          :delta="kpis.avgMttaMin.delta"
          :delta-pct="kpis.avgMttaMin.deltaPct"
          :sparkline="kpis.avgMttaMin.sparkline"
          :timestamps="volumeTrend.timestamps"
          :range="selectedRange"
          :loading="initialLoading"
          :decimals="1"
          unit="m"
          :color="colors.warning"
          badge="MTTA"
        />

        <kpi-sparkline-card
          label="Mean Time to Resolve"
          :value="kpis.avgMttrMin.value"
          :previous="kpis.avgMttrMin.previous"
          :delta="kpis.avgMttrMin.delta"
          :delta-pct="kpis.avgMttrMin.deltaPct"
          :sparkline="kpis.avgMttrMin.sparkline"
          :timestamps="volumeTrend.timestamps"
          :range="selectedRange"
          :loading="initialLoading"
          :decimals="1"
          unit="m"
          :color="colors.normal"
          :badge="kpis.avgMttrMin.fallback30d ? '30d MTTR' : 'MTTR'"
        />

        <kpi-sparkline-card
          label="Open Incidents"
          :value="kpis.activeIncidents.value"
          :previous="kpis.activeIncidents.previous"
          :delta="kpis.activeIncidents.delta"
          :delta-pct="kpis.activeIncidents.deltaPct"
          :sparkline="kpis.activeIncidents.sparkline"
          :timestamps="volumeTrend.timestamps"
          :range="selectedRange"
          :loading="initialLoading"
          :color="colors.slate600"
          badge="Active"
          clickable
          @click="$router.push('/incidents')"
        />
      </div>

      <!-- Row 2: Alert Volume & Recovery Trend (8) + Environment & Status Breakdown (4) -->
      <div class="noc-row">
        <div class="noc-col-8">
          <chart-card
            title="Alert Volume & Recovery Trend"
            :subtitle="`Opened vs. restored alerts · Bucketed every ${meta.bucketInterval || '1h'} (IST)`"
            :height="310"
            :loading="initialLoading"
            :empty="!hasVolumeData"
            empty-text="No alert volume recorded in this window"
            show-csv
            show-png
            @export-csv="exportVolumeCsv"
            @export-png="exportChart('volumeChart', 'alert-volume-trend.png')"
          >
            <template #controls>
              <button
                type="button"
                class="noc-mini-toggle"
                :class="{'noc-mini-toggle--active': showSeverityBars}"
                @click="showSeverityBars = !showSeverityBars"
              >
                Severity Bars
              </button>
            </template>
            <div
              class="noc-chart-box"
              style="width: 100%; height: 300px; position: relative;"
            >
              <v-chart
                ref="volumeChart"
                :option="volumeOption"
                :autoresize="true"
                class="dashboard-chart"
                style="width: 100%; height: 300px;"
              />
            </div>
          </chart-card>
        </div>

        <div class="noc-col-4">
          <chart-card
            title="Environment & Status Breakdown"
            subtitle="Click inner ring to filter env, outer ring to drill down"
            :height="310"
            :loading="initialLoading"
            :empty="envTotalCount === 0"
            empty-text="No alerts across environments"
            empty-icon="mdi-chart-donut"
            show-png
            @export-png="exportChart('envChart', 'environment-breakdown.png')"
          >
            <div
              class="noc-chart-box"
              style="width: 100%; height: 300px; position: relative;"
            >
              <v-chart
                ref="envChart"
                :option="envDonutOption"
                :autoresize="true"
                class="dashboard-chart"
                style="width: 100%; height: 300px;"
                @click="onEnvDonutClick"
              />
            </div>
          </chart-card>
        </div>
      </div>

      <!-- Row 3: Delay Latency Trend (6) + Duration & Polling Distribution (6) -->
      <div class="noc-row">
        <div class="noc-col-6">
          <chart-card
            title="Delay Latency Trend"
            subtitle="Ingestion lag (s), acknowledgement delay (m), and resolution duration (m)"
            :height="280"
            :loading="initialLoading"
            :empty="!hasDelayTrendData"
            empty-text="No latency samples available"
            show-csv
            show-png
            @export-csv="exportDelayCsv"
            @export-png="exportChart('delayTrendChart', 'delay-latency-trend.png')"
          >
            <div
              class="noc-chart-box"
              style="width: 100%; height: 300px; position: relative;"
            >
              <v-chart
                ref="delayTrendChart"
                :option="delayTrendOption"
                :autoresize="true"
                class="dashboard-chart"
                style="width: 100%; height: 300px;"
              />
            </div>
          </chart-card>
        </div>

        <div class="noc-col-6">
          <chart-card
            title="Outage Duration & Polling Lag Distribution"
            :subtitle="distSubtitle"
            :height="280"
            :loading="initialLoading"
            :empty="distTab === 'resolution' ? !hasResolutionBuckets : !hasPollingBuckets"
            :empty-text="distTab === 'resolution' ? 'No closed alerts in this window' : 'No ingestion lag samples'"
            empty-icon="mdi-chart-bar"
            show-png
            @export-png="exportChart('distChart', 'duration-distribution.png')"
          >
            <template #controls>
              <div class="noc-mini-seg">
                <button
                  type="button"
                  class="noc-mini-seg-btn"
                  :class="{'noc-mini-seg-btn--active': distTab === 'resolution'}"
                  @click="distTab = 'resolution'"
                >
                  Resolution
                </button>
                <button
                  type="button"
                  class="noc-mini-seg-btn"
                  :class="{'noc-mini-seg-btn--active': distTab === 'polling'}"
                  @click="distTab = 'polling'"
                >
                  Polling Lag
                </button>
              </div>
            </template>
            <div
              class="noc-chart-box"
              style="width: 100%; height: 300px; position: relative;"
            >
              <v-chart
                ref="distChart"
                :option="distributionOption"
                :autoresize="true"
                class="dashboard-chart"
                style="width: 100%; height: 300px;"
              />
            </div>
          </chart-card>
        </div>
      </div>

      <!-- Row 4: Outages by Regional Zone (7) + Event & Source Distribution (5) -->
      <div class="noc-row">
        <div class="noc-col-7">
          <chart-card
            title="Outages by Regional Zone"
            subtitle="Stacked by status across top regional tags · Click a bar to filter"
            :height="280"
            :loading="initialLoading"
            :empty="regionalBreakdown.length === 0"
            empty-text="No tagged regional alerts found"
            empty-icon="mdi-map-marker-radius-outline"
            show-csv
            show-png
            @export-csv="exportRegionalCsv"
            @export-png="exportChart('regionalChart', 'regional-outages.png')"
          >
            <div
              class="noc-chart-box"
              style="width: 100%; height: 300px; position: relative;"
            >
              <v-chart
                ref="regionalChart"
                :option="regionalOption"
                :autoresize="true"
                class="dashboard-chart"
                style="width: 100%; height: 300px;"
                @click="onRegionalClick"
              />
            </div>
          </chart-card>
        </div>

        <div class="noc-col-5">
          <chart-card
            title="Event & Source Distribution"
            :subtitle="eventTab === 'event' ? 'Breakdown by alert event type' : 'Breakdown by monitoring source / service'"
            :height="280"
            :loading="initialLoading"
            :empty="eventTab === 'event' ? eventBreakdown.length === 0 : serviceBreakdown.length === 0"
            empty-text="No event composition data"
            empty-icon="mdi-chart-pie"
            show-png
            @export-png="exportChart('eventChart', 'event-distribution.png')"
          >
            <template #controls>
              <div class="noc-mini-seg">
                <button
                  type="button"
                  class="noc-mini-seg-btn"
                  :class="{'noc-mini-seg-btn--active': eventTab === 'event'}"
                  @click="eventTab = 'event'"
                >
                  Events
                </button>
                <button
                  type="button"
                  class="noc-mini-seg-btn"
                  :class="{'noc-mini-seg-btn--active': eventTab === 'service'}"
                  @click="eventTab = 'service'"
                >
                  Services
                </button>
              </div>
            </template>
            <div
              class="noc-chart-box"
              style="width: 100%; height: 300px; position: relative;"
            >
              <v-chart
                ref="eventChart"
                :option="eventDistributionOption"
                :autoresize="true"
                class="dashboard-chart"
                style="width: 100%; height: 300px;"
              />
            </div>
          </chart-card>
        </div>
      </div>

      <!-- Row 5: Top 10 Flapping Interfaces (6) + Top 10 Longest-Standing Outages (6) -->
      <div class="noc-row">
        <div class="noc-col-6">
          <chart-card
            title="Top 10 Chronically Flapping Interfaces"
            subtitle="Ranked by duplicate count + history state changes · Click bar to inspect alerts"
            :height="300"
            :loading="initialLoading"
            :empty="topFlapping.length === 0"
            empty-text="No flapping resources detected"
            empty-icon="mdi-pulse"
            show-csv
            show-png
            @export-csv="exportFlappingCsv"
            @export-png="exportChart('flappingChart', 'top-flapping.png')"
          >
            <div
              class="noc-chart-box"
              style="width: 100%; height: 300px; position: relative;"
            >
              <v-chart
                ref="flappingChart"
                :option="flappingOption"
                :autoresize="true"
                class="dashboard-chart"
                style="width: 100%; height: 300px;"
                @click="onFlappingClick"
              />
            </div>
          </chart-card>
        </div>

        <div class="noc-col-6">
          <chart-card
            title="Top 10 Longest-Standing Active Outages"
            subtitle="Open & acknowledged alerts ranked by elapsed duration · Click bar to open alert"
            :height="300"
            :loading="initialLoading"
            :empty="topLongestOutages.length === 0"
            empty-text="No active unresolved outages"
            empty-hint="All monitored interfaces are currently clear."
            empty-icon="mdi-check-circle-outline"
            show-csv
            show-png
            @export-csv="exportLongestCsv"
            @export-png="exportChart('longestChart', 'longest-outages.png')"
          >
            <div
              class="noc-chart-box"
              style="width: 100%; height: 300px; position: relative;"
            >
              <v-chart
                ref="longestChart"
                :option="longestOption"
                :autoresize="true"
                class="dashboard-chart"
                style="width: 100%; height: 300px;"
                @click="onLongestClick"
              />
            </div>
          </chart-card>
        </div>
      </div>

      <!-- Row 6: 24x7 Outage Heatmap (7) + Incident Workload & Pipeline Health (5) -->
      <div class="noc-row">
        <div class="noc-col-7">
          <chart-card
            title="24×7 Outage Density Heatmap (IST)"
            subtitle="Day-of-week × hour-of-day alert distribution in Asia/Kolkata shift time"
            :height="310"
            :loading="initialLoading"
            :empty="!hasHeatmapData"
            empty-text="No shift density data in selected window"
            empty-icon="mdi-grid"
            show-png
            @export-png="exportChart('heatmapChart', 'outage-heatmap-ist.png')"
          >
            <div
              class="noc-chart-box"
              style="width: 100%; height: 300px; position: relative;"
            >
              <v-chart
                ref="heatmapChart"
                :option="heatmapOption"
                :autoresize="true"
                class="dashboard-chart"
                style="width: 100%; height: 300px;"
              />
            </div>
          </chart-card>
        </div>

        <div class="noc-col-5">
          <chart-card
            title="Incident Workload & Pipeline Health"
            subtitle="Assignee load, poller heartbeats, and notification plugin delivery"
            :height="310"
            :loading="initialLoading"
            :empty="false"
            show-png
            @export-png="exportChart('incidentChart', 'incident-workload.png')"
          >
            <template #controls>
              <span
                class="noc-blackout-badge"
                :class="{
                  'noc-blackout-badge--active': pipelineHealth.activeBlackouts > 0,
                  'noc-blackout-badge--readonly': !isAdmin
                }"
                @click="isAdmin && $router.push('/blackouts')"
              >
                <v-icon
                  size="12"
                  :color="pipelineHealth.activeBlackouts > 0 ? '#B45309' : '#64748B'"
                >
                  mdi-bell-off-outline
                </v-icon>
                {{ pipelineHealth.activeBlackouts }} Blackout{{ pipelineHealth.activeBlackouts === 1 ? '' : 's' }}
              </span>
            </template>

            <div class="noc-pipeline-layout">
              <!-- Incident Assignee Stacked Bar -->
              <div class="noc-pipeline-chart-wrap">
                <div
                  v-if="incidentsByAssignee.length > 0"
                  class="noc-chart-box"
                  style="width: 100%; height: 135px; position: relative;"
                >
                  <v-chart
                    ref="incidentChart"
                    :option="incidentOption"
                    :autoresize="true"
                    class="incident-workload-chart"
                    style="width: 100%; height: 135px;"
                    @click="$router.push('/incidents')"
                  />
                </div>
                <div
                  v-else
                  class="noc-inline-empty"
                >
                  <v-icon
                    size="18"
                    color="#94A3B8"
                  >
                    mdi-account-check-outline
                  </v-icon>
                  <span>No active incident workload</span>
                </div>
              </div>

              <!-- Heartbeats Strip -->
              <div class="noc-health-section">
                <div class="noc-health-heading">
                  <span>Poller Heartbeats</span>
                  <router-link
                    v-if="isAdmin"
                    to="/heartbeats"
                    class="noc-health-link"
                  >
                    View all
                  </router-link>
                </div>
                <div
                  v-if="heartbeats.length === 0"
                  class="noc-health-empty"
                >
                  No heartbeats registered
                </div>
                <div
                  v-else
                  class="noc-hb-list"
                >
                  <div
                    v-for="hb in heartbeats.slice(0, 4)"
                    :key="hb.id"
                    class="noc-hb-item"
                  >
                    <div class="noc-hb-meta">
                      <span
                        class="noc-status-dot"
                        :class="`noc-status-dot--${hb.status}`"
                      />
                      <span class="noc-hb-origin">{{ hb.origin }}</span>
                      <span class="noc-hb-age">{{ formatAge(hb.ageSec) }}</span>
                    </div>
                    <div class="noc-hb-meter">
                      <div
                        class="noc-hb-bar"
                        :class="`noc-hb-bar--${hb.status}`"
                        :style="{width: `${heartbeatBarPct(hb)}%`}"
                      />
                    </div>
                    <span class="noc-hb-lat">{{ hb.latencyMs }}ms</span>
                  </div>
                </div>
              </div>

              <!-- Notification Plugins Health Pills -->
              <div class="noc-health-section">
                <div class="noc-health-heading">
                  <span>Notification Plugins</span>
                  <router-link
                    v-if="isAdmin"
                    to="/plugins"
                    class="noc-health-link"
                  >
                    Configure
                  </router-link>
                </div>
                <div
                  v-if="plugins.length === 0"
                  class="noc-health-empty"
                >
                  No plugins configured
                </div>
                <div
                  v-else
                  class="noc-plugin-pills"
                >
                  <div
                    v-for="p in plugins"
                    :key="p.name"
                    class="noc-plugin-pill"
                    :class="[pluginPillClass(p), {'noc-plugin-pill--readonly': !isAdmin}]"
                    :title="pluginTooltip(p)"
                    @click="isAdmin && $router.push('/plugins')"
                  >
                    <span
                      class="noc-status-dot"
                      :class="pluginDotClass(p)"
                    />
                    <span class="noc-plugin-name">{{ p.displayName || p.name }}</span>
                    <span class="noc-plugin-state">{{ pluginStateLabel(p) }}</span>
                  </div>
                </div>
              </div>
            </div>
          </chart-card>
        </div>
      </div>
    </div>
  </div>
</template>

<script lang="ts">
import Vue from 'vue'
import DashboardApi from '@/services/api/dashboard.service'
import utils from '@/common/utils'
import KpiSparklineCard from '@/components/dashboard/KpiSparklineCard.vue'
import ChartCard from '@/components/dashboard/ChartCard.vue'
import {
  VChart,
  NOC_COLORS,
  TOOLTIP_BASE,
  AXIS_LINE_STYLE,
  SPLIT_LINE_STYLE,
  AXIS_LABEL_STYLE,
  formatDurationMin,
  formatISTTime,
  formatBucketLabel,
  formatRelativeAge,
  downloadCsv,
  exportChartPng,
  safeNum,
  safeNumArray,
  safeChartOption
} from '@/components/dashboard/echarts'

const DAYS_IST = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const HOURS_IST = Array.from({length: 24}, (_, i) => `${String(i).padStart(2, '0')}:00`)

function emptyKpi() {
  return {value: 0, previous: 0, delta: 0, deltaPct: null, sparkline: [], p95: 0, fallback30d: false}
}

export default Vue.extend({
  name: 'Dashboard',
  components: {
    VChart,
    KpiSparklineCard,
    ChartCard
  },
  data() {
    return {
      colors: NOC_COLORS,
      selectedRange: '24h',
      selectedEnv: 'ALL',
      selectedTag: null as string | null,
      customMenu: false,
      customFromInput: '',
      customToInput: '',
      customFromIso: null as string | null,
      customToIso: null as string | null,
      customError: '',
      autoRefresh: true,
      refreshTimer: null as number | null,
      loading: false,
      initialLoading: true,
      errorMessage: '',
      showSeverityBars: true,
      distTab: 'resolution' as 'resolution' | 'polling',
      eventTab: 'event' as 'event' | 'service',
      rangeOptions: [
        {label: '1H', value: '1h'},
        {label: '6H', value: '6h'},
        {label: '24H', value: '24h'},
        {label: '7D', value: '7d'},
        {label: '30D', value: '30d'}
      ],
      metrics: {
        meta: {
          range: '24h',
          bucketInterval: '1h',
          generatedAt: null as string | null,
          availableEnvironments: ['Last Mile', 'Production', 'System'],
          availableTags: [] as string[]
        },
        kpis: {
          activeOutages: emptyKpi(),
          avgPollingDelaySec: emptyKpi(),
          avgMttaMin: emptyKpi(),
          avgMttrMin: emptyKpi(),
          activeIncidents: emptyKpi()
        },
        volumeTrend: {
          timestamps: [] as string[],
          opened: [] as number[],
          closed: [] as number[],
          bySeverity: {
            critical: [] as number[],
            major: [] as number[],
            warning: [] as number[],
            minor: [] as number[],
            normal: [] as number[]
          }
        },
        delayAnalytics: {
          pollingDelayBuckets: [] as Array<{label: string; count: number}>,
          resolutionBuckets: {
            labels: ['<5m', '5–15m', '15–60m', '1–4h', '4–24h', '>24h'],
            byEnvironment: {} as Record<string, number[]>,
            fallback30d: false,
            windowLabel: '24H'
          },
          delayTrend: {
            timestamps: [] as string[],
            avgPollingDelaySec: [] as number[],
            avgMttaMin: [] as number[],
            avgMttrMin: [] as number[]
          }
        },
        environmentBreakdown: [] as Array<{
          environment: string
          total: number
          statuses: {open: number; ack: number; shelved: number; closed: number}
        }>,
        regionalBreakdown: [] as Array<{
          tag: string
          open: number
          ack: number
          shelved: number
          closed: number
          total: number
          avgMttrMin: number
        }>,
        eventAndServiceBreakdown: {
          byEvent: [] as Array<{name: string; count: number}>,
          byService: [] as Array<{name: string; count: number}>,
          matrix: [] as Array<{event: string; service: string; count: number}>
        },
        topFlapping: [] as Array<{
          resource: string
          environment: string
          region: string
          flaps: number
          duplicateCount: number
          stateChanges: number
          currentStatus: string
        }>,
        topLongestOutages: [] as Array<{
          id: string
          resource: string
          environment: string
          severity: string
          status: string
          region: string
          durationMinutes: number
          createTime: string
        }>,
        outageHeatmap: [] as Array<[number, number, number]>,
        incidentAndPipelineHealth: {
          incidentsByAssignee: [] as Array<{
            assignee: string
            open: number
            ack: number
            closed: number
            total: number
          }>,
          heartbeats: [] as Array<{
            id: string
            origin: string
            status: string
            latencyMs: number
            ageSec: number
            timeout: number
            tags: string[]
            receiveTime: string | null
          }>,
          plugins: [] as Array<{
            name: string
            displayName: string
            enabled: boolean
            lastSentAt: string | null
            lastError: string | null
          }>,
          activeBlackouts: 0
        }
      }
    }
  },
  computed: {
    globalRefresh(): boolean {
      return this.$store.state.refresh
    },
    isAdmin(): boolean {
      return Boolean(this.$store.getters['auth/isAdmin'])
    },
    meta(): any {
      return this.metrics.meta
    },
    kpis(): any {
      return this.metrics.kpis
    },
    volumeTrend(): any {
      return this.metrics.volumeTrend
    },
    regionalBreakdown(): any[] {
      return this.metrics.regionalBreakdown
    },
    eventBreakdown(): any[] {
      return this.metrics.eventAndServiceBreakdown.byEvent
    },
    serviceBreakdown(): any[] {
      return this.metrics.eventAndServiceBreakdown.byService
    },
    topFlapping(): any[] {
      return this.metrics.topFlapping
    },
    topLongestOutages(): any[] {
      return this.metrics.topLongestOutages
    },
    outageHeatmap(): any[] {
      return this.metrics.outageHeatmap
    },
    pipelineHealth(): any {
      return this.metrics.incidentAndPipelineHealth
    },
    incidentsByAssignee(): any[] {
      return this.pipelineHealth.incidentsByAssignee
    },
    heartbeats(): any[] {
      return this.pipelineHealth.heartbeats
    },
    plugins(): any[] {
      return this.pipelineHealth.plugins
    },
    environmentOptions(): string[] {
      const fromApi = this.meta.availableEnvironments || ['Last Mile', 'Production', 'System']
      return ['ALL', ...fromApi.filter((e: string) => e && e !== 'ALL')]
    },
    availableTags(): string[] {
      const list = [...(this.meta.availableTags || [])]
      if (this.selectedTag && !list.includes(this.selectedTag)) {
        list.unshift(this.selectedTag)
      }
      return list
    },
    selectedTagModel: {
      get(): string {
        return this.selectedTag || ''
      },
      set(val: string) {
        this.setTag(val || null)
      }
    },
    hasActiveFilters(): boolean {
      return this.selectedEnv !== 'ALL' || Boolean(this.selectedTag)
    },
    lastUpdatedIST(): string {
      return this.meta.generatedAt ? formatISTTime(this.meta.generatedAt) : ''
    },
    envTotalCount(): number {
      return this.metrics.environmentBreakdown.reduce((acc, item) => acc + (item.total || 0), 0)
    },
    hasVolumeData(): boolean {
      return (
        this.volumeTrend.opened.some((v: number) => v > 0) ||
        this.volumeTrend.closed.some((v: number) => v > 0) ||
        Object.values(this.volumeTrend.bySeverity || {}).some(
          (arr: any) => Array.isArray(arr) && arr.some((v: number) => v > 0)
        )
      )
    },
    hasHeatmapData(): boolean {
      return this.outageHeatmap.some((cell: any) => Array.isArray(cell) && Number(cell[2] || 0) > 0)
    },
    hasDelayTrendData(): boolean {
      const dt = this.metrics.delayAnalytics.delayTrend
      return (
        dt.avgPollingDelaySec.some((v: number) => v > 0) ||
        dt.avgMttaMin.some((v: number) => v > 0) ||
        dt.avgMttrMin.some((v: number) => v > 0)
      )
    },
    distSubtitle(): string {
      if (this.distTab === 'polling') {
        return 'Cacti-to-Alerta ingestion lag histogram (active + window alerts)'
      }
      const res = this.metrics.delayAnalytics.resolutionBuckets
      return res && res.fallback30d
        ? 'Closed alert resolution buckets by environment (Last 30d fallback)'
        : 'Closed alert resolution buckets by environment'
    },
    hasResolutionBuckets(): boolean {
      const byEnv = (this.metrics.delayAnalytics.resolutionBuckets && this.metrics.delayAnalytics.resolutionBuckets.byEnvironment) || {}
      return Object.values(byEnv).some((arr: any) => Array.isArray(arr) && arr.some((v: any) => safeNum(v) > 0))
    },
    hasPollingBuckets(): boolean {
      const buckets = this.metrics.delayAnalytics.pollingDelayBuckets || []
      return buckets.some((b: any) => safeNum(b && b.count) > 0)
    },

    // ── Chart 1: Volume & Recovery Trend ─────────────────────────────────────
    volumeOption(): object {
      return safeChartOption(() => {
        const vt = this.volumeTrend || {}
        const timestamps = Array.isArray(vt.timestamps) ? vt.timestamps : []
        const labels = timestamps.map((t: string) =>
          formatBucketLabel(t, this.selectedRange)
        )
        const sev = vt.bySeverity || {}
        const series: any[] = []

        if (this.showSeverityBars) {
          const defs = [
            {name: 'Critical', data: safeNumArray(sev.critical), color: NOC_COLORS.critical},
            {name: 'Major', data: safeNumArray(sev.major), color: NOC_COLORS.major},
            {name: 'Warning', data: safeNumArray(sev.warning), color: NOC_COLORS.warning},
            {name: 'Minor', data: safeNumArray(sev.minor), color: NOC_COLORS.minor},
            {name: 'Normal', data: safeNumArray(sev.normal), color: '#94A3B8'}
          ]
          defs.forEach(d => {
            series.push({
              name: d.name,
              type: 'bar',
              stack: 'severity',
              barMaxWidth: 16,
              itemStyle: {color: d.color, opacity: 0.78},
              data: d.data
            })
          })
        }

        series.push(
          {
            name: 'Opened',
            type: 'line',
            smooth: 0.25,
            showSymbol: false,
            symbolSize: 5,
            lineStyle: {width: 2.2, color: NOC_COLORS.open},
            itemStyle: {color: NOC_COLORS.open},
            areaStyle: this.showSeverityBars
              ? undefined
              : {color: 'rgba(234, 88, 12, 0.12)'},
            z: 4,
            data: safeNumArray(vt.opened)
          },
          {
            name: 'Restored / Closed',
            type: 'line',
            smooth: 0.25,
            showSymbol: false,
            symbolSize: 5,
            lineStyle: {width: 2.2, color: NOC_COLORS.closed},
            itemStyle: {color: NOC_COLORS.closed},
            areaStyle: this.showSeverityBars
              ? undefined
              : {color: 'rgba(22, 163, 74, 0.10)'},
            z: 4,
            data: safeNumArray(vt.closed)
          }
        )

        return {
          grid: {left: 16, right: 20, top: 36, bottom: 56, containLabel: true},
          legend: {
            top: 0,
            right: 0,
            itemWidth: 10,
            itemHeight: 10,
            textStyle: {fontSize: 11, color: NOC_COLORS.slate600}
          },
          tooltip: {
            ...TOOLTIP_BASE,
            trigger: 'axis',
            axisPointer: {type: 'cross', lineStyle: {color: NOC_COLORS.slate300}}
          },
          xAxis: {
            type: 'category',
            data: labels,
            axisLine: {lineStyle: AXIS_LINE_STYLE},
            axisTick: {show: false},
            axisLabel: {...AXIS_LABEL_STYLE, hideOverlap: true}
          },
          yAxis: {
            type: 'value',
            minInterval: 1,
            axisLine: {show: false},
            axisTick: {show: false},
            splitLine: {lineStyle: SPLIT_LINE_STYLE},
            axisLabel: AXIS_LABEL_STYLE
          },
          dataZoom: [
            {type: 'inside', xAxisIndex: 0},
            {
              type: 'slider',
              xAxisIndex: 0,
              height: 18,
              bottom: 8,
              borderColor: '#E2E8F0',
              backgroundColor: '#F8FAFC',
              fillerColor: 'rgba(71, 85, 105, 0.12)',
              handleStyle: {color: '#64748B', borderColor: '#475569'},
              textStyle: {color: '#64748B', fontSize: 10}
            }
          ],
          series
        }
      })
    },

    // ── Chart 2: Environment & Status Nested Donut ───────────────────────────
    envDonutOption(): object {
      const innerData: any[] = []
      const outerData: any[] = []
      const statusColors: Record<string, string> = {
        open: NOC_COLORS.open,
        ack: NOC_COLORS.ack,
        shelved: NOC_COLORS.shelved,
        closed: NOC_COLORS.closed
      }
      const statusLabels: Record<string, string> = {
        open: 'Open',
        ack: 'Ack',
        shelved: 'Shelved',
        closed: 'Closed'
      }

      this.metrics.environmentBreakdown.forEach(item => {
        if (item.total <= 0) return
        innerData.push({
          name: item.environment,
          value: item.total,
          ring: 'env',
          env: item.environment,
          itemStyle: {
            color: NOC_COLORS.env[item.environment] || NOC_COLORS.slate500,
            borderColor: '#FFFFFF',
            borderWidth: 2
          }
        })
        ;(['open', 'ack', 'shelved', 'closed'] as const).forEach(st => {
          const val = item.statuses[st] || 0
          if (val > 0) {
            outerData.push({
              name: `${item.environment} · ${statusLabels[st]}`,
              value: val,
              ring: 'status',
              env: item.environment,
              status: st,
              itemStyle: {
                color: statusColors[st],
                borderColor: '#FFFFFF',
                borderWidth: 1.5
              }
            })
          }
        })
      })

      return {
        tooltip: {
          ...TOOLTIP_BASE,
          trigger: 'item',
          formatter: (p: any) => {
            return `<div style="font-size:12px"><strong>${p.name}</strong><br/>Alerts: <strong>${p.value}</strong> (${p.percent}%)</div>`
          }
        },
        title: {
          text: String(this.envTotalCount.toLocaleString('en-IN')),
          subtext: 'Total Alerts',
          left: 'center',
          top: '40%',
          itemGap: 2,
          textStyle: {
            fontSize: 22,
            fontWeight: 700,
            color: NOC_COLORS.slate900
          },
          subtextStyle: {
            fontSize: 11,
            color: NOC_COLORS.slate500
          }
        },
        series: [
          {
            name: 'Environment',
            type: 'pie',
            selectedMode: false,
            radius: ['38%', '56%'],
            center: ['50%', '48%'],
            label: {show: false},
            emphasis: {scale: true, scaleSize: 4},
            data: innerData
          },
          {
            name: 'Status',
            type: 'pie',
            radius: ['62%', '78%'],
            center: ['50%', '48%'],
            label: {
              show: true,
              fontSize: 10.5,
              color: NOC_COLORS.slate600,
              formatter: (p: any) => (p.percent >= 8 ? `${p.percent.toFixed(0)}%` : '')
            },
            labelLine: {length: 8, length2: 6, lineStyle: {color: NOC_COLORS.slate300}},
            data: outerData
          }
        ]
      }
    },

    // ── Chart 3: Delay Latency Trend (Multi-axis) ────────────────────────────
    delayTrendOption(): object {
      const dt = this.metrics.delayAnalytics.delayTrend
      const labels = dt.timestamps.map((t: string) => formatBucketLabel(t, this.selectedRange))
      return {
        grid: {left: 16, right: 20, top: 52, bottom: 32, containLabel: true},
        legend: {
          top: 0,
          right: 0,
          itemWidth: 10,
          itemHeight: 10,
          textStyle: {fontSize: 11, color: NOC_COLORS.slate600}
        },
        tooltip: {
          ...TOOLTIP_BASE,
          trigger: 'axis',
          axisPointer: {type: 'cross', lineStyle: {color: NOC_COLORS.slate300}}
        },
        xAxis: {
          type: 'category',
          data: labels,
          axisLine: {lineStyle: AXIS_LINE_STYLE},
          axisTick: {show: false},
          axisLabel: {...AXIS_LABEL_STYLE, hideOverlap: true}
        },
        yAxis: [
          {
            type: 'value',
            name: 'Lag (s)',
            nameGap: 12,
            nameTextStyle: {color: NOC_COLORS.slate500, fontSize: 10, align: 'left'},
            axisLine: {show: false},
            axisTick: {show: false},
            splitLine: {lineStyle: SPLIT_LINE_STYLE},
            axisLabel: AXIS_LABEL_STYLE
          },
          {
            type: 'value',
            name: 'MTTA/MTTR (m)',
            nameGap: 12,
            nameTextStyle: {color: NOC_COLORS.slate500, fontSize: 10, align: 'right'},
            axisLine: {show: false},
            axisTick: {show: false},
            splitLine: {show: false},
            axisLabel: AXIS_LABEL_STYLE
          }
        ],
        series: [
          {
            name: 'Polling Lag (s)',
            type: 'bar',
            yAxisIndex: 0,
            barMaxWidth: 14,
            itemStyle: {color: '#CBD5E1', borderRadius: [2, 2, 0, 0]},
            data: dt.avgPollingDelaySec
          },
          {
            name: 'MTTA (m)',
            type: 'line',
            yAxisIndex: 1,
            smooth: 0.25,
            showSymbol: false,
            lineStyle: {width: 2, color: NOC_COLORS.warning},
            itemStyle: {color: NOC_COLORS.warning},
            data: dt.avgMttaMin
          },
          {
            name: 'MTTR (m)',
            type: 'line',
            yAxisIndex: 1,
            smooth: 0.25,
            showSymbol: false,
            lineStyle: {width: 2, color: NOC_COLORS.normal},
            itemStyle: {color: NOC_COLORS.normal},
            data: dt.avgMttrMin
          }
        ]
      }
    },

    // ── Chart 4: Resolution Buckets / Polling Lag Histogram ──────────────────
    distributionOption(): object {
      if (this.distTab === 'polling') {
        const buckets = this.metrics.delayAnalytics.pollingDelayBuckets
        return {
          grid: {left: 16, right: 20, top: 24, bottom: 32, containLabel: true},
          tooltip: {
            ...TOOLTIP_BASE,
            trigger: 'axis',
            axisPointer: {type: 'shadow'}
          },
          xAxis: {
            type: 'category',
            data: buckets.map(b => b.label),
            axisLine: {lineStyle: AXIS_LINE_STYLE},
            axisTick: {show: false},
            axisLabel: AXIS_LABEL_STYLE
          },
          yAxis: {
            type: 'value',
            minInterval: 1,
            axisLine: {show: false},
            axisTick: {show: false},
            splitLine: {lineStyle: SPLIT_LINE_STYLE},
            axisLabel: AXIS_LABEL_STYLE
          },
          series: [
            {
              name: 'Alerts',
              type: 'bar',
              barMaxWidth: 36,
              data: buckets.map((b, idx) => ({
                value: b.count,
                itemStyle: {
                  color: [
                    NOC_COLORS.normal,
                    '#65A30D',
                    NOC_COLORS.minor,
                    NOC_COLORS.major,
                    NOC_COLORS.critical
                  ][idx] || NOC_COLORS.slate500,
                  borderRadius: [3, 3, 0, 0]
                }
              })),
              label: {
                show: true,
                position: 'top',
                fontSize: 10.5,
                color: NOC_COLORS.slate600,
                formatter: (p: any) => (p.value > 0 ? p.value : '')
              }
            }
          ]
        }
      }

      const res = this.metrics.delayAnalytics.resolutionBuckets
      const envNames = Object.keys(res.byEnvironment)
      return {
        grid: {left: 16, right: 24, top: 36, bottom: 28, containLabel: true},
        legend: {
          top: 0,
          right: 0,
          itemWidth: 10,
          itemHeight: 10,
          textStyle: {fontSize: 11, color: NOC_COLORS.slate600}
        },
        tooltip: {
          ...TOOLTIP_BASE,
          trigger: 'axis',
          axisPointer: {type: 'shadow'}
        },
        xAxis: {
          type: 'value',
          minInterval: 1,
          axisLine: {show: false},
          axisTick: {show: false},
          splitLine: {lineStyle: SPLIT_LINE_STYLE},
          axisLabel: AXIS_LABEL_STYLE
        },
        yAxis: {
          type: 'category',
          data: res.labels,
          axisLine: {lineStyle: AXIS_LINE_STYLE},
          axisTick: {show: false},
          axisLabel: AXIS_LABEL_STYLE
        },
        series: envNames.map(env => ({
          name: env,
          type: 'bar',
          stack: 'total',
          barMaxWidth: 20,
          itemStyle: {color: NOC_COLORS.env[env] || NOC_COLORS.slate400},
          data: res.byEnvironment[env]
        }))
      }
    },

    // ── Chart 5: Outages by Regional Zone ────────────────────────────────────
    regionalOption(): object {
      const items = [...this.regionalBreakdown].slice(0, 10)
      return {
        grid: {left: 16, right: 28, top: 36, bottom: 28, containLabel: true},
        legend: {
          top: 0,
          right: 0,
          itemWidth: 10,
          itemHeight: 10,
          textStyle: {fontSize: 11, color: NOC_COLORS.slate600}
        },
        tooltip: {
          ...TOOLTIP_BASE,
          trigger: 'axis',
          axisPointer: {type: 'shadow'},
          formatter: (params: any[]) => {
            if (!params || !params.length) return ''
            const idx = params[0].dataIndex
            const row = items[idx]
            const lines = params.map(
              p => `<div style="display:flex;justify-content:space-between;gap:14px"><span>${p.marker}${p.seriesName}</span><strong>${p.value}</strong></div>`
            )
            const mttrLine = row && row.avgMttrMin > 0
              ? `<div style="border-top:1px solid #E2E8F0;margin-top:4px;padding-top:4px;color:#475569">Avg MTTR: <strong>${formatDurationMin(row.avgMttrMin)}</strong></div>`
              : ''
            return `<div style="font-size:12px"><strong>${row ? row.tag : ''}</strong>${lines.join('')}${mttrLine}</div>`
          }
        },
        xAxis: {
          type: 'value',
          minInterval: 1,
          axisLine: {show: false},
          axisTick: {show: false},
          splitLine: {lineStyle: SPLIT_LINE_STYLE},
          axisLabel: AXIS_LABEL_STYLE
        },
        yAxis: {
          type: 'category',
          inverse: true,
          data: items.map(r => r.tag),
          axisLine: {lineStyle: AXIS_LINE_STYLE},
          axisTick: {show: false},
          axisLabel: {
            ...AXIS_LABEL_STYLE,
            width: 98,
            overflow: 'truncate'
          }
        },
        series: [
          {
            name: 'Open',
            type: 'bar',
            stack: 'reg',
            barMaxWidth: 18,
            itemStyle: {color: NOC_COLORS.open},
            data: items.map(r => r.open)
          },
          {
            name: 'Ack',
            type: 'bar',
            stack: 'reg',
            barMaxWidth: 18,
            itemStyle: {color: NOC_COLORS.ack},
            data: items.map(r => r.ack)
          },
          {
            name: 'Closed',
            type: 'bar',
            stack: 'reg',
            barMaxWidth: 18,
            itemStyle: {color: NOC_COLORS.closed, borderRadius: [0, 3, 3, 0]},
            data: items.map(r => r.closed)
          }
        ]
      }
    },

    // ── Chart 6: Event & Source Distribution ─────────────────────────────────
    eventDistributionOption(): object {
      const source = this.eventTab === 'event' ? this.eventBreakdown : this.serviceBreakdown
      const items = [...source].slice(0, 10)
      const palette = [
        NOC_COLORS.slate700,
        NOC_COLORS.warning,
        NOC_COLORS.major,
        NOC_COLORS.normal,
        NOC_COLORS.critical,
        NOC_COLORS.minor,
        NOC_COLORS.slate500,
        '#0EA5E9',
        '#65A30D',
        '#94A3B8'
      ]
      return {
        grid: {left: 16, right: 40, top: 16, bottom: 24, containLabel: true},
        tooltip: {
          ...TOOLTIP_BASE,
          trigger: 'axis',
          axisPointer: {type: 'shadow'}
        },
        xAxis: {
          type: 'value',
          minInterval: 1,
          axisLine: {show: false},
          axisTick: {show: false},
          splitLine: {lineStyle: SPLIT_LINE_STYLE},
          axisLabel: AXIS_LABEL_STYLE
        },
        yAxis: {
          type: 'category',
          inverse: true,
          data: items.map(i => i.name),
          axisLine: {lineStyle: AXIS_LINE_STYLE},
          axisTick: {show: false},
          axisLabel: {
            ...AXIS_LABEL_STYLE,
            width: 108,
            overflow: 'truncate'
          }
        },
        series: [
          {
            name: 'Count',
            type: 'bar',
            barMaxWidth: 16,
            data: items.map((i, idx) => ({
              value: i.count,
              itemStyle: {
                color: palette[idx % palette.length],
                borderRadius: [0, 3, 3, 0]
              }
            })),
            label: {
              show: true,
              position: 'right',
              fontSize: 10.5,
              color: NOC_COLORS.slate600
            }
          }
        ]
      }
    },

    // ── Chart 7: Top 10 Chronically Flapping Interfaces ──────────────────────
    flappingOption(): object {
      const items = [...this.topFlapping]
      return {
        grid: {left: 16, right: 48, top: 16, bottom: 28, containLabel: true},
        tooltip: {
          ...TOOLTIP_BASE,
          trigger: 'axis',
          axisPointer: {type: 'shadow'},
          formatter: (params: any[]) => {
            if (!params || !params.length) return ''
            const item = items[params[0].dataIndex]
            if (!item) return ''
            return `<div style="font-size:12px;line-height:1.5">
              <strong>${item.resource}</strong><br/>
              <span style="color:#64748B">${item.environment} · ${item.region}</span><br/>
              Total Flaps: <strong>${item.flaps}</strong><br/>
              Duplicates: ${item.duplicateCount} · State Changes: ${item.stateChanges}<br/>
              Current Status: <strong style="text-transform:capitalize">${item.currentStatus}</strong>
            </div>`
          }
        },
        xAxis: {
          type: 'value',
          minInterval: 1,
          axisLine: {show: false},
          axisTick: {show: false},
          splitLine: {lineStyle: SPLIT_LINE_STYLE},
          axisLabel: AXIS_LABEL_STYLE
        },
        yAxis: {
          type: 'category',
          inverse: true,
          data: items.map(i => i.resource),
          axisLine: {lineStyle: AXIS_LINE_STYLE},
          axisTick: {show: false},
          axisLabel: {
            ...AXIS_LABEL_STYLE,
            width: 140,
            overflow: 'truncate'
          }
        },
        series: [
          {
            name: 'Flaps',
            type: 'bar',
            barWidth: 6,
            itemStyle: {color: NOC_COLORS.slate300, borderRadius: [0, 3, 3, 0]},
            data: items.map(i => i.flaps),
            z: 2
          },
          {
            name: 'Flap Count',
            type: 'scatter',
            symbolSize: 11,
            data: items.map(i => ({
              value: i.flaps,
              itemStyle: {
                color: i.currentStatus === 'open' ? NOC_COLORS.critical : NOC_COLORS.major,
                borderColor: '#FFFFFF',
                borderWidth: 1.5
              }
            })),
            label: {
              show: true,
              position: 'right',
              distance: 6,
              fontSize: 10.5,
              fontWeight: 600,
              color: NOC_COLORS.slate700
            },
            z: 3
          }
        ]
      }
    },

    // ── Chart 8: Top 10 Longest-Standing Active Outages ──────────────────────
    longestOption(): object {
      const items = [...this.topLongestOutages]
      return {
        grid: {left: 16, right: 64, top: 16, bottom: 28, containLabel: true},
        tooltip: {
          ...TOOLTIP_BASE,
          trigger: 'axis',
          axisPointer: {type: 'shadow'},
          formatter: (params: any[]) => {
            if (!params || !params.length) return ''
            const item = items[params[0].dataIndex]
            if (!item) return ''
            return `<div style="font-size:12px;line-height:1.5">
              <strong>${item.resource}</strong><br/>
              <span style="color:#64748B">${item.environment} · ${item.region}</span><br/>
              Duration: <strong>${formatDurationMin(item.durationMinutes)}</strong><br/>
              Severity: <strong style="text-transform:capitalize">${item.severity}</strong> · Status: <strong style="text-transform:capitalize">${item.status}</strong>
            </div>`
          }
        },
        xAxis: {
          type: 'value',
          axisLine: {show: false},
          axisTick: {show: false},
          splitLine: {lineStyle: SPLIT_LINE_STYLE},
          axisLabel: {
            ...AXIS_LABEL_STYLE,
            formatter: (v: number) => formatDurationMin(v)
          }
        },
        yAxis: {
          type: 'category',
          inverse: true,
          data: items.map(i => i.resource),
          axisLine: {lineStyle: AXIS_LINE_STYLE},
          axisTick: {show: false},
          axisLabel: {
            ...AXIS_LABEL_STYLE,
            width: 140,
            overflow: 'truncate'
          }
        },
        series: [
          {
            name: 'Duration',
            type: 'bar',
            barMaxWidth: 16,
            data: items.map(i => ({
              value: i.durationMinutes,
              itemStyle: {
                color: NOC_COLORS.severity[i.severity] || NOC_COLORS.slate500,
                borderRadius: [0, 3, 3, 0]
              }
            })),
            label: {
              show: true,
              position: 'right',
              fontSize: 10.5,
              fontWeight: 600,
              color: NOC_COLORS.slate700,
              formatter: (p: any) => formatDurationMin(p.value)
            }
          }
        ]
      }
    },

    // ── Chart 9: 24x7 Outage Density Heatmap (IST) ───────────────────────────
    heatmapOption(): object {
      const cells: Array<[number, number, number]> = []
      const lookup = new Map<string, number>()
      let maxVal = 0
      this.outageHeatmap.forEach(([dow, hod, count]) => {
        lookup.set(`${dow}-${hod}`, count)
        if (count > maxVal) maxVal = count
      })
      for (let d = 0; d < 7; d++) {
        for (let h = 0; h < 24; h++) {
          cells.push([h, d, lookup.get(`${d}-${h}`) || 0])
        }
      }
      return {
        grid: {left: 12, right: 16, top: 12, bottom: 58, containLabel: true},
        tooltip: {
          ...TOOLTIP_BASE,
          position: 'top',
          formatter: (p: any) => {
            const [hourIdx, dayIdx, count] = p.value
            return `<div style="font-size:12px"><strong>${DAYS_IST[dayIdx]} · ${HOURS_IST[hourIdx]} IST</strong><br/>Alerts Created: <strong>${count}</strong></div>`
          }
        },
        xAxis: {
          type: 'category',
          data: HOURS_IST,
          axisLine: {show: false},
          axisTick: {show: false},
          splitArea: {show: false},
          axisLabel: {
            ...AXIS_LABEL_STYLE,
            interval: 2,
            fontSize: 10.5
          }
        },
        yAxis: {
          type: 'category',
          data: DAYS_IST,
          inverse: true,
          axisLine: {show: false},
          axisTick: {show: false},
          splitArea: {show: false},
          axisLabel: AXIS_LABEL_STYLE
        },
        visualMap: {
          min: 0,
          max: Math.max(1, maxVal),
          calculable: false,
          orient: 'horizontal',
          left: 'center',
          bottom: 4,
          itemWidth: 12,
          itemHeight: 160,
          text: ['High', 'Low'],
          textStyle: {fontSize: 10.5, color: NOC_COLORS.slate500},
          inRange: {
            color: ['#F1F5F9', '#FED7AA', '#F59E0B', '#EA580C', '#DC2626']
          }
        },
        series: [
          {
            name: 'Outage Density',
            type: 'heatmap',
            data: cells,
            itemStyle: {
              borderColor: '#FFFFFF',
              borderWidth: 2,
              borderRadius: 2
            },
            emphasis: {
              itemStyle: {
                borderColor: '#0F172A',
                borderWidth: 1.5
              }
            }
          }
        ]
      }
    },

    // ── Chart 10: Incidents by Assignee ──────────────────────────────────────
    incidentOption(): object {
      const items = [...this.incidentsByAssignee].slice(0, 6)
      return {
        grid: {left: 12, right: 24, top: 24, bottom: 20, containLabel: true},
        legend: {
          top: 0,
          right: 0,
          itemWidth: 9,
          itemHeight: 9,
          textStyle: {fontSize: 10.5, color: NOC_COLORS.slate600}
        },
        tooltip: {
          ...TOOLTIP_BASE,
          trigger: 'axis',
          axisPointer: {type: 'shadow'}
        },
        xAxis: {
          type: 'value',
          minInterval: 1,
          axisLine: {show: false},
          axisTick: {show: false},
          splitLine: {lineStyle: SPLIT_LINE_STYLE},
          axisLabel: {...AXIS_LABEL_STYLE, fontSize: 10}
        },
        yAxis: {
          type: 'category',
          inverse: true,
          data: items.map(i => i.assignee),
          axisLine: {lineStyle: AXIS_LINE_STYLE},
          axisTick: {show: false},
          axisLabel: {
            ...AXIS_LABEL_STYLE,
            width: 86,
            overflow: 'truncate',
            fontSize: 10.5
          }
        },
        series: [
          {
            name: 'Open',
            type: 'bar',
            stack: 'inc',
            barMaxWidth: 14,
            itemStyle: {color: NOC_COLORS.open},
            data: items.map(i => i.open)
          },
          {
            name: 'Ack',
            type: 'bar',
            stack: 'inc',
            barMaxWidth: 14,
            itemStyle: {color: NOC_COLORS.ack},
            data: items.map(i => i.ack)
          },
          {
            name: 'Closed',
            type: 'bar',
            stack: 'inc',
            barMaxWidth: 14,
            itemStyle: {color: NOC_COLORS.closed, borderRadius: [0, 3, 3, 0]},
            data: items.map(i => i.closed)
          }
        ]
      }
    }
  },
  watch: {
    globalRefresh(val: boolean) {
      if (val) this.fetchMetrics()
    },
    autoRefresh(enabled: boolean) {
      this.setupTimer(enabled)
    }
  },
  created() {
    this.initCustomInputs()
    this.fetchMetrics()
    this.setupTimer(this.autoRefresh)
  },
  beforeDestroy() {
    this.clearTimer()
  },
  methods: {
    initCustomInputs() {
      const now = new Date()
      const prev = new Date(now.getTime() - 24 * 3600 * 1000)
      this.customToInput = now.toISOString().slice(0, 16)
      this.customFromInput = prev.toISOString().slice(0, 16)
    },
    setupTimer(enabled: boolean) {
      this.clearTimer()
      if (enabled) {
        this.refreshTimer = window.setInterval(() => {
          if (!document.hidden) this.fetchMetrics()
        }, 60000)
      }
    },
    clearTimer() {
      if (this.refreshTimer !== null) {
        clearInterval(this.refreshTimer)
        this.refreshTimer = null
      }
    },
    async fetchMetrics() {
      this.loading = true
      this.errorMessage = ''
      try {
        const res = await DashboardApi.getMetrics({
          range: this.selectedRange,
          environment: this.selectedEnv,
          tag: this.selectedTag,
          from: this.customFromIso,
          to: this.customToIso
        })
        if (res && res.status === 'ok') {
          this.metrics = {
            ...this.metrics,
            ...res
          }
        }
      } catch (err: any) {
        this.errorMessage =
          (err && err.response && err.response.data && err.response.data.message) ||
          'Failed to load dashboard metrics. Please try again.'
      } finally {
        this.loading = false
        this.initialLoading = false
        await this.$nextTick()
        this.resizeAllCharts()
      }
    },
    resizeAllCharts() {
      const chartRefs = [
        'volumeChart',
        'envChart',
        'delayTrendChart',
        'distChart',
        'regionalChart',
        'eventChart',
        'flappingChart',
        'longestChart',
        'heatmapChart',
        'incidentChart'
      ]
      chartRefs.forEach(name => {
        const ref = this.$refs[name] as any
        if (ref && typeof ref.resize === 'function') {
          try {
            ref.resize()
          } catch (e) {
            // ignore resize errors on unmounted charts
          }
        }
      })
      window.dispatchEvent(new Event('resize'))
    },
    setEnv(env: string) {
      if (this.selectedEnv === env) return
      this.selectedEnv = env
      this.fetchMetrics()
    },
    setTag(tag: string | null) {
      if (this.selectedTag === tag) return
      this.selectedTag = tag
      this.fetchMetrics()
    },
    resetFilters() {
      this.selectedEnv = 'ALL'
      this.selectedTag = null
      this.fetchMetrics()
    },
    selectRange(range: string) {
      this.selectedRange = range
      this.fetchMetrics()
    },
    applyCustomRange() {
      this.customError = ''
      if (!this.customFromInput || !this.customToInput) {
        this.customError = 'Select both start and end timestamps.'
        return
      }
      const fromIso = `${this.customFromInput}:00Z`
      const toIso = `${this.customToInput}:00Z`
      if (new Date(toIso).getTime() <= new Date(fromIso).getTime()) {
        this.customError = 'End time must be after start time.'
        return
      }
      this.customFromIso = fromIso
      this.customToIso = toIso
      this.selectedRange = 'custom'
      this.customMenu = false
      this.fetchMetrics()
    },
    goToAlerts(filters: Record<string, string>) {
      const merged: Record<string, string> = {...filters}
      if (this.selectedEnv !== 'ALL' && !merged.environment) {
        merged.environment = this.selectedEnv
      }
      if (this.selectedTag && !merged.tags) {
        merged.tags = this.selectedTag
      }
      this.$router.push({path: '/alerts', hash: '#' + utils.toHash(merged)})
    },
    onEnvDonutClick(params: any) {
      const data = params && params.data
      if (!data) return
      if (data.ring === 'env') {
        this.setEnv(this.selectedEnv === data.env ? 'ALL' : data.env)
      } else if (data.ring === 'status') {
        this.goToAlerts({environment: data.env, status: data.status})
      }
    },
    onRegionalClick(params: any) {
      if (!params || !params.name) return
      this.setTag(this.selectedTag === params.name ? null : params.name)
    },
    onFlappingClick(params: any) {
      const item = this.topFlapping[params.dataIndex]
      if (!item) return
      this.goToAlerts({
        environment: item.environment,
        text: item.resource,
        status: 'open,ack,assign,closed'
      })
    },
    onLongestClick(params: any) {
      const item = this.topLongestOutages[params.dataIndex]
      if (!item || !item.id) return
      this.$router.push({path: `/alert/${item.id}`})
    },
    exportChart(refName: string, filename: string) {
      const chart = this.$refs[refName] as any
      exportChartPng(chart, filename)
    },
    exportVolumeCsv() {
      const vt = this.volumeTrend
      const rows = vt.timestamps.map((t: string, i: number) => [
        t,
        vt.opened[i] || 0,
        vt.closed[i] || 0,
        vt.bySeverity.critical[i] || 0,
        vt.bySeverity.major[i] || 0,
        vt.bySeverity.warning[i] || 0,
        vt.bySeverity.minor[i] || 0,
        vt.bySeverity.normal[i] || 0
      ])
      downloadCsv(
        'alert-volume-trend.csv',
        ['timestamp_utc', 'opened', 'closed', 'critical', 'major', 'warning', 'minor', 'normal'],
        rows
      )
    },
    exportDelayCsv() {
      const dt = this.metrics.delayAnalytics.delayTrend
      const rows = dt.timestamps.map((t: string, i: number) => [
        t,
        dt.avgPollingDelaySec[i] || 0,
        dt.avgMttaMin[i] || 0,
        dt.avgMttrMin[i] || 0
      ])
      downloadCsv(
        'delay-latency-trend.csv',
        ['timestamp_utc', 'avg_polling_delay_sec', 'avg_mtta_min', 'avg_mttr_min'],
        rows
      )
    },
    exportRegionalCsv() {
      const rows = this.regionalBreakdown.map(r => [r.tag, r.open, r.ack, r.closed, r.total, r.avgMttrMin])
      downloadCsv('regional-outages.csv', ['region', 'open', 'ack', 'closed', 'total', 'avg_mttr_min'], rows)
    },
    exportFlappingCsv() {
      const rows = this.topFlapping.map(r => [
        r.resource,
        r.environment,
        r.region,
        r.flaps,
        r.duplicateCount,
        r.stateChanges,
        r.currentStatus
      ])
      downloadCsv(
        'top-flapping-interfaces.csv',
        ['resource', 'environment', 'region', 'flaps', 'duplicate_count', 'state_changes', 'current_status'],
        rows
      )
    },
    exportLongestCsv() {
      const rows = this.topLongestOutages.map(r => [
        r.id,
        r.resource,
        r.environment,
        r.region,
        r.severity,
        r.status,
        r.durationMinutes
      ])
      downloadCsv(
        'longest-active-outages.csv',
        ['id', 'resource', 'environment', 'region', 'severity', 'status', 'duration_minutes'],
        rows
      )
    },
    formatAge(sec: number): string {
      return formatRelativeAge(sec)
    },
    heartbeatBarPct(hb: any): number {
      const lat = Number(hb.latencyMs || 0)
      return Math.min(100, Math.max(8, Math.round((lat / 2500) * 100)))
    },
    pluginPillClass(p: any): string {
      if (!p.enabled) return 'noc-plugin-pill--disabled'
      if (p.lastError) return 'noc-plugin-pill--error'
      return 'noc-plugin-pill--ok'
    },
    pluginDotClass(p: any): string {
      if (!p.enabled) return 'noc-status-dot--disabled'
      if (p.lastError) return 'noc-status-dot--expired'
      return 'noc-status-dot--ok'
    },
    pluginStateLabel(p: any): string {
      if (!p.enabled) return 'Off'
      if (p.lastError) return 'Error'
      return 'Active'
    },
    pluginTooltip(p: any): string {
      const parts = [p.displayName || p.name]
      parts.push(`Enabled: ${p.enabled ? 'Yes' : 'No'}`)
      if (p.lastSentAt) parts.push(`Last sent: ${formatISTTime(p.lastSentAt, true)} IST`)
      if (p.lastError) parts.push(`Last error: ${p.lastError}`)
      return parts.join('\n')
    }
  }
})
</script>

<style scoped>
.noc-dashboard {
  background: #F8FAFC;
  min-height: calc(100vh - 64px);
  padding: 0 20px 28px;
  font-variant-numeric: tabular-nums;
}

/* Sticky Top Control Header */
.noc-header {
  position: sticky;
  top: 0;
  z-index: 5;
  background: rgba(248, 250, 252, 0.96);
  backdrop-filter: blur(4px);
  border-bottom: 1px solid #E2E8F0;
  margin: 0 -20px 16px;
  padding: 12px 20px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.noc-header__left {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.noc-header__title-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.noc-header__title {
  margin: 0;
  font-size: 18px;
  font-weight: 700;
  color: #0F172A;
  letter-spacing: -0.02em;
  line-height: 1.2;
}

.noc-updated-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  font-weight: 500;
  color: #475569;
  background: #FFFFFF;
  border: 1px solid #E2E8F0;
  border-radius: 4px;
  padding: 2px 8px;
}

.noc-live-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #94A3B8;
}

.noc-live-dot--active {
  background: #16A34A;
}

.noc-active-filters {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.noc-filter-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  font-weight: 500;
  color: #0F172A;
  background: #FFFFFF;
  border: 1px solid #CBD5E1;
  border-radius: 4px;
  padding: 1px 7px;
  cursor: pointer;
}

.noc-filter-chip:hover {
  background: #F1F5F9;
}

.noc-chip-x {
  color: #64748B;
  font-weight: 700;
}

.noc-clear-link {
  background: none;
  border: none;
  color: #2563EB;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  padding: 0 2px;
}

.noc-clear-link:hover {
  text-decoration: underline;
}

.noc-header__controls {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 10px;
  min-width: 0;
}

.noc-segmented {
  display: inline-flex;
  flex-wrap: nowrap;
  flex-shrink: 0;
  background: #FFFFFF;
  border: 1px solid #E2E8F0;
  border-radius: 6px;
}

.noc-seg-btn {
  background: transparent;
  border: none;
  border-right: 1px solid #E2E8F0;
  padding: 5px 11px;
  font-size: 11.5px;
  font-weight: 500;
  line-height: 1.25;
  color: #475569;
  cursor: pointer;
  white-space: nowrap;
  flex-shrink: 0;
  box-sizing: border-box;
  transition: background-color 0.12s ease, color 0.12s ease;
}

.noc-seg-btn:first-child {
  border-top-left-radius: 5px;
  border-bottom-left-radius: 5px;
}

.noc-seg-btn:last-child {
  border-right: none;
  border-top-right-radius: 5px;
  border-bottom-right-radius: 5px;
}

.noc-seg-btn:hover {
  background: #F8FAFC;
  color: #0F172A;
}

.noc-seg-btn--active {
  background: #0F172A;
  color: #FFFFFF;
}

.noc-seg-btn--active:hover {
  background: #1E293B;
  color: #FFFFFF;
}

.noc-select {
  background: #FFFFFF;
  border: 1px solid #E2E8F0;
  border-radius: 6px;
  padding: 5px 10px;
  font-size: 11.5px;
  font-weight: 500;
  line-height: 1.25;
  color: #334155;
  height: 30px;
  min-width: 140px;
  flex-shrink: 0;
  cursor: pointer;
  outline: none;
}

.noc-select:focus {
  border-color: #64748B;
}

.noc-refresh-group {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.noc-auto-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: #FFFFFF;
  border: 1px solid #E2E8F0;
  border-radius: 6px;
  padding: 4px 8px;
  height: 29px;
  font-size: 11px;
  font-weight: 600;
  color: #64748B;
  cursor: pointer;
}

.noc-auto-toggle--on {
  color: #0F172A;
  border-color: #CBD5E1;
}

.noc-auto-track {
  width: 24px;
  height: 13px;
  border-radius: 999px;
  background: #CBD5E1;
  position: relative;
  display: inline-block;
  transition: background-color 0.15s ease;
}

.noc-auto-toggle--on .noc-auto-track {
  background: #16A34A;
}

.noc-auto-thumb {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: #FFFFFF;
  position: absolute;
  top: 2px;
  left: 2px;
  transition: transform 0.15s ease;
}

.noc-auto-toggle--on .noc-auto-thumb {
  transform: translateX(11px);
}

.noc-refresh-btn {
  width: 29px;
  height: 29px;
  border-radius: 6px;
  border: 1px solid #E2E8F0;
  background: #FFFFFF;
  color: #334155;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.noc-refresh-btn:hover {
  background: #F1F5F9;
  border-color: #CBD5E1;
}

.noc-refresh-btn--spin .v-icon {
  animation: noc-spin 0.8s linear infinite;
}

@keyframes noc-spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

/* Custom Range Popover */
.noc-custom-popover {
  background: #FFFFFF;
  border: 1px solid #CBD5E1;
  border-radius: 6px;
  padding: 12px 14px;
  width: 250px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.noc-custom-popover__title {
  font-size: 12px;
  font-weight: 700;
  color: #0F172A;
}

.noc-custom-label {
  display: flex;
  flex-direction: column;
  gap: 3px;
  font-size: 11px;
  font-weight: 600;
  color: #475569;
}

.noc-custom-input {
  border: 1px solid #CBD5E1;
  border-radius: 4px;
  padding: 4px 8px;
  font-size: 12px;
  color: #0F172A;
  font-variant-numeric: tabular-nums;
}

.noc-custom-error {
  font-size: 11px;
  color: #DC2626;
}

.noc-custom-actions {
  display: flex;
  justify-content: flex-end;
  gap: 6px;
  margin-top: 2px;
}

.noc-btn-ghost,
.noc-btn-primary {
  border-radius: 4px;
  padding: 4px 10px;
  font-size: 11.5px;
  font-weight: 600;
  cursor: pointer;
}

.noc-btn-ghost {
  background: #FFFFFF;
  border: 1px solid #E2E8F0;
  color: #475569;
}

.noc-btn-primary {
  background: #0F172A;
  border: 1px solid #0F172A;
  color: #FFFFFF;
}

/* Error Banner */
.noc-error-banner {
  background: #FEF2F2;
  border: 1px solid #FECACA;
  color: #991B1B;
  border-radius: 6px;
  padding: 8px 12px;
  font-size: 12px;
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 14px;
}

/* Grid Layout */
.noc-grid-container {
  display: flex;
  flex-direction: column;
  gap: 14px;
  max-width: 1680px;
  margin: 0 auto;
}

.noc-kpi-row {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
}

.noc-row {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 14px;
}

.noc-col-8 { grid-column: span 8; min-width: 0; }
.noc-col-7 { grid-column: span 7; min-width: 0; }
.noc-col-6 { grid-column: span 6; min-width: 0; }
.noc-col-5 { grid-column: span 5; min-width: 0; }
.noc-col-4 { grid-column: span 4; min-width: 0; }

@media (max-width: 1280px) {
  .noc-kpi-row {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .noc-col-8,
  .noc-col-7,
  .noc-col-5,
  .noc-col-4 {
    grid-column: span 6;
  }
}

@media (max-width: 900px) {
  .noc-kpi-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .noc-col-8,
  .noc-col-7,
  .noc-col-6,
  .noc-col-5,
  .noc-col-4 {
    grid-column: span 12;
  }
}

@media (max-width: 560px) {
  .noc-kpi-row {
    grid-template-columns: 1fr;
  }
  .noc-dashboard {
    padding: 0 12px 24px;
  }
  .noc-header {
    margin: 0 -12px 12px;
    padding: 10px 12px;
  }
}

.noc-chart-box {
  position: relative;
  width: 100%;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.noc-chart-box--300 {
  height: 300px;
  min-height: 300px;
}

.noc-chart-box--290 {
  height: 290px;
  min-height: 290px;
}

.noc-chart-box--145 {
  height: 145px;
  min-height: 145px;
}

.noc-chart-canvas {
  width: 100% !important;
  height: 100% !important;
  min-height: 100% !important;
  display: flex !important;
  flex-direction: column !important;
  flex: 1 1 auto !important;
}

.noc-chart-box >>> x-vue-echarts {
  width: 100% !important;
  height: 100% !important;
  display: flex !important;
  flex-direction: column !important;
  min-width: 0 !important;
  min-height: 0 !important;
}

.noc-chart-box >>> .vue-echarts-inner {
  width: 100% !important;
  height: 100% !important;
  flex: 1 1 auto !important;
  min-width: 0 !important;
  min-height: 0 !important;
}

/* Card Header Mini Controls */
.noc-mini-toggle {
  border: 1px solid #E2E8F0;
  background: #FFFFFF;
  color: #64748B;
  border-radius: 4px;
  padding: 3px 8px;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}

.noc-mini-toggle--active {
  background: #F1F5F9;
  border-color: #CBD5E1;
  color: #0F172A;
}

.noc-mini-seg {
  display: inline-flex;
  border: 1px solid #E2E8F0;
  border-radius: 4px;
  overflow: hidden;
  background: #FFFFFF;
}

.noc-mini-seg-btn {
  border: none;
  border-right: 1px solid #E2E8F0;
  background: transparent;
  color: #64748B;
  font-size: 11px;
  font-weight: 600;
  padding: 3px 8px;
  cursor: pointer;
}

.noc-mini-seg-btn:last-child {
  border-right: none;
}

.noc-mini-seg-btn--active {
  background: #0F172A;
  color: #FFFFFF;
}

/* Pipeline Health Panel */
.noc-blackout-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  font-weight: 600;
  padding: 3px 8px;
  border-radius: 4px;
  border: 1px solid #E2E8F0;
  background: #F8FAFC;
  color: #475569;
  cursor: pointer;
}

.noc-blackout-badge--readonly,
.noc-plugin-pill--readonly {
  cursor: default;
}

.noc-blackout-badge--active {
  background: #FFFBEB;
  border-color: #FDE68A;
  color: #B45309;
}

.noc-pipeline-layout {
  display: flex;
  flex-direction: column;
  gap: 10px;
  height: 100%;
}

.noc-pipeline-chart-wrap {
  min-height: 120px;
}

.noc-inline-empty {
  height: 110px;
  border: 1px dashed #E2E8F0;
  border-radius: 4px;
  background: #F8FAFC;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  font-size: 12px;
  color: #64748B;
}

.noc-health-section {
  border-top: 1px solid #F1F5F9;
  padding-top: 8px;
}

.noc-health-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: #64748B;
  margin-bottom: 6px;
}

.noc-health-link {
  font-size: 11px;
  font-weight: 600;
  text-transform: none;
  letter-spacing: 0;
  color: #2563EB;
  text-decoration: none;
}

.noc-health-link:hover {
  text-decoration: underline;
}

.noc-health-empty {
  font-size: 11.5px;
  color: #94A3B8;
  padding: 2px 0;
}

.noc-hb-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.noc-hb-item {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 72px 46px;
  align-items: center;
  gap: 8px;
}

.noc-hb-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.noc-hb-origin {
  font-size: 11.5px;
  font-weight: 500;
  color: #0F172A;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.noc-hb-age {
  font-size: 10.5px;
  color: #94A3B8;
  white-space: nowrap;
}

.noc-hb-meter {
  height: 5px;
  background: #F1F5F9;
  border-radius: 999px;
  overflow: hidden;
}

.noc-hb-bar {
  height: 100%;
  border-radius: 999px;
}

.noc-hb-bar--ok { background: #16A34A; }
.noc-hb-bar--slow { background: #F59E0B; }
.noc-hb-bar--expired { background: #DC2626; }

.noc-hb-lat {
  font-size: 11px;
  font-weight: 600;
  color: #475569;
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.noc-status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
}

.noc-status-dot--ok { background: #16A34A; }
.noc-status-dot--slow { background: #F59E0B; }
.noc-status-dot--expired { background: #DC2626; }
.noc-status-dot--disabled { background: #94A3B8; }

.noc-plugin-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.noc-plugin-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border: 1px solid #E2E8F0;
  border-radius: 4px;
  padding: 4px 8px;
  font-size: 11.5px;
  cursor: pointer;
  background: #FFFFFF;
}

.noc-plugin-pill:hover {
  border-color: #CBD5E1;
}

.noc-plugin-pill--ok {
  background: #F0FDF4;
  border-color: #DCFCE7;
}

.noc-plugin-pill--error {
  background: #FEF2F2;
  border-color: #FEE2E2;
}

.noc-plugin-pill--disabled {
  background: #F8FAFC;
  border-color: #E2E8F0;
  color: #64748B;
}

.noc-plugin-name {
  font-weight: 600;
  color: #0F172A;
}

.noc-plugin-pill--disabled .noc-plugin-name {
  color: #64748B;
}

.noc-plugin-state {
  font-size: 10.5px;
  font-weight: 600;
  color: #475569;
}
</style>

<style>
.noc-dashboard .dashboard-chart,
.noc-dashboard x-vue-echarts.dashboard-chart {
  width: 100% !important;
  height: 300px !important;
  min-height: 300px !important;
  display: flex !important;
  flex-direction: column !important;
}

.noc-dashboard .dashboard-chart .vue-echarts-inner {
  width: 100% !important;
  height: 300px !important;
  min-height: 300px !important;
  flex: 1 1 auto !important;
}

.noc-dashboard .kpi-sparkline-chart,
.noc-dashboard x-vue-echarts.kpi-sparkline-chart {
  width: 100% !important;
  height: 38px !important;
  min-height: 38px !important;
  display: flex !important;
  flex-direction: column !important;
}

.noc-dashboard .kpi-sparkline-chart .vue-echarts-inner {
  width: 100% !important;
  height: 38px !important;
  min-height: 38px !important;
  flex: 1 1 auto !important;
}

.noc-dashboard .incident-workload-chart,
.noc-dashboard x-vue-echarts.incident-workload-chart {
  width: 100% !important;
  height: 135px !important;
  min-height: 135px !important;
  display: flex !important;
  flex-direction: column !important;
}

.noc-dashboard .incident-workload-chart .vue-echarts-inner {
  width: 100% !important;
  height: 135px !important;
  min-height: 135px !important;
  flex: 1 1 auto !important;
}
</style>
