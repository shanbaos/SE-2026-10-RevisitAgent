<script setup>
import { computed, nextTick, ref } from 'vue'
import { makeRequest, maskSensitive, sendChat } from './chat.js'

const input = ref('')
const session = ref(null)
const current = ref(null)
const messages = ref([{ id: 0, role: 'assistant', text: '您好，我可以帮您安排复诊。请告诉我，您想去哪家医院？' }])
const waiting = ref(false)
const error = ref('')
const uncertain = ref(false)
const stalePlan = ref(false)
const optionPage = ref(0)
const largeCard = ref(false)
const cardView = ref(false)
const cardViewHeading = ref(null)
const openCardButton = ref(null)
const chatEnd = ref(null)
const inputRef = ref(null)
let id = 1
const locked = computed(() => waiting.value || uncertain.value)
const allOptions = computed(() => current.value?.options || (session.value === null ? ['我想复诊'] : []))
const options = computed(() => allOptions.value.slice(optionPage.value * 2, optionPage.value * 2 + 2))
const cardFields = computed(() => {
  const c = current.value?.card
  if (!c) return []
  return [
    ['医院和科室', [c.hospital, c.dept].filter(Boolean).join(' ') || '未提供'],
    ['预约时间', [c.appoint_date, c.appoint_time].filter(Boolean).join(' ') || '未预约'],
    ['预约号', c.appoint_id || '未提供'],
    ['需要携带', Array.isArray(c.materials) ? c.materials.join('、') || '暂无' : c.materials || '暂无'],
    ['建议出发', [c.depart_time, c.transport, c.duration_min != null ? `约 ${c.duration_min} 分钟` : ''].filter(Boolean).join('，') || '未提供'],
    ['提醒', c.remind || '未设置'],
    ['家属通知', c.notify_status || '未通知'],
  ]
})

async function submit(text = input.value) {
  const value = text.trim()
  if (!value || locked.value) return
  if (stalePlan.value && /^(确认|确定|好|好的|可以|行|对|是|同意|先不办|不办|取消)[。！!\s]*$/.test(value)) {
    error.value = '原计划已过期，请先重新说明您想预约的时间，不要直接确认或拒绝旧计划。'
    return
  }
  const token = current.value?.need_confirmation ? current.value.confirmation_id : null
  messages.value.push({ id: id++, role: 'user', text: maskSensitive(value) })
  input.value = ''
  error.value = ''
  waiting.value = true
  try {
    const response = await sendChat(makeRequest(session.value, value, token))
    session.value = response.session_id
    current.value = response
    stalePlan.value = false
    optionPage.value = 0
    messages.value.push({ id: id++, role: 'assistant', text: maskSensitive(response.reply) })
  } catch (e) {
    error.value = maskSensitive(e.message || '连接失败，请检查服务是否启动。')
    if (e.status === 409 && e.code === 'STALE_CONFIRMATION') {
      if (current.value) current.value = { ...current.value, need_confirmation: false, confirmation_id: null, options: [] }
      optionPage.value = 0
      stalePlan.value = true
      error.value += ' 原计划可能已过期，请重新说明您想预约的时间，不要直接确认旧计划。'
    } else if (e.status === 404 && e.code === 'SESSION_NOT_FOUND') {
      uncertain.value = true
      error.value += ' 请先核对已办事项，再重新开始。'
    } else if (!(e.status === 422 && e.code === 'BAD_REQUEST')) {
      uncertain.value = true
      error.value += ' 操作结果可能未返回，请先核对已办事项，再重新开始。'
    }
  } finally {
    waiting.value = false
    await nextTick()
    chatEnd.value?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }
}

function simulateVoice() {
  input.value = '我想去市第一人民医院心血管内科复诊。'
  inputRef.value?.focus()
}
async function showCard() {
  cardView.value = true
  await nextTick()
  cardViewHeading.value?.focus()
}
async function returnToChat() {
  cardView.value = false
  await nextTick()
  openCardButton.value?.focus()
}
function reset() {
  if (!window.confirm('开始新的办理前，请先核对之前是否已预约、设置提醒或通知家属。确定开始新办理吗？')) return
  session.value = null; current.value = null; input.value = ''; error.value = ''; uncertain.value = false; stalePlan.value = false; optionPage.value = 0; largeCard.value = false; cardView.value = false
  messages.value = [{ id: id++, role: 'assistant', text: '您好，请告诉我您想怎么安排复诊。' }]
}
</script>

