import { useEffect, useState } from 'react'

const SECTIONS = ['와글와글', '자료공유', 'Q&A', '기타']

export default function SharedBangTab({ token }) {
  const [section, setSection] = useState(SECTIONS[0])
  const [posts, setPosts] = useState([])
  useEffect(() => {
    fetch(`/api/shared/${encodeURIComponent(token)}/bang/${encodeURIComponent(section)}`)
      .then(response => response.json()).then(body => setPosts(body.posts || []))
      .catch(() => setPosts([]))
  }, [token, section])
  return <section className="card"><h2>마방 · 읽기 전용</h2><div className="bangtabs">{SECTIONS.map(name => <button key={name} className="pick cmbtn" aria-selected={section === name} onClick={() => setSection(name)}>{name}</button>)}</div>
    {posts.length ? posts.map((post, index) => <article className="chart-candidate" key={index}><span className="sub">{post.label} · {post.at}</span><p>{post.text}</p></article>) : <p>게시글이 없습니다.</p>}</section>
}
