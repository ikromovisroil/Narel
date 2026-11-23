import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { t } from '../i18n'
import { ProductImage } from './ProductCard'

// Barmoq bilan surish: gorizontal harakat 40px dan oshsa — keyingi/oldingi rasm
function useSwipe(onPrev, onNext) {
  const start = useRef(null)
  return {
    onTouchStart: e => { const p = e.touches[0]; start.current = { x: p.clientX, y: p.clientY } },
    onTouchEnd: e => {
      if (!start.current) return
      const p = e.changedTouches[0]
      const dx = p.clientX - start.current.x
      const dy = p.clientY - start.current.y
      start.current = null
      if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy)) (dx > 0 ? onPrev : onNext)()
    },
  }
}

function Lightbox({ images, index, alt, onPrev, onNext, onClose }) {
  const closeRef = useRef(null)
  const swipe = useSwipe(onPrev, onNext)
  const many = images.length > 1

  useEffect(() => {
    const back = document.activeElement
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    closeRef.current?.focus()
    return () => { document.body.style.overflow = overflow; back?.focus?.({ preventScroll: true }) }
  }, [])

  useEffect(() => {
    const onKey = e => {
      if (e.key === 'Escape') onClose()
      else if (e.key === 'ArrowLeft') onPrev()
      else if (e.key === 'ArrowRight') onNext()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onPrev, onNext, onClose])

  return createPortal(
    <div className="lightbox" role="dialog" aria-modal="true" aria-label={alt} onClick={onClose} {...swipe}>
      <button ref={closeRef} className="lb-close" onClick={onClose} aria-label={t('Yopish')}>✕</button>
      {many && <span className="lb-count">{index + 1} / {images.length}</span>}
      <img src={images[index]} alt={alt} onClick={e => e.stopPropagation()} />
      {many && <>
        <button className="gal-arrow left" onClick={e => { e.stopPropagation(); onPrev() }} aria-label={t('Oldingi rasm')}>‹</button>
        <button className="gal-arrow right" onClick={e => { e.stopPropagation(); onNext() }} aria-label={t('Keyingi rasm')}>›</button>
      </>}
    </div>,
    document.body,
  )
}

export default function Gallery({ images, alt }) {
  const [index, setIndex] = useState(0)
  const [full, setFull] = useState(false)
  const thumbsRef = useRef(null)
  const count = images.length
  const many = count > 1

  const prev = useCallback(() => setIndex(i => (i - 1 + count) % count), [count])
  const next = useCallback(() => setIndex(i => (i + 1) % count), [count])
  const close = useCallback(() => setFull(false), [])
  const swipe = useSwipe(prev, next)

  // Tanlangan kichik rasm ko'rinib tursin (faqat qator suriladi, sahifa emas)
  useEffect(() => {
    const row = thumbsRef.current
    const btn = row?.children[index]
    if (btn) row.scrollTo({ left: btn.offsetLeft - (row.clientWidth - btn.offsetWidth) / 2, behavior: 'smooth' })
  }, [index])

  if (!count) return <div className="gallery"><div className="gallery-main"><ProductImage alt={alt} /></div></div>

  return (
    <div className="gallery">
      <div className="gallery-main" {...swipe}>
        <button className="gallery-open" onClick={() => setFull(true)} aria-label={t('Rasmni kattalashtirish')}>
          <img src={images[index]} alt={alt} />
        </button>
        {many && <>
          <button className="gal-arrow left" onClick={prev} aria-label={t('Oldingi rasm')}>‹</button>
          <button className="gal-arrow right" onClick={next} aria-label={t('Keyingi rasm')}>›</button>
          <span className="gal-count">{index + 1} / {count}</span>
        </>}
      </div>
      {many && (
        <div className="thumbs" ref={thumbsRef}>
          {images.map((src, i) => (
            <button key={src} className={i === index ? 'on' : ''} onClick={() => setIndex(i)}
                    aria-label={`${t('Rasm')} ${i + 1}`} aria-current={i === index}>
              <img src={src} alt="" loading="lazy" />
            </button>
          ))}
        </div>
      )}
      {full && <Lightbox images={images} index={index} alt={alt} onPrev={prev} onNext={next} onClose={close} />}
    </div>
  )
}