<template>
  <div class="page">
    <main v-if="cardView && cardFields.length" class="card-focus" aria-labelledby="focus-card-title" @keydown.esc="returnToChat">
      <div class="focus-heading"><div><p class="eyebrow">您的复诊信息</p><h1 id="focus-card-title" ref="cardViewHeading" tabindex="-1">复诊事项卡</h1></div><div class="focus-actions"><button type="button" class="secondary" @click="largeCard = !largeCard">{{ largeCard ? '恢复字号' : '放大文字' }}</button><button type="button" class="primary" @click="returnToChat">返回对话</button></div></div>
      <p v-if="stalePlan" class="error" role="status">这些信息可能已经过期，请返回对话重新核对。</p>
      <dl :class="['focus-fields', { enlarged: largeCard }]"><div v-for="[label, value] in cardFields" :key="label"><dt>{{ label }}</dt><dd>{{ maskSensitive(value) }}</dd></div></dl>
      <p class="help">请以医院实际通知为准。</p>
    </main>
    <template v-else>
    <header class="top"><div><p class="eyebrow">复诊事项协同办理</p><h1>复诊小帮手</h1></div><button class="text-button" type="button" @click="reset">重新开始</button></header>
    <main class="layout">
      <section class="conversation" aria-labelledby="chat-title">
        <div class="section-heading"><div><p class="eyebrow">一步一步，慢慢来</p><h2 id="chat-title">和我说说您的安排</h2></div><span class="service-label">模拟办理服务</span></div>
        <p class="notice">本服务不提供诊断或用药建议。身体突发严重不适时，请立即拨打 120。</p>
        <div class="messages" role="log" aria-live="polite" aria-relevant="additions text">
          <article v-for="message in messages" :key="message.id" :class="['message', message.role]"><p class="speaker">{{ message.role === 'assistant' ? '复诊小帮手' : '您' }}</p><p class="message-text">{{ message.text }}</p></article>
          <p v-if="waiting" class="pending" role="status">正在处理，请稍等…</p><div ref="chatEnd"></div>
        </div>
        <div v-if="current?.need_confirmation" class="confirmation" role="region" aria-label="等待您的确认"><strong>请仔细核对上面的内容</strong><p>每项操作都需要您单独决定。请回复“确认”，或输入您的想法。</p></div>
        <div v-if="error" class="error" role="alert"><strong>{{ stalePlan ? '请重新核对' : '暂时无法继续' }}</strong><p>{{ error }}</p></div>
        <div v-if="options.length && !locked" class="options" aria-label="快捷回答"><button v-for="option in options" :key="option" type="button" class="option" @click="submit(option)">{{ maskSensitive(option) }}</button><button v-if="allOptions.length > 2" type="button" class="option" @click="optionPage = optionPage === 0 ? 1 : 0">{{ optionPage === 0 ? '还有 ' + (allOptions.length - 2) + ' 个选项' : '返回前面选择' }}</button></div>
        <form class="composer" @submit.prevent="submit()"><label for="message">请输入您的回答</label><textarea id="message" ref="inputRef" v-model="input" :disabled="locked" rows="2" placeholder="例如：我想安排复诊"></textarea><div class="actions"><button class="secondary" type="button" :disabled="locked" @click="simulateVoice">模拟语音输入</button><button class="primary" type="submit" :disabled="locked || !input.trim()">发送</button></div><p class="help">模拟语音会填入示例文字，您可以修改后再发送。</p></form>
      </section>
      <aside class="side" aria-label="办理进度与结果">
        <section class="plan"><p class="eyebrow">您的办理进度</p><h2>复诊计划</h2><p v-if="stalePlan" class="error" role="status">以下为之前的计划，可能已过期，请以重新核对后的内容为准。</p><p v-if="!current?.plan?.length" class="muted">告诉我您的需求后，计划会显示在这里。</p><ol v-else><li v-for="(step, index) in current.plan" :key="index"><span>{{ maskSensitive(step.name) }}</span><strong>{{ maskSensitive(step.status) }}</strong></li></ol></section>
        <section v-if="cardFields.length" :class="['card', { enlarged: largeCard }]" aria-labelledby="card-title"><div class="card-head"><div><p class="eyebrow">请保存好这份信息</p><h2 id="card-title">复诊事项卡</h2></div><button type="button" class="secondary" @click="largeCard = !largeCard">{{ largeCard ? '恢复字号' : '放大文字' }}</button></div><dl><div v-for="[label, value] in cardFields" :key="label"><dt>{{ label }}</dt><dd>{{ maskSensitive(value) }}</dd></div></dl><p class="help">请以医院实际通知为准。</p><button ref="openCardButton" type="button" class="secondary card-focus-button" @click="showCard">单独查看事项卡</button></section>
      </aside>
    </main>
    </template>
  </div>
</template>
