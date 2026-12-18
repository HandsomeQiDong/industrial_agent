<script setup>
defineProps({ guard: Object })
</script>
<template>
  <div v-if="guard.draft.value" class="editor-draft-notice" role="status">
    <span>{{ guard.stale.value ? '有一份基于旧版本的草稿，当前资料已更新，请清除旧草稿后重新编辑。' : '此表单有未保存的草稿，可恢复后继续编辑。' }}</span>
    <el-button v-if="!guard.stale.value" size="small" @click="guard.restoreDraft">恢复草稿</el-button>
    <el-button size="small" text @click="guard.discardDraft">清除草稿</el-button>
  </div>
  <p v-else-if="guard.dirty.value" class="editor-draft-status" role="status">{{ guard.stored.value ? '修改尚未提交 · 草稿已保存在本标签页' : '修改尚未提交' }}</p>
</template>
<style scoped>
.editor-draft-notice { display:flex; flex-wrap:wrap; align-items:center; gap:8px; padding:12px; margin:12px 28px; border:1px solid var(--edge); border-radius:6px; background:var(--soft); color:var(--text); }
.editor-draft-notice span { flex:1 1 240px; }
.editor-draft-status { color:var(--muted); font-size:13px; margin:12px 28px; }
@media (max-width:540px) { .editor-draft-notice,.editor-draft-status { margin-inline:20px; } }
</style>
