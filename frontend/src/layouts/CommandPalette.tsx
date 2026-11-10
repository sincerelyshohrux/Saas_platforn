import { useState, type KeyboardEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { cn } from '@/shared/ui/cn'
import { IconArrowRight, IconSearch } from '@/shared/ui/icons'
import { Modal } from '@/shared/ui/Modal'

import type { NavSection } from './AppShell'

/** ⌘K / Ctrl+K quick navigation between the pages of the current area. */
export function CommandPalette({
  open,
  sections,
  onClose,
}: {
  open: boolean
  sections: readonly NavSection[]
  onClose: () => void
}) {
  return open ? <PaletteBody sections={sections} onClose={onClose} /> : null
}

function PaletteBody({ sections, onClose }: { sections: readonly NavSection[]; onClose: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const items = sections.flatMap((section) =>
    section.items.map((item) => ({ ...item, section: section.title })),
  )
  const term = query.trim().toLowerCase()
  const results = term ? items.filter((item) => item.label.toLowerCase().includes(term)) : items

  function go(index: number) {
    const item = results[index]
    if (!item) return
    onClose()
    void navigate(item.to)
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setActive((i) => (results.length ? (i + 1) % results.length : 0))
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setActive((i) => (results.length ? (i - 1 + results.length) % results.length : 0))
    } else if (event.key === 'Enter') {
      event.preventDefault()
      go(active)
    }
  }

  return (
    <Modal open title={t('palette.title')} onClose={onClose} size="md">
      <div className="flex flex-col gap-3">
        <div className="flex items-center gap-2 rounded-xl border border-line bg-field px-3">
          <IconSearch className="text-faint" />
          <input
            role="combobox"
            aria-expanded="true"
            aria-controls="palette-list"
            aria-activedescendant={results[active] ? `palette-${active}` : undefined}
            className="h-11 flex-1 bg-transparent text-sm outline-none placeholder:text-faint"
            placeholder={t('palette.placeholder')}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value)
              setActive(0)
            }}
            onKeyDown={onKeyDown}
          />
        </div>
        <ul id="palette-list" role="listbox" className="flex flex-col gap-1">
          {results.length === 0 && <li className="px-3 py-2 text-sm text-muted">{t('palette.empty')}</li>}
          {results.map((item, index) => (
            <li
              key={item.to}
              id={`palette-${index}`}
              role="option"
              aria-selected={index === active}
              onMouseEnter={() => setActive(index)}
              onClick={() => go(index)}
              className={cn(
                'flex cursor-pointer items-center gap-3 rounded-xl px-3 py-2.5 text-sm',
                index === active ? 'bg-brand-500/15 text-fg' : 'text-muted',
              )}
            >
              <span className="text-muted">{item.icon}</span>
              <span className="flex-1 font-medium">{item.label}</span>
              <span className="text-xs text-faint">{item.section}</span>
              <IconArrowRight size={14} className={index === active ? 'opacity-100' : 'opacity-0'} />
            </li>
          ))}
        </ul>
      </div>
    </Modal>
  )
}
