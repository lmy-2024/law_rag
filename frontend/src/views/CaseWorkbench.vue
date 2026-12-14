<template>
  <div>
    <el-card shadow="never">
      <div class="toolbar">
        <el-select v-model="caseId" placeholder="选择案件" style="width: 320px" @change="onSelect">
          <el-option v-for="c in store.cases" :key="c.id" :value="c.id" :label="`#${c.id} ${c.title}`" />
        </el-select>
        <el-button type="primary" @click="dialog = true">新建案件</el-button>
        <el-popconfirm v-if="caseId" title="删除该案件及其文书？" @confirm="removeCase">
          <template #reference><el-button type="danger" plain>删除案件</el-button></template>
        </el-popconfirm>
        <span v-if="cur" class="case-meta">{{ cur.dispute_type || '未抽取要素' }}</span>
      </div>
    </el-card>

    <el-card v-if="cur" shadow="never" style="margin-top: 16px">
      <el-tabs v-model="tab">
        <el-tab-pane label="案件要素" name="elements">
          <el-button type="primary" :loading="busy === 'extract'" @click="run('extract')">AI 抽取要素</el-button>
          <el-button v-if="edit" :loading="busy === 'save'" @click="saveElements">保存修改</el-button>
          <div v-if="edit" class="elements">
            <el-form label-width="90px">
              <el-form-item label="纠纷类型"><el-input v-model="edit.dispute_type" /></el-form-item>
              <el-form-item label="当事人">
                <div v-for="(p, i) in edit.parties" :key="i" class="row">
                  <el-input v-model="p.name" placeholder="姓名" style="width: 180px" />
                  <el-input v-model="p.role" placeholder="角色" style="width: 140px" />
                  <el-button link type="danger" @click="edit.parties.splice(i, 1)">移除</el-button>
                </div>
                <el-button link type="primary" @click="edit.parties.push({ name: '', role: '' })">+ 添加当事人</el-button>
              </el-form-item>
              <el-form-item label="诉求">
                <el-input v-model="claimsText" type="textarea" :rows="3" placeholder="每行一条诉求" />
              </el-form-item>
              <el-form-item label="事实时间线">
                <div v-for="(f, i) in edit.facts" :key="i" class="row">
                  <el-input v-model="f.date" placeholder="时间" style="width: 140px" />
                  <el-input v-model="f.event" placeholder="事实" />
                  <el-button link type="danger" @click="edit.facts.splice(i, 1)">移除</el-button>
                </div>
                <el-button link type="primary" @click="edit.facts.push({ date: '', event: '' })">+ 添加事实</el-button>
              </el-form-item>
              <el-form-item label="涉案金额">
                <div v-for="(a, i) in edit.amounts" :key="i" class="row">
                  <el-input v-model="a.item" placeholder="名目" style="width: 180px" />
                  <el-input v-model="a.value" placeholder="金额" style="width: 180px" />
                  <el-button link type="danger" @click="edit.amounts.splice(i, 1)">移除</el-button>
                </div>
                <el-button link type="primary" @click="edit.amounts.push({ item: '', value: '' })">+ 添加金额</el-button>
              </el-form-item>
              <el-form-item label="证据清单">
                <el-input v-model="evidenceText" type="textarea" :rows="2" placeholder="每行一项证据" />
              </el-form-item>
            </el-form>
          </div>
          <el-empty v-else description="尚未抽取要素，点击上方按钮开始" />
        </el-tab-pane>

        <el-tab-pane label="争议焦点" name="disputes">
          <el-button type="primary" :loading="busy === 'disputes'" @click="run('disputes')">AI 识别争议焦点</el-button>
          <div v-for="(f, i) in cur.disputes?.focuses || []" :key="i" class="focus">
            <div class="focus-title">{{ i + 1 }}. {{ f.focus }}</div>
            <div class="focus-analysis">{{ f.analysis }}</div>
            <el-tag size="small" type="warning">{{ f.legal_basis }}</el-tag>
          </div>
          <RefsPanel :refs="cur.disputes?.refs" />
        </el-tab-pane>

        <el-tab-pane label="类案检索" name="similar">
          <el-button type="primary" :loading="busy === 'similar'" @click="run('similar')">AI 检索类案</el-button>
          <template v-if="cur.similar_cases">
            <el-alert :title="cur.similar_cases.summary" type="info" :closable="false" style="margin: 12px 0" />
            <el-table :data="cur.similar_cases.comparisons || []" size="small">
              <el-table-column prop="case_title" label="类案" width="200" />
              <el-table-column prop="similarity" label="相似点" min-width="160" />
              <el-table-column prop="key_points" label="裁判/调解要旨" min-width="200" />
              <el-table-column prop="reference" label="可借鉴之处" min-width="180" />
            </el-table>
            <RefsPanel :refs="cur.similar_cases.refs" />
          </template>
        </el-tab-pane>
      </el-tabs>
    </el-card>
    <el-empty v-else description="暂无案件，请先新建" />

    <el-dialog v-model="dialog" title="新建案件" width="640px">
      <el-form label-width="80px">
        <el-form-item label="案件标题"><el-input v-model="form.title" placeholder="如：张某与李某民间借贷纠纷" /></el-form-item>
        <el-form-item label="案情文本"><el-input v-model="form.raw_text" type="textarea" :rows="10" placeholder="粘贴案情、笔录或当事人陈述" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" :loading="busy === 'create'" @click="createCase">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onActivated, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'
