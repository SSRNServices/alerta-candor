import api from './index'

export default {
  createIncident(data: object) {
    return api.post('/incident', data)
  },
  getIncidents(query: object) {
    const config = {
      params: query
    }
    return api.get('/incidents', config)
  },
  getIncident(incidentId: string) {
    return api.get(`/incident/${incidentId}`)
  },
  updateIncident(incidentId: string, data: object) {
    return api.put(`/incident/${incidentId}`, data)
  },
  actionIncident(incidentId: string, data: object) {
    return api.post(`/incident/${incidentId}/action`, data)
  },
  addAlerts(incidentId: string, alertIds: string[]) {
    return api.post(`/incident/${incidentId}/alerts`, {alertIds})
  },
  removeAlert(incidentId: string, alertId: string) {
    return api.delete(`/incident/${incidentId}/alerts/${alertId}`)
  },
  removeAlerts(incidentId: string, alertIds: string[]) {
    return api.post(`/incident/${incidentId}/alerts/remove`, {alertIds})
  },
  addNote(incidentId: string, data: object) {
    return api.post(`/incident/${incidentId}/note`, data)
  },
  deleteNote(incidentId: string, noteId: string) {
    return api.delete(`/incident/${incidentId}/note/${noteId}`)
  },
  deleteIncident(incidentId: string) {
    return api.delete(`/incident/${incidentId}`)
  },
  assignAlertsToIncident(data: object) {
    return api.put('/alerts/incident', data)
  }
}
