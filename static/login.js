(() => {
  const page = document.querySelector('[data-login-page]');
  if (!page) return;

  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const particles = page.querySelector('[data-login-particles]');
  if (particles && !reducedMotion) {
    const fragment = document.createDocumentFragment();
    for (let index = 0; index < 24; index += 1) {
      const dot = document.createElement('i');
      dot.style.setProperty('--x', `${5 + Math.random() * 53}%`);
      dot.style.setProperty('--y', `${7 + Math.random() * 82}%`);
      dot.style.setProperty('--delay', `${Math.random() * -8}s`);
      dot.style.setProperty('--duration', `${5 + Math.random() * 6}s`);
      dot.style.setProperty('--size', `${2 + Math.random() * 3}px`);
      fragment.appendChild(dot);
    }
    particles.appendChild(fragment);
  }

  const toggle = page.querySelector('[data-password-toggle]');
  const password = document.getElementById('login-password');
  if (toggle && password) {
    toggle.addEventListener('click', () => {
      const reveal = password.type === 'password';
      password.type = reveal ? 'text' : 'password';
      toggle.setAttribute('aria-pressed', String(reveal));
      toggle.setAttribute('aria-label', reveal ? '隐藏密码' : '显示密码');
      password.focus({ preventScroll: true });
    });
  }

  if (!reducedMotion && window.matchMedia('(pointer: fine)').matches) {
    const mascot = page.querySelector('[data-login-mascot]');
    const card = page.querySelector('[data-login-card]');
    page.addEventListener('pointermove', (event) => {
      const x = event.clientX / window.innerWidth - 0.5;
      const y = event.clientY / window.innerHeight - 0.5;
      if (mascot) mascot.style.transform = `translate3d(${x * 10}px, ${y * 8}px, 0) rotate(${x * 1.8}deg)`;
      if (card) card.style.setProperty('--pointer-x', `${x * 4}px`);
    }, { passive: true });
    page.addEventListener('pointerleave', () => {
      if (mascot) mascot.style.transform = '';
      if (card) card.style.setProperty('--pointer-x', '0px');
    });
  }

  requestAnimationFrame(() => page.classList.add('is-ready'));
})();
