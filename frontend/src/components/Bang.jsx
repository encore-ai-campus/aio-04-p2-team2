import { useEffect, useId, useRef, useState } from 'react'
import CarLoader from './CarLoader.jsx'
import { ChevronLeft, FieldError, FileRow, MoreIcon, UploadIcon, confirmDialog } from './ui.jsx'

export const COMMUNITY_TAB = '공유자 소통공간'
const EXAMPLE_POSTS = [
  {
    exampleKey: 'dashcam-time', section: 'Q&A', title: '블랙박스에 찍힌 시각이 달라요', author_name: '사고기록자', at: '2026-12-11T03:00:00Z',
    text: '블랙박스 화면에 찍힌 시각과 제가 기억하는 사고 시각이 조금 달라요. 두 시각을 어떻게 기록해두면 좋을까요?',
    exampleComments: [
      { id: 1, author_name: '도로메모', at: '2026-12-11T06:40:00Z', text: '영상에 표시된 시각과 기억하는 사고 시각을 따로 적어두면 비교하기 쉬워요.' },
      { id: 2, parent_id: 1, author_name: '사고기록자', at: '2026-12-11T06:45:00Z', text: '감사해요. 영상은 15시 08분, 기억하는 시각은 15시쯤으로 나눠 적었어요.' },
    ],
  },
  {
    exampleKey: 'evidence-checklist', section: '자료공유', title: '사고 자료 체크리스트', author_name: '안전운전노트', at: '2026-12-09T02:00:00Z',
    text: '현장 사진, 블랙박스 영상, 보험 접수 문자, 수리 견적서 순으로 확인하고 있어요.',
    exampleComments: [
      { id: 1, author_name: '교차로기록', at: '2026-12-09T03:20:00Z', text: '블랙박스 파일은 앞뒤 영상도 같이 정리하셨나요?' },
      { id: 2, parent_id: 1, author_name: '안전운전노트', at: '2026-12-09T03:45:00Z', text: '네, 사고 전후 영상까지 따로 모아두었어요.' },
      { id: 3, author_name: '도로메모', at: '2026-12-09T04:20:00Z', text: '사진을 찍은 날짜도 파일명에 적어두니 찾기 쉬웠어요.' },
      { id: 4, parent_id: 3, author_name: '안전운전노트', at: '2026-12-09T04:45:00Z', text: '좋네요. 현장 사진을 정리할 때 써볼게요.' },
    ],
  },
  {
    exampleKey: 'repair-estimates', section: 'Q&A', title: '수리 견적서 두 장을 어떻게 비교하나요?', author_name: '교차로기록', at: '2026-12-08T03:00:00Z',
    text: '수리 견적서를 두 곳에서 받았는데 항목 이름이 달라요. 어떤 순서로 비교해보면 좋을까요?',
    exampleComments: [],
  },
]

function examplePost(example, count) {
  return {
    ...example,
    comment_count: example.exampleComments.length + count,
    exampleComments: example.exampleComments.map(comment => ({
      ...comment, id: `example-${comment.id}`, parent_id: comment.parent_id ? `example-${comment.parent_id}` : null,
    })),
  }
}

async function request(path, options) {
  const response = await fetch(path, options)
  if (response.status === 204) return
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(body.detail || '게시판 요청에 실패했습니다.')
  return body
}

function sendJson(path, body, method = 'POST') {
  return request(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

function encodeAttachment(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve({ name: file.name, data: reader.result.split(',')[1] })
    reader.onerror = () => reject(new Error(`${file.name} 파일을 읽을 수 없습니다.`))
    reader.readAsDataURL(file)
  })
}

