import { shallowRef } from 'vue'

// 前端适配器契约，不规定 DSH 的 URL 或传输协议。
// run({ prompt, files, context, signal, onEvent }) -> Promise<string>
// onEvent 接受 tool、approval 或 pageAction。审批由用户显式触发。
// approve(id, decision) 仅在有审批能力时提供；signal 用于取消运行。
export const agentAdapter = shallowRef(null)
export function registerAgentAdapter(adapter) {
  if (adapter !== null && typeof adapter?.run !== 'function') throw new TypeError('适配器缺少 run 方法')
  agentAdapter.value = adapter
}
