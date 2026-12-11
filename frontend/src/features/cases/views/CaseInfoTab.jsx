import CaseInfoFields from './CaseInfoFields.jsx'

export default function CaseInfoTab({ item, view, onEdit, onBack, editor, typeSelection, readOnly = false, fileBase = `/api/cases/${item.id}/files` }) {
  const { files } = view
  return <>
    <section className="card">
      <div className="row">
        <div className="case-info-heading">
          <h2>사건 정보</h2>
          {!readOnly && <p className="sub">문서를 넣고 AI 자동입력을 누르면 빈 항목을 채웁니다</p>}
        </div>
        {!readOnly && <button type="button" className={editor ? 'btn-quiet' : 'cmbtn'} onClick={editor ? onBack : onEdit}>{editor ? '취소' : '수정'}</button>}
      </div>
      <div className="case-info-content">{editor || <CaseInfoFields item={item} view={view} />}</div>
    </section>
    {typeSelection}
    <section className="card"><h2>등록된 원본 자료</h2><p className="sub">이 사건에 저장된 파일과 업로드 당시 계산한 SHA-256입니다.</p>
      {files.length ? <table><thead><tr><th>자료 제목·파일</th><th>종류·크기</th><th>SHA-256</th><th>원본</th></tr></thead><tbody>{files.map(file => <tr key={file.id}><td>{file.title || file.name}<div className="sub">{file.name}</div></td><td>{file.evidence_code} · {(file.size / 1024).toFixed(1)}KB</td><td className="hash-cell">{file.sha256}</td><td><a href={`${fileBase}/${file.id}`}>다운로드</a></td></tr>)}</tbody></table>
        : <p className="sub">등록된 원본이 없습니다.{!readOnly && ' 유형을 선택한 뒤 [자료 추천]에서 올릴 수 있습니다.'}</p>}</section>
  </>
}