function PostAttachments({ path }) {
  const [files, setFiles] = useState([])
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    request(path, { signal: controller.signal }).then(body => {
      if (!controller.signal.aborted) setFiles(body.attachments)
    }).catch(cause => {
      if (!controller.signal.aborted) setError(cause.message)
    })
    return () => controller.abort()
  }, [path])
  if (error) return <p className="warn" role="alert">{error}</p>
  if (!files.length) return null
  return (
    <section className="community-attachments" aria-label="첨부 파일">
      <h3>첨부 파일</h3>
      {files.some(file => file.mime.startsWith('image/')) && <ul className="file-thumbs">
        {files.filter(file => file.mime.startsWith('image/')).map(file => (
          <li key={file.id}><a href={`${path}/${file.id}`} target="_blank" rel="noreferrer" title={`${file.name} 크게 보기`}>
            <img src={`${path}/${file.id}`} loading="lazy" alt={file.name} /><span>{file.name}</span></a></li>
        ))}
      </ul>}
      {files.some(file => !file.mime.startsWith('image/')) && <ul className="file-list">
        {files.filter(file => !file.mime.startsWith('image/')).map(file => <FileRow key={file.id} name={file.name} href={`${path}/${file.id}?download=1`} />)}
      </ul>}
    </section>
  )
}

const dateFormat = new Intl.DateTimeFormat('ko-KR', { dateStyle: 'short', timeStyle: 'short' })
const dateOnlyFormat = new Intl.DateTimeFormat('ko-KR', { dateStyle: 'medium' })

function PostTime({ at, editedAt, dateOnly = false }) {
  const timestamp = editedAt || at
  const formatter = dateOnly && !editedAt ? dateOnlyFormat : dateFormat
  return (
    <span className="community-activity-time">
      <time dateTime={timestamp}>{formatter.format(new Date(timestamp))}</time>
      {editedAt && <span className="community-edited">수정됨</span>}
    </span>
  )
}

function ActionsMenu({ label, busy, onEdit, onDelete }) {
  if (!onEdit && !onDelete) return null
  const activate = (event, action) => {
    event.currentTarget.closest('details').open = false
    action()
  }
  return (
    <details className="community-action-menu" name="community-action-menu">
      <summary aria-label={label}><MoreIcon /></summary>
      <div className="community-action-options">
        {onEdit && <button type="button" disabled={busy} onClick={onEdit}>수정</button>}
        {onDelete && <button type="button" className="community-action-delete" disabled={busy}
          onClick={onDelete}>삭제</button>}
      </div>
    </details>
  )
}

function CommentEditor({ label, text, maxText, busy, error, action, onChange, onSubmit, onCancel }) {
  const errorId = useId()
  const [empty, setEmpty] = useState(false)
  const submit = event => {
    if (!text.trim()) { event.preventDefault(); setEmpty(true); event.currentTarget.querySelector('textarea')?.focus(); return }
    onSubmit(event)
  }
  return (
    <form className="community-comment-form" onSubmit={submit} noValidate>
      <label>{label}
        <textarea className="bangbox" rows={2} maxLength={maxText} value={text} disabled={busy}
          aria-invalid={empty || undefined} aria-describedby={empty ? errorId : undefined}
          onChange={event => { setEmpty(false); onChange(event.target.value) }} required />
      </label>
      <FieldError id={errorId}>{empty && '내용을 적어 주세요.'}</FieldError>
      {error && <p className="warn" role="alert">{error}</p>}
      <div className="community-comment-actions form-actions" style={{ marginTop: 0 }}>
        {onCancel && <button type="button" className="btn-quiet" disabled={busy} onClick={onCancel}>취소</button>}
        <button type="submit" className="solid-button" disabled={busy}>
          {busy ? '저장 중…' : action}
        </button>
      </div>
    </form>
  )
}

function CommentThread({ comment, replies, renderComment, replyTarget, replyForm }) {
  const children = replies.get(comment.id)
  return (
    <li>
      {renderComment(comment)}
      {replyTarget === comment.id && <div className="community-reply-form">{replyForm}</div>}
      {children && (
        <ul className="community-replies" aria-label="답글 목록">
          {children.map(child => <CommentThread key={child.id} comment={child} replies={replies}
            renderComment={renderComment} replyTarget={replyTarget} replyForm={replyForm} />)}
        </ul>
      )}
    </li>
  )
}

