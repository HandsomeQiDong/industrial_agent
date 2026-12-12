// Shared by the actual iframe, settings and service diagnostics.
export function normalizeDshAddress(value) {
  if (!value || /[\s\\?#]/.test(value) || /[\u0000-\u001f\u007f]/.test(value)) throw Error('请填写完整的 http 或 https 地址，不包含空格、查询参数或片段。')
  const url = new URL(value)
  if (!['http:', 'https:'].includes(url.protocol) || !url.hostname || url.username || url.password || url.port === '0') throw Error('服务地址不能包含账号、密码或令牌。')
  return url.href
}

export function resolveDshAddress(configured, environment, pageUrl) {
  const page = new URL(pageUrl)
  const automatic = new URL(page.origin)
  automatic.port = '3080'
  automatic.pathname = '/'
  const source = configured ? '系统配置' : environment ? '部署环境' : '当前访问主机'
  try {
    const url = normalizeDshAddress(configured || environment || automatic.href)
    const parsed = new URL(url)
    return {url,source,error:page.protocol === 'https:' && parsed.protocol === 'http:' ? '当前平台使用 HTTPS，请配置 HTTPS 的 DSH 地址，避免浏览器拦截。' : '',
      loopback:!['localhost','127.0.0.1','[::1]'].includes(page.hostname) && ['localhost','127.0.0.1','[::1]'].includes(parsed.hostname)}
  } catch {
    return {url:'',source,error:'DSH 服务地址无效，请在“系统配置 → 服务接入”修改。',loopback:false}
  }
}
