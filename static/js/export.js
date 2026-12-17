/* EduForge AI — export.js: trigger export endpoints, handle download links */

const ExportManager = (function () {
  'use strict';

  // ── SVG export dispatcher ─────────────────────────────────────────────────

  async function exportSvg(svgContent, format, btnEl) {
    if (!svgContent) return;

    btnEl.classList.add('loading');
    btnEl.textContent = '…';

    try {
      if (format === 'png') {
        // PNG: render in-browser via Canvas (no server-side Cairo needed)
        await exportSvgAsPngClientSide(svgContent);
      } else if (format === 'svg') {
        await exportSvgRaw(svgContent);
      } else if (format === 'pdf') {
        await exportViaServer('/api/export/svg-pdf', { svg: svgContent, title: 'EduForge Diagram' }, 'eduforge-diagram.pdf');
      }
    } catch (e) {
      alert('Export error: ' + e.message);
    } finally {
      btnEl.classList.remove('loading');
      btnEl.textContent = format.toUpperCase();
    }
  }

  // ── PNG via HTML5 Canvas (no external library needed) ────────────────────

  async function exportSvgAsPngClientSide(svgContent) {
    // Parse viewBox to get native dimensions
    const dims = parseSvgDimensions(svgContent);
    const scale = 2; // 2× for crisp output
    const w = dims.w * scale;
    const h = dims.h * scale;

    // Ensure SVG has explicit pixel dimensions for the Image element
    const svgForRender = svgContent
      .replace(/width="[^"]*"/, `width="${w}"`)
      .replace(/height="[^"]*"/, `height="${h}"`)
      // If no height attr at all, inject it after width
      .replace(/(<svg[^>]*)(width="\d+")([^>]*>)/, (_, pre, wAttr, rest) => {
        if (!rest.includes('height=')) return `${pre}${wAttr} height="${h}"${rest}`;
        return `${pre}${wAttr}${rest}`;
      });

    const blob = new Blob([svgForRender], { type: 'image/svg+xml;charset=utf-8' });
    const url  = URL.createObjectURL(blob);

    return new Promise((resolve, reject) => {
      const img    = new Image();
      img.onload = () => {
        const canvas = document.createElement('canvas');
        canvas.width  = w;
        canvas.height = h;
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, w, h);
        ctx.drawImage(img, 0, 0, w, h);
        URL.revokeObjectURL(url);

        canvas.toBlob(pngBlob => {
          if (!pngBlob) { reject(new Error('Canvas export failed')); return; }
          const dlUrl = URL.createObjectURL(pngBlob);
          triggerDownload(dlUrl, 'eduforge-diagram.png');
          setTimeout(() => URL.revokeObjectURL(dlUrl), 2000);
          resolve();
        }, 'image/png');
      };
      img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('SVG load failed')); };
      img.src = url;
    });
  }

  function parseSvgDimensions(svg) {
    // Try viewBox first: viewBox="0 0 W H"
    const vb = svg.match(/viewBox="[^"]*\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)"/);
    if (vb) return { w: parseFloat(vb[1]), h: parseFloat(vb[2]) };
    // Fall back to explicit width/height
    const w = svg.match(/\bwidth="(\d+(?:\.\d+)?)"/);
    const h = svg.match(/\bheight="(\d+(?:\.\d+)?)"/);
    return { w: w ? parseFloat(w[1]) : 800, h: h ? parseFloat(h[1]) : 600 };
  }

  // ── SVG raw download ──────────────────────────────────────────────────────

  async function exportSvgRaw(svgContent) {
    // Try server first (gives a proper filename), fall back to client-side
    try {
      await exportViaServer('/api/export/svg', { svg: svgContent }, 'eduforge-diagram.svg');
    } catch {
      const blob = new Blob([svgContent], { type: 'image/svg+xml;charset=utf-8' });
      const url  = URL.createObjectURL(blob);
      triggerDownload(url, 'eduforge-diagram.svg');
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    }
  }

  // ── Server-side export (PDF, DOCX) ────────────────────────────────────────

  async function exportViaServer(endpoint, body, filename) {
    const resp = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await resp.json();
    if (data.url) {
      triggerDownload(data.url, filename);
    } else {
      throw new Error(data.error || 'Export failed');
    }
  }

  async function exportText(content, format, title, btnEl) {
    if (!content) return;
    const endpointMap = { pdf: '/api/export/pdf', docx: '/api/export/docx' };
    const endpoint = endpointMap[format];
    if (!endpoint) return;

    if (btnEl) { btnEl.classList.add('loading'); btnEl.textContent = '…'; }
    try {
      await exportViaServer(endpoint, { content, title: title || 'EduForge AI' }, `eduforge-content.${format}`);
    } catch (e) {
      alert('Export error: ' + e.message);
    } finally {
      if (btnEl) { btnEl.classList.remove('loading'); btnEl.textContent = format.toUpperCase(); }
    }
  }

  // ── Utilities ─────────────────────────────────────────────────────────────

  function triggerDownload(url, filename) {
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    setTimeout(() => document.body.removeChild(a), 100);
  }

  // Text export bars are now injected by chat.js after streaming completes.

  return { exportSvg, exportText };
})();
