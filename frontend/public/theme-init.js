// Apply the saved theme before first paint (avoids a light flash in dark mode).
// A separate file, not an inline <script>: the Content-Security-Policy allows scripts from 'self' only.
try {
  var t = localStorage.getItem('theme')
  // Dark navy is the default look; users can switch to light (remembered per browser).
  if (t !== 'light') document.documentElement.classList.add('dark')
} catch (e) {
  document.documentElement.classList.add('dark')
}
