<script setup>
import { ref } from 'vue'
import { Search } from '@element-plus/icons-vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import PageHeading from '../../components/common/PageHeading.vue'
import RequestState from '../../components/RequestState.vue'
import CustomerEditor from '../../components/CustomerEditor.vue'
import { customerGroups, customerStatuses } from '../../config/customers.js'
import { useRegister } from '../../composables/useRegister.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
const keyword = usePageQuery('keyword')
const category = usePageQuery('category')
const customerId = usePageQuery('customer')
const route = useRoute()
const router = useRouter()
const { data, loading, error, refresh } = useRegister('/api/customers',
  () => ({ keyword: keyword.value, category: category.value }), customerId)
const editorOpen = ref(false)
const editing = ref(null)
const deleting = ref(false)
function edit(row = null) { editing.value = row; editorOpen.value = true }
async function saved() {
  editorOpen.value = false
  await refresh(editing.value ? data.value?.page : 1)
  ElMessage.success('客户资料已保存')
}
async function remove(row) {
  if (deleting.value) return
  deleting.value = true
  try {
    await ElMessageBox.confirm('确认删除客户「' + row.customer_name + '」？', '删除客户',
      { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' })
    await axios.delete('/api/customers', { data: { customer_id: row.customer_id, version: row.version } })
    if (customerId.value === row.customer_id) customerId.value = ''
    await refresh()
    ElMessage.success('客户已删除')
  } catch (cause) {
    if (cause === 'cancel' || cause === 'close') return
    ElMessage.error(cause.response?.data?.error || '删除失败，请刷新后重试')
    await refresh()
  } finally { deleting.value = false }
}
function time(value) { return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false }) }
</script>
<template>
  <PageHeading title="客户管理"><el-button @click="refresh()">刷新</el-button></PageHeading>
  <CustomerEditor v-if="editorOpen" :customer="editing" @close="editorOpen = false" @saved="saved" />
  <div class="register-layout" :class="{'with-selection': customerId}">
    <section class="panel">
      <div class="filter-row">
        <el-input v-model="keyword" :prefix-icon="Search" placeholder="搜索客户、编号或联系人" aria-label="搜索客户" clearable />
        <el-select v-model="category" placeholder="全部客户阶段" aria-label="客户阶段" clearable>
          <el-option v-for="status in customerStatuses" :key="status" :value="status" />
        </el-select>
        <el-button v-if="keyword || category" text size="small" @click="router.replace({query:{...route.query,keyword:undefined,category:undefined}})">清除筛选</el-button>
        <small v-if="data" class="result-count">{{ data.total }} 位客户</small>
      </div>
      <RequestState :loading="loading" :error="error" @retry="refresh()">
        <el-table :data="data?.items" row-key="customer_id" empty-text="无匹配客户" @row-click="row => customerId = row.customer_id">
          <el-table-column prop="customer_code" label="客户编号" min-width="110" />
          <el-table-column label="客户名称" min-width="160"><template #default="{row}">
            <el-button link type="primary" @click.stop="customerId = row.customer_id">{{ row.customer_name }}</el-button>
          </template></el-table-column>
          <el-table-column prop="status" label="客户阶段" min-width="100" />
          <el-table-column prop="industry" label="行业" min-width="90" />
          <el-table-column prop="contact_name" label="主要联系人" min-width="100" />
          <el-table-column prop="phone" label="联系电话" min-width="125" />
          <el-table-column prop="owner_name" label="销售负责人" min-width="100" />
          <el-table-column label="操作" width="108"><template #default="{row}">
            <el-button link type="primary" @click.stop="edit(row)">编辑</el-button>
            <el-button link type="danger" :disabled="deleting" @click.stop="remove(row)">删除</el-button>
          </template></el-table-column>
        </el-table>
      </RequestState>
      <el-tooltip content="点击新增客户" placement="top" effect="light" :trigger-keys="[]">
        <button type="button" class="inline-create-customer" aria-label="新增客户" @click="edit()">
          <span aria-hidden="true">+</span> 新增客户
        </button>
      </el-tooltip>
      <el-pagination v-if="data && data.total > data.page_size" layout="prev, pager, next"
        :current-page="data.page" :page-size="data.page_size" :total="data.total" @current-change="refresh" />
    </section>
    <section v-if="customerId" class="panel detail-block">
      <div class="toolbar"><h2>客户详情</h2><el-button text @click="customerId = ''">收起</el-button></div>
      <template v-if="data?.selected">
        <template v-for="group in customerGroups" :key="group.title">
          <h3>{{ group.title }}</h3>
          <el-descriptions :column="1" border>
            <el-descriptions-item v-for="field in group.fields" :key="field.key" :label="field.label">{{ data.selected[field.key] ?? '—' }}</el-descriptions-item>
          </el-descriptions>
        </template>
        <p>创建于 {{ time(data.selected.created_at) }}</p><p>更新于 {{ time(data.selected.updated_at) }}</p>
      </template>
      <el-empty v-else-if="data" description="未找到该客户" />
    </section>
  </div>
</template>
<style scoped>
.inline-create-customer { display: flex; align-items: center; justify-content: center; gap: 6px; width: 100%; height: 44px; box-sizing: border-box; margin-top: 8px; border: 1px dashed var(--edge); border-radius: 4px; background: var(--surface); color: var(--accent); font: inherit; cursor: pointer; }
.inline-create-customer:hover { background: var(--soft); border-color: var(--accent); }
.inline-create-customer:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
</style>
