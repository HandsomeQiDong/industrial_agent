<script setup>
import {inject} from 'vue'
const reservedNumber=inject('reserved-number',null)
defineProps({ label: { type: String, required: true }, value: String,
  placeholder: { type: String, default: '' } })
</script>

<template>
  <label class="auto-number-field"><span>{{ label }}</span>
    <input class="system-number" :value="value || reservedNumber || ''" :placeholder="placeholder" :aria-label="label" readonly />
  </label>
</template>
