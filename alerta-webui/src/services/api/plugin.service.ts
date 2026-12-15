import api from './index'

export default {
  getPlugins(reveal = true) {
    return api.get('/admin/plugins', {
      params: reveal ? {reveal: true} : {}
    })
  },
  updatePlugin(name: string, data: object, reveal = true) {
    return api.put(`/admin/plugins/${name}`, data, {
      params: reveal ? {reveal: true} : {}
    })
  },
  testSlackPlugin(data: object = {}) {
    return api.post('/admin/plugins/slack/test', data)
  },
  testTelegramPlugin(data: object = {}) {
    return api.post('/admin/plugins/telegram/test', data)
  }
}
