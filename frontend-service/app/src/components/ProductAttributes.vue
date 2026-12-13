<script setup>
const props=defineProps({schema:{type:Array,default:()=>[]},modelValue:{type:Object,default:()=>({})},disabled:Boolean,locked:Boolean,lockedKeys:Array,readonly:Boolean,validateRequired:{type:Boolean,default:true}})
const emit=defineEmits(['update:modelValue'])
function decimal(value){const parts=String(value??'').match(/^(-?)(\d+)(?:\.(\d+))?$/);if(!parts)return null;const fraction=(parts[3]||'').replace(/0+$/,'');const text=BigInt(parts[2]).toString()+(fraction?'.'+fraction:'');return (parts[1]&&text!=='0'?'-':'')+text}
function required(f){
 if(!props.validateRequired)return false
 if(f.required)return true
 if(!f.required_when)return false
 const value=props.modelValue[f.required_when.key],expected=f.required_when.equals
 if(value==null||value==='')return false
 const other=props.schema.find(field=>field.key===f.required_when.key)
 return other?.type==='number'?decimal(value)!==null&&decimal(value)===decimal(expected):other?.type==='boolean'?value===expected:String(value)===String(expected)
}
function change(key,value){emit('update:modelValue',{...props.modelValue,[key]:value})}
const protectedField=field=>props.locked&&(props.lockedKeys?props.lockedKeys.includes(field.key):field.identity)
const display=value=>value==null||value===''?'—':typeof value==='boolean'?(value?'是':'否'):String(value)
</script>
<template><div class="product-attributes"><p v-if="!schema.length" class="attribute-empty">该分类尚未配置扩展属性。</p><label v-for="f in schema" :key="f.key"><span>{{f.label}}<span v-if="f.unit">（{{f.unit}}）</span><span v-if="required(f)&&!readonly" class="required-mark"> *</span><small v-if="f.identity&&!readonly">关键规格</small></span>
<span v-if="readonly" class="attribute-value">{{display(modelValue[f.key])}}</span>
<select v-else-if="f.type==='enum'||f.type==='boolean'" :value="modelValue[f.key]??''" :aria-label="f.label" :required="required(f)" :disabled="disabled||protectedField(f)" @change="change(f.key,f.type==='boolean'?($event.target.value===''?'':$event.target.value==='true'):$event.target.value)"><option value="">请选择</option><template v-if="f.type==='enum'"><option v-for="v in f.options" :key="v" :value="v">{{v}}</option></template><template v-else><option value="true">是</option><option value="false">否</option></template></select>
<input v-else :value="modelValue[f.key]??''" :aria-label="f.label" :type="f.type==='number'?'number':f.type==='date'?'date':'text'" :required="required(f)" :min="f.min" :max="f.max" :step="f.type==='number'?10**-(f.precision??6):undefined" :maxlength="f.max_length??1000" :disabled="disabled" :readonly="protectedField(f)" :class="{'system-number':protectedField(f)}" @input="change(f.key,$event.target.value)"/>
</label></div></template>
<style scoped>.product-attributes{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 20px;min-width:0}.product-attributes label{min-width:0;display:flex;flex-direction:column;gap:6px;font-size:13px}.product-attributes input,.product-attributes select{width:100%;min-width:0;box-sizing:border-box;height:32px;padding:0 8px;border:1px solid var(--edge);border-radius:4px;color:var(--text);background:var(--surface);font:inherit}.product-attributes input:focus,.product-attributes select:focus{outline:2px solid var(--accent);outline-offset:1px}.product-attributes small{margin-left:8px;color:var(--muted);font-size:12px}.attribute-value{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.7}.attribute-empty{color:var(--muted);font-size:12px;margin:0;grid-column:1/-1}.product-attributes input.system-number,.product-attributes select:disabled{background:var(--canvas);color:var(--muted)}@media(max-width:600px){.product-attributes{grid-template-columns:1fr}}</style>
