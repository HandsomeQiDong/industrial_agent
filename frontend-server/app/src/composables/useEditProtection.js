import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import { currentUser } from '../stores/auth.js'

const pendingEditors = new Set()
export async function confirmPendingEdits() {
  for (const confirm of pendingEditors) if (!await confirm()) return false
  return true
}

// Drafts stay in this tab, isolated by account, entity and record. They are never
// submitted automatically; stale edit drafts cannot overwrite a newer server version.
export function useEditProtection({ key, version = '', state, restore, busy, close, transientState = () => null, persistDraft = true, discardMessage, numbering }) {
  const storageKey = 'industrial.draft.' + JSON.stringify([currentUser.value?.username, key])
  const fingerprint = () => JSON.stringify({state:state(),transient:transientState()})
  const baseline = ref(fingerprint())
  const dirty = computed(() => fingerprint() !== baseline.value)
  const draft = ref(null)
  const stored = ref(false)
  let approved = '', confirming
  let timer
  try {
    const saved = persistDraft ? JSON.parse(sessionStorage.getItem(storageKey)) : null
    if (saved?.format === 1 && saved.state && typeof saved.state === 'object') {draft.value = saved;numbering?.attachDraft(saved.numberReservation,discardDraft)}
  } catch { /* Corrupt or unavailable storage must not prevent editing. */ }
  const stale = computed(() => draft.value && String(draft.value.version) !== String(version))
  function persist() {
    clearTimeout(timer)
    if (numbering&&!numbering.ready.value) return
    if (!persistDraft) return
    if (!dirty.value) return
    try {
      sessionStorage.setItem(storageKey, JSON.stringify({ format: 1, version, state: state(), numberReservation:numbering?.snapshot(), savedAt: Date.now() }))
      stored.value = true
    } catch { stored.value = false }
  }
  function discardDraft() {
    try { sessionStorage.removeItem(storageKey) } catch { /* Optional storage. */ }
    draft.value = null
    stored.value = false
  }
  function restoreDraft() {
    if (!draft.value || stale.value) return
    restore(draft.value.state)
    draft.value = null
    persist()
  }
  function markSaved() {
    clearTimeout(timer)
    baseline.value = fingerprint()
    discardDraft()
  }
  async function confirmLeave() {
    if (busy.value) return false
    if (!dirty.value || approved === fingerprint()) return true
    if (confirming) return confirming
    persist()
    confirming = ElMessageBox.confirm(
      stored.value ? '修改尚未保存。关闭后可在本标签页重新打开表单恢复草稿。' : persistDraft ? '修改尚未保存，当前浏览器无法保存草稿。离开会丢失修改。' : discardMessage || '密码等未保存输入不会存入草稿。离开会丢失当前修改。',
      '离开未保存的表单？',
      { confirmButtonText: stored.value ? '保留草稿并离开' : '放弃修改并离开', cancelButtonText: '继续编辑', type: 'warning', closeOnHashChange: false }
    ).then(() => { approved = fingerprint(); return true }).catch(() => false).finally(() => { confirming = null })
    return confirming
  }
  async function requestClose() { if (await confirmLeave()) { close(); return true } return false }
  function unload(event) {
    if (!dirty.value && !busy.value) return
    persist()
    event.preventDefault()
    event.returnValue = ''
  }
  watch(fingerprint, () => {
    clearTimeout(timer)
    if (dirty.value) timer = setTimeout(persist, 300)
    else if (stored.value) discardDraft()
  })
  pendingEditors.add(confirmLeave)
  onBeforeRouteLeave(confirmLeave)
  onBeforeRouteUpdate(confirmLeave)
  window.addEventListener('beforeunload', unload)
  onBeforeUnmount(() => {
    persist()
    clearTimeout(timer)
    window.removeEventListener('beforeunload', unload)
    pendingEditors.delete(confirmLeave)
  })
  return { dirty, draft, stale, stored, restoreDraft, discardDraft, markSaved, requestClose }
}
