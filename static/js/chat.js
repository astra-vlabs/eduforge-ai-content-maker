/* EduForge AI — chat.js: session management, message streaming, UI rendering */

(function () {
  'use strict';

  // ── State ────────────────────────────────────────────────────────────────

  let sessionId = localStorage.getItem('eduforge_session_id') || null;
  let isStreaming = false;

  const el = {
    messages:       () => document.getElementById('messagesList'),
    container:      () => document.getElementById('messagesContainer'),
    welcomeScreen:  () => document.getElementById('welcomeScreen'),
    input:          () => document.getElementById('userInput'),
    sendBtn:        () => document.getElementById('sendBtn'),
    newChatBtn:     () => document.getElementById('newChatBtn'),
    headerStatus:   () => document.getElementById('headerStatus'),
    sidebar:        () => document.getElementById('sidebar'),
    sidebarToggle:  () => document.getElementById('sidebarToggle'),
    gradeLevel:     () => document.getElementById('gradeLevel'),
    subjectInput:   () => document.getElementById('subjectInput'),
    languageSel:    () => document.getElementById('languageSel'),
    curriculumSel:  () => document.getElementById('curriculumSel'),
    saveSettingsBtn:() => document.getElementById('saveSettingsBtn'),
    settingsSaved:  () => document.getElementById('settingsSaved'),
  };

  // ── Init ─────────────────────────────────────────────────────────────────

  async function init() {
    if (!sessionId) {
      await startNewSession();
    } else {
      await loadSettings();
    }
    attachEventListeners();
    el.input().focus();
  }

  async function startNewSession() {
    try {
      const resp = await fetch('/api/session/new', { method: 'POST' });
      const data = await resp.json();
      sessionId = data.session_id;
      localStorage.setItem('eduforge_session_id', sessionId);
    } catch (e) {
      console.error('Session creation failed', e);
    }
  }

  async function loadSettings() {
    try {
      const resp = await fetch(`/api/settings?session_id=${sessionId}`);
      const data = await resp.json();
      if (data.grade)      setSelectValue(el.gradeLevel(), data.grade);
      if (data.subject)    el.subjectInput().value = data.subject;
      if (data.language)   setSelectValue(el.languageSel(), data.language);
      if (data.curriculum) setSelectValue(el.curriculumSel(), data.curriculum);
    } catch (e) { /* silent */ }
  }

  function setSelectValue(select, value) {
    for (const opt of select.options) {
      if (opt.value === value || opt.text === value) {
        select.value = opt.value;
        return;
      }
    }
  }

  // ── Event Listeners ───────────────────────────────────────────────────────

  function attachEventListeners() {
    el.sendBtn().addEventListener('click', handleSend);

    el.input().addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
    });

    el.input().addEventListener('input', autoResize);

    el.newChatBtn().addEventListener('click', async () => {
      await startNewSession();
      el.messages().innerHTML = '';
      el.welcomeScreen().style.display = '';
      el.input().value = '';
      autoResize.call(el.input());
    });

    el.sidebarToggle().addEventListener('click', () => {
      el.sidebar().classList.toggle('collapsed');
    });

    el.saveSettingsBtn().addEventListener('click', saveSettings);

    document.querySelectorAll('.quick-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const prompt = btn.dataset.prompt;
        if (prompt) {
          el.input().value = prompt;
          autoResize.call(el.input());
          handleSend();
        }
      });
    });
  }

  function autoResize() {
    this.style.height = 'auto';
    this.style.height = Math.min(this.scrollHeight, 200) + 'px';
  }

  // ── Settings ──────────────────────────────────────────────────────────────

  async function saveSettings() {
    try {
      await fetch('/api/settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId,
          grade:      el.gradeLevel().value || el.gradeLevel().options[el.gradeLevel().selectedIndex].text,
          subject:    el.subjectInput().value,
          language:   el.languageSel().options[el.languageSel().selectedIndex].text,
          curriculum: el.curriculumSel().options[el.curriculumSel().selectedIndex].text,
        }),
      });
      el.settingsSaved().classList.add('show');
      setTimeout(() => el.settingsSaved().classList.remove('show'), 2000);
    } catch (e) { /* silent */ }
  }

  // ── Send Message ──────────────────────────────────────────────────────────

  async function handleSend() {
    if (isStreaming) return;
    const text = el.input().value.trim();
    if (!text) return;

    el.welcomeScreen().style.display = 'none';
    el.input().value = '';
    autoResize.call(el.input());

    appendMessage('user', text);
    const botEl = appendThinking();

    setStatus('Thinking…', true);
    setStreaming(true);

    try {
      await streamMessage(text, botEl);
    } catch (e) {
      replaceThinking(botEl, null, `Error: ${e.message}`);
    } finally {
      setStatus('', false);
      setStreaming(false);
      scrollToBottom();
    }
  }

  async function streamMessage(text, botEl) {
    const grade    = el.gradeLevel().options[el.gradeLevel().selectedIndex].text;
    const subject  = el.subjectInput().value;
    const language = el.languageSel().options[el.languageSel().selectedIndex].text;
    const curriculum = el.curriculumSel().options[el.curriculumSel().selectedIndex].text;

    const response = await fetch('/api/message', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text, session_id: sessionId, grade, subject, language, curriculum }),
    });

    if (!response.ok) throw new Error(`Server error ${response.status}`);

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let firstEvent = true;
    let textAccum = '';
    let hadText = false;

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop(); // keep incomplete line

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const raw = line.slice(6).trim();
        if (raw === '[DONE]') break;

        let event;
        try { event = JSON.parse(raw); } catch { continue; }

        if (firstEvent) {
          removeThinking(botEl);
          firstEvent = false;
        }

        if (event.type === 'text') hadText = true;
        handleStreamEvent(event, botEl, textAccum, (newAccum) => { textAccum = newAccum; });
        scrollToBottom();
      }
    }

    // Add export bar once streaming is done, if response contained text
    if (hadText && textAccum.trim()) {
      addTextExportBar(botEl, textAccum);
    }
  }

  function handleStreamEvent(event, botEl, textAccum, setAccum) {
    if (event.type === 'text') {
      const newAccum = textAccum + event.content;
      setAccum(newAccum);
      let textEl = botEl.querySelector('.message-text');
      if (!textEl) {
        const bubble = getOrCreateBubble(botEl);
        textEl = document.createElement('div');
        textEl.className = 'message-text';
        bubble.appendChild(textEl);
      }
      textEl.innerHTML = renderMarkdown(newAccum);

    } else if (event.type === 'svg') {
      const bubble = getOrCreateBubble(botEl);
      bubble.appendChild(createSvgViewer(event.content));

    } else if (event.type === 'error') {
      const bubble = getOrCreateBubble(botEl);
      const errEl = document.createElement('div');
      errEl.className = 'message-error';
      errEl.textContent = event.content;
      bubble.appendChild(errEl);
    }
  }

  // ── Export bar for text responses ────────────────────────────────────────

  function addTextExportBar(botEl, rawMarkdown) {
    const bubble = botEl.querySelector('.message-bubble');
    if (!bubble || bubble.querySelector('.text-export-bar')) return;

    const bar = document.createElement('div');
    bar.className = 'download-bar text-export-bar';
    bar.innerHTML = `
      <span class="dl-label">Export:</span>
      <button class="dl-btn" data-fmt="pdf">PDF</button>
      <button class="dl-btn" data-fmt="docx">DOCX</button>`;

    bar.querySelectorAll('.dl-btn').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        ExportManager.exportText(rawMarkdown, btn.dataset.fmt, 'EduForge AI', btn);
      });
    });

    bubble.appendChild(bar);
  }

  // ── DOM Helpers ───────────────────────────────────────────────────────────

  function appendMessage(role, text) {
    const msgEl = document.createElement('div');
    msgEl.className = `message ${role}`;
    msgEl.innerHTML = `
      <div class="message-avatar">${role === 'user' ? 'U' : 'EF'}</div>
      <div class="message-body">
        <div class="message-bubble">
          ${role === 'user'
            ? `<div class="message-text">${escapeHtml(text)}</div>`
            : ''
          }
        </div>
      </div>`;
    el.messages().appendChild(msgEl);
    scrollToBottom();
    return msgEl;
  }

  function appendThinking() {
    const msgEl = document.createElement('div');
    msgEl.className = 'message assistant thinking-bubble';
    msgEl.innerHTML = `
      <div class="message-avatar">EF</div>
      <div class="message-body">
        <div class="message-bubble">
          <div class="thinking-dots">
            <span></span><span></span><span></span>
          </div>
        </div>
      </div>`;
    el.messages().appendChild(msgEl);
    scrollToBottom();
    return msgEl;
  }

  function removeThinking(msgEl) {
    msgEl.classList.remove('thinking-bubble');
    const dots = msgEl.querySelector('.thinking-dots');
    if (dots) dots.remove();
  }

  function replaceThinking(msgEl, svgContent, errorText) {
    removeThinking(msgEl);
    const bubble = getOrCreateBubble(msgEl);
    if (errorText) {
      const errEl = document.createElement('div');
      errEl.className = 'message-error';
      errEl.textContent = errorText;
      bubble.appendChild(errEl);
    }
  }

  function getOrCreateBubble(msgEl) {
    let bubble = msgEl.querySelector('.message-bubble');
    if (!bubble) {
      const body = msgEl.querySelector('.message-body');
      bubble = document.createElement('div');
      bubble.className = 'message-bubble';
      body.appendChild(bubble);
    }
    return bubble;
  }

  function createSvgViewer(svgContent) {
    const container = document.createElement('div');
    container.className = 'svg-container';

    const toolbar = document.createElement('div');
    toolbar.className = 'svg-toolbar';
    toolbar.innerHTML = `
      <span class="svg-toolbar-label">Diagram</span>
      <button class="svg-tool-btn" data-action="zoom-in">+</button>
      <button class="svg-tool-btn" data-action="zoom-out">−</button>
      <button class="svg-tool-btn" data-action="reset">⊡</button>
      <button class="svg-tool-btn" data-action="dark">◑</button>
      <button class="svg-tool-btn" data-action="fullscreen">⤢</button>`;

    const viewport = document.createElement('div');
    viewport.className = 'svg-viewport';
    viewport.innerHTML = svgContent;

    const dlBar = document.createElement('div');
    dlBar.className = 'download-bar';
    dlBar.innerHTML = `
      <span class="dl-label">Download:</span>
      <button class="dl-btn" data-fmt="svg">SVG</button>
      <button class="dl-btn" data-fmt="png">PNG</button>
      <button class="dl-btn" data-fmt="pdf">PDF</button>`;

    container.appendChild(toolbar);
    container.appendChild(viewport);
    container.appendChild(dlBar);

    // Wire toolbar buttons
    SvgRenderer.init(viewport, toolbar, svgContent);

    // Wire download buttons
    dlBar.querySelectorAll('.dl-btn').forEach(btn => {
      btn.addEventListener('click', () => ExportManager.exportSvg(svgContent, btn.dataset.fmt, btn));
    });

    return container;
  }

  function scrollToBottom() {
    const c = el.container();
    c.scrollTop = c.scrollHeight;
  }

  function setStreaming(val) {
    isStreaming = val;
    el.sendBtn().disabled = val;
    el.input().disabled = val;
  }

  function setStatus(text, active) {
    const s = el.headerStatus();
    s.textContent = text;
    s.className = 'header-status' + (active ? ' thinking' : '');
  }

  function renderMarkdown(text) {
    if (typeof marked !== 'undefined') {
      return marked.parse(text, { breaks: true, gfm: true });
    }
    return escapeHtml(text).replace(/\n/g, '<br>');
  }

  function escapeHtml(str) {
    return str.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
              .replace(/"/g,'&quot;').replace(/'/g,'&#39;');
  }

  // ── Bootstrap ─────────────────────────────────────────────────────────────
  document.addEventListener('DOMContentLoaded', init);

})();
