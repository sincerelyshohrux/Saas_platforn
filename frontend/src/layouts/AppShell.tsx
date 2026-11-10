import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, Outlet, useLocation } from 'react-router'

import { useLogout } from '@/features/auth/hooks'
import { useAuthStore } from '@/features/auth/store'
import { Alert } from '@/shared/ui/Alert'
import { Backdrop } from '@/shared/ui/Backdrop'
import { cn } from '@/shared/ui/cn'
import { IconClose, IconLogout, IconMenu, IconSearch, IconStore } from '@/shared/ui/icons'
import { LanguageSwitcher } from '@/shared/ui/LanguageSwitcher'
import { ThemeSwitch, ThemeToggle } from '@/shared/ui/ThemeToggle'
import { greetingKey, longDate } from '@/shared/utils/greeting'

import { CommandPalette } from './CommandPalette'

export interface NavItem {
  to: string
  label: string
  icon: ReactNode
  /** Root routes need `end` so they are not active on child routes. */
  end?: boolean
  badge?: number
}

export interface NavSection {
  title: string
  items: readonly NavItem[]
}

function initials(name: string): string {
  return (
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase())
      .join('') || '?'
  )
}

/** Nav list with a highlight that glides to the active item. */
function NavList({ sections, onNavigate }: { sections: readonly NavSection[]; onNavigate?: () => void }) {
  const { t } = useTranslation()
  const location = useLocation()
  const navRef = useRef<HTMLElement>(null)
  const indicatorRef = useRef<HTMLSpanElement>(null)

  // Position the indicator imperatively (pure DOM measurement; no extra React render).
  useLayoutEffect(() => {
    const indicator = indicatorRef.current
    const active = navRef.current?.querySelector<HTMLElement>('a[aria-current="page"]')
    if (!indicator) return
    if (!active) {
      indicator.style.opacity = '0'
      return
    }
    indicator.style.opacity = '1'
    indicator.style.top = `${active.offsetTop}px`
    indicator.style.height = `${active.offsetHeight}px`
  }, [location.pathname, sections])

  return (
    <nav ref={navRef} className="relative flex flex-col gap-5 px-3" aria-label={t('common.menu')}>
      <span
        ref={indicatorRef}
        aria-hidden="true"
        className="absolute right-3 left-3 rounded-xl bg-gradient-to-r from-brand-600 to-brand-500 opacity-0 shadow-[0_8px_24px_-10px_rgb(37_99_235/0.9)] transition-all duration-300 ease-out"
      />
      {sections.map((section) => (
        <div key={section.title} className="flex flex-col gap-1">
          <p className="px-3 pb-1 text-[11px] font-semibold tracking-widest text-faint uppercase">
            {section.title}
          </p>
          {section.items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={onNavigate}
              className={({ isActive }) =>
                cn(
                  'relative z-10 flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors',
                  isActive ? 'text-white' : 'text-muted hover:bg-subtle hover:text-fg',
                )
              }
            >
              {item.icon}
              <span className="flex-1 truncate">{item.label}</span>
              {item.badge ? (
                <span className="rounded-full bg-brand-500/20 px-1.5 text-xs text-brand-300">
                  {item.badge}
                </span>
              ) : null}
            </NavLink>
          ))}
        </div>
      ))}
    </nav>
  )
}

function Sidebar({
  sections,
  title,
  subtitle,
  onSearch,
  onNavigate,
}: {
  sections: readonly NavSection[]
  title: string
  subtitle: string
  onSearch: () => void
  onNavigate?: () => void
}) {
  const { t } = useTranslation()
  const user = useAuthStore((state) => state.user)
  const logout = useLogout()
  const name = user?.full_name || user?.username || ''

  return (
    <div className="card flex h-full flex-col overflow-hidden">
      <div className="flex items-center gap-3 px-4 pt-4 pb-3">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-brand-400 to-brand-700 text-white shadow-[0_6px_16px_-6px_rgb(37_99_235/0.9)]">
          <IconStore size={18} />
        </span>
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold" title={title}>
            {title}
          </p>
          <p className="truncate text-xs text-faint">{subtitle}</p>
        </div>
      </div>

      <div className="px-3 pb-4">
        <button
          type="button"
          onClick={onSearch}
          className="flex h-9 w-full items-center gap-2 rounded-xl border border-line bg-field px-3 text-sm text-faint transition hover:text-muted"
        >
          <IconSearch size={16} />
          <span className="flex-1 text-left">{t('palette.search')}</span>
          <kbd className="rounded-md border border-line px-1.5 text-[10px] font-medium">⌘K</kbd>
        </button>
      </div>

      <div className="flex-1 overflow-y-auto pb-4">
        <NavList sections={sections} onNavigate={onNavigate} />
      </div>

      <div className="border-t border-line p-2">
        <ThemeSwitch />
        <div className="mt-1 flex items-center gap-3 rounded-xl px-2 py-2">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-slate-500 to-slate-700 text-xs font-semibold text-white">
            {initials(name)}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium">{name}</p>
            <p className="truncate text-xs text-faint">{user ? t(`roles.${user.role}`) : ''}</p>
          </div>
          <button
            type="button"
            onClick={() => void logout()}
            className="rounded-lg p-2 text-muted transition hover:bg-subtle hover:text-fg"
            aria-label={t('common.logout')}
            title={t('common.logout')}
          >
            <IconLogout size={16} />
          </button>
        </div>
      </div>
    </div>
  )
}