function BangComments({ path, count, maxText, onCountChange, exampleComments, base, actionsBusy }) {
  const [loadedComments, setComments] = useState(null)
  const [storedPostId, setStoredPostId] = useState(null)
  const comments = loadedComments && (exampleComments ? [...exampleComments, ...loadedComments] : loadedComments)
  const editPath = storedPostId ? `${base}/${storedPostId}/comments` : path
  const [loadError, setLoadError] = useState('')
  const [text, setText] = useState('')
  const [writeError, setWriteError] = useState('')
  const [busy, setBusy] = useState(false)
  const [draft, setDraft] = useState(null)
  const [deleteError, setDeleteError] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    setLoadError('')
    request(path, { signal: controller.signal }).then(body => {
      if (!controller.signal.aborted) {
        setComments(body.comments)
        setStoredPostId(body.post_id ?? null)
      }
    }).catch(error => {
      if (!controller.signal.aborted) setLoadError(error.message)
    })
    return () => controller.abort()
  }, [path])

  async function submit(event) {
    event.preventDefault()
    const content = (draft?.text ?? text).trim()
    if (busy || !content) return
    setBusy(true)
    setWriteError('')
    try {
      if (draft?.kind === 'edit') {
        const updated = await sendJson(`${editPath}/${draft.id}`, { text: content }, 'PATCH')
        setComments(current => current.map(comment => comment.id === draft.id ? { ...comment, ...updated } : comment))
      } else {
        const target = draft?.id
        const replyTo = typeof target === 'string' ? { example_parent_id: Number(target.slice('example-'.length)) } : { parent_id: target }
        const comment = await sendJson(path, { text: content, ...replyTo })
        if (comment.post_id) setStoredPostId(comment.post_id)
        setComments(current => [...current, comment])
        onCountChange?.(comments.length + 1)
        if (!draft) setText('')
      }
      setDraft(null)
    } catch (error) {
      setWriteError(error.message)
    } finally {
      setBusy(false)
    }
  }

  async function deleteComment(commentId) {
    if (busy || !await confirmDialog({ title: '이 댓글을 삭제할까요?', body: '삭제 후에는 복구할 수 없습니다.', action: '삭제', danger: true })) return
    setBusy(true)
    setDeleteError(null)
    try {
      await request(`${editPath}/${commentId}`, { method: 'DELETE' })
      setComments(current => current
        .filter(comment => comment.id !== commentId)
        .map(comment => comment.parent_id === commentId ? { ...comment, parent_id: null } : comment))
      onCountChange?.(comments.length - 1)
    } catch (error) {
      setDeleteError({ id: commentId, message: error.message })
    } finally {
      setBusy(false)
    }
  }

  function openDraft(kind, comment) {
    setWriteError('')
    setDeleteError(null)
    setDraft({ kind, id: comment.id, text: kind === 'edit' ? comment.text : '' })
  }

  function cancelDraft() {
    setWriteError('')
    setDraft(null)
  }

  const rootComments = []
  const replies = new Map()
  for (const comment of comments ?? []) {
    const parent = comment.example_parent_id ? `example-${comment.example_parent_id}` : comment.parent_id
    if (parent) {
      if (!replies.has(parent)) replies.set(parent, [])
      replies.get(parent).push(comment)
    } else {
      rootComments.push(comment)
    }
  }

  function commentEditor(label, action) {
    return <CommentEditor label={label} action={action} text={draft.text} maxText={maxText} busy={busy}
      error={writeError} onChange={value => setDraft({ ...draft, text: value })} onSubmit={submit} onCancel={cancelDraft} />
  }

  function renderComment(comment) {
    const author = comment.author_name || '작성자 미상'
    const isEditing = draft?.kind === 'edit' && draft.id === comment.id
    return (
      <article className="community-comment">
        <span className="community-comment-avatar" aria-hidden="true">
          {comment.author_name ? Array.from(comment.author_name)[0].toUpperCase() : '?'}
        </span>
        <div className="community-comment-content">
          <strong className="community-author">{author}</strong>
          {isEditing ? commentEditor('댓글 수정', '저장') : <>
            <p>{comment.text}</p>
            <div className="community-comment-meta sub">
              <PostTime at={comment.at} editedAt={comment.edited_at} />
              {maxText && !draft && (
                <button type="button" className="community-reply-button" disabled={busy}
                  onClick={() => openDraft('reply', comment)}>답글</button>
              )}
            </div>
          </>}
          {deleteError?.id === comment.id && <p className="warn" role="alert">{deleteError.message}</p>}
        </div>
        {!draft && (
          <ActionsMenu label="댓글 메뉴" busy={busy || actionsBusy}
            onEdit={maxText && comment.can_edit ? () => openDraft('edit', comment) : undefined}
            onDelete={maxText && comment.can_delete ? () => deleteComment(comment.id) : undefined} />
        )}
      </article>
    )
  }

  const replyTarget = draft?.kind === 'reply' ? draft.id : null
  const replyForm = replyTarget === null ? null : commentEditor('답글', '답글 등록')
  return (
    <section className="community-comments" aria-label="댓글">
      <h3>댓글 {comments?.length ?? count}개</h3>
      {loadError ? <p className="warn" role="alert">{loadError}</p>
        : comments === null ? <p className="sub" role="status">댓글 불러오는 중…</p>
        : <>
          {comments.length === 0 ? <p className="sub">아직 댓글이 없습니다.</p>
            : <ul className="community-comment-list">
              {rootComments.map(comment => <CommentThread key={comment.id} comment={comment} replies={replies}
                renderComment={renderComment} replyTarget={replyTarget} replyForm={replyForm} />)}
            </ul>}
          {maxText && !draft && <CommentEditor label="댓글" action="댓글 등록" text={text} maxText={maxText}
            busy={busy} error={writeError} onChange={setText} onSubmit={submit} />}
        </>}
    </section>
  )
}

