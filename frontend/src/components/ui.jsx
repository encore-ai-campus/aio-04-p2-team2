// 여러 화면이 같이 쓰는 작은 조각: 선 아이콘, 파일 한 줄, 앱 안의 확인 창.
// 아이콘은 16~18px, 선 굵기 1.5. 글자 색을 따라간다(currentColor).

const Svg = ({ size = 18, children }) => <svg viewBox="0 0 20 20" width={size} height={size} fill="none" stroke="currentColor"
  strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">{children}</svg>

export const ChevronRight = ({ size }) => <Svg size={size}><path d="M8 5l5 5-5 5" /></Svg>
export const ChevronLeft = ({ size }) => <Svg size={size}><path d="M12 5l-5 5 5 5" /></Svg>
export const CloseIcon = ({ size }) => <Svg size={size}><path d="M6 6l8 8M14 6l-8 8" /></Svg>
export const TrashIcon = ({ size }) => <Svg size={size}><path d="M4 6h12M8 6V4h4v2M6 6l1 10h6l1-10" /></Svg>
export const DownloadIcon = ({ size }) => <Svg size={size}><path d="M10 3v10M6 9l4 4 4-4M4 16h12" /></Svg>
export const UploadIcon = ({ size }) => <Svg size={size}><path d="M10 13V3M6 7l4-4 4 4M4 16h12" /></Svg>
export const HomeIcon = ({ size = 14 }) => <Svg size={size}><path d="M3 9l7-6 7 6v8H3z" /></Svg>
export const PlusIcon = ({ size = 16 }) => <Svg size={size}><path d="M10 4v12M4 10h12" /></Svg>
export const MinusIcon = ({ size = 16 }) => <Svg size={size}><path d="M4 10h12" /></Svg>
export const ResetIcon = ({ size = 16 }) => <Svg size={size}><path d="M4 10a6 6 0 1 0 2-4.5M4 3v3h3" /></Svg>
export const HelpIcon = ({ size = 18 }) => <Svg size={size}><circle cx="10" cy="10" r="7.5" /><path d="M8 8a2 2 0 1 1 2.8 1.8c-.5.3-.8.7-.8 1.2v.5" /><path d="M10 14.2v.1" /></Svg>
export const MoreIcon = ({ size = 18 }) => <Svg size={size}><path d="M10 5v.1M10 10v.1M10 15v.1" strokeWidth="2.2" /></Svg>
// 보기가 몇 개뿐인 선택: 셀렉트 대신 한눈에 보이는 칩. 실제 라디오라 화살표 키로도 고른다.
export function ChoiceChips({ name, options, value, onChange, disabled, labelledBy, describedBy }) {
  return <div className="choice-chips" role="radiogroup" aria-labelledby={labelledBy} aria-describedby={describedBy}>
    {options.map(([key, text]) => <label key={key} className={`choice-chip${value === key ? ' on' : ''}${key === 'unknown' ? ' unknown' : ''}`}>
      <input type="radio" name={name} value={key} checked={value === key} disabled={disabled} onChange={() => onChange(key)} />{text}</label>)}
  </div>
}
// 칸 바로 아래 붙는 오류 문구. 입력칸의 aria-describedby와 id를 맞춘다.
export const FieldError = ({ id, children }) => children ? <p id={id} className="field-error" role="alert">{children}</p> : null
export const FoldIcon = ({ open }) => <span className={`fold-icon${open ? ' open' : ''}`}><ChevronRight size={16} /></span>

// 경로 표시: 첫 화면 › 사건 목록 › 지금 화면
export function Breadcrumb({ items }) {
  return <nav className="case-breadcrumb" aria-label="현재 위치">
    {items.map((item, index) => <span key={item.label} style={{ display: 'contents' }}>
      {index > 0 && <span aria-hidden="true">›</span>}
      {item.onClick ? <button type="button" onClick={item.onClick}>{index === 0 && <HomeIcon />}{item.label}</button>
        : <span aria-current="page">{item.label}</span>}
    </span>)}
  </nav>
}

