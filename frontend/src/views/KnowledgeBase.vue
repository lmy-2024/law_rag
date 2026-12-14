<template>
  <div>
    <el-card shadow="never">
      <el-radio-group v-model="collection" @change="loadDocs">
        <el-radio-button v-for="c in collections" :key="c.key" :value="c.key">
          {{ c.label }}（{{ c.chunk_count }}）
        </el-radio-button>
      </el-radio-group>
      <el-upload class="uploader" drag :show-file-list="false" :http-request="upload" accept=".pdf,.docx,.txt,.md">
        <el-icon size="40"><UploadFilled /></el-icon>
        <div>拖拽或点击上传法条 / 案例文件（pdf / docx / txt / md）</div>
      </el-upload>
      <el-table :data="docs" v-loading="loadingDocs" size="small">
        <el-table-column prop="filename" label="文件名" min-width="220" />
        <el-table-column prop="doc_type" label="类型" width="90">
          <template #default="{ row }">{{ row.doc_type === 'statute' ? '法条' : '案例' }}</template>
        </el-table-column>
        <el-table-column prop="chunk_count" label="切分块数" width="90" />
        <el-table-column prop="status" label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.status === 'ready' ? 'success' : 'danger'" size="small">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="入库时间" width="170">
          <template #default="{ row }">{{ row.created_at.replace('T', ' ').slice(0, 19) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="80">
          <template #default="{ row }">
            <el-popconfirm title="删除文档及其向量？" @confirm="remove(row.id)">
              <template #reference><el-button link type="danger" size="small">删除</el-button></template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card shadow="never" style="margin-top: 16px">
      <template #header>检索测试（向量 + BM25 混合召回，RRF 融合，可选精排）</template>
      <el-input v-model="query" placeholder="如：借款到期不还，逾期利息如何计算" @keyup.enter="search">
        <template #append>
          <el-button :loading="searching" @click="search">检索</el-button>
        </template>
      </el-input>
      <div v-for="(h, i) in hits" :key="i" class="hit">
        <div class="hit-head">
          <el-tag size="small">{{ h.collection_label }}</el-tag>
          <b>{{ h.source }}</b>
          <span class="score">RRF {{ h.rrf_score }}<template v-if="h.rerank_score != null"> · 精排 {{ h.rerank_score }}</template></span>
        </div>
        <div class="hit-body">{{ h.content }}</div>
      </div>
      <el-empty v-if="searched && !hits.length" description="未检索到相关内容" />
    </el-card>
  </div>
</template>

<script setup>
import { onActivated, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import { api } from '../api'

const collections = ref([])
const collection = ref('laws')
const docs = ref([])
const loadingDocs = ref(false)
const query = ref('')
const hits = ref([])
const searching = ref(false)
const searched = ref(false)

async function loadCollections() {
  const { data } = await api.get('/knowledge/collections')
  collections.value = data
}
async function loadDocs() {
  loadingDocs.value = true
  try {
    const { data } = await api.get('/knowledge/documents', { params: { collection: collection.value } })
    docs.value = data
  } finally { loadingDocs.value = false }
}
async function upload({ file }) {
  const form = new FormData()
  form.append('file', file)
  form.append('collection', collection.value)
  await api.post('/knowledge/documents', form)
  ElMessage.success('入库成功')
  await Promise.all([loadCollections(), loadDocs()])
}
async function remove(id) {
  await api.delete(`/knowledge/documents/${id}`)
  await Promise.all([loadCollections(), loadDocs()])
}
async function search() {
  if (!query.value.trim()) return
  searching.value = true
  try {
    const { data } = await api.post('/knowledge/search', { query: query.value, top_k: 6 })
    hits.value = data.hits
    searched.value = true
  } finally { searching.value = false }
}
// keep-alive 首次挂载与切回都触发：只刷新列表数据，保留检索词与命中结果
onActivated(async () => { await loadCollections(); await loadDocs() })
</script>

<style scoped>
.uploader { margin: 16px 0; }
.hit { border: 1px solid #e4e7ed; border-radius: 6px; padding: 10px 12px; margin-top: 10px; background: #fff; }
.hit-head { display: flex; gap: 8px; align-items: center; margin-bottom: 6px; }
.score { color: #909399; font-size: 12px; margin-left: auto; }
.hit-body { white-space: pre-wrap; color: #606266; font-size: 13px; max-height: 160px; overflow: auto; }
</style>