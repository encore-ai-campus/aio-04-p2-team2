import { useEffect, useState } from 'react'

// AI를 쓸 수 있는지 서버에 한 번만 묻고 화면 전체가 같이 쓴다. 키가 없으면 AI 버튼을 끄고 이유를 알린다.
let cached = null
export const loadAiStatus = () => cached ??= fetch('/api/analysis/mode')
  .then(response => response.ok ? response.json() : {})
  .then(result => ({ ready: Boolean(result.ai_ready), fake: Boolean(result.fake_ai), localDb: Boolean(result.local_db) }))
  .catch(() => ({ ready: false, fake: false, localDb: false }))

export function useAiStatus() {
  const [status, setStatus] = useState(null)
  useEffect(() => { let live = true; loadAiStatus().then(value => { if (live) setStatus(value) }); return () => { live = false } }, [])
  return status
}

export const AI_OFF_TEXT = 'AI를 쓸 수 없습니다. 서버에 OpenAI API 키(LLM_API_KEY)를 설정하면 켜집니다.'
export const AiOff = ({ status }) => status && !status.ready ? <p className="ai-off" role="note">{AI_OFF_TEXT}</p> : null
