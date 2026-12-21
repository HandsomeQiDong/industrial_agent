<script setup>
import {ref} from 'vue'
import {useSalesFlow} from '../composables/useSalesFlow.js'
import {ElMessage} from 'element-plus'
const emit=defineEmits(['saved'])
const {write,busy,data}=useSalesFlow('funnel',()=>({}))
const visible=ref(false),csv=ref(''),preview=ref(null),done=ref(false)
const template='data:text/csv;charset=utf-8,'+encodeURIComponent('\uFEFF客户名称,税号,联系人,联系电话,行业,客户来源,销售负责人\r\n')
async function select(e){
 preview.value=null;done.value=false
 const file=e.target.files?.[0]
 if(!file)return
 if(file.size>500000)return ElMessage.error('文件大小不能超过 500 KB')
 csv.value=await file.text()
 preview.value=await write('import',{csv:csv.value})
}
async function submit(){
 const result=await write('import',{csv:csv.value,confirm:true})
 if(!result)return
 preview.value=result;done.value=true
 ElMessage.success('已导入 '+result.saved+' 位客户')
 if(result.saved)emit('saved')
}
</script>
<template>
<span v-for="f in data" :key="f.status">{{f.status}} {{f.count}}</span>
<el-button :disabled="busy" @click="visible=true;preview=null;done=false">批量导入</el-button>
<el-dialog v-if="visible" :model-value="true" append-to-body title="导入客户" @close="visible=false" width="min(720px,95vw)">
 <p><a :href="template" download="客户导入模板.csv">下载 CSV 模板</a> · UTF-8 编码，每次最多 500 行，仅导入通过校验的记录。</p>
 <input type="file" accept=".csv" :disabled="busy" @change="select"/>
 <el-table v-if="preview" :data="preview.rows" max-height="360">
 <el-table-column prop="line" label="行号" width="80"/><el-table-column prop="name" label="客户名称"/>
 <el-table-column label="结果"><template #default="{row}">{{row.error||(done?'已导入':'可导入')}}</template></el-table-column>
 </el-table>
 <template #footer><el-button @click="visible=false">关闭</el-button><el-button type="primary" :loading="busy" :disabled="done||!preview?.rows.some(r=>!r.error)" @click="submit">确认导入有效行</el-button></template>
</el-dialog>
</template>
