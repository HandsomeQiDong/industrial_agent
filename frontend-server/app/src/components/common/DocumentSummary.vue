<script setup>
import { formatAmount } from '../../stores/baseData.js'
defineProps({net:String,tax:String,shipping:String,total:String,currency:String})
</script>
<template><dl class="document-summary" aria-label="报价金额汇总" aria-live="polite"><div><dt>未税总额</dt><dd>{{formatAmount(net)}}</dd></div><div><dt>税额合计</dt><dd>{{formatAmount(tax)}}</dd></div><div><dt>运费（含税）</dt><dd>{{formatAmount(shipping)}}</dd></div><div class="document-grand-total"><dt>含税总额 · {{currency}}</dt><dd>{{formatAmount(total)}}</dd></div></dl></template>
