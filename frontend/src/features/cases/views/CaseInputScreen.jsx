import CaseTypeSelection from '../CaseTypeSelection.jsx'
import { shiftDate } from './format.js'

const SAMPLE = {
  place: '가상시 새솔동 신호등 있는 교차로', statement_time: '08:20', video_time: '08:23',
  statement: '가상시 새솔동 교차로에서 직진하던 중 왼쪽 도로에서 좌회전하던 차량과 접촉했습니다. 제 차량의 앞 범퍼가 파손되었습니다.',
  type_id: ''
}

export default function CaseInputScreen({ item, form, setForm, onSubmit, busy, analysis, savedInput, onChanged, onSelected, onBack }) {
  const update = (key, value) => setForm(current => ({ ...current, [key]: value }))
  const sample = () => setForm(current => ({ ...current, ...SAMPLE, photo_date: shiftDate(item.accident_date, -1) }))
  return <>
    <div className="row case-entry-heading"><div><span className="landing-kicker">사건 입력</span><h2>사고 내용을 입력하고 유형을 선택합니다</h2></div><button className="text-button" onClick={onBack}>이전 화면으로</button></div>
    <section className="card"><div className="row"><div><h2>1. 사고 내용 입력</h2><p className="sub">사고 경위와 확인한 내용을 저장해 주세요. 저장 후 아래에서 사고유형을 추천받을 수 있습니다.</p></div><button type="button" className="pick cmbtn" onClick={sample}>예시 값 채우기</button></div>
      <form onSubmit={onSubmit} className="created-form">
        <label>사고 장소<input value={form.place} maxLength={200} onChange={e => update('place', e.target.value)} placeholder="예: ○○ 교차로" /></label>
        <label>사고 시각(진술)<input type="time" value={form.statement_time} onChange={e => update('statement_time', e.target.value)} /></label>
        <label>영상 시계 시각<input type="time" value={form.video_time} onChange={e => update('video_time', e.target.value)} /></label>
        <label>현장 사진 촬영일<input type="date" value={form.photo_date} onChange={e => update('photo_date', e.target.value)} /></label>
        <label className="wide">사고 경위<textarea rows={5} maxLength={5000} value={form.statement} onChange={e => update('statement', e.target.value)} placeholder="본인이 확인한 사실과 진술을 입력하세요." /></label>
        <div className="wide"><button className="solid-button" disabled={busy}>{busy ? '저장 중…' : '사고 내용 저장'}</button></div>
      </form></section>
    <CaseTypeSelection caseId={item.id} analysis={analysis} savedInput={savedInput} draft={form} onChanged={onChanged} onSelected={onSelected} />
  </>
}
