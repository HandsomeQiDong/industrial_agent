<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { brand } from '../config/platform.js'
import { login } from '../stores/auth.js'
const route = useRoute()
const router = useRouter()
const username = ref('')
const password = ref('')
const busy = ref(false)
const error = ref('')
async function submit() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await login(username.value, password.value)
    password.value = ''
    const next = route.query.redirect
    await router.replace(typeof next === 'string' && next.startsWith('/') && !next.startsWith('//') && !next.startsWith('/login') ? next : '/')
  } catch (cause) {
    error.value = cause.response?.data?.error || '无法连接登录服务，请稍后重试'
  } finally { busy.value = false }
}
</script>
<template>
  <main class="login-page">
    <section class="login-intro">
      <img v-if="brand.logoUrl && !brand.logoFailed" :src="brand.logoUrl" alt="企业标识" width="40" height="40" style="object-fit:contain;margin-bottom:16px" @error="brand.logoFailed=true" />
      <span class="login-company">{{ brand.company }}</span>
      <h1>{{ brand.platform }}</h1>
      <p>连接订单、生产与交付</p>
    </section>
    <section class="login-card">
      <h2>账号登录</h2>
      <p>使用管理员分配的账号进入工作台</p>
      <form @submit.prevent="submit">
        <label for="login-username">账号</label>
        <input id="login-username" v-model="username" name="username" autocomplete="username" required maxlength="100" autofocus />
        <label for="login-password">密码</label>
        <input id="login-password" v-model="password" name="password" type="password" autocomplete="current-password" required maxlength="1024" />
        <p v-if="error" role="alert" class="login-error">{{ error }}</p>
        <el-button type="primary" native-type="submit" :loading="busy">登录工作台</el-button>
      </form>
      <small>账号或密码问题，请联系管理员</small>
    </section>
  </main>
</template>
<style scoped>
.login-page { min-height: 100dvh; display: grid; grid-template-columns: 1.1fr 1fr; background: #f1f5f4; color: #182230; }
.login-intro { display: flex; flex-direction: column; justify-content: center; padding: clamp(32px, 8vw, 130px); background: #123e39; color: #fff; }
.login-company { color: #a6d3c7; font-size: 15px; overflow-wrap:anywhere; }
.login-intro h1 { font-size: clamp(28px, 3vw, 48px); line-height: 1.35; margin: 24px 0 12px; overflow-wrap:anywhere; }
.login-intro p { color: #c6ded8; font-size: 18px; }
.login-card { align-self: center; width: min(380px, calc(100% - 48px)); margin: 36px auto; }
.login-card h2 { font-size: 28px; margin: 0 0 12px; }
.login-card > p, .login-card small { color: #606d7e; }
form { display: grid; gap: 10px; margin: 32px 0 24px; }
label { margin-top: 10px; }
input { width: 100%; box-sizing: border-box; font: inherit; padding: 12px; border: 1px solid #c9d5d1; border-radius: 6px; background: white; color: #182230; }
input:focus { outline: 2px solid #16776e; outline-offset: 2px; }
form .el-button { margin-top: 18px; min-height: 44px; }
.login-error { color: #b22b2b; margin: 8px 0 0; }
@media(max-width: 720px) { .login-page { grid-template-columns: 1fr; } .login-intro { padding: 32px 24px; } .login-intro h1 { margin-top: 16px; } }
</style>
