import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ArrowLeft, ArrowRight, Pause, Play, Wheat } from 'lucide-react'
import { useText } from './language'
import velvet from './hero/red-velvet-cake.webp'
import blueberry from './hero/blueberry-cupcake.webp'
import chocolate from './hero/belgian-chocolate-cake.webp'
import cookie from './hero/chocolate-chip-cookie.webp'
import './hero.css'

// Public artwork and its two-line captions, shown before a workspace exists.
const slides = [
  { image: velvet, title: 'Red Velvet', subtitle: 'Cake' },
  { image: blueberry, title: 'Blueberry', subtitle: 'Cupcake' },
  { image: chocolate, title: 'Belgian', subtitle: 'Chocolate Cake' },
  { image: cookie, title: 'Chocolate', subtitle: 'Chip Cookie' },
]

export function ProductHero({ children }: { children: ReactNode }) {
  const t = useText()
  const [index, setIndex] = useState(0)
  const [paused, setPaused] = useState(false)
  const [hidden, setHidden] = useState(document.hidden)
  const touch = useRef<{ clientX: number; clientY: number } | null>(null)
  const slide = slides[index]

  useEffect(() => {
    const visibility = () => setHidden(document.hidden)
    document.addEventListener('visibilitychange', visibility)
    return () => document.removeEventListener('visibilitychange', visibility)
  }, [])

  function move(step: number) {
    setIndex(current => (current + step + slides.length) % slides.length)
  }

  return <section className="product-hero" aria-label={t('Featured products')}
    data-paused={paused || hidden}
    onKeyDown={event => {
      if (event.altKey || event.ctrlKey || event.metaKey) return
      if (event.key === 'ArrowLeft') move(-1)
      if (event.key === 'ArrowRight') move(1)
    }}
    onTouchStart={event => { touch.current = event.touches.length === 1 ? event.touches[0] : null }}
    onTouchEnd={event => {
      if (!touch.current) return
      const dx = event.changedTouches[0].clientX - touch.current.clientX
      const dy = event.changedTouches[0].clientY - touch.current.clientY
      if (Math.abs(dx) > Math.max(45, Math.abs(dy) * 1.5)) move(dx < 0 ? 1 : -1)
      touch.current = null
    }}>
    <div className="hero-photos" aria-hidden="true">
      {slides.map(({ image }, i) => <img key={image} src={image} alt=""
        fetchPriority={i === 0 ? 'high' : 'low'} data-current={i === index} />)}
    </div>
    <div className="hero-copy">
      <div className="hero-bakery"><Wheat size={19} aria-hidden="true" /> Whisk &amp; Bloom</div>
      <div aria-live={paused ? 'polite' : 'off'} aria-atomic="true">
        <h2 key={slide.image} lang="en">
          {slide.title} <em className={slide.subtitle.length > 10 ? 'long-caption' : ''}>{slide.subtitle}</em>
        </h2>
      </div>
      <p>{t('Your bakery orders, in one place.')}</p>
      <div className="hero-actions">{children}</div>
    </div>
    <div className="hero-controls">
      <div className="hero-transport">
        <button type="button" aria-label={t('Previous product')} onClick={() => move(-1)}>
          <ArrowLeft size={20} />
        </button>
        <button type="button" aria-label={t('Next product')} onClick={() => move(1)}>
          <ArrowRight size={20} />
        </button>
        <div className="hero-position" aria-hidden="true">
          {String(index + 1).padStart(2, '0')}
          <span className="hero-progress">
            <span key={slide.image} onAnimationEnd={() => move(1)} />
          </span>
          <span>{String(slides.length).padStart(2, '0')}</span>
        </div>
        <button type="button" className="hero-play" onClick={() => setPaused(!paused)}
          aria-label={paused ? t('Resume slideshow') : t('Pause slideshow')}>
          {paused ? <Play size={16} fill="currentColor" /> : <Pause size={16} fill="currentColor" />}
        </button>
      </div>
      <div className="hero-thumbs">
        {slides.map(({ image, title, subtitle }, i) =>
          <button type="button" key={image} aria-current={index === i} onClick={() => setIndex(i)}>
            <img src={image} alt={title + ' ' + subtitle} lang="en" />
          </button>)}
      </div>
    </div>
  </section>
}