/** Floating glass sidebar on desktop, drawer on mobile; greeting header; ⌘K palette. */
export function AppShell({
  sections,
  title,
  subtitle,
  banner,
}: {
  sections: readonly NavSection[]
  title: string
  subtitle: string
  banner?: ReactNode
}) {
  const { t } = useTranslation()
  const user = useAuthStore((state) => state.user)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [paletteOpen, setPaletteOpen] = useState(false)
  const firstName = (user?.full_name || user?.username || '').split(' ')[0]

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setDrawerOpen(false)
        setPaletteOpen(true)
      } else if (event.key === 'Escape' && drawerOpen) {
        setDrawerOpen(false)
      }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [drawerOpen])

  return (
    <div className="min-h-dvh">
      <Backdrop />

      <aside className="fixed inset-y-3 left-3 hidden w-64 lg:block">
        <Sidebar
          sections={sections}
          title={title}
          subtitle={subtitle}
          onSearch={() => setPaletteOpen(true)}
        />
      </aside>

      {drawerOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div
            aria-hidden="true"
            className="absolute inset-0 bg-slate-950/60 backdrop-blur-sm"
            onClick={() => setDrawerOpen(false)}
          />
          <aside id="mobile-drawer" className="absolute inset-y-2 left-2 w-72 max-w-[85vw]">
            <Sidebar
              sections={sections}
              title={title}
              subtitle={subtitle}
              onSearch={() => {
                setDrawerOpen(false)
                setPaletteOpen(true)
              }}
              onNavigate={() => setDrawerOpen(false)}
            />
          </aside>
        </div>
      )}

      <div className="flex min-h-dvh flex-col lg:pl-[17.5rem]">
        <header className="sticky top-0 z-30 flex items-center gap-3 px-4 pt-4 pb-2 backdrop-blur-md lg:px-8 lg:pt-6">
          <button
            type="button"
            className="flex size-9 items-center justify-center rounded-xl border border-line bg-field text-muted lg:hidden"
            aria-label={drawerOpen ? t('common.close_menu') : t('common.menu')}
            aria-expanded={drawerOpen}
            aria-controls="mobile-drawer"
            onClick={() => setDrawerOpen((open) => !open)}
          >
            {drawerOpen ? <IconClose /> : <IconMenu />}
          </button>
          <div className="min-w-0 flex-1">
            <p className="truncate text-base font-semibold sm:text-lg">
              {t(greetingKey())}, {firstName}
            </p>
            <p className="flex items-center gap-1.5 text-xs text-muted">
              <span aria-hidden="true" className="size-1.5 rounded-full bg-emerald-500" />
              {longDate()}
            </p>
          </div>
          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            className="flex size-9 items-center justify-center rounded-xl border border-line bg-field text-muted transition hover:text-fg"
            aria-label={t('palette.search')}
          >
            <IconSearch />
          </button>
          <div className="hidden sm:block">
            <LanguageSwitcher />
          </div>
          <ThemeToggle />
        </header>

        {banner && <div className="px-4 pt-2 lg:px-8">{banner}</div>}
        <main className="flex-1 px-4 pt-4 pb-10 lg:px-8">
          <Outlet />
        </main>
      </div>

      <CommandPalette open={paletteOpen} sections={sections} onClose={() => setPaletteOpen(false)} />
    </div>
  )
}

export function ReadOnlyBanner() {
  const { t } = useTranslation()
  return <Alert tone="warning">{t('shop_home.read_only_banner')}</Alert>
}
