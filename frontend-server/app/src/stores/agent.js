import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { agentAdapter } from '../agent/adapter.js'

export const useAgent = defineStore('agent', () => {
  let sequence = 0
  let controller
  const sessions = ref([])
  const activeId = ref(0)
  const runningId = ref(null)
  const current = computed(() => sessions.value.find(s => s.id === activeId.value))
  function create() {
    const id = ++sequence
    sessions.value.unshift({ id, title: '新会话', draft: '', files: [], messages: [], tools: [], approval: null, status: '待命' })
    activeId.value = id
  }
  create()
  async function send(context, applyAction) {
    const session = current.value
    const prompt = session.draft.trim()
    if (!prompt || runningId.value !== null) return
    session.messages.push({ role: '用户', text: prompt, context, files: session.files.map(f => f.name) })
    if (session.messages.length === 1) session.title = prompt.slice(0, 20)
    const files = [...session.files]
    session.files = []
    session.draft = ''
    if (!agentAdapter.value) { session.status = '本地记录 · 未发送'; return }
    const job = new AbortController()
    controller = job
    runningId.value = session.id
    session.status = '执行中'
    try {
      const answer = await agentAdapter.value.run({ prompt, files, context, signal: job.signal,
        async onEvent(event) {
          if (!event || job.signal.aborted || controller !== job) return
          if (event.type === 'tool') session.tools.push({ name: String(event.name), status: String(event.status) })
          if (event.type === 'approval' && typeof event.id === 'string') session.approval = { id: event.id, label: String(event.label) }
          if (event.type === 'pageAction') await applyAction(event.action)
        } })
      if (!job.signal.aborted) {
        session.messages.push({ role: 'DSH', text: String(answer) })
        session.status = '已完成'
      }
    } catch (error) {
      session.status = job.signal.aborted ? '已停止' : '执行失败 · ' + error.message
    } finally {
      if (job.signal.aborted) session.status = '已停止'
      session.approval = null
      runningId.value = null
      controller = null
    }
  }
  function stop() { controller?.abort() }
  async function decide(approved) {
    const session = current.value
    const request = session.approval
    if (!request || typeof agentAdapter.value?.approve !== 'function') return
    session.approval = null
    try { await agentAdapter.value.approve(request.id, approved) }
    catch (error) { session.status = '审批失败 · ' + error.message; if (runningId.value === session.id) session.approval = request }
  }
  return { sessions, activeId, runningId, current, create, send, stop, decide }
})
