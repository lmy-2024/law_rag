<template>
  <el-collapse v-if="refs && refs.length" style="margin-top: 12px">
    <el-collapse-item :title="`知识库引用（${refs.length}）`">
      <div v-for="(r, i) in refs" :key="i" class="ref">
        <div class="ref-head"><el-tag size="small">{{ r.collection_label }}</el-tag><b>{{ r.source }}</b></div>
        <div class="ref-body">{{ r.content }}</div>
      </div>
    </el-collapse-item>
  </el-collapse>
</template>

<script setup>
defineProps({ refs: { type: Array, default: () => [] } })
</script>

<style scoped>
.ref { border-top: 1px dashed #e4e7ed; padding: 8px 0; }
.ref-head { display: flex; gap: 8px; align-items: center; margin-bottom: 4px; }
.ref-body { white-space: pre-wrap; color: #606266; font-size: 12px; max-height: 140px; overflow: auto; }
</style>