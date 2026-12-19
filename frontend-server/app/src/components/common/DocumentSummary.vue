<script setup>
import { formatAmount, currencySymbol } from '../../stores/baseData.js'
const props=defineProps({net:String,tax:String,shipping:String,total:String,currency:String,showSymbol:Boolean})
function displayAmount(value) {
  const text = formatAmount(value)
  return props.showSymbol && text !== '—' ? currencySymbol(props.currency) + text : text
}
</script>
<template><dl class="document-summary" aria-label="报价金额汇总" aria-live="polite"><div><dt>未税总额</dt><dd>{{displayAmount(net)}}</dd></div><div><dt>税额合计</dt><dd>{{displayAmount(tax)}}</dd></div><div><dt>运费（含税）</dt><dd>{{displayAmount(shipping)}}</dd></div><div class="document-grand-total"><dt>含税总额 · {{currency}}</dt><dd>{{displayAmount(total)}}</dd></div></dl></template>
