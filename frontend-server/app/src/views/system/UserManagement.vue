<script setup>
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import DocumentDrawer from '../../components/common/DocumentDrawer.vue'

import { computed, ref, watch } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'
import { Search } from '@element-plus/icons-vue'
import { currentUser, roleNames } from '../../stores/auth.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useRegister } from '../../composables/useRegister.js'
import { useResource } from '../../composables/useResource.js'
import StatusLabel from '../../components/common/StatusLabel.vue'
import RequestState from '../../components/RequestState.vue'
import UserEditor from '../../components/UserEditor.vue'
import UserActionDialog from '../../components/UserActionDialog.vue'
import '../../assets/styles/sales-workspace.css'
const keyword=usePageQuery('keyword'),role=usePageQuery('role'),active=usePageQuery('active'),selected=usePageQuery('user', { record:true })
const {data,loading,error,refresh}=useRegister('/api/users',()=>({keyword:keyword.value,role:role.value,active:active.value}),selected,{retainData:true})
const row=computed(()=>data.value?.selected?.user_id===selected.value ? data.value.selected : null),editorOpen=ref(false),editing=ref(null),editorRef=ref(null),action=ref(''),tab=ref('profile'),historyPage=ref(1)
const {data:history,loading:historyLoading,error:historyError,load:loadHistory}=useResource(async(id,page,signal)=>(await axios.get('/api/users/audit',{params:{user_id:id,page},signal,timeout:15000})).data)
function refreshHistory(page=1){historyPage.value=page;if(selected.value)return loadHistory(selected.value,page)}
watch(selected,()=>{tab.value='profile';action.value='';historyPage.value=1})
watch(tab,value=>{if(value==='history')refreshHistory()})
async function selectUser(user){if(editorOpen.value&&!await editorRef.value?.requestClose())return;selected.value=user.user_id}
async function edit(record=null){if(editorOpen.value&&!await editorRef.value?.requestClose())return;editing.value=record;if(!record)selected.value='';editorOpen.value=true}
async function saved(id){editorOpen.value=false;action.value='';if(selected.value===id)await refresh();else selected.value=id;if(row.value?.user_id===currentUser.value?.user_id)currentUser.value.display_name=row.value.display_name;tab.value='profile';ElMessage.success('账号资料已保存')}
const self=computed(()=>row.value?.user_id===currentUser.value?.user_id)
const permissions=computed(()=>({admin:[['账号与角色','管理'],['企业配置','管理'],['内部业务资料','查看与维护'],['DSH / MCP','独立服务身份，须单独控制授权']],operator:[['账号与角色','无权管理'],['企业配置','无权修改'],['内部业务资料','查看与维护'],['数据范围','内部共享，未按部门或负责人隔离'],['DSH / 专业服务','一期不开放']],viewer:[['内部业务资料','仅查看'],['新增、修改、删除、报工','不允许'],['本人密码与通知已读','允许维护'],['DSH / 专业服务','一期不开放']]}[row.value?.role]||[]))
const time=value=>value?new Date(value).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'尚未登录'
function changes(item){const labels={display_name:'姓名',role:'角色',is_active:'账号状态',must_change_password:'下次登录改密'};const text=(key,value)=>key==='role'?roleNames[value]:key==='is_active'?(value?'启用':'停用'):key==='must_change_password'?(value?'是':'否'):value;return Object.entries(labels).filter(([key])=>item.before_data&&item.before_data[key]!==item.after_data[key]).map(([key,label])=>`${label}：${text(key,item.before_data[key])} → ${text(key,item.after_data[key])}`).join('；')}
const { filtersActive, resetFilters } = useQueryFilterReset({keyword,role,active})
</script>
<template>
  <UserActionDialog v-if="action&&row" :record="row" :action="action" @close="action=''" @saved="saved"/>
  <UserEditor v-if="editorOpen" ref="editorRef" :key="editing?.user_id||'new'" :record="editing" @close="editorOpen=false" @saved="saved"/>
  <DocumentWorkspace record label="用户管理" :selected="selected" :rows="data?.items" id-key="user_id"
  :ready="Boolean(row)" :loading="loading" :error="error" :busy="editorOpen || Boolean(action)" @select="selected=$event" @retry="refresh()">
    <ListWorkspace title="用户管理" register-label="内部用户列表" :loading="loading" :error="error"
      :has-data="Boolean(data)" :total="data?.total" count-unit="位用户" :page="data?.page" :page-size="50"
      :refresh="()=>refresh()" :disabled="editorOpen || Boolean(action)" :filters-active="filtersActive" :reset-filters="resetFilters"
      create-label="新增用户" @create="edit()" @page-change="refresh">
      <template #filters>
        <div class="crm-search-field"><label for="user-search">搜索用户</label><el-input id="user-search" v-model="keyword" :prefix-icon="Search" clearable placeholder="姓名或登录账号"/></div>
      </template>
      <el-table :data="data?.items||[]" row-key="user_id" :row-class-name="({row})=>row.user_id===selected?'crm-row-selected':''" @row-click="selectUser">
        <el-table-column label="姓名 / 登录账号" min-width="175"><template #default="{row:user}"><el-button link class="crm-record-link" @click.stop="selectUser(user)">{{user.display_name}}</el-button><small v-if="user.user_id===currentUser?.user_id" class="users-self">本人</small><span class="crm-secondary">{{user.username}}</span></template></el-table-column>
        <el-table-column label="角色" min-width="120">
          <template #header><ColumnFilter label="角色" :model-value="role" :options="Object.entries(roleNames).map(([value,label])=>({value,label}))" :allow-empty="false" @apply="role=$event.value"/></template><template #default="{row:user}">{{roleNames[user.role]}}</template></el-table-column>
        <el-table-column label="状态" min-width="100">
          <template #header><ColumnFilter label="状态" :model-value="active" :options="[{label:'启用',value:'1'},{label:'停用',value:'0'}]" :allow-empty="false" @apply="active=$event.value"/></template><template #default="{row:user}"><StatusLabel :tone="user.is_active?'success':'neutral'">{{user.is_active?'启用':'停用'}}</StatusLabel></template></el-table-column>
        <el-table-column label="最近登录" min-width="175"><template #default="{row:user}">{{time(user.last_login_at)}}</template></el-table-column><template #empty><div class="crm-empty"><h3>{{keyword||role||active?'没有匹配用户':'尚无用户'}}</h3><p>调整筛选条件，或从下方新增内部员工账号。</p></div></template>
      </el-table>
    </ListWorkspace>
    <template #document>
      <header class="document-title">
        <h2>{{row.display_name}}</h2>
        <StatusLabel :tone="row.is_active?'success':'neutral'">{{row.is_active?'启用':'停用'}}</StatusLabel>
        <span class="crm-secondary">{{row.username}}</span>
        <div class="workspace-actions"><el-button text @click="tab='history'">操作记录</el-button><el-button :disabled="loading||!!error" @click="edit(row)">编辑资料</el-button><el-button :disabled="loading||!!error||self" @click="action='reset-password'">重置密码</el-button><el-button :disabled="loading||!!error||self" :type="row.is_active?'danger':undefined" :plain="row.is_active" @click="action=row.is_active?'disable':'enable'">{{row.is_active?'停用账号':'启用账号'}}</el-button></div>
      </header>
      <section class="document-group">
        <h3>账号资料</h3>
        <dl class="document-facts"><div v-for="(value,label) in {'登录账号':row.username,'姓名':row.display_name,'角色':roleNames[row.role],'密码要求':row.must_change_password?'下次登录须修改密码':'已完成初始密码设置','创建时间':time(row.created_at),'最近登录':time(row.last_login_at),'有效会话数':row.active_sessions}" :key="label"><dt>{{label}}</dt><dd>{{value}}</dd></div></dl>
        <p class="users-hint">{{self?'当前账号不可自行停用或修改自己的角色；本人改密请进入右上角用户设置。':'停用、重置密码或角色变更后，旧会话立即失效。'}}</p>
      </section>
      <section class="document-group">
        <h3>角色权限 · {{roleNames[row.role]}}</h3><dl class="document-facts"><div v-for="[label,value] in permissions" :key="label"><dt>{{label}}</dt><dd>{{value}}</dd></div></dl><p class="users-hint">权限依据角色标识判断。登录名为 admin 不会自动获得管理员权限。独立 DSH 的认证与会话不受平台角色自动约束。</p>
      </section>
      <DocumentDrawer :open="tab==='history'" :title="row.display_name+' · 操作记录'" @close="tab='profile'">
        <RequestState :loading="historyLoading" :error="historyError" @retry="refreshHistory(historyPage)"><el-timeline v-if="history?.items.length"><el-timeline-item v-for="entry in history.items" :key="entry.audit_id" :timestamp="time(entry.created_at)"><strong>{{entry.action}}</strong><p>{{entry.actor_name}} · {{entry.reason}}</p><p v-if="changes(entry)">{{changes(entry)}}</p></el-timeline-item></el-timeline><p v-else>尚无账号管理操作记录；登录行为仅更新最近登录时间。</p><el-pagination v-if="history?.total>20" :total="history.total" :page-size="20" :current-page="history.page" layout="prev,pager,next" @current-change="refreshHistory"/></RequestState>
      </DocumentDrawer>
    </template>
  </DocumentWorkspace>
</template>
<style scoped>
.users-hint,.users-self{color:var(--muted);font-size:var(--type-small)}
.users-self{margin-left:var(--s2)}
</style>