import { useCaseStore } from '../stores/case'
import RefsPanel from '../components/RefsPanel.vue'

const store = useCaseStore()
const caseId = ref(null)
const tab = ref('elements')
const busy = ref('')
const dialog = ref(false)
const form = ref({ title: '', raw_text: '' })
const edit = ref(null)
const claimsText = ref('')
const evidenceText = ref('')
const cur = computed(() => store.current)

watch(cur, (c) => {
  if (c?.elements) {
    edit.value = JSON.parse(JSON.stringify(c.elements))
    edit.value.parties ||= []
    edit.value.facts ||= []
    edit.value.amounts ||= []
    claimsText.value = (c.elements.claims || []).join('\n')
    evidenceText.value = (c.elements.evidence || []).join('\n')
  } else edit.value = null
}, { immediate: true })

async function onSelect(id) { await store.select(id) }
async function createCase() {
  busy.value = 'create'
  try {
    const { data } = await api.post('/cases', form.value)
    dialog.value = false
    form.value = { title: '', raw_text: '' }
    await store.loadCases()
    await store.select(data.id)
    caseId.value = data.id
    ElMessage.success('案件已创建')
  } finally { busy.value = '' }
}
async function removeCase() {
  await api.delete(`/cases/${caseId.value}`)
  caseId.value = null
  store.current = null
  await store.loadCases()
  caseId.value = store.currentId
}
async function run(kind) {
  busy.value = kind
  try {
    await api.post(`/analysis/${caseId.value}/${kind}`)
    await store.refresh()
    ElMessage.success('分析完成')
  } finally { busy.value = '' }
}
async function saveElements() {
  busy.value = 'save'
  try {
    const elements = {
      ...edit.value,
      claims: claimsText.value.split('\n').map(s => s.trim()).filter(Boolean),
      evidence: evidenceText.value.split('\n').map(s => s.trim()).filter(Boolean),
    }
    await api.put(`/cases/${caseId.value}`, { elements })
    await store.refresh()
    ElMessage.success('要素已保存')
  } finally { busy.value = '' }
}
// keep-alive 切回只刷新案件列表，不重拉当前案件详情，避免覆盖未保存的要素编辑
onActivated(async () => { await store.loadCases(); if (!caseId.value) caseId.value = store.currentId })
</script>

<style scoped>
.toolbar { display: flex; gap: 12px; align-items: center; }
.case-meta { color: #909399; font-size: 13px; }
.elements { margin-top: 16px; }
.row { display: flex; gap: 8px; margin-bottom: 6px; width: 100%; }
.focus { border: 1px solid #e4e7ed; border-radius: 6px; padding: 10px 12px; margin-top: 10px; background: #fff; }
.focus-title { font-weight: 600; margin-bottom: 6px; }
.focus-analysis { color: #606266; font-size: 13px; margin-bottom: 8px; }
</style>