import { defineStore } from 'pinia'
import { api } from '../api'

export const useCaseStore = defineStore('case', {
  state: () => ({ cases: [], currentId: null, current: null }),
  actions: {
    async loadCases() {
      const { data } = await api.get('/cases')
      this.cases = data
      if (!this.currentId && data.length) await this.select(data[0].id)
    },
    async select(id) {
      this.currentId = id
      const { data } = await api.get(`/cases/${id}`)
      this.current = data
    },
    async refresh() {
      if (this.currentId) await this.select(this.currentId)
      const { data } = await api.get('/cases')
      this.cases = data
    },
  },
})