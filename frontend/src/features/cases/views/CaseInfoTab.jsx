import { won } from './format.js'

export default function CaseInfoTab({ item, view, onEdit, readOnly = false, fileBase = `/api/cases/${item.id}/files` }) {
  const { input: data, files, calc, chart_analysis: analysis } = view
  const rows = [
    ['사건명', item.title], ['사건 번호', item.id], ['사고일', item.accident_date],
    ['사고 장소', data.place], ['진술 시각', data.statement_time], ['영상 시계', data.video_time],
    ['사진 촬영일', data.photo_date],
    ...((calc?.estimate_date || data.estimate_date) ? [['수리 견적일', calc?.estimate_date || data.estimate_date]] : []),
    ['사고유형 검토 상태', analysis.status],
    ...(data.doc_total != null ? [['기존 입력 견적서 합계', won(data.doc_total)]] : [])
  ]
  return <>
    <section className="card"><div className="row"><h2>사건 정보</h2>{!readOnly && <button className="pick cmbtn" onClick={onEdit}>입력값 수정</button>}</div>
      <dl className="case-info-grid">{rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value || '미입력'}</dd></div>)}</dl>
      <h3>사고 경위</h3><p className="case-info-statement">{data.statement || '입력된 사고 경위가 없습니다.'}</p>
    </section>
    <section className="card"><h2>등록된 원본 자료</h2><p className="sub">이 사건에 저장된 파일과 업로드 당시 계산한 SHA-256입니다.</p>
      {files.length ? <table><thead><tr><th>자료 제목·파일</th><th>종류·크기</th><th>SHA-256</th><th>원본</th></tr></thead><tbody>{files.map(file => <tr key={file.id}><td>{file.title || file.name}<div className="sub">{file.name}</div></td><td>{file.evidence_code} · {(file.size / 1024).toFixed(1)}KB</td><td className="hash-cell">{file.sha256}</td><td><a href={`${fileBase}/${file.id}`}>다운로드</a></td></tr>)}</tbody></table>
        : <p className="sub">등록된 원본이 없습니다.{!readOnly && ' 유형을 선택한 뒤 [자료 추천]에서 올릴 수 있습니다.'}</p>}</section>
  </>
}
