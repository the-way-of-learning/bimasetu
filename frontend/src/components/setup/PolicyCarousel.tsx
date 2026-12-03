/**
 * Policy carousel — step 2b of a new sale: the Executive picks the policy THEY recommend.
 *
 * Every approved policy is shown as a card in a horizontal, swipeable (scroll-snap) track with
 * arrow buttons and a need-type filter. Cards whose need type matches what the customer asked
 * for are labelled "Customer asked for …" and listed first. That label is a set lookup on the
 * customer's own words (need types), not an AI recommendation; the choice is the Executive's.
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import type { ProductListItem } from '../../api/types'
import { Pill } from '../ui'

interface Props {
  products: ProductListItem[]
  needTypes: Record<string, string>
  /** Need types the customer asked for (from the needs recording). */
  lookingFor: string[]
  selectedId: string
  disabled: boolean
  onSelect: (p: ProductListItem) => void
}

export function PolicyCarousel({ products, needTypes, lookingFor, selectedId, disabled, onSelect }: Props) {
  const trackRef = useRef<HTMLDivElement>(null)
  const [filter, setFilter] = useState('all')
  const [edges, setEdges] = useState({ start: true, end: true })

  const kinds = useMemo(() => [...new Set(products.map((p) => p.need_type))], [products])
  const shown = useMemo(() => {
    const list = filter === 'all' ? products : products.filter((p) => p.need_type === filter)
    const rank = (p: ProductListItem) => (lookingFor.includes(p.need_type) ? 0 : 1)
    return [...list].sort((a, b) => rank(a) - rank(b))
  }, [products, filter, lookingFor])

  const updateEdges = () => {
    const el = trackRef.current
    if (!el) return
    setEdges({ start: el.scrollLeft <= 4, end: el.scrollLeft + el.clientWidth >= el.scrollWidth - 4 })
  }
  useEffect(() => {
    updateEdges()
    window.addEventListener('resize', updateEdges)
    return () => window.removeEventListener('resize', updateEdges)
  }, [shown])

  const scrollBy = (dir: 1 | -1) => {
    const el = trackRef.current
    if (!el) return
    const card = el.querySelector<HTMLElement>('.policy-card')
    el.scrollBy({ left: dir * ((card?.offsetWidth ?? 300) + 14), behavior: 'smooth' })
  }

  return (
    <div className={`policy-picker ${disabled ? 'disabled' : ''}`} aria-disabled={disabled}>
      <div className="row wrap" style={{ gap: 8 }}>
        {kinds.length > 1 && (
          <div className="seg-toggle" role="group" aria-label="Filter policies">
            <button className={filter === 'all' ? 'on' : ''} onClick={() => setFilter('all')} disabled={disabled}>
              All · {products.length}
            </button>
            {kinds.map((k) => (
              <button key={k} className={filter === k ? 'on' : ''} onClick={() => setFilter(k)} disabled={disabled}>
                {needTypes[k] ?? k}
              </button>
            ))}
          </div>
        )}
        <span className="spacer" />
        <button className="btn icon-btn" onClick={() => scrollBy(-1)} disabled={disabled || edges.start} aria-label="Previous policies">
          ‹
        </button>
        <button className="btn icon-btn" onClick={() => scrollBy(1)} disabled={disabled || edges.end} aria-label="More policies">
          ›
        </button>
      </div>

      <div className="policy-track" ref={trackRef} onScroll={updateEdges} role="listbox" aria-label="Policies">
        {shown.map((p) => {
          const selected = p.product_id === selectedId
          const asked = lookingFor.includes(p.need_type)
          return (
            <article
              key={p.product_id}
              className={`policy-card ${selected ? 'selected' : ''} ${asked ? 'asked' : ''}`}
              role="option"
              aria-selected={selected}
            >
              <div className="row" style={{ gap: 6 }}>
                <Pill tone="ai">{p.category}</Pill>
                <span className="spacer" />
                <span className="faint small">v{p.version}</span>
              </div>
              <h4>{p.product_name}</h4>
              <div className="muted small">{p.insurer_name}</div>
              <div className="policy-headline">{p.headline}</div>
              {p.overview.length > 1 && (
                <ul className="policy-overview">
                  {p.overview.slice(1, 4).map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              )}
              <div className="policy-foot">
                {asked ? (
                  <span className="asked-tag">✓ Customer asked for {(needTypes[p.need_type] ?? p.need_type).toLowerCase()}</span>
                ) : (
                  <span className="faint small">{p.points} must-explain points</span>
                )}
                <button
                  className={`btn sm ${selected ? 'primary' : ''}`}
                  onClick={() => onSelect(p)}
                  disabled={disabled}
                  aria-pressed={selected}
                >
                  {selected ? '✓ Recommended' : 'Recommend'}
                </button>
              </div>
            </article>
          )
        })}
      </div>
      {shown.length > 1 && (
        <div className="faint small policy-hint">Swipe or use ‹ › to see all {shown.length} policies</div>
      )}
    </div>
  )
}
