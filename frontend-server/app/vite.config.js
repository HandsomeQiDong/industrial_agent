import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'API_')
  // Dedicated equipment/algorithm services do not yet share platform roles.
  // Keep this fallback administrator-only, including manually constructed requests.
  const professionalAccess = async (req,res) => {
    if(!res)return false
    let status=503,body={error:'认证服务暂时不可用，请稍后重试'}
    try{
      const response=await fetch(new URL('/api/auth/me',env.API_ORDERS_PROXY_TARGET||'http://db-mcp:8000'),{headers:{cookie:req.headers.cookie||''},signal:AbortSignal.timeout(5000)})
      if(response.ok){const user=await response.json();if(user.role==='admin'&&!user.must_change_password){if(['GET','HEAD','OPTIONS'].includes(req.method)||req.headers['x-csrf-token']===user.csrf_token)return;status=403;body={error:'登录校验已失效，请刷新页面'}}else {status=403;body=user.must_change_password?{error:'请先修改登录密码',code:'PASSWORD_CHANGE_REQUIRED'}:{error:'专业服务尚未接入细分角色，一期仅系统管理员可访问'}}}
      else {status=response.status===401?401:503;body={error:status===401?'请先登录':'认证服务暂时不可用'}}
    }catch{/* fail closed */}
    res.statusCode=status;res.setHeader('Content-Type','application/json; charset=utf-8');res.setHeader('Cache-Control','no-store');res.end(JSON.stringify(body));return req.url
  }
  const proxy = {
    '/api/organization': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '/api/fulfillment': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '^/api/equipment(?:/(?:options|workspace|references|export|import))?(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '^/api/inventory/(?:options|requirements|items|racks|batches|documents|balances|ledger|export|workspace|attachments)(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '^/api/(?:branding(?:/logo)?|settings(?:/(?:audit|rules|dsh))?|preferences)(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '^/api/products(?:/(?:options|workspace|export|categories|category-history|templates|template-preview|reclassify|batch))?(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '/api/quotes': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '/api/sales-flow': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '/api/sales-orders': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '/api/number-reservations': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '/api/base-data': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '/api/auth': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '^/api/users(?:/audit)?(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '^/api/work-orders(?:/reports)?(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '^/api/production-plans(?:/(?:options|materials))?(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '^/api/notifications(?:/read)?(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '^/api/customers(?:/export)?(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '^/api/quotations(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '^/api/boms(?:/(?:workspace|orders))?(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true },
    '^/api/(?:orders(?:/(?:pending-summary|workspace|milestones|followups))?|(?:production-events|production-event-files)(?:/latest)?)(?:\\?|$)': {
      target: env.API_ORDERS_PROXY_TARGET || 'http://db-mcp:8000', changeOrigin: true
    },
    '/api': { target: env.API_PROXY_TARGET || 'http://127.0.0.1:5000', changeOrigin: true, bypass:professionalAccess }
  }
  return {
    plugins: [vue()],
    server: {
      host: '0.0.0.0', port: 5173, strictPort: true, proxy,
      fs: { allow: [process.cwd()], deny: ['.env', '.env.*', '*.{crt,pem}', '**/.git/**', '**/*.py', '**/__pycache__/**'] }
    },
    preview: { host: '0.0.0.0', port: 4173, strictPort: true, proxy }
  }
})
