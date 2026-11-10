export type Translate = (key: string, options?: Record<string, string>) => string

/** Ready-to-send message for the shop admin (Telegram etc.). */
export function credentialsMessage(
  t: Translate,
  {
    shopName,
    username,
    password,
    loginUrl,
  }: { shopName: string; username: string; password: string; loginUrl: string },
): string {
  return [
    t('shops.share_title'),
    `${t('shops.share_site')}: ${loginUrl}`,
    `${t('shops.share_shop')}: ${shopName}`,
    `${t('auth.username')}: ${username}`,
    `${t('auth.password')}: ${password}`,
    t('shops.share_note'),
  ].join('\n')
}
