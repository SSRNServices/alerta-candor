import api from './index'

export default {
  getTags(query: object = {}) {
    return api.get('/tags', { params: query })
  },
  createTag(data: {
    name: string
    description?: string
    color?: string
    matchPatterns?: string[]
    applyToExisting?: boolean
  }) {
    return api.post('/tag', data)
  },
  updateTag(
    tagName: string,
    data: {
      name?: string
      description?: string
      color?: string
      matchPatterns?: string[]
      applyToExisting?: boolean
    }
  ) {
    return api.put(`/tag/${encodeURIComponent(tagName)}`, data)
  },
  deleteTag(tagName: string, removeFromAlerts = false) {
    return api.delete(`/tag/${encodeURIComponent(tagName)}`, {
      params: removeFromAlerts ? { removeFromAlerts: 'true' } : {}
    })
  },
  reapplyRules() {
    return api.post('/tags/reapply', {})
  }
}
