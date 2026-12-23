<template>
  <div
    class="kpi-card"
    :class="{'kpi-card--clickable': clickable}"
    @click="clickable && $emit('click')"
  >
    <template v-if="loading">
      <div class="kpi-skel kpi-skel--label" />
      <div class="kpi-skel kpi-skel--value" />
      <div class="kpi-skel kpi-skel--spark" />
    </template>
    <template v-else>
      <div class="kpi-card__top">
        <span class="kpi-card__label">{{ label }}</span>
        <span
          v-if="badge"
          class="kpi-card__badge"
        >{{ badge }}</span>
      </div>

      <div class="kpi-card__main">
        <div class="kpi-card__value-wrap">
          <span class="kpi-card__value">{{ formattedValue }}</span>
          <span
            v-if="unit"
            class="kpi-card__unit"
          >{{ unit }}</span>
        </div>

        <span
          v-if="deltaText"
          class="kpi-delta"
          :class="deltaClass"
          :title="`Previous period: ${previousFormatted}${unit || ''}`"
        >
          {{ deltaText }}
        </span>
      </div>

      <div class="kpi-card__spark">
        <v-chart
          v-if="hasSparkline"
          :option="sparkOption"
          :autoresize="true"
          class="kpi-spark-chart kpi-sparkline-chart"
          style="width: 100%; height: 38px;"
        />
        <div
          v-else
          class="kpi-spark-empty"
        >
          No trend samples
        </div>
      </div>
    </template>
  </div>
</template>

<script lang="ts">
import Vue from 'vue'
import {VChart, NOC_COLORS, TOOLTIP_BASE, formatBucketLabel} from './echarts'

export default Vue.extend({
  name: 'KpiSparklineCard',
  components: {VChart},
  props: {
    label: {type: String, required: true},
    value: {type: Number, default: 0},
    unit: {type: String, default: ''},
    decimals: {type: Number, default: 0},
    previous: {type: Number, default: 0},
    delta: {type: Number, default: 0},
    deltaPct: {type: Number, default: null},
    badge: {type: String, default: ''},
    color: {type: String, default: NOC_COLORS.slate600},
    sparkline: {type: Array, default: () => []},
    timestamps: {type: Array, default: () => []},
    range: {type: String, default: '24h'},
    loading: {type: Boolean, default: false},
    invertGood: {type: Boolean, default: true},
    clickable: {type: Boolean, default: false}
  },
  computed: {
    formattedValue(): string {
      const num = Number(this.value || 0)
      if (this.decimals > 0) return num.toFixed(this.decimals)
      return Math.round(num).toLocaleString('en-IN')
    },
    previousFormatted(): string {
      const num = Number(this.previous || 0)
      if (this.decimals > 0) return num.toFixed(this.decimals)
      return Math.round(num).toLocaleString('en-IN')
    },
    deltaText(): string {
      if (this.delta === 0 || (this.previous === 0 && this.value === 0)) {
        return '— 0'
      }
      const arrow = this.delta > 0 ? '▲' : '▼'
      if (this.deltaPct !== null && this.deltaPct !== undefined) {
        const absPct = Math.abs(this.deltaPct)
        return `${arrow} ${absPct > 999 ? '>999' : absPct.toFixed(1)}%`
      }
      const absDelta = this.decimals > 0 ? Math.abs(this.delta).toFixed(this.decimals) : Math.abs(Math.round(this.delta))
      return `${arrow} ${absDelta}${this.unit}`
    },
    deltaClass(): string {
      if (this.delta === 0) return 'kpi-delta--flat'
      const isUp = this.delta > 0
      const isGood = this.invertGood ? !isUp : isUp
      return isGood ? 'kpi-delta--good' : 'kpi-delta--bad'
    },
    hasSparkline(): boolean {
      return Array.isArray(this.sparkline) && this.sparkline.length > 0
    },
    sparkOption(): object {
      const data = (this.sparkline as number[]).map(v => Number(v || 0))
      const labels = (this.timestamps as string[]).map(t => formatBucketLabel(t, this.range))
      const stroke = this.color
      return {
        animation: false,
        grid: {left: 0, right: 0, top: 4, bottom: 2},
        tooltip: {
          ...TOOLTIP_BASE,
          trigger: 'axis',
          confine: true,
          padding: [4, 8],
          axisPointer: {
            type: 'line',
            lineStyle: {color: NOC_COLORS.slate300, width: 1}
          },
          formatter: (params: any[]) => {
            if (!params || !params.length) return ''
            const p = params[0]
            const lbl = labels[p.dataIndex] || ''
            const val = this.decimals > 0 ? Number(p.value).toFixed(this.decimals) : p.value
            return `<div style="font-size:11px;line-height:1.4"><span style="color:#64748B">${lbl}</span><br/><strong>${val}${this.unit}</strong></div>`
          }
        },
        xAxis: {
          type: 'category',
          show: false,
          boundaryGap: false,
          data: labels.length === data.length ? labels : data.map((_, i) => String(i))
        },
        yAxis: {
          type: 'value',
          show: false,
          min: 0,
          max: (val: {max: number}) => (val.max > 0 ? val.max * 1.15 : 1)
        },
        series: [
          {
            type: 'line',
            data,
            smooth: 0.25,
            showSymbol: false,
            symbol: 'circle',
            symbolSize: 4,
            lineStyle: {width: 1.75, color: stroke},
            itemStyle: {color: stroke},
            areaStyle: {
              color: {
                type: 'linear',
                x: 0,
                y: 0,
                x2: 0,
                y2: 1,
                colorStops: [
                  {offset: 0, color: `${stroke}26`},
                  {offset: 1, color: `${stroke}03`}
                ]
              }
            }
          }
        ]
      }
    }
  }
})
</script>

