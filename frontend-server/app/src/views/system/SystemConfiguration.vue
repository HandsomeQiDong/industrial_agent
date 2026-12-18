<script setup>
import BaseDataSettings from '../../components/BaseDataSettings.vue'
import DataActionButton from '../../components/common/DataActionButton.vue'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import axios from 'axios'
import { ElMessageBox } from 'element-plus'
import PageHeading from '../../components/common/PageHeading.vue'
import RequestState from '../../components/RequestState.vue'
import SystemEnterpriseEditor from '../../components/SystemEnterpriseEditor.vue'
import DshConnectionEditor from '../../components/DshConnectionEditor.vue'
import { readDshSettings } from '../../stores/dshConnection.js'
import { currentUser, isAdmin, canUseAI } from '../../stores/auth.js'
import { preferences, preferenceState, homePages, resolvePreferences } from '../../stores/preferences.js'
import { useResource } from '../../composables/useResource.js'
import '../../assets/styles/system-settings.css'
const route=useRoute(),router=useRouter(),editor=ref(null),connectionEditor=ref(null),baseDataEditor=ref(null)
const tabs=computed(()=>isAdmin.value?[['enterprise','企业信息'],['preferences','我的偏好'],['rules','业务规则'],['services','服务配置'],['base-data','基础数据'],['history','变更记录']]:[['preferences','我的偏好'],['rules','业务规则']])
const active=computed(()=>tabs.value.some(([id])=>id===route.query.tab)?route.query.tab:tabs.value[0][0])
async function selectTab(id){if(id===active.value)return;const currentEditor=active.value==='enterprise'?editor.value:active.value==='services'?connectionEditor.value:active.value==='base-data'?baseDataEditor.value:null;if(currentEditor&&!await currentEditor.requestClose())return;await router.replace({query:{...route.query,tab:id}})}
const config=useResource(async(signal)=>(await axios.get('/api/settings',{signal,timeout:10000})).data)
const rules=useResource(async(signal)=>(await axios.get('/api/settings/rules',{signal,timeout:10000})).data)
const connection=useResource(()=>readDshSettings())
const history=useResource(async(page,signal)=>(await axios.get('/api/settings/audit',{params:{page},signal,timeout:10000})).data)
const historyPage=ref(1)
function loadHistory(page=1){historyPage.value=page;return history.load(page)}
watch(active,value=>{if(value==='enterprise')config.load();if(value==='services')connection.load();if(value==='rules')rules.load();if(value==='history')loadHistory()},{immediate:true})
const statusText=computed(()=>({idle:'尚未载入',loading:'正在读取云端偏好',pending:'等待同步',saving:'正在同步',saved:preferenceState.source==='default'?'使用账号默认值':'已同步至当前账号',error:'同步失败',conflict:'多设备设置冲突'}[preferenceState.status]))
const navMode=computed({get:()=>preferences.compact_nav===null?'auto':preferences.compact_nav?'compact':'expanded',set:value=>{preferences.compact_nav=value==='auto'?null:value==='compact'}})
async function resetLayout(){try{await ElMessageBox.confirm('恢复本账号的自动导航、导航分组和560px AI宽度。主题与默认页面保持当前设置。','恢复布局',{confirmButtonText:'恢复',cancelButtonText:'取消'});Object.assign(preferences,{compact_nav:null,nav_expanded:null,agent_width:560})}catch{/* cancelled */}}
const time=value=>value?new Date(value).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'
const labels={company_name:'企业全称',short_name:'企业简称',platform_name:'平台名称',logo:'企业标识',dsh_web_url:'DSH服务地址'}
function diffs(item){return Object.entries(labels).filter(([key])=>item.before_data[key]!==item.after_data[key]).map(([key,label])=>({label,before:key==='logo'?(item.before_data.logo?'已设置':'默认图标'):item.before_data[key]||'未填写',after:key==='logo'?(item.after_data.logo?'已设置 / 更换':'默认图标'):item.after_data[key]||'未填写'}))}
</script>
<template><div class="settings-workspace"><PageHeading title="系统配置"/><p class="settings-intro">{{isAdmin?'维护企业标识，管理自己的工作习惯，了解平台运行规则。':'设置自己的工作习惯，了解平台业务规则。'}}</p>
<div class="settings-layout workspace-card" :class="{'settings-base-data':active==='base-data'}"><nav class="settings-navigation" aria-label="配置分类"><button v-for="[id,label] in tabs" :key="id" :aria-current="active===id?'page':undefined" @click="selectTab(id)">{{label}}</button></nav><section class="settings-content">
<template v-if="active==='enterprise'"><RequestState :loading="config.loading.value" :error="config.error.value" :has-data="Boolean(config.data.value)" @retry="config.load()"><SystemEnterpriseEditor v-if="config.data.value" ref="editor" :key="config.data.value.version" :record="config.data.value" @reload="config.load()" @saved="data=>config.data.value=data"/></RequestState></template>
<template v-else-if="active==='preferences'"><div class="settings-section-heading"><div><h2>我的偏好</h2><p>仅影响 {{currentUser?.display_name}}（{{currentUser?.username}}）。修改即时生效，稍后同步至当前账号。</p></div><el-button @click="resetLayout">恢复布局</el-button></div>
<div class="settings-sync" role="status" :data-status="preferenceState.status"><span class="settings-state-dot"/><strong>{{statusText}}</strong><span v-if="!preferenceState.storage">浏览器存储不可用，离线修改可能丢失</span></div>
<div v-if="['error','conflict'].includes(preferenceState.status)" class="settings-notice"><p>{{preferenceState.error}}</p><el-button :disabled="preferenceState.status==='loading'" @click="resolvePreferences(true)">{{preferenceState.status==='conflict'?'保留本机并保存':'重试同步本机设置'}}</el-button><el-button @click="resolvePreferences(false)">采用云端设置</el-button></div>
<fieldset class="settings-preferences" :disabled="preferenceState.status==='loading'"><label for="preference-theme">界面主题<el-select id="preference-theme" v-model="preferences.theme"><el-option label="浅色" value="light"/><el-option label="深色" value="dark"/></el-select></label><label for="preference-nav">导航显示<el-select id="preference-nav" v-model="navMode"><el-option label="自动适应窗口" value="auto"/><el-option label="展开导航" value="expanded"/><el-option label="紧凑导航" value="compact"/></el-select></label><label class="settings-wide" for="preference-home">登录后默认页面<el-select id="preference-home" v-model="preferences.home_page" :disabled="!homePages.length"><el-option v-for="page in homePages" :key="page.id" :label="page.title" :value="page.id"/></el-select><small>仅用于从平台首页进入；业务链接仍进入指定页面。</small></label><div v-if="canUseAI" class="settings-wide"><label for="preference-width">AI 工作区首选宽度 · {{preferences.agent_width}}px</label><el-slider id="preference-width" v-model="preferences.agent_width" :min="360" :max="840" :step="20" show-input/><small>窗口较小时会自动限制实际宽度；再次登录时 DSH 默认展开，认证和会话由 DSH 管理。</small></div></fieldset><p class="settings-muted">导航展开分组也会自动记忆。个人偏好不写入企业配置变更记录。</p></template>
<template v-else-if="active==='rules'"><div class="settings-section-heading"><div><h2>业务规则</h2><p>规则由现有业务校验和数据库约束执行，本期仅供查阅。</p></div></div><RequestState :loading="rules.loading.value" :error="rules.error.value" @retry="rules.load()"><dl class="settings-rules"><template v-for="rule in rules.data.value?.items||[]" :key="rule.title"><dt>{{rule.title}}</dt><dd><p>{{rule.description}}</p><router-link v-if="rule.page" :to="{name:rule.page}">查看相关业务 →</router-link></dd></template></dl></RequestState></template>
<template v-else-if="active==='services'"><div class="settings-section-heading"><div><h2>服务配置</h2><p>维护服务入口与配置来源；连接验证结果在“服务连接状态”查看。</p></div><router-link :to="{name:'system.connections'}">查看服务连接状态 →</router-link></div><RequestState :loading="connection.loading.value" :error="connection.error.value" :has-data="Boolean(connection.data.value)" @retry="connection.load()"><DshConnectionEditor v-if="connection.data.value" ref="connectionEditor" :key="connection.data.value.version" :record="connection.data.value" @reload="connection.load()" @saved="data=>connection.data.value=data"/></RequestState><p class="settings-muted">DSH 使用原生认证、设备配对和会话。这里的设置仅管理 Web 入口，不修改 DSH 登录凭据。</p></template>
<template v-else-if="active==='base-data'"><BaseDataSettings ref="baseDataEditor" /></template>
<template v-else-if="active==='history'"><div class="settings-section-heading"><div><h2>企业配置变更记录</h2><p>记录企业信息的修改内容、操作人、时间与原因。</p></div><DataActionButton :loading="history.loading.value" :action="()=>loadHistory(historyPage)" /></div><RequestState :loading="history.loading.value" :error="history.error.value" @retry="loadHistory(historyPage)"><div v-if="!history.data.value?.items.length" class="settings-empty">尚无企业配置变更记录</div><article v-for="entry in history.data.value?.items||[]" :key="entry.audit_id" class="settings-history"><header><strong>{{entry.actor_name}}</strong><time>{{time(entry.created_at)}} · 北京时间</time></header><p>{{entry.reason}}</p><dl><template v-for="change in diffs(entry)" :key="change.label"><dt>{{change.label}}</dt><dd>{{change.before}} → {{change.after}}</dd></template></dl></article><el-pagination v-if="history.data.value?.total>20" :current-page="history.data.value.page" :total="history.data.value.total" :page-size="20" layout="prev,pager,next" @current-change="loadHistory"/></RequestState></template>
</section></div></div></template>
