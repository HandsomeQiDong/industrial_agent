<script setup>
defineProps({ label: { type: String, required: true }, value: String,
  placeholder: { type: String, default: '保存后自动生成' } })
</script>

<template>
  <label class="auto-number-field"><span>{{ label }}</span>
    <input class="system-number" :value="value || ''" :placeholder="placeholder" :aria-label="label" readonly />
  </label>
</template>
