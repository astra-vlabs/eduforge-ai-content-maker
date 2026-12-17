/* EduForge AI — svg_renderer.js: zoom, pan, fullscreen, dark-mode for SVG diagrams */

const SvgRenderer = (function () {
  'use strict';

  const modal = {
    el:       () => document.getElementById('svgModal'),
    backdrop: () => document.getElementById('svgModalBackdrop'),
    viewport: () => document.getElementById('svgModalViewport'),
    title:    () => document.getElementById('svgModalTitle'),
    zoomIn:   () => document.getElementById('modalZoomIn'),
    zoomOut:  () => document.getElementById('modalZoomOut'),
    reset:    () => document.getElementById('modalReset'),
    dark:     () => document.getElementById('modalDark'),
    close:    () => document.getElementById('modalClose'),
  };

  let modalScale = 1;
  let modalDark = false;
  let currentSvg = '';

  // ── Init inline viewer ────────────────────────────────────────────────────

  function init(viewport, toolbar, rawSvg) {
    let scale = 1;
    let dark = false;

    function applyScale() {
      const svgEl = viewport.querySelector('svg');
      if (svgEl) svgEl.style.transform = `scale(${scale})`;
    }

    toolbar.querySelectorAll('[data-action]').forEach(btn => {
      btn.addEventListener('click', () => {
        const action = btn.dataset.action;
        if (action === 'zoom-in')   { scale = Math.min(scale + 0.2, 4); applyScale(); }
        if (action === 'zoom-out')  { scale = Math.max(scale - 0.2, 0.3); applyScale(); }
        if (action === 'reset')     { scale = 1; applyScale(); }
        if (action === 'dark')      { dark = !dark; viewport.classList.toggle('dark-bg', dark); }
        if (action === 'fullscreen') { openModal(rawSvg); }
      });
    });

    // Scroll-to-zoom inside viewport
    viewport.addEventListener('wheel', (e) => {
      e.preventDefault();
      scale = e.deltaY < 0
        ? Math.min(scale + 0.1, 4)
        : Math.max(scale - 0.1, 0.3);
      applyScale();
    }, { passive: false });
  }

  // ── Modal ─────────────────────────────────────────────────────────────────

  function openModal(svgContent) {
    currentSvg = svgContent;
    modalScale = 1;
    modalDark = false;

    modal.viewport().innerHTML = svgContent;
    modal.viewport().classList.remove('dark');
    applySvgScale();

    modal.el().style.display = 'flex';
    document.body.style.overflow = 'hidden';
  }

  function closeModal() {
    modal.el().style.display = 'none';
    document.body.style.overflow = '';
  }

  function applySvgScale() {
    const svgEl = modal.viewport().querySelector('svg');
    if (svgEl) svgEl.style.transform = `scale(${modalScale})`;
  }

  // Wire modal controls once DOM is ready
  document.addEventListener('DOMContentLoaded', () => {
    modal.close().addEventListener('click', closeModal);
    modal.backdrop().addEventListener('click', closeModal);
    modal.zoomIn().addEventListener('click', () => { modalScale = Math.min(modalScale + 0.2, 5); applySvgScale(); });
    modal.zoomOut().addEventListener('click', () => { modalScale = Math.max(modalScale - 0.2, 0.2); applySvgScale(); });
    modal.reset().addEventListener('click', () => { modalScale = 1; applySvgScale(); });
    modal.dark().addEventListener('click', () => {
      modalDark = !modalDark;
      modal.viewport().classList.toggle('dark', modalDark);
    });

    // Keyboard controls
    document.addEventListener('keydown', (e) => {
      if (modal.el().style.display === 'none') return;
      if (e.key === 'Escape') closeModal();
      if (e.key === '+' || e.key === '=') { modalScale = Math.min(modalScale + 0.2, 5); applySvgScale(); }
      if (e.key === '-') { modalScale = Math.max(modalScale - 0.2, 0.2); applySvgScale(); }
    });

    // Scroll-zoom in modal viewport
    modal.viewport().addEventListener('wheel', (e) => {
      e.preventDefault();
      modalScale = e.deltaY < 0
        ? Math.min(modalScale + 0.1, 5)
        : Math.max(modalScale - 0.1, 0.2);
      applySvgScale();
    }, { passive: false });
  });

  return { init, openModal, closeModal };
})();
