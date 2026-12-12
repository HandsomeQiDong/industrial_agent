import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'API_')
  const proxy = {
    '/api/auth': { target: env.API_ORDERS_PROXY_TARGET || 'http://python-dev:8000', changeOrigin: true },
    '^/api/work-orders(?:/reports)?(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://python-dev:8000', changeOrigin: true },
    '^/api/production-plans(?:/(?:options|materials))?(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://python-dev:8000', changeOrigin: true },
    '^/api/notifications(?:/read)?(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://python-dev:8000', changeOrigin: true },
    '^/api/customers(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://python-dev:8000', changeOrigin: true },
    '^/api/quotations(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://python-dev:8000', changeOrigin: true },
    '^/api/boms(?:/(?:workspace|orders))?(?:\\?|$)': { target: env.API_ORDERS_PROXY_TARGET || 'http://python-dev:8000', changeOrigin: true },
    '^/api/(?:orders(?:/(?:pending-summary|workspace|milestones|followups))?|(?:production-events|production-event-files)(?:/latest)?)(?:\\?|$)': {
      target: env.API_ORDERS_PROXY_TARGET || 'http://python-dev:8000', changeOrigin: true
    },
    '/api': { target: env.API_PROXY_TARGET || 'http://127.0.0.1:5000', changeOrigin: true }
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
