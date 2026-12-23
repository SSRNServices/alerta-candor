import IncidentsApi from '@/services/api/incident.service'

const namespaced = true

const state = {
  isLoading: false,
  incidents: [],
  total: 0,
  statusCounts: {},
  severityCounts: {},
  incident: null,
  incidentAlerts: [],
  filter: {
    status: ['open', 'ack'],
    severity: null,
    assignee: null,
    q: null,
    dateRange: [null, null]
  },
  pagination: {
    page: 1,
    rowsPerPage: 20,
    sortBy: 'lastReceiveTime',
    descending: true,
    rowsPerPageItems: [10, 20, 50, 100]
  }
}

const mutations = {
  SET_LOADING(state) {
    state.isLoading = true
  },
  RESET_LOADING(state) {
    state.isLoading = false
  },
  SET_INCIDENTS(state, {incidents, total, statusCounts, severityCounts}) {
    state.isLoading = false
    state.incidents = incidents || []
    state.total = total || 0
    state.statusCounts = statusCounts || {}
    state.severityCounts = severityCounts || {}
  },
  SET_INCIDENT(state, {incident, alerts}) {
    state.isLoading = false
    state.incident = incident || null
    if (alerts !== undefined) {
      state.incidentAlerts = alerts || []
    }
  },
  SET_FILTER(state, filter) {
    state.filter = Object.assign({}, state.filter, filter)
  },
  SET_PAGINATION(state, pagination) {
    state.pagination = Object.assign({}, state.pagination, pagination)
  }
}

const actions = {
  getIncidents({commit, state}) {
    commit('SET_LOADING')
    const params = new URLSearchParams()

    if (state.filter.status && state.filter.status.length) {
      state.filter.status.forEach(s => params.append('status', s))
    }
    if (state.filter.severity) {
      params.append('severity', state.filter.severity)
    }
    if (state.filter.assignee) {
      params.append('assignee', state.filter.assignee)
    }
    if (state.filter.q) {
      params.append('q', state.filter.q)
    }

    const dr = state.filter.dateRange || [null, null]
    if (dr[0] > 0) {
      params.append('from-date', new Date(dr[0] * 1000).toISOString())
    } else if (dr[0] < 0) {
      params.append('from-date', new Date(Date.now() + dr[0] * 1000).toISOString())
    }
    if (dr[1] > 0) {
      params.append('to-date', new Date(dr[1] * 1000).toISOString())
    } else if (dr[1] < 0) {
      params.append('to-date', new Date(Date.now() + dr[1] * 1000).toISOString())
    }

    const sortBy = state.pagination.sortBy || 'lastReceiveTime'
    params.append('sort-by', (state.pagination.descending ? '-' : '') + sortBy)
    params.append('page', String(state.pagination.page || 1))
    params.append('page-size', String(state.pagination.rowsPerPage || 20))

    return IncidentsApi.getIncidents(params)
      .then(data => {
        commit('SET_INCIDENTS', data)
        return data
      })
      .catch(err => {
        commit('RESET_LOADING')
        throw err
      })
  },
  getIncident({commit}, incidentId) {
    commit('SET_LOADING')
    return IncidentsApi.getIncident(incidentId)
      .then(data => {
        commit('SET_INCIDENT', data)
        return data
      })
      .catch(err => {
        commit('RESET_LOADING')
        throw err
      })
  },
  createIncident({dispatch}, payload) {
    return IncidentsApi.createIncident(payload).then(data => {
      dispatch(
        'notifications/success',
        {
          text: `Incident "${data.incident ? data.incident.title : ''}" created`,
          route: data.incident && data.incident.id ? `/incidents/${data.incident.id}` : null,
          action: 'OPEN',
          timeout: 6000
        },
        {root: true}
      )
      return data
    })
  },
  updateIncident({commit}, [incidentId, payload]) {
    return IncidentsApi.updateIncident(incidentId, payload).then(data => {
      commit('SET_INCIDENT', {incident: data.incident})
      return data
    })
  },
  actionIncident({dispatch}, args) {
    let incidentId
    let payload
    if (args.length === 2 && typeof args[1] === 'object') {
      ;[incidentId, payload] = args
    } else {
      const [id, action, text = '', closeAlerts = true] = args
      incidentId = id
      payload = {action, text, closeAlerts}
    }
    return IncidentsApi.actionIncident(incidentId, payload).then(data => {
      return dispatch('getIncident', incidentId).then(() => data)
    })
  },
  addAlerts({dispatch}, [incidentId, alertIds]) {
    return IncidentsApi.addAlerts(incidentId, alertIds).then(data => {
      dispatch('notifications/success', `Linked ${data.linkedCount || alertIds.length} alert(s)`, {root: true})
      return data
    })
  },
  removeAlert({dispatch}, [incidentId, alertId]) {
    return IncidentsApi.removeAlert(incidentId, alertId).then(data => {
      dispatch('notifications/success', 'Alert unlinked from incident', {root: true})
      return data
    })
  },
  removeAlerts({dispatch}, [incidentId, alertIds]) {
    return IncidentsApi.removeAlerts(incidentId, alertIds).then(data => {
      dispatch('notifications/success', `Removed ${data.removedCount || alertIds.length} alert(s) from incident`, {
        root: true
      })
      return dispatch('getIncident', incidentId).then(() => data)
    })
  },
  addNote({commit}, [incidentId, text]) {
    return IncidentsApi.addNote(incidentId, {text}).then(data => {
      commit('SET_INCIDENT', {incident: data.incident})
      return data
    })
  },
  deleteNote({commit}, [incidentId, noteId]) {
    return IncidentsApi.deleteNote(incidentId, noteId).then(data => {
      commit('SET_INCIDENT', {incident: data.incident})
      return data
    })
  },
  deleteIncident({dispatch}, incidentId) {
    return IncidentsApi.deleteIncident(incidentId).then(() => {
      dispatch('notifications/success', 'Incident deleted', {root: true})
    })
  },
  assignAlertsToIncident({dispatch}, payload) {
    return IncidentsApi.assignAlertsToIncident(payload).then(data => {
      dispatch(
        'notifications/success',
        {
          text: `Assigned ${data.linkedCount || payload.alertIds.length} alert(s) to incident "${data.incident.title}"`,
          route: data.incident && data.incident.id ? `/incidents/${data.incident.id}` : null,
          action: 'OPEN',
          timeout: 6000
        },
        {root: true}
      )
      return data
    })
  },
  setFilter({commit}, filter) {
    commit('SET_FILTER', filter)
  },
  resetFilter({commit}) {
    commit('SET_FILTER', {
      status: ['open', 'ack'],
      severity: null,
      assignee: null,
      q: null,
      dateRange: [null, null]
    })
  },
  setPagination({commit}, pagination) {
    commit('SET_PAGINATION', pagination)
  }
}

const getters = {
  incidents: state => state.incidents,
  incident: state => state.incident,
  incidentAlerts: state => state.incidentAlerts
}

export default {
  namespaced,
  state,
  mutations,
  actions,
  getters
}
