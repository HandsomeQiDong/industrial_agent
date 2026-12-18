<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { equipmentQr, qrPath } from '../views/equipment/equipmentQr.js'
import { display, specText } from '../utils/productWorkspace.js'
import DocumentDrawer from './common/DocumentDrawer.vue'

const props=defineProps({detail:Object,report:Object})
defineEmits(['close'])
const router=useRouter()
const url=computed(()=>new URL(router.resolve({name:'process.products',query:{product:props.detail.product_id}}).href,location.href).href)
const code=computed(()=>{
  try { return qrPath(equipmentQr(url.value)) } catch { return '' }
})
const sheet=ref(null), label=ref(null)
const checks=computed(()=>[
  '产品名称、规格、单位与实物相符',
  '图号、版本、材料及技术要求已核对',
  ...(props.detail.can_manufacture?['适用 BOM、工艺路线、模具和作业文件已核对']:[]),
  '检验要求及交付条件已核对',
  ...(props.detail.can_stock?['库存单位、批次与追溯要求已核对']:[])
])
const confirmed=ref([])
function print(target){
  const frame=document.createElement('iframe')
  frame.title='打印产品资料'
  frame.style.cssText='position:fixed;left:-10000px;top:0;width:1px;height:1px;border:0'
  document.body.append(frame)
  const doc=frame.contentDocument
  doc.title=props.detail.product_code
  const style=doc.createElement('style')
  style.textContent='body{color:#111;font:13px/1.55 sans-serif;overflow-wrap:anywhere}svg{width:42mm;height:42mm}header{text-align:center;break-inside:avoid}h2,h3,h4,p{margin:6px 0}dl{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}dl>div,label{break-inside:avoid}dt{color:#555}dd{margin:0;white-space:pre-wrap}label{display:block}footer{margin-top:24px;break-inside:avoid}small{display:none}'
  doc.head.append(style)
  const copy=target.cloneNode(true)
  copy.querySelectorAll('input').forEach((input,i)=>{input.checked=confirmed.value.includes(checks.value[i])})
  doc.body.append(copy)
  frame.contentWindow.addEventListener('afterprint',()=>frame.remove(),{once:true})
  frame.contentWindow.focus()
  frame.contentWindow.print()
  setTimeout(()=>frame.remove(),60000)
}
</script>

<template>
  <DocumentDrawer open title="现场核对与产品二维码" @close="$emit('close')">
    <div class="workspace-actions">
      <el-button :disabled="!code" @click="print(label)">打印产品标签</el-button>
      <el-button @click="print(sheet)">打印技术核对单</el-button>
    </div>
    <p class="muted">扫码登录后查看当前档案。勾选仅用于本次核对，签审结果请在纸质单上记录。</p>
    <section ref="sheet">
      <header ref="label">
        <h3>{{detail.product_name}} · {{detail.product_code}}</h3>
        <p>{{detail.product_model}}　{{detail.attributes?.material}}</p>
        <svg v-if="code" viewBox="0 0 49 49" role="img" aria-label="产品档案二维码" shape-rendering="crispEdges">
          <rect width="49" height="49" fill="white"/><path :d="code" fill="black"/>
        </svg>
        <p v-else>地址过长，无法生成二维码。请使用较短的系统域名。</p>
        <p v-if="detail.attributes?.drawing_number">图号 {{detail.attributes.drawing_number}}　{{detail.attributes.drawing_revision}}</p>
        <small>请确认扫码设备能够访问当前系统地址。</small>
      </header>
      <h3>技术核对单</h3>
      <p>档案更新时间　{{new Date(detail.updated_at).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'})}}</p>
      <p>单位　{{detail.unit}}　交付状态　{{display(detail.delivery_state)}}　启用 BOM　{{detail.active_bom_count}} 个</p>
      <p>技术参数　{{report.count}} / {{report.total}} 项　{{report.label}}</p>
      <p v-if="report.note">{{report.note}}</p>
      <section v-for="group in report.sections" :key="group.name">
        <h4>{{group.name}}</h4>
        <dl class="document-facts">
          <div v-for="field in group.items" :key="field.key">
            <dt>{{field.label}}</dt><dd>{{field.missing?'未填写':specText(field)}}</dd>
          </div>
        </dl>
      </section>
      <p>标准技术说明　{{display(detail.technical_requirements)}}</p>
      <label v-for="check in checks" :key="check"><input v-model="confirmed" type="checkbox" :value="check"/> {{check}}</label>
      <footer>审核意见　________________________<br/>审核人　____________　日期　____________</footer>
    </section>
  </DocumentDrawer>
</template>

<style scoped>
header {text-align:center;padding:var(--s3);border-block:1px solid var(--edge)}
header,section {overflow-wrap:anywhere}
svg {width:min(180px,100%);height:auto}
label {display:block;margin-block:var(--s2)}
footer {margin-top:var(--s4);line-height:2}
h4 {margin:var(--s4) 0 var(--s2)}
section .document-facts {grid-template-columns:repeat(auto-fit,minmax(min(175px,100%),1fr));margin:0;gap:var(--s2)}
</style>
