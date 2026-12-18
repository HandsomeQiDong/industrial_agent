import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { router } from './router/index.js'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import 'element-plus/theme-chalk/dark/css-vars.css'
import './assets/styles/tokens.css'
import './assets/styles/element-plus.css'
import './assets/styles/base.css'
import './assets/console.css'
import './assets/platform.css'
import App from './App.vue'

const app = createApp(App).use(createPinia()).use(router).use(ElementPlus, { locale: zhCn })
router.isReady().then(() => app.mount('#app'))
