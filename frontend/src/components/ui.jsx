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
