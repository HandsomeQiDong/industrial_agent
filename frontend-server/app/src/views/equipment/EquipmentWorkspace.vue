<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { apiEnabled, assetApi, plantApi } from '../../api/index.js'
import { useResource } from '../../composables/useResource.js'
import AlarmTicker from '../../components/AlarmTicker.vue'
import RequestState from '../../components/RequestState.vue'
import ValveNav from '../../components/ValveNav.vue'
import ValveDetail from '../../components/ValveDetail.vue'
import PatrolReport from '../../components/PatrolReport.vue'
import FlowView from './FlowView.vue'
import AlarmView from './AlarmView.vue'
import TrendView from './TrendView.vue'
import AssetView from './AssetView.vue'
import AssetWorkflow from '../algorithms/AssetWorkflow.vue'

import { useRoute, useRouter } from 'vue-router'


const route = useRoute()
const router = useRouter()

const legacyPage = { 'equipment.assets': 'assets', 'equipment.alarms': 'alarms', 'equipment.plant': 'flow',
  'equipment.trends': 'trend', 'equipment.health': 'health', 'algorithms.training': 'training',
  'algorithms.inference': 'inference', 'agent.patrol': 'patrol' }
const page = computed(() => legacyPage[route.name])
const selected = computed({
  get: () => typeof route.query.device === 'string' ? route.query.device : '',
  set: device => router.replace({ query: { ...route.query, device } })
})
const faceplate = ref(true)
const navOpen = ref(window.innerWidth > 860)
const detailOpen = ref(false)
const patrolOpen = ref(false)
const flow = ref(null)
const { data: scene, loading, error, load } = useResource(plantApi.scene)
const { data: patrol, loading: inspecting, error: patrolError, load: inspect } = useResource(plantApi.patrol)
const { data: registry, loading: listing, error: assetError, load: list } = useResource(assetApi.list)
const assets = ref([])
watch(registry, result => { if (result) assets.value = result.assets })
const assetPage = computed(() => ['assets','training','inference'].includes(page.value))
const showAssetViews = computed(() => !apiEnabled || registry.value || assets.value.length)
async function loadScene() { await load() }
watch(page, current => {
  detailOpen.value = false
  patrolOpen.value = false
  if (!apiEnabled) return
  if (assetPage.value) list()
  if (current === 'patrol' || current === 'alarms') inspect()
  if (['flow','health','assets','alarms','trend'].includes(current) && !scene.value && !loading.value) loadScene()

}, { immediate: true })
async function diagnose(tag) {
  patrolOpen.value = false
  await router.replace({ query: { ...route.query, device: tag } })
  if (selected.value === tag) detailOpen.value = true
}
async function locate(tag) {
  detailOpen.value = false
  await router.push({ name: 'equipment.plant', query: { device: tag } })
  await nextTick()
  const valve = scene.value?.valves.find(v => v.tag === tag)
  if (valve) flow.value?.focus(valve)
}
async function fromNav(valve) {
  await locate(valve.tag)
  diagnose(valve.tag)
}
function showPatrol() { patrolOpen.value = true; if (apiEnabled) inspect() }
</script>
<template>
  <div v-if="page === 'flow'" class="toolbar"><h1>工艺装置监测</h1><el-button @click="navOpen = !navOpen">装置导航</el-button></div>
  <AlarmTicker v-if="page === 'flow' && scene" :alarms="scene.alarms" @select="diagnose" />
  <div class="equipment-layout">
    <ValveNav v-if="page === 'flow' && navOpen && (scene || !apiEnabled)" :scene="scene" :selected="selected" @select="fromNav" @mode="faceplate = $event" />
    <div class="equipment-body">
      <template v-if="assetPage">
        <el-alert v-if="assetError" type="error" :title="assetError" :closable="false"><el-button @click="list()">重试</el-button></el-alert>
        <el-skeleton v-if="listing && !assets.length" animated />
      </template>
      <AssetView v-if="page === 'assets' && showAssetViews" :assets="assets" :valves="scene?.valves || []" @select="diagnose" @refresh="list()" />
      <KeepAlive>
        <AssetWorkflow v-if="['training','inference'].includes(page) && showAssetViews" :key="page"
          :training="page === 'training'" :assets="assets" @register="router.push({ name: 'equipment.assets' })" @refresh="list()" />
      </KeepAlive>
      <template v-if="page === 'patrol'">
        <h1>AI 巡检</h1>
        <section class="workspace-card" aria-label="巡检报告">
          <el-empty v-if="!apiEnabled" description="接入设备巡检服务后可生成报告" />
          <RequestState v-else :loading="inspecting" :error="patrolError" @retry="inspect()">
            <PatrolReport v-if="patrol" :report="patrol" @select="diagnose" />
          </RequestState>
        </section>
      </template>
      <RequestState v-if="!assetPage && page !== 'patrol'" :loading="loading" :error="error" @retry="loadScene">
        <template v-if="scene || !apiEnabled">
          <template v-if="page === 'flow'">

            <div class="summary-grid">
              <div><small>在线阀门</small><strong>{{ scene?.summary.online_total ?? '—' }} <em v-if="scene">/ {{ scene.summary.valve_total }}</em></strong></div>
              <div><small>工艺回路</small><strong>{{ scene?.loops.length ?? '—' }}</strong></div>
              <div><small>关注指标</small><strong class="warning">{{ scene?.summary.warn_total ?? '—' }}</strong></div>
              <div><small>严重报警</small><strong class="danger">{{ scene?.summary.alarm_total ?? '—' }}</strong></div>
            </div>
            <FlowView v-if="scene" ref="flow" v-model:faceplate="faceplate" :scene="scene" @select="diagnose" />
            <section v-else class="panel flow-panel"><h2>工艺流程图</h2><el-empty description="接入装置数据后显示工艺回路、测点和阀门" /></section>
          </template>
          <AlarmView v-if="page === 'alarms'" :scene="scene" :report="patrol" :loading="inspecting" :error="patrolError"
            @select="diagnose" @patrol="showPatrol" @retry="inspect()" />
          <template v-if="page === 'health'">
            <h1>设备健康诊断</h1>
            <section class="workspace-card" aria-label="设备健康诊断">
              <el-select v-model="selected" filterable placeholder="选择在役设备" :disabled="!scene?.valves.length">
                <el-option v-for="v in scene?.valves || []" :key="v.tag" :value="v.tag" :label="v.tag + ' · ' + v.name" />
              </el-select>
              <ValveDetail v-if="apiEnabled && selected" :key="selected" :tag="selected" @locate="locate" />
              <el-empty v-else description="选择在役设备后查看健康评分、寿命与诊断问答" />
            </section>
          </template>
          <TrendView v-if="page === 'trend'" :valves="scene?.valves || []" :selected="selected" @select="selected = $event" @diagnose="diagnose" />
        </template>
      </RequestState>
    </div>
  </div>
  <el-dialog v-model="detailOpen" :title="selected + ' · 阀门诊断'" width="min(1000px, 96vw)" destroy-on-close>
    <ValveDetail v-if="detailOpen" :key="selected" :tag="selected" @locate="locate" />
  </el-dialog>
  <el-dialog v-model="patrolOpen" title="装置巡检报告" width="min(880px, 96vw)">
    <el-empty v-if="!apiEnabled" description="接入巡检服务后可生成装置巡检报告" />
    <RequestState v-else :loading="inspecting" :error="patrolError" @retry="inspect()"><PatrolReport v-if="patrol" :report="patrol" @select="diagnose" /></RequestState>
  </el-dialog>

</template>
