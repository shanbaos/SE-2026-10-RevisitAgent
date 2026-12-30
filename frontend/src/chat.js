export function maskSensitive(value) {
  return String(value ?? '')
    .replace(/(?<!\d)(1\d{2})\d{4}(\d{4})(?!\d)/g, '$1****$2')
    .replace(/((?:住址|地址|出发地|住在)\s*[:：是为]?\s*)([^\s，。；;\n]+)/g, '$1[详细地址已隐藏]')
}

export function makeRequest(sessionId, message, confirmationId) {
  return { session_id: sessionId, message: message.trim(), confirmation_id: confirmationId || null }
}

export function validateResponse(data) {
  if (!data || typeof data.session_id !== 'string' || !data.session_id || typeof data.state !== 'string' || typeof data.reply !== 'string' || !Array.isArray(data.options) || !data.options.every(option => typeof option === 'string') || !Array.isArray(data.plan) || !data.plan.every(step => step && typeof step.name === 'string' && typeof step.status === 'string') || typeof data.need_confirmation !== 'boolean' || !Object.hasOwn(data, 'card') || (data.card !== null && (typeof data.card !== 'object' || Array.isArray(data.card))) || !Object.hasOwn(data, 'confirmation_id') || (data.confirmation_id !== null && (typeof data.confirmation_id !== 'string' || !data.confirmation_id))) {
    throw new Error('返回的数据不完整，请联系工作人员。')
  }
  if ((data.need_confirmation && !data.confirmation_id) || (!data.need_confirmation && data.confirmation_id !== null)) throw new Error('确认信息不完整，请联系工作人员。')
  return data
}

export async function sendChat(payload, fetcher = fetch) {
  const res = await fetcher('/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
  let data
  try { data = await res.json() } catch { throw new Error('服务返回异常，请联系工作人员。') }
  if (!res.ok) {
    const err = new Error(data.reply || '服务暂时不可用，请联系工作人员。')
    err.code = data.code
    err.status = res.status
    throw err
  }
  return validateResponse(data)
}
