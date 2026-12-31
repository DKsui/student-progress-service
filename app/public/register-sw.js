// Register only the production build. Development and automated Vite tests stay uncached.
window.addEventListener('load', () => {
  const built = [...document.querySelectorAll('script[type="module"][src]')]
    .some((script) => new URL(script.src).pathname.startsWith('/assets/'));
  if (built && 'serviceWorker' in navigator && window.isSecureContext) {
    navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' })
      .then((registration) => registration.update())
      .catch(() => { /* The online app continues if installation is unavailable. */ });
  }
});
