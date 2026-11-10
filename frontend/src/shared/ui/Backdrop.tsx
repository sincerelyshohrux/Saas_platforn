/** Fixed ambient glow behind the app (the soft blue / amber / teal light of the navy theme). */
export function Backdrop() {
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <div
        className="absolute -bottom-40 -left-32 size-[34rem] rounded-full blur-3xl"
        style={{ background: 'var(--glow-a)' }}
      />
      <div
        className="absolute -top-40 right-[-8rem] size-[30rem] rounded-full blur-3xl"
        style={{ background: 'var(--glow-b)' }}
      />
      <div
        className="absolute right-[10%] -bottom-48 size-[28rem] rounded-full blur-3xl"
        style={{ background: 'var(--glow-c)' }}
      />
    </div>
  )
}
