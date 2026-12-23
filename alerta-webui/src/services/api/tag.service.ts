import api from './index'

export default {
  getTags(query: object = {}) {
    return api.get('/tags', { params: query })
  },
  createTag(data: { name: string; description?: string; color?: string }) {
    return api.post('/tag', data)
  },
  updateTag(
    tagName: string,
    data: { name?: string; description?: string; color?: string }
  ) {
    return api.put(`/tag/${encodeURIComponent(tagName)}`, data)
  },
  deleteTag(tagName: string, removeFromAlerts = false) {
    return api.delete(`/tag/${encodeURIComponent(tagName)}`, {
      params: removeFromAlerts ? { removeFromAlerts: 'true' } : {}
    })
  }
}
