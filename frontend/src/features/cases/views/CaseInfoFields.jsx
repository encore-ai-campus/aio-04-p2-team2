import { useId } from 'react'
import { caseNumberForAccidentDate, won } from './format.js'

export default function CaseInfoFields({ item, view, form, onUpdate, disabled = false }) {
  const id = useId()
  const { input, calc, chart_analysis: analysis } = view
  const estimateDate = calc?.estimate_date || input.estimate_date
  const caseNumber = caseNumberForAccidentDate(item, form?.accident_date || item.accident_date)
  const rows = [
    ['사건명', item.title, 'title', { maxLength: 100, required: true }],
    ['사건 번호', caseNumber],
    ['사고일', item.accident_date, 'accident_date', { type: 'date', required: true }],
    ['사고 장소', input.place, 'place', { maxLength: 200, placeholder: '예: ○○ 교차로' }],
    ['진술 시각', input.statement_time, 'statement_time', { type: 'time' }],
    ['영상 시계', input.video_time, 'video_time', { type: 'time' }],
    ['사진 촬영일', input.photo_date, 'photo_date', { type: 'date' }],
    ['선택한 사고유형', analysis.selected_chart?.name || '선택 전'],
    ...(estimateDate ? [['수리 견적일', estimateDate]] : []),
    ...(input.doc_total != null ? [['기존 입력 견적서 합계', won(input.doc_total)]] : [])
  ]

  return <div className="case-info-details wide">
    <dl className="case-info-grid">
      {rows.map(([label, value, key, options]) => {
        const editable = Boolean(form && key)
        const fieldId = `${id}-${key}`
        return <div key={label}>
          <dt>{editable ? <label htmlFor={fieldId}>{label}</label> : label}</dt>
          <dd className={editable ? undefined : form ? 'case-info-locked' : 'case-info-value'}>
            {editable ? <input id={fieldId} {...options} disabled={disabled}
              value={form[key]} onChange={event => onUpdate(key, event.target.value)} /> : value || <span className="empty-value">입력 전</span>}
          </dd>
        </div>
      })}
    </dl>
    <h3>{form ? <label htmlFor={`${id}-statement`}>사고 경위</label> : '사고 경위'}</h3>
    {form ? <textarea id={`${id}-statement`} rows={5} maxLength={5000} disabled={disabled} value={form.statement}
      onChange={event => onUpdate('statement', event.target.value)} placeholder="사고 경위서 본문을 붙여넣거나 직접 입력하세요." />
      : <p className="case-info-statement">{input.statement || '입력된 사고 경위가 없습니다.'}</p>}
  </div>
}