function BackButton({ onClick, disabled, label = '목록으로 돌아가기' }) {
  return (
    <button type="button" className="btn-quiet btn-sm back-btn" aria-label={label}
      onClick={onClick} disabled={disabled}>
      <ChevronLeft size={16} />목록
    </button>
  )
}

export default function Bang({ caseId, token, shareRevision }) {
  const base = token ? `/api/shared/${encodeURIComponent(token)}/bang` : `/api/cases/${encodeURIComponent(caseId)}/bang`
  const [meta, setMeta] = useState(null)
  const [section, setSection] = useState('')
  const [shareFilter, setShareFilter] = useState('')
  const [dropOver, setDropOver] = useState(false)
  const [attachmentRevision, setAttachmentRevision] = useState(0)
  const [posts, setPosts] = useState(null)
  const [initialPostsLoaded, setInitialPostsLoaded] = useState(false)
  const skipInitialList = useRef(false)
  const [draft, setDraft] = useState(null)
  const [openedPost, setOpenedPost] = useState(null)
  const [revision, setRevision] = useState(0)
  const [loadError, setLoadError] = useState('')
  const [writeError, setWriteError] = useState('')
  const [busy, setBusy] = useState(false)
  const heading = useRef(null)
  const [deleteError, setDeleteError] = useState('')
  const [actionError, setActionError] = useState('')
  const [actionMessage, setActionMessage] = useState('')
  const [draftErrors, setDraftErrors] = useState({})
  useEffect(() => { if (!draft) setDraftErrors({}) }, [!draft])
  const visibilityHintId = useId()
  const screen = draft ? 'form' : openedPost ? 'post' : 'list'
  const communityChart = meta?.community_chart
  const sections = communityChart ? meta.sections : undefined
  const waitingForBoard = !loadError && (!meta || Boolean(communityChart && !initialPostsLoaded))
  const boardSearch = communityChart ? `?board=${encodeURIComponent(communityChart.chart_no)}` : ''
  const listSearch = `${boardSearch}${shareFilter && !token ? `${boardSearch ? '&' : '?'}share=${encodeURIComponent(shareFilter)}` : ''}`

  useEffect(() => { heading.current?.focus() }, [screen, waitingForBoard])
  useEffect(() => {
    if (!actionMessage) return
    const timer = window.setTimeout(() => setActionMessage(''), 4000)
    return () => window.clearTimeout(timer)
  }, [actionMessage])

  useEffect(() => {
    const controller = new AbortController()
    request(`${base}?initial=true`, { signal: controller.signal }).then(body => {
      if (controller.signal.aborted) return
      if (!initialPostsLoaded && body.initial_posts) {
        skipInitialList.current = true
        setPosts(body.initial_posts)
        setInitialPostsLoaded(true)
      }
      setMeta(body)
    }).catch(error => {
      if (!controller.signal.aborted) setLoadError(error.message)
    })
    return () => controller.abort()
  }, [base, shareRevision])

  useEffect(() => {
    if (!sections) return
    if (skipInitialList.current) {
      skipInitialList.current = false
      return
    }
    const controller = new AbortController()
    setPosts(null)
    setLoadError('')
    const selectedSections = section ? [section] : sections
    Promise.all(selectedSections.map(async name => {
      const body = await request(`${base}/${encodeURIComponent(name)}${listSearch}`, { signal: controller.signal })
      return body.posts.map(post => ({ ...post, section: name }))
    })).then(groups => {
      if (!controller.signal.aborted) {
        setPosts(groups.flat().sort((first, second) => second.id - first.id))
        setInitialPostsLoaded(true)
      }
    }).catch(error => {
      if (!controller.signal.aborted) setLoadError(error.message)
    })
    return () => controller.abort()
  }, [base, listSearch, section, sections, revision])

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const missing = { title: !draft.title.trim() && '제목을 적어 주세요.', text: !draft.text.trim() && '본문을 적어 주세요.' }
    if (missing.title || missing.text) {
      setDraftErrors(missing)
      document.getElementById(missing.title ? 'compose-title' : 'compose-text')?.focus()
      return
    }
    setBusy(true)
    setWriteError('')
    try {
      const content = { title: draft.title, text: draft.text }
      if (openedPost) {
        const attachments = await Promise.all(draft.files.map(encodeAttachment))
        const updated = await sendJson(`${base}/${openedPost.id}/with-attachments`, {
          ...content, keep_attachment_ids: draft.existing.map(file => file.id), attachments,
        }, 'PATCH')
        setPosts(current => current.map(post => post.id === openedPost.id ? { ...post, ...updated } : post))
        setOpenedPost({ ...openedPost, ...updated })
        setAttachmentRevision(value => value + 1)
      } else {
        const path = `${base}/${encodeURIComponent(draft.section)}`
        if (draft.files.length) {
          const attachments = await Promise.all(draft.files.map(encodeAttachment))
          await sendJson(`${path}/with-attachments${boardSearch}`, { ...content, attachments })
        } else {
          await sendJson(`${path}${boardSearch}`, content)
        }
        setSection(draft.section)
        setRevision(value => value + 1)
      }
      setDraft(null)
    } catch (error) {
      setWriteError(error.message)
    } finally {
      setBusy(false)
    }
  }

  function addAttachments(incoming) {
    const existing = draft.existing
    const files = [...draft.files, ...incoming]
    const limits = meta.attachments
    if (existing.length + files.length > limits.max_files) {
      setWriteError(`파일은 최대 ${limits.max_files}개까지 첨부할 수 있습니다.`)
      return
    }
    if (files.some(file => !file.size || file.size > limits.max_file_bytes)
      || existing.reduce((total, file) => total + file.size, 0)
        + files.reduce((total, file) => total + file.size, 0) > limits.max_total_bytes) {
      setWriteError('개당 10MB, 합계 20MB 이하만 첨부할 수 있습니다.')
      return
    }
    if (files.some(file => !limits.extensions.some(extension => file.name.toLowerCase().endsWith(extension)))) {
      setWriteError('JPG, PNG, WEBP, PDF, TXT 파일만 첨부할 수 있습니다.')
      return
    }
    setWriteError('')
    setDraft(current => ({ ...current, existing, files }))
  }

  function selectAttachments(event) {
    addAttachments(event.currentTarget.files)
    event.currentTarget.value = ''
  }

  async function deletePost() {
    if (busy) return
    // 다른 사람 댓글이 있으면 서버가 본문·첨부만 지우고 댓글은 남긴다. 창 문구도 그에 맞춘다.
    let othersComments = 0
    try {
      const { comments } = await request(`${base}/${openedPost.id}/comments`)
      othersComments = comments.filter(comment => !comment.can_edit).length
    } catch { othersComments = -1 }
    const body = othersComments > 0
      ? `제목·본문·첨부 파일이 삭제됩니다. 다른 사람이 쓴 댓글 ${othersComments}개는 남고, 글은 '삭제된 글입니다'로 표시됩니다.`
      : othersComments < 0
        ? "제목·본문·첨부 파일이 삭제됩니다. 다른 사람이 쓴 댓글이 있으면 댓글은 남고 글은 '삭제된 글입니다'로 표시됩니다."
        : '첨부 파일과 댓글도 함께 삭제되며, 다시 볼 수 없습니다.'
    if (!await confirmDialog({ title: '이 게시글을 삭제할까요?', body, action: '삭제', danger: true })) return
    setBusy(true)
    setDeleteError('')
    try {
      await request(`${base}/${openedPost.id}`, { method: 'DELETE' })
      if (othersComments === 0) setPosts(current => current.filter(post => post.id !== openedPost.id))
      else setRevision(value => value + 1)
      setOpenedPost(null)
    } catch (error) {
      setDeleteError(error.message)
    } finally {
      setBusy(false)
    }
  }

  async function toggleVisibility(visible) {
    if (busy || !openedPost?.can_publish) return
    setBusy(true)
    setActionError('')
    setActionMessage('')
    try {
      const updated = await sendJson(`${base}/${openedPost.id}/visibility`, { visible_to_all: visible }, 'PUT')
      setOpenedPost(current => ({ ...current, ...updated }))
      setPosts(current => current.map(post => post.id === openedPost.id ? { ...post, ...updated } : post))
    } catch (error) { setActionError(error.message) } finally { setBusy(false) }
  }

  function resetPostAction() {
    setActionError('')
    setActionMessage('')
  }

  if (waitingForBoard) return <CarLoader label="공유자 소통공간을 불러오는 중" />

  if (openedPost && !draft) {
    const detailPath = `${base}/${openedPost.id}`
    const maxCommentText = token && openedPost.exampleKey ? undefined : meta?.max_text
    const commentActions = { actionsBusy: busy }
    return (
      <section className="card community-board" aria-labelledby="community-title">
        <div className="community-screen-heading">
          <BackButton onClick={() => setOpenedPost(null)} disabled={busy} />
          <h2 id="community-title" ref={heading} tabIndex={-1} className={openedPost.removed ? 'community-post-removed' : undefined}>{openedPost.title}</h2>
          <ActionsMenu label="게시글 메뉴" busy={busy}
            onEdit={openedPost.can_edit ? async () => {
              setWriteError('')
              setDeleteError('')
              resetPostAction()
              setBusy(true)
              try {
                const result = await request(`${detailPath}/attachments`)
                setDraft({ title: openedPost.title, text: openedPost.text, existing: result.attachments, files: [] })
              } catch (error) { setDeleteError(error.message) } finally { setBusy(false) }
            } : undefined}
            onDelete={openedPost.can_delete ? deletePost : undefined} />
        </div>
        {deleteError && <p className="warn" role="alert">{deleteError}</p>}
        {openedPost.can_publish && <div className="community-visibility">
          <label className="toggle-switch">
            <input type="checkbox" role="switch" checked={openedPost.visible_to_all} aria-disabled={busy}
              aria-describedby={visibilityHintId} onChange={event => toggleVisibility(event.target.checked)} />
            <span>모든 공유자에게 공개</span>
          </label>
          <p id={visibilityHintId} className="sub" role="status">{openedPost.visible_to_all
            ? '이 사건의 모든 공유자가 볼 수 있습니다.'
            : '이 글이 작성된 링크의 공유자만 볼 수 있습니다.'}</p>
        </div>}
        {actionError && <p className="warn" role="alert">{actionError}</p>}
        <div className="community-action-status" role="status">{actionMessage}</div>
        <div className="community-post-detail">
          <div className="community-post-meta sub">
            <span className="community-category">{openedPost.section}</span>
            {!openedPost.removed && <span className="community-author">{openedPost.author_name || '작성자 미상'}</span>}
            <PostTime at={openedPost.at} editedAt={openedPost.edited_at} />
          </div>
          {openedPost.removed ? <p className="sub">글쓴이가 삭제한 글입니다. 댓글만 남아 있습니다.</p> : <p>{openedPost.text}</p>}
          {openedPost.id && !openedPost.removed && <PostAttachments key={`${openedPost.id}-${attachmentRevision}`} path={`${detailPath}/attachments`} />}
          {openedPost.id && <BangComments path={`${detailPath}/comments`}
            count={openedPost.comment_count} maxText={maxCommentText} {...commentActions}
            onCountChange={count => setPosts(current => current.map(post =>
              post.id === openedPost.id ? { ...post, comment_count: count } : post))} />}
          {openedPost.exampleKey && <BangComments base={base} path={`${base}/examples/${openedPost.exampleKey}/comments`}
            count={openedPost.comment_count} maxText={maxCommentText} exampleComments={openedPost.exampleComments} {...commentActions} />}
        </div>
      </section>
    )
  }

  if (draft) {
    return (
      <section className="card community-board" aria-labelledby="community-title">
        <div className="community-screen-heading">
          <BackButton onClick={() => setDraft(null)} disabled={busy}
            label={openedPost ? '글 상세로 돌아가기' : undefined} />
          <h2 id="community-title" ref={heading} tabIndex={-1}>{openedPost ? '글 수정' : '글쓰기'}</h2>
        </div>
        <form className="community-compose" onSubmit={submit} noValidate>
          {token && <p className="community-compose-note">작성자 · {meta.share_label || '공유자'}</p>}
          <p className="community-compose-note">이름·연락처·차량번호가 보이지 않게 해 주세요.</p>
          {!openedPost && (
            <div className="compose-section"><span id="compose-section-label">분류</span>
              <div className="segmented" role="group" aria-labelledby="compose-section-label">
                {sections.map(name => <button type="button" key={name} aria-pressed={draft.section === name} disabled={busy}
                  onClick={() => setDraft({ ...draft, section: name })}>{name}</button>)}
              </div>
            </div>
          )}
          <label>제목
            <input id="compose-title" className="bangbox" type="text" maxLength={meta.max_title} value={draft.title} disabled={busy}
              aria-invalid={draftErrors.title ? true : undefined} aria-describedby={draftErrors.title ? 'compose-title-error' : undefined}
              onChange={event => { setDraftErrors(current => ({ ...current, title: '' })); setDraft({ ...draft, title: event.target.value }) }} required />
          </label>
          <FieldError id="compose-title-error">{draftErrors.title}</FieldError>
          <label>본문
            <textarea id="compose-text" className="bangbox" rows={4} maxLength={meta.max_text} value={draft.text} disabled={busy}
              aria-invalid={draftErrors.text ? true : undefined} aria-describedby={draftErrors.text ? 'compose-text-error' : undefined}
              onChange={event => { setDraftErrors(current => ({ ...current, text: '' })); setDraft({ ...draft, text: event.target.value }) }} required />
          </label>
          <FieldError id="compose-text-error">{draftErrors.text}</FieldError>
          {meta.attachments && <div className="community-attachment-picker">
            <strong>사진 및 자료 첨부</strong>
            <div className={`drop-box${dropOver ? ' over' : ''}`}
              onDragOver={event => { event.preventDefault(); setDropOver(true) }}
              onDragLeave={event => { if (!event.currentTarget.contains(event.relatedTarget)) setDropOver(false) }}
              onDrop={event => { event.preventDefault(); setDropOver(false); if (!busy) addAttachments(event.dataTransfer.files) }}>
              <input id="community-files" type="file" multiple accept={meta.attachments.extensions.join(',')} disabled={busy} onChange={selectAttachments} hidden />
              {draft.existing?.length > 0 && <ul className="file-list" aria-label="기존 첨부 파일">{draft.existing.map(file =>
                <FileRow key={file.id} name={file.name} href={`${base}/${openedPost.id}/attachments/${file.id}?download=1`} busy={busy} removeLabel={`${file.name} 첨부 빼기`}
                  onDismiss={() => setDraft(current => ({ ...current, existing: current.existing.filter(item => item.id !== file.id) }))} />)}</ul>}
              {draft.files.length > 0 && <ul className="file-list" aria-label="선택한 첨부 파일">{draft.files.map((file, index) => <FileRow key={`${file.name}-${index}`} name={file.name}
                meta="아직 등록 전 · 글을 저장하면 올라갑니다" busy={busy} removeLabel={`${file.name} 첨부 빼기`} onDismiss={() => setDraft(current => ({ ...current, files: current.files.filter((_, position) => position !== index) }))} />)}</ul>}
              <button type="button" className="drop-hint" disabled={busy} onClick={() => document.getElementById('community-files')?.click()}><UploadIcon size={16} />파일을 끌어다 놓거나 <b>파일 선택</b></button>
            </div>
            <p className="sub">JPG, PNG, WEBP, PDF, TXT · 최대 5개 · 개당 10MB, 합계 20MB</p>
          </div>}
          {writeError && <p className="warn" role="alert">{writeError}</p>}
          <div className="community-heading">
            <span className="sub">{draft.text.length} / {meta.max_text}자</span>
            <button type="submit" className="solid-button" disabled={busy}>
              {openedPost ? (busy ? '저장 중…' : '저장') : (busy ? '등록 중…' : '등록')}
            </button>
          </div>
        </form>
      </section>
    )
  }

  return (
    <section className="card community-board" aria-labelledby="community-title">
      <div className="community-heading">
        <h2 id="community-title" ref={heading} tabIndex={-1}>{COMMUNITY_TAB}</h2>
        {communityChart && <button type="button" className="solid-button" onClick={() => {
          setWriteError('')
          setDraft({ section: section || sections[0], title: '', text: '', existing: [], files: [] })
        }}>글쓰기</button>}
      </div>
      {loadError ? <p className="warn" role="alert">{loadError}</p>
        : !communityChart ? <p className="sub">사건 정보에서 사고유형을 먼저 선택해 주세요.</p>
        : <div className="community-layout">
        {!token && meta.share_links?.length > 0 && <label className="community-share-filter">작성자 필터 <select className="select-field" value={shareFilter} onChange={event => setShareFilter(event.target.value)}><option value="">모든 글</option>{meta.share_links.map(link => <option key={link.id} value={link.id}>{link.label}{link.revoked_at ? ' (공유 꺼짐)' : ''}</option>)}</select></label>}
        <div className="community-filters" role="group" aria-label="게시글 분류">
          <button type="button" aria-pressed={!section} onClick={() => setSection('')}>전체 글</button>
          {sections.map(name => (
            <button key={name} type="button" aria-pressed={section === name}
              onClick={() => setSection(name)}>{name}</button>
          ))}
        </div>

        {posts === null ? <CarLoader label="공유자 소통공간 게시글을 불러오는 중" />
          : posts.length === 0 ? <p className="community-empty sub">게시글이 없습니다.</p>
          : <ul className="community-posts" aria-label="게시글 목록">
            {posts.map(post => (
              <li key={post.id}>
                <div className="community-list-main">
                  <button type="button" className={`community-post-title${post.removed ? ' community-post-removed' : ''}`} onClick={() => {
                    setDeleteError('')
                    resetPostAction()
                    setOpenedPost(post)
                  }}>
                    {!section && <span className="community-category community-list-category">{post.section}</span>}
                    {post.title}
                  </button>
                  {!post.removed && <span className="sub community-list-author">{post.author_name || '작성자 미상'}</span>}
                </div>
                <span className="sub community-list-meta">
                  <PostTime at={post.at} editedAt={post.edited_at} dateOnly />
                  <span>댓글 {post.comment_count}개</span>
                </span>
              </li>
            ))}
          </ul>}
      </div>}
    </section>
  )
}
