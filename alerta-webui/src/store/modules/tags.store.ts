import TagsApi from '@/services/api/tag.service'

const namespaced = true

const state = {
  isLoading: false,
  tags: []
}

const mutations = {
  SET_LOADING(state) {
    state.isLoading = true
  },
  SET_TAGS(state, tags) {
    state.isLoading = false
    state.tags = tags || []
  },
  RESET_LOADING(state) {
    state.isLoading = false
  }
}

const actions = {
  getTags({ commit }, query = {}) {
    commit('SET_LOADING')
    return TagsApi.getTags(query)
      .then(({ tags }) => {
        commit('SET_TAGS', tags)
        return tags
      })
      .catch(err => {
        commit('RESET_LOADING')
        throw err
      })
  },
  createTag({ dispatch }, payload) {
    return TagsApi.createTag(payload).then(res => {
      dispatch('getTags')
      return res
    })
  },
  updateTag({ dispatch }, [tagName, payload]) {
    return TagsApi.updateTag(tagName, payload).then(res => {
      dispatch('getTags')
      return res
    })
  },
  deleteTag({ dispatch }, [tagName, removeFromAlerts = false]) {
    return TagsApi.deleteTag(tagName, removeFromAlerts).then(res => {
      dispatch('getTags')
      return res
    })
  },
  reapplyRules({ dispatch }) {
    return TagsApi.reapplyRules().then(res => {
      dispatch('getTags')
      return res
    })
  }
}

const getters = {
  tags: state => state.tags,
  tagMap: state => {
    const map: Record<string, any> = {}
    for (const tag of state.tags || []) {
      if (tag && tag.name) {
        map[String(tag.name).toLowerCase()] = tag
      }
    }
    return map
  },
  tagNames: state => {
    return (state.tags || [])
      .map(t => t.name)
      .filter(n => !!n)
      .sort((a, b) => a.localeCompare(b, undefined, { sensitivity: 'base' }))
  }
}

export default {
  namespaced,
  state,
  mutations,
  actions,
  getters
}
