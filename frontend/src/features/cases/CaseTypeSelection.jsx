import { useEffect, useState } from 'react'

// 유형 저장. 새 추천 목록에서 빠지는 파일이 있으면 알리고, 취소하면 false를 돌려준다. 자료 추천 화면도 같이 쓴다.
export async function saveSelectedChart(caseId, chartNo) {
  const request = async confirmExcluded => {
    const response = await fetch(`/api/cases/${caseId}/selected-chart`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ chart_no: chartNo, confirm_excluded: confirmExcluded }) })
    const body = await response.json()
    return { response, body }
  }
  let { response, body } = await request(false)
  if (response.status === 409 && body.detail?.excluded_files) {
    const names = body.detail.excluded_files.map(file => `• ${file.name}`).join('\n')
    const approved = window.confirm(`유형을 바꾸면 다음 업로드 자료가 새 추천 목록에서 제외됩니다. 파일은 사건 정보에 보존됩니다.\n\n${names}\n\n계속할까요?`)
    if (!approved) return false
    ;({ response, body } = await request(true))
  }
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : '유형을 저장하지 못했습니다.')
  return true
}

export default function CaseTypeSelection({ caseId, analysis, savedInput, draft, savingInput, onChanged, onSelected }) {
  const [suggestion, setSuggestion] = useState(null)
  const [answers, setAnswers] = useState({})
  const [choice, setChoice] = useState(analysis.selected_chart_no || '')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  useEffect(() => { setChoice(analysis.selected_chart_no || '') }, [analysis.selected_chart_no])
  useEffect(() => { setSuggestion(null); setAnswers({}) }, [savedInput.statement, savedInput.place])
  const draftChanged = draft.statement !== (savedInput.statement || '') || draft.place !== (savedInput.place || '')
  const ready = Boolean(savedInput.statement) && !draftChanged && !savingInput
  const recommend = async () => {
    setBusy('recommend'); setError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/ai/chart-type`, { method: 'POST' })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || '유형을 추천하지 못했습니다.')
      setSuggestion(body)
    } catch (cause) { setError(cause.message) } finally { setBusy('') }
  }
  const saveAnswers = async () => {
    setBusy('facts'); setError('')
    try {
      const response = await fetch(`/api/cases/${caseId}/chart-facts`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...(savedInput.fact_overrides || {}), ...answers }) })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || '추가 정보를 저장하지 못했습니다.')
      setAnswers({})
      await onChanged()
      const nextResponse = await fetch(`/api/cases/${caseId}/ai/chart-type`, { method: 'POST' })
      const next = await nextResponse.json()
      if (!nextResponse.ok) throw new Error(next.detail || '다시 추천하지 못했습니다.')
      setSuggestion(next)
    } catch (cause) { setError(cause.message) } finally { setBusy('') }
  }
  const select = async chartNo => {
    if (!chartNo) return
    setBusy('select'); setError('')
    try {
      const request = async confirmExcluded => {
        const response = await fetch(`/api/cases/${caseId}/selected-chart`, {
          method: 'PUT', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ chart_no: chartNo, confirm_excluded: confirmExcluded }) })
        const body = await response.json()
        return { response, body }
      }
      let { response, body } = await request(false)
      if (response.status === 409 && body.detail?.excluded_files) {
        const names = body.detail.excluded_files.map(file => `• ${file.name}`).join('\n')
        const approved = window.confirm(`유형을 바꾸면 다음 업로드 자료가 새 추천 목록에서 제외됩니다. 파일은 사건 정보에 보존됩니다.\n\n${names}\n\n계속할까요?`)
        if (!approved) return
        ;({ response, body } = await request(true))
      }
      if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : '유형을 저장하지 못했습니다.')
      await onChanged()
      onSelected()
    } catch (cause) { setError(cause.message) } finally { setBusy('') }
  }
  const questions = analysis.questions
  const pendingAnswers = Object.entries(answers).some(([key, value]) => value !== (savedInput.fact_overrides?.[key] || 'unknown'))
  const actionsDisabled = !ready || Boolean(busy)
  return <section className="card type-selection"><h2>사고유형 선택</h2>
    {!ready && <p className="warn">사고 경위를 저장하면 유형을 추천받거나 직접 선택할 수 있습니다.</p>}
    {questions.length > 0 && <div className="type-questions"><h3>판단에 필요한 추가 정보</h3>{questions.map(row => {
        const fact = analysis.facts.find(item => item.key === row.fact)
        return <label key={row.fact}>{row.question}<select disabled={actionsDisabled} value={answers[row.fact] ?? savedInput.fact_overrides?.[row.fact] ?? 'unknown'} onChange={event => setAnswers(current => ({ ...current, [row.fact]: event.target.value }))}>{Object.entries(fact.options).map(([value, name]) => <option key={value} value={value}>{name}</option>)}</select></label>
      })}<button type="button" className="pick cmbtn" disabled={actionsDisabled || !pendingAnswers} onClick={saveAnswers}>{busy === 'facts' ? '저장 중…' : '추가 정보 저장 및 추천'}</button></div>}
    <div className="type-recommend">
      <h3>AI 사고유형 추천</h3>
      <p className="sub">추천 후보의 적용 조건을 확인하고 유형을 선택하세요.</p>
      <button type="button" className="solid-button" onClick={recommend} disabled={actionsDisabled || pendingAnswers}>{busy === 'recommend' ? '검토 중…' : 'AI 사고유형 추천'}</button>
      {suggestion && ready && <><p className="sub">{suggestion.method} 추천 · {suggestion.note}</p>
        {suggestion.suggestions.length ? <div className="type-candidates">{suggestion.suggestions.map(row => <article className="chart-candidate" key={row.chart_no}><div className="row"><strong>{row.chart_no} · {row.name}</strong><span className="badge">{row.status}</span></div><p>{row.reason}</p>{row.quote && <p className="sub">입력 근거: “{row.quote}”</p>}<button type="button" className="pick cmbtn" disabled={actionsDisabled || pendingAnswers} onClick={() => select(row.chart_no)}>이 유형 선택</button></article>)}</div> : <p>현재 입력으로 추천할 수 있는 도표가 없습니다. 위 질문에 답하거나 아래에서 ‘해당 도표 없음’을 선택해 담당자 검토를 요청할 수 있습니다.</p>}
      </>}
    </div>
    <div className="type-manual">
      <h3>{analysis.selected_chart ? '선택한 유형 수정' : '직접 유형 선택'}</h3>
      <select aria-label="사고유형 직접 선택" value={choice} disabled={actionsDisabled} onChange={event => setChoice(event.target.value)}><option value="">유형을 선택해 주세요</option>{analysis.selection_options.map(row => <option value={row.chart_no} key={row.chart_no}>{row.chart_no === 'other' ? '' : `${row.chart_no} · `}{row.name}</option>)}</select>
      <button type="button" className="pick cmbtn" onClick={() => select(choice)} disabled={!choice || actionsDisabled || pendingAnswers}>{busy === 'select' ? '저장 중…' : '유형 선택 후 자료 추천 보기'}</button>
    </div>
    {error && <p role="alert" className="warn">{error}</p>}
  </section>
}
