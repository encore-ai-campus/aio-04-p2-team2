import { useEffect, useId, useState } from 'react'
import { ChoiceChips, confirmDialog } from '../../components/ui.jsx'
import { AiOff, useAiStatus } from '../../components/aiStatus.jsx'
import { shownChartNo } from './chartNo.js'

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
    const approved = await confirmDialog({ title: '사고유형을 바꿀까요?', body: `아래 자료는 새 추천 목록에서 빠집니다. 파일은 그대로 남습니다.\n\n${names}`, action: '바꾸기' })
    if (!approved) return false
    ;({ response, body } = await request(true))
  }
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : '유형을 저장하지 못했습니다.')
  return true
}

export default function CaseTypeSelection({ caseId, analysis, savedInput, draft, savingInput, onChanged, onSelected }) {
  const questionId = useId()
  const [suggestion, setSuggestion] = useState(null)
  const [answers, setAnswers] = useState({})
  const [choice, setChoice] = useState(analysis.selected_chart_no || '')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  useEffect(() => { setChoice(analysis.selected_chart_no || '') }, [analysis.selected_chart_no])
  useEffect(() => { setSuggestion(null); setAnswers({}) }, [savedInput.statement, savedInput.place])
  const draftChanged = draft.statement !== (savedInput.statement || '') || draft.place !== (savedInput.place || '')
  const ready = Boolean(savedInput.statement) && !draftChanged && !savingInput
  const questions = analysis.questions
  const pendingAnswers = Object.entries(answers).some(([key, value]) => value !== (savedInput.fact_overrides?.[key] || 'unknown'))
  const actionsDisabled = !ready || Boolean(busy)
  const ai = useAiStatus()
  // 고른 추가 정보는 추천·유형 저장 전에 먼저 저장한다(AI가 꺼져 있어도 유형은 정할 수 있게).
  const saveAnswers = async () => {
    if (!pendingAnswers) return
    const saved = await fetch(`/api/cases/${caseId}/chart-facts`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...(savedInput.fact_overrides || {}), ...answers }) })
    if (!saved.ok) throw new Error((await saved.json()).detail || '추가 정보를 저장하지 못했습니다.')
    await onChanged()
    setAnswers({})
  }
  const recommend = async () => {
    setBusy(pendingAnswers ? 'facts' : 'recommend'); setError(''); setSuggestion(null)
    try {
      if (pendingAnswers) { await saveAnswers(); setBusy('recommend') }
      const response = await fetch(`/api/cases/${caseId}/ai/chart-type`, { method: 'POST' })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || '유형을 추천하지 못했습니다.')
      setSuggestion(body)
    } catch (cause) { setError(cause.message) } finally { setBusy('') }
  }
  const select = async chartNo => {
    if (!chartNo) return
    setBusy('select'); setError('')
    try {
      await saveAnswers()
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
        const approved = await confirmDialog({ title: '사고유형을 바꿀까요?', body: `아래 자료는 새 추천 목록에서 빠집니다. 파일은 그대로 남습니다.\n\n${names}`, action: '바꾸기' })
        if (!approved) return
        ;({ response, body } = await request(true))
      }
      if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : '유형을 저장하지 못했습니다.')
      await onChanged()
      onSelected()
    } catch (cause) { setError(cause.message) } finally { setBusy('') }
  }
  return <section className="card type-selection"><h2>사고유형 선택</h2>
    {!ready && <p className="warn">사고 경위를 저장하면 유형을 고를 수 있습니다.</p>}
    {ready && <div className="type-questions"><h3>판단에 필요한 추가 정보</h3>
      {questions.length > 0 ? <>
        <p className="sub">아는 항목만 고르세요. 모르면 추천을 받을 수 있습니다.</p>
        <div className="type-question-list">{questions.map(row => {
          const fact = analysis.facts.find(item => item.key === row.fact)
          const id = `${questionId}-${row.fact}`
          return <div className="type-question" key={row.fact}>
            <div className="type-question-text">
              <strong id={id}>{row.label}</strong>
              <p id={`${id}-hint`}>{row.question}</p>
            </div>
            <ChoiceChips name={id} labelledBy={id} describedBy={`${id}-hint`} options={Object.entries(fact.options)} disabled={actionsDisabled}
              value={answers[row.fact] ?? savedInput.fact_overrides?.[row.fact] ?? 'unknown'}
              onChange={value => setAnswers(current => ({ ...current, [row.fact]: value }))} />
          </div>
        })}</div>
      </> : <p className="sub">더 확인할 항목이 없습니다.</p>}
    </div>}
    <div className="type-recommend">
      <h3>AI 사고유형 추천</h3>
      <p className="sub">저장한 사고 경위로 찾은 후보입니다. 조건을 보고 고르세요.</p>
      <AiOff status={ai} />
      <button type="button" className="solid-button" onClick={recommend} disabled={actionsDisabled || !ai?.ready}>{busy === 'facts' ? '추가 정보 저장 중…' : busy === 'recommend' ? '검토 중…' : 'AI 사고유형 추천'}</button>
      {suggestion && ready && <><p className="sub">{suggestion.method === 'AI' ? 'AI 검토' : suggestion.method} · {suggestion.note}</p>
        {suggestion.suggestions.length ? <div className="type-candidates">{suggestion.suggestions.map(row => <article className="chart-candidate" key={row.chart_no}><div className="row"><strong>{shownChartNo(analysis.selection_options, row.chart_no)} · {row.name}</strong><span className="badge">{row.status}</span></div><p>{row.reason}</p>{row.quote && <p className="sub">입력 근거: “{row.quote}”</p>}<button type="button" className="pick cmbtn" disabled={actionsDisabled} onClick={() => select(row.chart_no)}>이 유형 선택</button></article>)}</div> : <p>현재 입력으로 추천할 수 있는 도표가 없습니다. {questions.length > 0 && '위 질문에 답한 뒤 다시 추천받거나 '}‘해당 도표 없음’을 선택해 담당자 검토를 요청할 수 있습니다.</p>}
      </>}
    </div>
    <div className="type-manual">
      <h3>직접 유형 선택</h3>
      <div className="type-manual-control">
        <div className="type-radio-list" role="radiogroup" aria-label="사고유형 직접 선택">
          {analysis.selection_options.map(row => <label key={row.chart_no} className={`type-radio${choice === row.chart_no ? ' on' : ''}`}>
            <input type="radio" name="manual-chart" value={row.chart_no} checked={choice === row.chart_no} disabled={actionsDisabled} onChange={() => setChoice(row.chart_no)} />
            <span className="type-radio-no">{row.chart_no === 'other' ? '—' : row.display_no || row.chart_no}</span><span className="type-radio-name">{row.name}</span></label>)}
        </div>
      </div>
      <button type="button" className="pick cmbtn" onClick={() => select(choice)} disabled={!choice || actionsDisabled}>{busy === 'select' ? '저장 중…' : '이 사고유형으로 정하기'}</button>
      {ready && !choice && <p className="need-hint">위 목록에서 유형을 고르면 정할 수 있습니다.</p>}
    </div>
    {error && <p role="alert" className="warn">{error}</p>}
  </section>
}