const IMAGE = /\.(png|jpe?g|gif|webp)$/i
const extOf = name => (name.split('.').pop() || '').slice(0, 4).toUpperCase()
const sizeOf = bytes => !Number.isFinite(bytes) ? '' : bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)}MB` : `${Math.max(1, Math.round(bytes / 1024))}KB`

// 파일 한 줄: 종류 아이콘 · 파일명 · 회색 정보 줄 · 오른쪽 끝 아이콘 버튼
// remove: 저장된 파일 삭제(휴지통) / dismiss: 아직 올리기 전 첨부 빼기(X)
export function FileRow({ name, href, meta, onRemove, onDismiss, removeLabel, busy, children }) {
  const image = IMAGE.test(name)
  const info = meta ?? extOf(name)
  return <li className="file-row">
    <span className={`file-icon${image ? ' image' : ''}`} aria-hidden="true">{extOf(name)}</span>
    <span className="file-main">
      {href ? <a className="file-name" href={href} title={name}>{name}</a> : <span className="file-name" title={name}>{name}</span>}
      {info && <span className="file-meta">{info}</span>}
      {children}
    </span>
    {href && <a className="icon-btn" href={href} download aria-label={`${name} 내려받기`} title="내려받기"><DownloadIcon /></a>}
    {onRemove && <button type="button" className="icon-btn danger" aria-label={removeLabel || `${name} 삭제`} title="삭제" disabled={busy} onClick={onRemove}><TrashIcon /></button>}
    {onDismiss && <button type="button" className="icon-btn" aria-label={removeLabel || `${name} 빼기`} title="빼기" disabled={busy} onClick={onDismiss}><CloseIcon /></button>}
  </li>
}
export const fileMeta = file => [extOf(file.name), sizeOf(file.size)].filter(Boolean).join(' · ')

// 앱 안의 확인 창. 브라우저 기본 경고창(window.confirm) 대신 쓴다.
// await confirmDialog({ title, body, action: '삭제', danger: true }) → true/false
export function confirmDialog({ title, body = '', action = '확인', cancel = '취소', danger = false }) {
  return new Promise(resolve => {
    const dialog = document.createElement('dialog')
    dialog.className = 'confirm-dialog'
    const heading = document.createElement('h2'); heading.textContent = title
    dialog.append(heading)
    if (body) { const text = document.createElement('p'); text.textContent = body; dialog.append(text) }
    const row = document.createElement('div'); row.className = 'form-actions'
    const no = document.createElement('button'); no.type = 'button'; no.className = 'btn-quiet'; no.textContent = cancel
    const yes = document.createElement('button'); yes.type = 'button'; yes.className = danger ? 'btn-danger solid' : 'solid-button'; yes.textContent = action
    row.append(no, yes); dialog.append(row)
    let answer = false
    no.onclick = () => dialog.close()
    yes.onclick = () => { answer = true; dialog.close() }
    dialog.addEventListener('close', () => { dialog.remove(); resolve(answer) })
    document.body.append(dialog)
    dialog.showModal()
    no.focus()
  })
}

// 고를 수 있는 확인 창: 항목마다 체크박스(처음엔 모두 선택). 고른 항목의 id 목록을 돌려주고, 취소하면 빈 목록.
// everything: { label, note? } 을 주면 '모두 바꾸기' 버튼을 더한다. 누르면 모든 id를 돌려주고 결과 배열에 everything=true를 붙인다.
export function pickDialog({ title, items, action = n => `선택한 ${n}개 적용`, cancel = '취소', everything = null }) {
  return new Promise(resolve => {
    const dialog = document.createElement('dialog')
    dialog.className = 'confirm-dialog pick-dialog'
    const heading = document.createElement('h2'); heading.textContent = title
    const list = document.createElement('div'); list.className = 'pick-list'
    const controls = items.map(item => {
      const row = document.createElement('label'); row.className = 'pick-row'
      const box = document.createElement('input'); box.type = 'checkbox'; box.checked = item.checked !== false; box.value = item.id
      const text = document.createElement('span'); text.className = 'pick-text'
      const name = document.createElement('strong'); name.textContent = item.label
      const from = document.createElement('span'); from.className = 'pick-from'; from.textContent = item.from
      const arrow = document.createElement('span'); arrow.className = 'pick-arrow'; arrow.setAttribute('aria-hidden', 'true'); arrow.textContent = '→'
      const values = document.createElement('span'); values.className = 'pick-values'; values.append(from, arrow)
      let select = null
      if (item.options?.length) {
        select = document.createElement('select'); select.className = 'pick-choice'; select.setAttribute('aria-label', `${item.label}에 적용할 AI 값`)
        const placeholder = document.createElement('option'); placeholder.value = ''; placeholder.textContent = 'AI 값 선택'; select.append(placeholder)
        item.options.forEach(option => { const entry = document.createElement('option'); entry.value = option.value; entry.textContent = option.label; select.append(entry) })
        select.addEventListener('change', () => { box.checked = Boolean(select.value); refresh() })
        values.append(select)
      } else {
        const to = document.createElement('span'); to.className = 'pick-to'; to.textContent = item.to; values.append(to)
      }
      text.append(name, values); row.append(box, text); list.append(row)
      return { box, select }
    })
    const all = document.createElement('label'); all.className = 'pick-all'
    const allBox = document.createElement('input'); allBox.type = 'checkbox'; allBox.checked = true
    all.append(allBox, document.createTextNode('모두 선택'))
    const row = document.createElement('div'); row.className = 'form-actions'
    const no = document.createElement('button'); no.type = 'button'; no.className = 'btn-quiet'; no.textContent = cancel
    const yes = document.createElement('button'); yes.type = 'button'; yes.className = 'solid-button'
    let whole = null
    const refresh = () => {
      const n = controls.filter(({ box }) => box.checked).length
      const missingChoice = controls.some(({ box, select }) => box.checked && select && !select.value)
      yes.textContent = n ? action(n) : '항목을 골라 주세요'; yes.disabled = !n || missingChoice
      if (whole) whole.disabled = controls.some(({ select }) => select && !select.value)
      allBox.checked = n === controls.length; allBox.indeterminate = n > 0 && n < controls.length
    }
    controls.forEach(({ box }) => box.addEventListener('change', refresh))
    allBox.addEventListener('change', () => { controls.forEach(({ box }) => { box.checked = allBox.checked }); refresh() })
    const extra = []
    if (everything) {
      whole = document.createElement('button'); whole.type = 'button'; whole.className = 'cmbtn pick-everything'; whole.textContent = everything.label
      whole.onclick = () => {
        answer = Object.assign(items.map(item => item.id), { everything: true,
          values: Object.fromEntries(controls.filter(({ select }) => select).map(({ box, select }) => [box.value, select.value])) })
        dialog.close()
      }
      row.append(no, whole, yes)
      const guidance = everything.note || (controls.some(({ select }) => select) ? '값이 여러 개인 항목은 AI 값을 고르면 모두 바꾸기를 사용할 수 있습니다.' : '')
      if (guidance) { const note = document.createElement('p'); note.className = 'sub pick-note'; note.textContent = guidance; extra.push(note) }
    } else {
      row.append(no, yes)
      if (controls.some(({ select }) => select)) { const note = document.createElement('p'); note.className = 'sub pick-note'; note.textContent = '값이 여러 개인 항목은 적용할 AI 값을 먼저 골라 주세요.'; extra.push(note) }
    }
    dialog.append(heading, ...(items.length > 1 ? [all] : []), list, ...extra, row)
    let answer = []
    no.onclick = () => dialog.close()
    yes.onclick = () => {
      answer = controls.filter(({ box }) => box.checked).map(({ box }) => box.value)
      answer.values = Object.fromEntries(controls.filter(({ box, select }) => box.checked && select).map(({ box, select }) => [box.value, select.value]))
      dialog.close()
    }
    dialog.addEventListener('close', () => { dialog.remove(); resolve(answer) })
    refresh()
    document.body.append(dialog)
    dialog.showModal()
    no.focus()
  })
}
