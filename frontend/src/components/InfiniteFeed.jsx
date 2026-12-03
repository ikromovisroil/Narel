import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { t } from '../i18n'

const fresh = query => ({ query, items: [], count: null, page: 1, hasMore: true, loading: true, error: false })

// Mahsulotlar lentasi: pastga tushgan sari keyingi sahifa o'zi yuklanadi.
// query — /products/ uchun so'rov qatori (page'siz); o'zgarsa lenta boshidan boshlanadi.
export function useInfiniteProducts(query) {
  const [state, setState] = useState(() => fresh(query))
  const [retry, setRetry] = useState(0)
  const sentinel = useRef(null)

  let current = state
  if (state.query !== query) {  // filtr/kategoriya o'zgardi — render paytida qayta boshlaymiz
    current = fresh(query)
    setState(current)
  }

  useEffect(() => {
    let alive = true
    setState(s => (s.query === query ? { ...s, loading: true, error: false } : s))
    api(`/products/?${query ? `${query}&` : ''}page=${current.page}`, { auth: false })
      .then(r => {
        if (!alive) return
        setState(s => {
          if (s.query !== query) return s
          const seen = new Set(s.items.map(p => p.id))
          return { ...s, items: [...s.items, ...r.results.filter(p => !seen.has(p.id))],
                   count: r.count, hasMore: Boolean(r.next), loading: false }
        })
      })
      .catch(() => alive && setState(s => (s.query === query ? { ...s, loading: false, error: true } : s)))
    return () => { alive = false }
  }, [query, current.page, retry])

  const { hasMore, loading, error } = current
  useEffect(() => {
    const el = sentinel.current
    if (!el || !hasMore || loading || error) return
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) setState(s => (s.loading || !s.hasMore ? s : { ...s, page: s.page + 1, loading: true }))
    }, { rootMargin: '800px 0px' })
    io.observe(el)
    return () => io.disconnect()
  }, [hasMore, loading, error])

  return { ...current, sentinel, retry: () => setRetry(n => n + 1) }
}

// Lenta oxiridagi kuzatuvchi: "Yuklanmoqda..." yoki xato bo'lsa "Qayta urinish"
export function FeedMore({ feed }) {
  return (
    <div ref={feed.sentinel} className="feed-more">
      {feed.loading && <span className="muted">{t('Yuklanmoqda...')}</span>}
      {feed.error && <button className="btn" onClick={feed.retry}>{t('Qayta urinish')}</button>}
    </div>
  )
}
