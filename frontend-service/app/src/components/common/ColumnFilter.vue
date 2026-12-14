<script setup>
import {computed,nextTick,ref,useId,watch} from 'vue'
import {Filter} from '@element-plus/icons-vue'

const props=defineProps({label:{type:String,required:true},modelValue:{type:String,default:''},empty:Boolean,
  options:Array,placeholder:{type:String,default:'输入关键词'},emptyLabel:{type:String,default:'未填写'},maxlength:{type:Number,default:200},
  allowEmpty:{type:Boolean,default:true},activeOverride:{type:Boolean,default:undefined},summary:String,triggerLabel:String,width:{type:Number,default:260},clearLabel:{type:String,default:'清除此列'}})
const emit=defineEmits(['apply','open'])
const visible=ref(false),draft=ref(''),draftEmpty=ref(false),input=ref(null),trigger=ref(null),panel=ref(null)
const panelId=useId()
const active=computed(()=>props.activeOverride??(props.empty||Boolean(props.modelValue.trim())))
const optionValue=option=>typeof option==='string'?option:option.value
const optionLabel=option=>typeof option==='string'?option:option.label
const description=computed(()=>props.summary||(active.value?props.label+'筛选：'+(props.empty?props.emptyLabel:optionLabel(props.options?.find(o=>optionValue(o)===props.modelValue)||props.modelValue)):'筛选'+props.label))
function focusField(){(input.value||panel.value?.querySelector('input:checked')||panel.value?.querySelector('select,input,[tabindex="0"]'))?.focus()}
function prepare(){draft.value=props.modelValue;draftEmpty.value=props.empty;emit('open');nextTick(focusField)}
watch(visible,value=>{if(value)prepare()})
watch(()=>[props.modelValue,props.empty],()=>{if(visible.value)prepare()})
function close(){visible.value=false;nextTick(()=>trigger.value?.focus())}
function apply(){emit('apply',{value:draftEmpty.value?'':draft.value.trim(),empty:draftEmpty.value});close()}
function clear(){emit('apply',{value:'',empty:false,clear:true});close()}
</script>

<template>
  <span class="column-filter-heading">
    <span v-if="!triggerLabel">{{label}}</span>
    <el-popover v-model:visible="visible" trigger="click" placement="bottom-start" :width="width" :popper-style="{maxWidth:'calc(100vw - 24px)'}" teleported @show="focusField">
      <template #reference>
        <button ref="trigger" type="button" class="column-filter-trigger" :class="{'is-active':active}"
          :aria-label="description" :title="description" aria-haspopup="dialog" :aria-expanded="visible" :aria-controls="panelId"
          @click.stop @keydown.esc.stop.prevent="close"><el-icon aria-hidden="true"><Filter/></el-icon><span v-if="triggerLabel">{{triggerLabel}}</span><span v-if="active" class="column-filter-active-mark" aria-hidden="true"/></button>
      </template>
      <form ref="panel" :id="panelId" class="column-filter-panel" role="dialog" :aria-label="label+'筛选条件'" @submit.prevent="apply" @keydown.esc.stop.prevent="close">
        <h3>{{label}}筛选</h3>
        <slot name="fields"><el-radio-group v-if="options" v-model="draft" :aria-label="label+'筛选值'" class="column-filter-options">
          <el-radio value="">全部</el-radio><el-radio v-for="option in options" :key="optionValue(option)" :value="optionValue(option)">{{optionLabel(option)}}</el-radio>
        </el-radio-group>
        <template v-else>
          <label v-if="allowEmpty" class="column-filter-field">匹配方式<select v-model="draftEmpty" :aria-label="label+'匹配方式'"><option :value="false">包含关键词</option><option :value="true">{{emptyLabel}}</option></select></label>
          <label v-if="!draftEmpty" class="column-filter-field">关键词<input ref="input" v-model="draft" :aria-label="label+'筛选关键词'" :placeholder="placeholder" :maxlength="maxlength" autocomplete="off"/></label>
        </template></slot>
        <div class="column-filter-actions"><el-button text :disabled="!active" @click="clear">{{clearLabel}}</el-button><div><el-button @click="close">取消</el-button><el-button type="primary" native-type="submit">确定</el-button></div></div>
      </form>
    </el-popover>
  </span>
</template>

<style scoped>
.column-filter-heading{display:inline-flex;align-items:center;gap:4px;max-width:100%;white-space:nowrap}
.column-filter-trigger{display:inline-flex;align-items:center;justify-content:center;gap:2px;flex:0 0 auto;height:26px;min-width:26px;padding:0 4px;border:0;border-radius:4px;background:transparent;color:var(--muted);cursor:pointer}
.column-filter-trigger .el-icon{font-size:14px}
.column-filter-trigger:hover{background:var(--hover);color:var(--text)}
.column-filter-trigger.is-active{color:var(--accent);background:var(--nav-selected)}
.column-filter-trigger:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.column-filter-active-mark{width:4px;height:4px;border-radius:50%;background:currentColor}
.column-filter-panel{color:var(--text);font-size:13px}
.column-filter-panel h3{margin:0 0 12px;font-size:13px;font-weight:600}
.column-filter-field{display:flex;flex-direction:column;gap:6px;margin-bottom:12px;color:var(--muted);font-size:12px}
.column-filter-field>:is(input,select){box-sizing:border-box;width:100%;height:32px;padding:5px 8px;border:1px solid var(--edge);border-radius:4px;background:var(--surface);color:var(--text);font:400 13px/20px var(--font-ui)}
.column-filter-field>input::placeholder{color:var(--muted)}
.column-filter-field>:is(input,select):focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.column-filter-options{display:flex;flex-direction:column;align-items:flex-start;width:100%;gap:0;max-height:240px;overflow:auto}
.column-filter-options :deep(.el-radio){height:32px;margin:0}
.column-filter-actions{display:flex;align-items:center;justify-content:space-between;gap:8px;border-top:1px solid var(--edge);margin-top:12px;padding-top:10px}
.column-filter-actions>div{display:flex;gap:8px}
.column-filter-actions :deep(.el-button){height:32px;min-height:32px;padding:0 10px;margin:0;font-size:13px}
.column-filter-actions :deep(.el-button.is-text){padding-inline:0;color:var(--muted)}
@media(pointer:coarse){.column-filter-trigger{min-width:36px;height:36px}}
</style>
