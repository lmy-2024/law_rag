<template>
  <div>
    <el-card shadow="never">
      <el-form inline>
        <el-form-item label="案件">
          <el-select v-model="caseId" style="width: 300px" @change="loadHistory">
            <el-option v-for="c in store.cases" :key="c.id" :value="c.id" :label="`#${c.id} ${c.title}`" />
          </el-select>
        </el-form-item>
        <el-form-item label="文书类型">
          <el-select v-model="docType" style="width: 180px">
            <el-option v-for="t in types" :key="t.key" :value="t.key" :label="t.label" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="generating" :disabled="!caseId" @click="generate">生成文书</el-button>
        </el-form-item>
      </el-form>
      <el-input v-model="extraText" type="textarea" :rows="4"
        placeholder="补充材料（可选）：如笔录原文、双方协商要点，用于笔录归纳或细化协议条款" />
    </el-card>

    <el-card v-if="preview" shadow="never" style="margin-top: 16px">
      <template #header>
        <div class="preview-head">
          <b>{{ preview.title }}</b>
          <el-button type="success" size="small" @click="download(preview.id)">下载 docx</el-button>
        </div>
      </template>
      <div class="paper">
        <h2 class="paper-title">{{ preview.content.title }}</h2>
        <template v-for="(s, i) in preview.content.sections" :key="i">
          <h3>{{ s.heading }}</h3>
          <p v-for="(p, j) in s.paragraphs" :key="j">{{ p }}</p>
        </template>
      </div>
    </el-card>

    <el-card shadow="never" style="margin-top: 16px">
      <template #header>生成历史</template>
      <el-table :data="history" size="small">
        <el-table-column prop="title" label="标题" min-width="200" />
        <el-table-column prop="doc_type" label="类型" width="160">
          <template #default="{ row }">{{ types.find(t => t.key === row.doc_type)?.label || row.doc_type }}</template>
        </el-table-column>
        <el-table-column prop="created_at" label="生成时间" width="170">
          <template #default="{ row }">{{ row.created_at.replace('T', ' ').slice(0, 19) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="open(row.id)">预览</el-button>
            <el-button link type="success" size="small" @click="download(row.id)">下载</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { onActivated, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'
import { useCaseStore } from '../stores/case'

const store = useCaseStore()
const caseId = ref(null)
const docType = ref('mediation_agreement')
const types = ref([])
const extraText = ref('')
const generating = ref(false)
const preview = ref(null)
const history = ref([])

async function loadHistory() {
  if (!caseId.value) return
  const { data } = await api.get('/docs', { params: { case_id: caseId.value } })
  history.value = data
}
async function generate() {
  generating.value = true
  try {
    const { data } = await api.post('/docs/generate', {
      case_id: caseId.value, doc_type: docType.value, extra_text: extraText.value,
    })
    preview.value = data
    await loadHistory()
    ElMessage.success('文书已生成')
  } finally { generating.value = false }
}
async function open(id) {
  const { data } = await api.get(`/docs/${id}`)
  preview.value = data
}
function download(id) { window.open(`/api/docs/${id}/download`, '_blank') }
// keep-alive 切回刷新类型/案件/历史，保留已选案件、补充材料与预览
onActivated(async () => {
  const { data } = await api.get('/docs/types')
  types.value = data
  await store.loadCases()
  if (!caseId.value) caseId.value = store.currentId
  await loadHistory()
})
</script>

<style scoped>
.preview-head { display: flex; justify-content: space-between; align-items: center; }
.paper { background: #fff; border: 1px solid #e4e7ed; padding: 32px 48px; max-width: 800px; margin: 0 auto; }
.paper-title { text-align: center; }
.paper p { line-height: 1.9; text-indent: 2em; margin: 6px 0; }
</style>