<style scoped>
.kpi-card {
  background: #FFFFFF;
  border: 1px solid #E2E8F0;
  border-radius: 6px;
  padding: 14px 16px 10px;
  display: flex;
  flex-direction: column;
  min-width: 0;
  transition: border-color 0.15s ease;
}

.kpi-card--clickable {
  cursor: pointer;
}

.kpi-card--clickable:hover {
  border-color: #CBD5E1;
}

.kpi-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}

.kpi-card__label {
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #64748B;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.kpi-card__badge {
  font-size: 10.5px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  color: #475569;
  background: #F1F5F9;
  border: 1px solid #E2E8F0;
  border-radius: 4px;
  padding: 1px 6px;
  white-space: nowrap;
}

.kpi-card__main {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.kpi-card__value-wrap {
  display: flex;
  align-items: baseline;
  gap: 3px;
  min-width: 0;
}

.kpi-card__value {
  font-size: 26px;
  font-weight: 700;
  line-height: 1.1;
  color: #0F172A;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.02em;
}

.kpi-card__unit {
  font-size: 13px;
  font-weight: 500;
  color: #64748B;
  font-variant-numeric: tabular-nums;
}

.kpi-delta {
  font-size: 11px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  padding: 2px 6px;
  border-radius: 4px;
  white-space: nowrap;
}

.kpi-delta--good {
  color: #15803D;
  background: #F0FDF4;
  border: 1px solid #DCFCE7;
}

.kpi-delta--bad {
  color: #B91C1C;
  background: #FEF2F2;
  border: 1px solid #FEE2E2;
}

.kpi-delta--flat {
  color: #64748B;
  background: #F8FAFC;
  border: 1px solid #E2E8F0;
}

.kpi-card__spark {
  height: 38px;
  min-height: 38px;
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  position: relative;
}

.kpi-spark-chart {
  width: 100% !important;
  height: 38px !important;
  min-height: 38px !important;
  display: flex !important;
  flex-direction: column !important;
}

.kpi-card__spark >>> x-vue-echarts {
  width: 100% !important;
  height: 38px !important;
  min-height: 38px !important;
  display: flex !important;
  flex-direction: column !important;
}

.kpi-card__spark >>> .vue-echarts-inner {
  width: 100% !important;
  height: 38px !important;
  min-height: 38px !important;
  flex: 1 1 auto !important;
}

.kpi-spark-empty {
  width: 100%;
  height: 2px;
  border-top: 1px dashed #E2E8F0;
  font-size: 10px;
  color: #94A3B8;
  text-align: right;
  padding-top: 4px;
}

.kpi-skel {
  border-radius: 4px;
  background: linear-gradient(90deg, #F1F5F9 25%, #E2E8F0 50%, #F1F5F9 75%);
  background-size: 200% 100%;
  animation: kpi-shimmer 1.4s ease-in-out infinite;
}

.kpi-skel--label {
  height: 12px;
  width: 55%;
  margin-bottom: 12px;
}

.kpi-skel--value {
  height: 28px;
  width: 40%;
  margin-bottom: 12px;
}

.kpi-skel--spark {
  height: 36px;
  width: 100%;
}

@keyframes kpi-shimmer {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}
</style>
