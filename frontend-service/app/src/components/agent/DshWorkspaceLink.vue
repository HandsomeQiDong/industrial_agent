<script setup>
// 浏览器使用的公开地址，对应 dsh/compose.yaml 的 --public-url。
const url = import.meta.env.VITE_DSH_WEB_URL || 'http://47.102.49.127:3080/'
</script>

<template>
  <a :href="url" target="_blank" rel="noopener noreferrer" title="在新标签页打开 DSH 原生工作区">
    <slot>打开 DSH 工作区 ↗</slot>
  </a>
</template>
