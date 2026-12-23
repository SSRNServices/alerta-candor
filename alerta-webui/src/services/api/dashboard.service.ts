import api from './index'

export interface DashboardQueryParams {
  range?: string
  environment?: string | null
  tag?: string | null
  from?: string | null
  to?: string | null
}

export default {
  getMetrics(params: DashboardQueryParams = {}) {
    const cleanParams: Record<string, string> = {}
    if (params.range) cleanParams.range = params.range
    if (params.environment && params.environment !== 'ALL') {
      cleanParams.environment = params.environment
    }
    if (params.tag) cleanParams.tag = params.tag
    if (params.range === 'custom') {
      if (params.from) cleanParams.from = params.from
      if (params.to) cleanParams.to = params.to
    }
    return api.get('/dashboard/metrics', {params: cleanParams})
  }
}
