/** Minimal typing of the Telegram Mini App bridge (telegram-web-app.js) that this app uses. */
interface BottomButton {
  setText(text: string): BottomButton
  show(): BottomButton
  hide(): BottomButton
  enable(): BottomButton
  disable(): BottomButton
  showProgress(leaveActive?: boolean): BottomButton
  hideProgress(): BottomButton
  onClick(callback: () => void): BottomButton
  offClick(callback: () => void): BottomButton
}

interface BackButton {
  show(): void
  hide(): void
  onClick(callback: () => void): void
  offClick(callback: () => void): void
}

export interface TelegramWebApp {
  initData: string
  initDataUnsafe: { user?: { language_code?: string; first_name?: string }; start_param?: string }
  colorScheme: 'light' | 'dark'
  platform: string
  ready(): void
  expand(): void
  close(): void
  setHeaderColor?(color: string): void
  setBackgroundColor?(color: string): void
  MainButton: BottomButton
  BackButton: BackButton
  HapticFeedback?: {
    impactOccurred(style: 'light' | 'medium' | 'heavy'): void
    notificationOccurred(type: 'error' | 'success' | 'warning'): void
  }
  openTelegramLink?(url: string): void
  onEvent?(event: string, callback: () => void): void
}

declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp }
  }
}

export function webApp(): TelegramWebApp | null {
  const app = window.Telegram?.WebApp
  // Outside Telegram the script still loads but initData is empty.
  return app && app.initData ? app : null
}

export function haptic(kind: 'light' | 'success' | 'error'): void {
  const feedback = window.Telegram?.WebApp?.HapticFeedback
  try {
    if (kind === 'light') feedback?.impactOccurred('light')
    else feedback?.notificationOccurred(kind)
  } catch {
    // Old clients
  }
}

/** Shop slug comes from the button URL the bot sends: tma.html?shop=<slug>. */
export function shopSlug(): string {
  return new URLSearchParams(window.location.search).get('shop') ?? ''
}
