import 'echarts'
import {use} from 'echarts/core'
import {CanvasRenderer} from 'echarts/renderers'
import {
  LineChart,
  BarChart,
  PieChart,
  SunburstChart,
  HeatmapChart,
  ScatterChart,
  EffectScatterChart,
  GaugeChart
} from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
  DataZoomComponent,
  DataZoomInsideComponent,
  DataZoomSliderComponent,
  VisualMapComponent,
  VisualMapContinuousComponent,
  VisualMapPiecewiseComponent,
  TitleComponent,
  ToolboxComponent,
  MarkLineComponent,
  MarkPointComponent,
  AriaComponent
} from 'echarts/components'
import VChart from 'vue-echarts'

use([
  CanvasRenderer,
  LineChart,
  BarChart,
  PieChart,
  SunburstChart,
  HeatmapChart,
  ScatterChart,
  EffectScatterChart,
  GaugeChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  DataZoomComponent,
  DataZoomInsideComponent,
  DataZoomSliderComponent,
  VisualMapComponent,
  VisualMapContinuousComponent,
  VisualMapPiecewiseComponent,
  TitleComponent,
  ToolboxComponent,
  MarkLineComponent,
  MarkPointComponent,
  AriaComponent
])

export function safeNum(val: any, fallback = 0): number {
  const n = Number(val)
  return Number.isFinite(n) ? n : fallback
}

export function safeNumArray(arr: any): number[] {
  if (!Array.isArray(arr)) return []
  return arr.map(v => safeNum(v, 0))
}

export function safeChartOption(builder: () => object): object {
  try {
    const opt = builder()
    return opt && typeof opt === 'object' ? opt : {}
  } catch (err) {
    // eslint-disable-next-line no-console
    console.error('[Dashboard] Failed to build ECharts option:', err)
    return {}
  }
}

export const NOC_COLORS = {
  critical: '#DC2626',
  criticalAlt: '#F78122',
  major: '#EA580C',
  majorAlt: '#F59E0B',
  warning: '#2563EB',
  minor: '#CA8A04',
  normal: '#16A34A',
  open: '#EA580C',
  ack: '#F59E0B',
  shelved: '#2563EB',
  closed: '#16A34A',
  slate900: '#0F172A',
  slate700: '#334155',
  slate600: '#475569',
  slate500: '#64748B',
  slate400: '#94A3B8',
  slate300: '#CBD5E1',
  slate200: '#E2E8F0',
  slate100: '#F1F5F9',
  slate50: '#F8FAFC',
  white: '#FFFFFF',
  env: {
    'Last Mile': '#EA580C',
    Production: '#2563EB',
    System: '#475569',
    Unknown: '#94A3B8'
  } as Record<string, string>,
  severity: {
    critical: '#DC2626',
    major: '#EA580C',
    warning: '#2563EB',
    minor: '#CA8A04',
    normal: '#16A34A',
    cleared: '#16A34A',
    ok: '#16A34A',
    informational: '#16A34A',
    indeterminate: '#64748B',
    unknown: '#94A3B8'
  } as Record<string, string>
}

export const TOOLTIP_BASE = {
  backgroundColor: '#FFFFFF',
  borderColor: '#CBD5E1',
  borderWidth: 1,
  textStyle: {
    color: '#0F172A',
    fontSize: 12,
    fontFamily: 'Roboto, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif'
  },
  extraCssText: 'box-shadow: 0 2px 8px rgba(15, 23, 42, 0.08); border-radius: 6px; font-variant-numeric: tabular-nums;'
}

export const AXIS_LINE_STYLE = {color: '#E2E8F0', width: 1}
export const SPLIT_LINE_STYLE = {color: '#F1F5F9', width: 1, type: 'solid' as const}
export const AXIS_LABEL_STYLE = {
  color: '#64748B',
  fontSize: 11,
  fontFamily: 'Roboto, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif'
}

export function formatDurationMin(minutes: number | null | undefined): string {
  const m = Number(minutes || 0)
  if (m <= 0) return '0m'
  if (m < 1) return `${Math.round(m * 60)}s`
  if (m < 60) return `${m.toFixed(m < 10 ? 1 : 0)}m`
  const totalMin = Math.round(m)
  if (totalMin < 1440) {
    const h = Math.floor(totalMin / 60)
    const rem = totalMin % 60
    return rem > 0 ? `${h}h ${rem}m` : `${h}h`
  }
  const d = Math.floor(totalMin / 1440)
  const h = Math.floor((totalMin % 1440) / 60)
  return h > 0 ? `${d}d ${h}h` : `${d}d`
}

export function formatISTTime(isoUtc: string | null | undefined, includeDate = false): string {
  if (!isoUtc) return '--'
  const date = new Date(isoUtc)
  if (Number.isNaN(date.getTime())) return '--'
  const opts: Intl.DateTimeFormatOptions = {
    timeZone: 'Asia/Kolkata',
    hour12: false,
    hour: '2-digit',
    minute: '2-digit'
  }
  if (includeDate) {
    opts.day = '2-digit'
    opts.month = 'short'
  } else {
    opts.second = '2-digit'
  }
  return new Intl.DateTimeFormat('en-IN', opts).format(date)
}

export function formatBucketLabel(isoUtc: string, range: string): string {
  const date = new Date(isoUtc)
  if (Number.isNaN(date.getTime())) return isoUtc
  const isMultiDay = range === '7d' || range === '30d' || range === 'custom'
  if (range === '30d') {
    return new Intl.DateTimeFormat('en-IN', {
      timeZone: 'Asia/Kolkata',
      day: '2-digit',
      month: 'short'
    }).format(date)
  }
  if (isMultiDay) {
    return new Intl.DateTimeFormat('en-IN', {
      timeZone: 'Asia/Kolkata',
      day: '2-digit',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false
    }).format(date)
  }
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false
  }).format(date)
}

export function formatRelativeAge(seconds: number | null | undefined): string {
  const s = Math.max(0, Math.round(Number(seconds || 0)))
  if (s < 60) return `${s}s ago`
  if (s < 3600) return `${Math.floor(s / 60)}m ago`
  if (s < 86400) return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m ago`
  return `${Math.floor(s / 86400)}d ago`
}

export function downloadCsv(filename: string, headers: string[], rows: Array<Array<string | number>>): void {
  const escapeCell = (val: string | number) => {
    const str = String(val ?? '')
    return /[",\n]/.test(str) ? `"${str.replace(/"/g, '""')}"` : str
  }
  const csv = [headers.map(escapeCell).join(',')]
    .concat(rows.map(row => row.map(escapeCell).join(',')))
    .join('\n')
  const blob = new Blob([csv], {type: 'text/csv;charset=utf-8;'})
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

export function exportChartPng(chartRef: any, filename: string): void {
  if (!chartRef || typeof chartRef.getDataURL !== 'function') return
  const dataUrl = chartRef.getDataURL({
    type: 'png',
    pixelRatio: 2,
    backgroundColor: '#FFFFFF'
  })
  const link = document.createElement('a')
  link.href = dataUrl
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
}

export {VChart}
