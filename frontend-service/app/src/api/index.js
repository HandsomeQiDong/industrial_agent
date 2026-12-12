import axios from 'axios'
import { attachSessionHeaders } from '../stores/auth.js'

export const apiEnabled = import.meta.env.VITE_API_ENABLED === 'true'

const http = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL || '/api' })
// 在传输前统一拦截，避免今后新增的入口在外壳模式误发请求。
http.interceptors.request.use(config => {
  if (!apiEnabled) throw new Error('数据服务尚未启用')
  return attachSessionHeaders(config)
})
http.interceptors.response.use(response => {
  // 代理误指向前端时可能返回 HTTP 200 的 HTML，避免将其当作装置数据渲染。
  if (response.data === null || typeof response.data !== 'object') {
    throw new Error('响应不是有效的 API 数据，请检查 /api 代理和后端服务地址')
  }
  return response.data
}, error => {
  if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') return Promise.reject(new Error('数据请求超时，请稍后重试'))
  const status = error.response?.status
  const fallback = status === 413 ? '上传请求超过后端 64 MB 限制' : status ? '请求失败（HTTP ' + status + '）' : '无法连接后端服务'
  return Promise.reject(new Error(error.response?.data?.error || fallback))
})

const tagPath = encodeURIComponent
// 交互式读取设定等待上限；长耗时训练和推理继续沿用原有提交行为。
const readOptions = signal => ({ signal, timeout: 60000 })
export const plantApi = {
  scene: signal => http.get('/plant', readOptions(signal)),
  detail: (tag, signal) => http.get('/valve/' + tagPath(tag), readOptions(signal)),
  patrol: signal => http.get('/ai/patrol', readOptions(signal)),
  diagnose: (tag, signal) => http.get('/ai/diagnose/' + tagPath(tag), readOptions(signal)),
  advice: (tag, signal) => http.get('/ai/advice/' + tagPath(tag), readOptions(signal)),
  ask: (question, tag) => http.post('/ai/ask', { question, tag })
}

export const mappingFields = ['时间（秒）', '行程（%）', '输入（%）', '压力（kPa）', '流量']
export const assetApi = {
  list: signal => http.get('/assets', readOptions(signal)),
  create: asset => http.post('/assets', asset),
  train(assetId, files) {
    const body = new FormData()
    body.append('asset_id', assetId)
    body.append('config', JSON.stringify({ indicator_names: null }))
    for (const file of files) body.append('files', file)
    return http.post('/train', body)
  },
  infer: (assetId, mapping) => http.post('/infer', { asset_id: assetId, tag_mapping: mapping })
}
