<template>
  <div class="chat-layout">
    <el-card shadow="never" class="sessions">
      <template #header>
        <div class="sess-head">
          <span>会话</span>
          <el-button type="primary" size="small" @click="newSession">新建</el-button>
        </div>
      </template>
      <div v-for="s in sessions" :key="s.id" class="sess-item" :class="{ active: s.id === sessionId }" @click="openSession(s.id)">
        <div class="sess-title">{{ s.title }}</div>
        <el-button link type="danger" size="small" @click.stop="removeSession(s.id)">删除</el-button>
      </div>
      <el-empty v-if="!sessions.length" description="暂无会话" :image-size="60" />
    </el-card>

    <el-card shadow="never" class="chat">
      <template #header>
        <div class="chat-head">
          <span>调解员智能助手</span>
          <el-select v-model="linkCase" placeholder="关联案件（可选）" clearable size="small" style="width: 260px" @change="relink">
            <el-option v-for="c in store.cases" :key="c.id" :value="c.id" :label="`#${c.id} ${c.title}`" />
          </el-select>
        </div>
      </template>
      <div ref="boxRef" class="messages">
        <div v-for="(m, i) in messages" :key="i" class="msg" :class="m.role">
          <div class="bubble">{{ m.content }}<span v-if="m.streaming" class="cursor">▌</span></div>
        </div>
        <el-empty v-if="!messages.length" description="向助手提问，如：民间借贷未约定利息，逾期利息怎么算？" />
      </div>
      <div class="input-bar">
        <el-input v-model="input" placeholder="输入问题，Enter 发送" :disabled="streaming" @keyup.enter="send" />
        <el-button type="primary" :loading="streaming" @click="send">发送</el-button>
      </div>
    </el-card>

    <el-card shadow="never" class="refs">
      <template #header>本轮引用法条 / 案例</template>
      <div v-for="(r, i) in refs" :key="i" class="ref">
        <div class="ref-head"><el-tag size="small">{{ r.collection_label }}</el-tag><b>{{ r.source }}</b></div>
        <div class="ref-body">{{ r.content }}</div>
      </div>
      <el-empty v-if="!refs.length" description="发送问题后展示检索引用" :image-size="60" />
    </el-card>
  </div>
</template>

<script setup>
import { nextTick, onActivated, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api, chatStream } from '../api'
import { useCaseStore } from '../stores/case'

const store = useCaseStore()
const sessions = ref([])
const sessionId = ref(null)
const linkCase = ref(null)
const messages = ref([])
const refs = ref([])
const input = ref('')
const streaming = ref(false)
const boxRef = ref(null)

async function loadSessions() {
  const { data } = await api.get('/assistant/sessions')
  sessions.value = data
}
async function newSession() {
  const { data } = await api.post('/assistant/sessions', { case_id: linkCase.value })
  await loadSessions()
  await openSession(data.id)
}
async function openSession(id) {
  sessionId.value = id
  const sess = sessions.value.find(s => s.id === id)
  linkCase.value = sess?.case_id ?? null
  const { data } = await api.get(`/assistant/sessions/${id}/messages`)
  messages.value = data
  refs.value = data.filter(m => m.refs?.length).at(-1)?.refs || []
  scroll()
}
async function removeSession(id) {
  await api.delete(`/assistant/sessions/${id}`)
  if (sessionId.value === id) { sessionId.value = null; messages.value = []; refs.value = [] }
  await loadSessions()
}
async function relink() {
  // 关联案件通过新建会话生效；此处提示用户
  ElMessage.info('关联案件将在新建会话时生效')
}
function scroll() { nextTick(() => { boxRef.value?.scrollTo({ top: boxRef.value.scrollHeight }) }) }
async function send() {
  const text = input.value.trim()
  if (!text || streaming.value) return
  if (!sessionId.value) await newSession()
  input.value = ''
  messages.value.push({ role: 'user', content: text })
  const reply = { role: 'assistant', content: '', streaming: true }
  messages.value.push(reply)
  streaming.value = true
  refs.value = []
  scroll()
  try {
    await chatStream({
      sessionId: sessionId.value,
      message: text,
      onRefs: (r) => { refs.value = r },
      onToken: (t) => { reply.content += t; scroll() },
    })
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    reply.streaming = false
    streaming.value = false
    await loadSessions()
    scroll()
  }
}
// keep-alive 切回：流式回答进行中则保留实时 UI 不重拉，否则同步会话与历史
onActivated(async () => {
  await store.loadCases()
  await loadSessions()
  if (streaming.value) { scroll(); return }
  if (sessionId.value) await openSession(sessionId.value)
  else if (sessions.value.length) await openSession(sessions.value[0].id)
})
</script>

<style scoped>
.chat-layout { display: grid; grid-template-columns: 220px minmax(0, 1fr) 300px; gap: 16px; height: calc(100vh - 120px); }
@media (max-width: 1100px) {
  .chat-layout { grid-template-columns: 1fr; height: auto; }
  .messages { max-height: 50vh; }
}
.sessions, .chat, .refs { display: flex; flex-direction: column; overflow: hidden; }
.sessions :deep(.el-card__body), .refs :deep(.el-card__body) { overflow: auto; flex: 1; }
.sess-head, .chat-head { display: flex; justify-content: space-between; align-items: center; }
.sess-item { display: flex; justify-content: space-between; align-items: center; padding: 8px; border-radius: 6px; cursor: pointer; }
.sess-item.active { background: #ecf5ff; }
.sess-title { font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chat :deep(.el-card__body) { display: flex; flex-direction: column; flex: 1; overflow: hidden; }
.messages { flex: 1; overflow: auto; padding: 8px; }
.msg { display: flex; margin-bottom: 12px; }
.msg.user { justify-content: flex-end; }
.bubble { max-width: 80%; padding: 10px 14px; border-radius: 10px; white-space: pre-wrap; line-height: 1.7; font-size: 14px; }
.msg.user .bubble { background: #409eff; color: #fff; }
.msg.assistant .bubble { background: #fff; border: 1px solid #e4e7ed; }
.cursor { animation: blink 1s infinite; }
@keyframes blink { 50% { opacity: 0; } }
.input-bar { display: flex; gap: 8px; padding-top: 10px; }
.ref { border-bottom: 1px dashed #e4e7ed; padding: 8px 0; }
.ref-head { display: flex; gap: 6px; align-items: center; margin-bottom: 4px; font-size: 13px; }
.ref-body { white-space: pre-wrap; color: #606266; font-size: 12px; max-height: 120px; overflow: auto; }
</style>