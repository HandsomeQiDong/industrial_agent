<script setup>
import { nextTick, ref } from 'vue'
import { plantApi } from '../api/index.js'
const props = defineProps({ tag: String, suggestions: Array })
const messages = ref([])
const choices = ref(props.suggestions?.length ? props.suggestions : ['装置整体状态如何？', '为什么会出现报警？', '给出维护建议'])
const question = ref('')
const busy = ref(false)
const thread = ref(null)
async function scroll() {
  await nextTick()
  if (thread.value) thread.value.scrollTop = thread.value.scrollHeight
}
async function send(text) {
  const prompt = text.trim()
  if (!prompt || busy.value) return
  busy.value = true
  question.value = ''
  messages.value.push({ speaker: '我', text: prompt })
  scroll()
  try {
    const result = await plantApi.ask(prompt, props.tag || '')
    messages.value.push({ speaker: '诊断助手', text: result.answer })
    if (result.suggestions?.length) choices.value = result.suggestions
  } catch (error) {
    messages.value.push({ speaker: '请求失败', text: error.message })
    question.value = prompt
  } finally { busy.value = false; scroll() }
}
</script>
<template>
  <p class="muted">提问范围 · {{ tag || '装置整体' }}</p>
  <div ref="thread" class="chat-log" role="log">
    <p v-for="(m, i) in messages" :key="i"><b>{{ m.speaker }}</b>{{ m.text }}</p>
    <small v-if="busy">正在查询诊断结果…</small>
  </div>
  <div class="actions"><el-button v-for="q in choices" :key="q" size="small" :disabled="busy" @click="send(q)">{{ q }}</el-button></div>
  <form class="ask-form" @submit.prevent="send(question)">
    <el-input v-model="question" maxlength="120" placeholder="输入运维问题" aria-label="运维问题" :disabled="busy" />
    <el-button type="primary" native-type="submit" :disabled="!question.trim()" :loading="busy">发送</el-button>
  </form>
</template>
