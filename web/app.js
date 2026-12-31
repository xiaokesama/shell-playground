/* ==========================================================================
   Shell 交互式实战训练营 — Frontend Application (3-Track Multi-Exercise)
   ========================================================================== */

(() => {
  'use strict';

  const STORAGE_COMPLETED_EX_KEY = 'shell_playground_completed_ex_v2';
  const STORAGE_LAST_TRACK_KEY = 'shell_playground_last_track_v1';
  const STORAGE_LAST_BY_TRACK_KEY = 'shell_playground_last_by_track_v1';

  const TRACKS = [
    { key: 'beginner', short: '入门', tabLabel: '🟢 入门篇', pillLabel: '🟢 入门', pillClass: 'level-pill-beginner' },
    { key: 'intermediate', short: '中级', tabLabel: '🔵 中级篇', pillLabel: '🔵 中级', pillClass: 'level-pill-intermediate' },
    { key: 'advanced', short: '高级', tabLabel: '🟣 高级篇', pillLabel: '🟣 高级', pillClass: 'level-pill-advanced' },
  ];

  const state = {
    lessons: [],
    currentTrack: 'beginner',
    currentLessonId: null,
    currentExerciseId: null,
    lastLessonByTrack: {},
    completedExercises: new Set(),
    authRequired: false,
    authenticated: false,
    user: null,
    authMode: 'login', // 'login' | 'register'
    appStarted: false,
    ws: null,
    wsConnected: false,
    reconnectTimer: null,
    reconnectAttempts: 0,
    pendingPrepareLessonId: null,
    pendingPrepareExercise: null,
    term: null,
    fitAddon: null,
    useFallbackTerminal: false,
  };

  // DOM References
  const elSidebar = document.getElementById('sidebar');
  const elTrackSwitcher = document.getElementById('track-switcher');
  const elLessonNav = document.getElementById('lesson-nav');
  const elLessonContent = document.getElementById('lesson-content');
  const elProgressText = document.getElementById('progress-text');
  const elProgressFill = document.getElementById('progress-fill');
  const elConnBadge = document.getElementById('conn-badge');
  const elConnText = document.getElementById('conn-text');
  const elXtermContainer = document.getElementById('xterm-container');
  const elFallbackTerminal = document.getElementById('fallback-terminal');
  const elFallbackOutput = document.getElementById('fallback-output');
  const elFallbackForm = document.getElementById('fallback-form');
  const elFallbackInput = document.getElementById('fallback-input');
  const elTerminalModeTag = document.getElementById('terminal-mode-tag');
  const elTerminalPane = document.getElementById('terminal-pane');
  const elSplitHandle = document.getElementById('split-handle');
  const elToast = document.getElementById('toast');
  const elUserChip = document.getElementById('user-chip');
  const elUserChipName = document.getElementById('user-chip-name');
  const elBtnLogout = document.getElementById('btn-logout');
  const elBtnClearProgress = document.getElementById('btn-clear-progress');
  const elAuthOverlay = document.getElementById('auth-overlay');
  const elAuthTabLogin = document.getElementById('auth-tab-login');
  const elAuthTabRegister = document.getElementById('auth-tab-register');
  const elAuthForm = document.getElementById('auth-form');
  const elAuthUsername = document.getElementById('auth-username');
  const elAuthPassword = document.getElementById('auth-password');
  const elAuthInviteWrap = document.getElementById('auth-invite-wrap');
  const elAuthInviteCode = document.getElementById('auth-invite-code');
  const elAuthError = document.getElementById('auth-error');
  const elAuthSubmitBtn = document.getElementById('auth-submit-btn');

  // ---------- Utilities ----------

  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function stripAnsi(str) {
    return String(str)
      .replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, '')
      .replace(/\x1b\][^\x07]*\x07/g, '');
  }

  function getLessonLevel(lesson) {
    const lv = lesson && lesson.level;
    if (lv === 'beginner' || lv === 'intermediate' || lv === 'advanced') return lv;
    return 'intermediate';
  }

  function getTrackMeta(levelKey) {
    return TRACKS.find((t) => t.key === levelKey) || TRACKS[1];
  }

  function getTrackLessons(levelKey) {
    return state.lessons.filter((l) => getLessonLevel(l) === levelKey);
  }

  function getLessonExercises(lesson) {
    if (!lesson) return [];
    if (Array.isArray(lesson.exercises) && lesson.exercises.length > 0) {
      return lesson.exercises;
    }
    if (lesson.exercise && typeof lesson.exercise === 'object') {
      return [
        {
          id: `${lesson.id}-1`,
          title: '本课实战练习',
          difficulty: '实战',
          ...lesson.exercise,
        },
      ];
    }
    return [];
  }

  function getDifficultyMeta(diff) {
    if (diff === '入门') return { dotClass: 'diff-dot-easy', badgeClass: 'diff-easy', label: '入门' };
    if (diff === '进阶') return { dotClass: 'diff-dot-hard', badgeClass: 'diff-hard', label: '进阶' };
    return { dotClass: 'diff-dot-mid', badgeClass: 'diff-mid', label: diff || '实战' };
  }

  function getLessonProgress(lesson) {
    const exs = getLessonExercises(lesson);
    const total = exs.length;
    const done = exs.filter((ex) => state.completedExercises.has(ex.id)).length;
    return { done, total, allDone: total > 0 && done === total };
  }

  function getTrackProgress(levelKey) {
    const lessons = getTrackLessons(levelKey);
    let done = 0;
    let total = 0;
    for (const l of lessons) {
      const p = getLessonProgress(l);
      done += p.done;
      total += p.total;
    }
    return { done, total };
  }

  let toastTimer = null;
  function showToast(msg, durationMs = 2400) {
    elToast.textContent = msg;
    elToast.classList.remove('hidden');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      elToast.classList.add('hidden');
    }, durationMs);
  }

  function loadProgress() {
    try {
      const raw = localStorage.getItem(STORAGE_COMPLETED_EX_KEY);
      if (raw) {
        const arr = JSON.parse(raw);
        if (Array.isArray(arr)) state.completedExercises = new Set(arr);
      }
      const savedMap = localStorage.getItem(STORAGE_LAST_BY_TRACK_KEY);
      if (savedMap) {
        const obj = JSON.parse(savedMap);
        if (obj && typeof obj === 'object') state.lastLessonByTrack = obj;
      }
      const savedTrack = localStorage.getItem(STORAGE_LAST_TRACK_KEY);
      if (savedTrack && TRACKS.some((t) => t.key === savedTrack)) {
        state.currentTrack = savedTrack;
      }
    } catch {
      state.completedExercises = new Set();
      state.lastLessonByTrack = {};
    }
  }

  function saveProgress() {
    // In authenticated multi-user mode, SQLite on the server is the source of truth
    if (state.authenticated) return;
    try {
      localStorage.setItem(STORAGE_COMPLETED_EX_KEY, JSON.stringify([...state.completedExercises]));
    } catch {
      // Ignore storage errors
    }
  }

  function saveNavigationState() {
    try {
      localStorage.setItem(STORAGE_LAST_TRACK_KEY, state.currentTrack);
      localStorage.setItem(STORAGE_LAST_BY_TRACK_KEY, JSON.stringify(state.lastLessonByTrack));
    } catch {
      // Ignore storage errors
    }
  }

  function updateProgressUI() {
    let totalEx = 0;
    let doneEx = 0;
    for (const lesson of state.lessons) {
      const p = getLessonProgress(lesson);
      totalEx += p.total;
      doneEx += p.done;
    }

    const trackProg = getTrackProgress(state.currentTrack);
    const trackMeta = getTrackMeta(state.currentTrack);
    elProgressText.textContent = `${trackMeta.short} ${trackProg.done} / ${trackProg.total} 题 · 全站 ${doneEx} / ${totalEx} 题`;
    const pct = totalEx > 0 ? Math.round((doneEx / totalEx) * 100) : 0;
    elProgressFill.style.width = `${pct}%`;

    renderTrackSwitcher();
  }

  // ---------- Lightweight Safe Markdown Renderer ----------

  function renderInlineMd(text) {
    let s = escapeHtml(text);
    const codeTokens = [];
    s = s.replace(/`([^`]+)`/g, (_, code) => {
      const idx = codeTokens.length;
      codeTokens.push(`<code>${code}</code>`);
      return `\u0000CODE${idx}\u0000`;
    });
    s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/(^|[^*])\*([^*]+)\*(?!\*)/g, '$1<em>$2</em>');
    s = s.replace(/\u0000CODE(\d+)\u0000/g, (_, idx) => codeTokens[Number(idx)]);
    return s;
  }

  function renderMarkdown(md) {
    if (!md) return '';
    const lines = String(md).replace(/\r\n/g, '\n').split('\n');
    const html = [];
    let i = 0;

    while (i < lines.length) {
      const line = lines[i];

      if (line.trim() === '') {
        i++;
        continue;
      }

      if (line.trim().startsWith('```')) {
        const codeLines = [];
        i++;
        while (i < lines.length && !lines[i].trim().startsWith('```')) {
          codeLines.push(lines[i]);
          i++;
        }
        if (i < lines.length) i++;
        html.push(`<pre><code>${escapeHtml(codeLines.join('\n'))}</code></pre>`);
        continue;
      }

      if (
        line.includes('|') &&
        i + 1 < lines.length &&
        /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$/.test(lines[i + 1])
      ) {
        const parseRow = (rowStr) =>
          rowStr
            .trim()
            .replace(/^\|/, '')
            .replace(/\|$/, '')
            .split('|')
            .map((c) => c.trim());

        const headers = parseRow(line);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].includes('|') && lines[i].trim() !== '') {
          rows.push(parseRow(lines[i]));
          i++;
        }
        let tableHtml = '<table><thead><tr>';
        headers.forEach((h) => {
          tableHtml += `<th>${renderInlineMd(h)}</th>`;
        });
        tableHtml += '</tr></thead><tbody>';
        rows.forEach((r) => {
          tableHtml += '<tr>';
          headers.forEach((_, colIdx) => {
            tableHtml += `<td>${renderInlineMd(r[colIdx] || '')}</td>`;
          });
          tableHtml += '</tr>';
        });
        tableHtml += '</tbody></table>';
        html.push(tableHtml);
        continue;
      }

      const hMatch = line.match(/^(#{1,4})\s+(.+)$/);
      if (hMatch) {
        const level = Math.min(hMatch[1].length + 1, 5);
        html.push(`<h${level}>${renderInlineMd(hMatch[2])}</h${level}>`);
        i++;
        continue;
      }

      if (line.trim().startsWith('>')) {
        const qLines = [];
        while (i < lines.length && lines[i].trim().startsWith('>')) {
          qLines.push(lines[i].trim().replace(/^>\s?/, ''));
          i++;
        }
        html.push(`<blockquote>${qLines.map(renderInlineMd).join('<br/>')}</blockquote>`);
        continue;
      }

      if (/^\s*[-*+]\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*[-*+]\s+/, ''));
          i++;
        }
        html.push(`<ul>${items.map((it) => `<li>${renderInlineMd(it)}</li>`).join('')}</ul>`);
        continue;
      }

      if (/^\s*\d+\.\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*\d+\.\s+/, ''));
          i++;
        }
        html.push(`<ol>${items.map((it) => `<li>${renderInlineMd(it)}</li>`).join('')}</ol>`);
        continue;
      }

      const pLines = [];
      while (
        i < lines.length &&
        lines[i].trim() !== '' &&
        !lines[i].trim().startsWith('```') &&
        !lines[i].trim().startsWith('>') &&
        !/^(#{1,4})\s+/.test(lines[i]) &&
        !/^\s*[-*+]\s+/.test(lines[i]) &&
        !/^\s*\d+\.\s+/.test(lines[i])
      ) {
        pLines.push(lines[i]);
        i++;
      }
      html.push(`<p>${pLines.map(renderInlineMd).join('<br/>')}</p>`);
    }

    return html.join('\n');
  }

  // ---------- Terminal Setup (xterm.js + Offline Fallback) ----------

  function initTerminal() {
    if (typeof window.Terminal === 'undefined') {
      state.useFallbackTerminal = true;
      elXtermContainer.classList.add('hidden');
      elFallbackTerminal.classList.remove('hidden');
      elTerminalModeTag.textContent = '轻量终端';

      elFallbackForm.addEventListener('submit', (e) => {
        e.preventDefault();
        const cmd = elFallbackInput.value;
        elFallbackInput.value = '';
        sendTerminalInput(cmd + '\n');
      });
      return;
    }

    const term = new window.Terminal({
      cursorBlink: true,
      fontSize: 14,
      lineHeight: 1.25,
      fontFamily: '"JetBrains Mono", "Cascadia Code", "Fira Code", Consolas, monospace',
      theme: {
        background: '#090d14',
        foreground: '#e5edf7',
        cursor: '#38bdf8',
        selectionBackground: 'rgba(56, 189, 248, 0.3)',
        black: '#1e293b',
        red: '#f87171',
        green: '#4ade80',
        yellow: '#fbbf24',
        blue: '#60a5fa',
        magenta: '#c084fc',
        cyan: '#22d3ee',
        white: '#f1f5f9',
      },
      scrollback: 3000,
    });

    if (window.FitAddon && window.FitAddon.FitAddon) {
      const fitAddon = new window.FitAddon.FitAddon();
      term.loadAddon(fitAddon);
      state.fitAddon = fitAddon;
    }

    term.open(elXtermContainer);
    state.term = term;

    term.onData((data) => {
      sendTerminalInput(data);
    });

    fitAndResizeTerminal();
    window.addEventListener('resize', () => {
      fitAndResizeTerminal();
    });
  }

  function fitAndResizeTerminal() {
    if (!state.term || !state.fitAddon) return;
    try {
      state.fitAddon.fit();
      if (state.wsConnected && state.term.cols && state.term.rows) {
        wsSend({ type: 'resize', cols: state.term.cols, rows: state.term.rows });
      }
    } catch {
      // Ignore fit errors during hidden layout transitions
    }
  }

  function writeToTerminal(text) {
    if (state.useFallbackTerminal) {
      elFallbackOutput.textContent += stripAnsi(text);
      if (elFallbackOutput.textContent.length > 60000) {
        elFallbackOutput.textContent = elFallbackOutput.textContent.slice(-50000);
      }
      elFallbackOutput.scrollTop = elFallbackOutput.scrollHeight;
    } else if (state.term) {
      state.term.write(text);
    }
  }

  function focusTerminal() {
    if (state.useFallbackTerminal) {
      elFallbackInput.focus();
    } else if (state.term) {
      state.term.focus();
    }
  }

  // ---------- WebSocket Connection ----------

  function setConnectionStatus(status) {
    elConnBadge.classList.remove('conn-connected', 'conn-connecting', 'conn-disconnected');
    if (status === 'connected') {
      elConnBadge.classList.add('conn-connected');
      elConnText.textContent = '已连接';
    } else if (status === 'connecting') {
      elConnBadge.classList.add('conn-connecting');
      elConnText.textContent = '连接中...';
    } else {
      elConnBadge.classList.add('conn-disconnected');
      elConnText.textContent = '重连中...';
    }
  }

  function wsSend(payload) {
    if (state.ws && state.ws.readyState === WebSocket.OPEN) {
      state.ws.send(JSON.stringify(payload));
      return true;
    }
    return false;
  }

  function sendTerminalInput(data) {
    if (!wsSend({ type: 'input', data })) {
      showToast('终端尚未连接，正在尝试重连...');
    }
  }

  function prepareLessonInTerminal(lessonId) {
    if (!lessonId) return;
    if (state.wsConnected) {
      wsSend({ type: 'prepare_lesson', lesson_id: lessonId });
      state.pendingPrepareLessonId = null;
    } else {
      state.pendingPrepareLessonId = lessonId;
    }
  }

  function prepareExerciseInTerminal(lessonId, exerciseId) {
    if (!lessonId || !exerciseId) return;
    if (state.wsConnected) {
      wsSend({ type: 'prepare_exercise', lesson_id: lessonId, exercise_id: exerciseId });
      state.pendingPrepareExercise = null;
    } else {
      state.pendingPrepareExercise = { lesson_id: lessonId, exercise_id: exerciseId };
    }
  }

  function connectWebSocket(isManual = false) {
    if (state.reconnectTimer) {
      clearTimeout(state.reconnectTimer);
      state.reconnectTimer = null;
    }
    if (state.ws) {
      try {
        state.ws.onclose = null;
        state.ws.close();
      } catch {
        // ignore
      }
      state.ws = null;
    }

    setConnectionStatus('connecting');
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${proto}//${window.location.host}/ws/terminal`;
    const ws = new WebSocket(wsUrl);
    state.ws = ws;

    ws.onopen = () => {
      state.wsConnected = true;
      state.reconnectAttempts = 0;
      setConnectionStatus('connected');
      fitAndResizeTerminal();

      const targetLesson = state.pendingPrepareLessonId || state.currentLessonId;
      if (targetLesson) {
        prepareLessonInTerminal(targetLesson);
      }
      if (state.pendingPrepareExercise) {
        const { lesson_id, exercise_id } = state.pendingPrepareExercise;
        setTimeout(() => prepareExerciseInTerminal(lesson_id, exercise_id), 250);
      }
      if (isManual) {
        showToast('终端已重新连接');
      }
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === 'output' && typeof msg.data === 'string') {
          writeToTerminal(msg.data);
        } else if (msg.type === 'ready' && msg.message) {
          showToast(msg.message, 1800);
        }
      } catch {
        if (typeof event.data === 'string') {
          writeToTerminal(event.data);
        }
      }
    };

    ws.onerror = () => {
      // onclose handles reconnect
    };

    ws.onclose = () => {
      state.wsConnected = false;
      setConnectionStatus('disconnected');
      state.reconnectAttempts++;
      const delay = Math.min(1000 * Math.pow(1.6, state.reconnectAttempts - 1), 8000);
      state.reconnectTimer = setTimeout(() => connectWebSocket(false), delay);
    };
  }

  // ---------- 3-Track Switcher & Sidebar Rendering ----------

  function renderTrackSwitcher() {
    if (!elTrackSwitcher) return;
    elTrackSwitcher.innerHTML = TRACKS.map((t) => {
      const prog = getTrackProgress(t.key);
      const isActive = state.currentTrack === t.key;
      const cls = ['track-tab', `track-${t.key}`];
      if (isActive) cls.push('active');
      return `
        <button class="${cls.join(' ')}" role="tab" aria-selected="${isActive}" data-track="${t.key}" title="${escapeHtml(t.tabLabel)} (${prog.done}/${prog.total} 题)">
          <span class="track-tab-name">${escapeHtml(t.tabLabel)}</span>
          <span class="track-tab-count">${prog.done}/${prog.total}</span>
        </button>
      `;
    }).join('');

    elTrackSwitcher.querySelectorAll('.track-tab').forEach((btn) => {
      btn.addEventListener('click', () => {
        const targetTrack = btn.getAttribute('data-track');
        if (targetTrack && targetTrack !== state.currentTrack) {
          selectTrack(targetTrack, true);
        }
      });
    });
  }

  function selectTrack(trackKey, prepareEnv = true) {
    const trackLessons = getTrackLessons(trackKey);
    if (trackLessons.length === 0) {
      showToast('该学习路径暂无课程');
      return;
    }

    state.currentTrack = trackKey;
    const savedId = state.lastLessonByTrack[trackKey];
    const targetLesson =
      (savedId && trackLessons.find((l) => l.id === savedId)) || trackLessons[0];

    saveNavigationState();
    updateProgressUI();
    selectLesson(targetLesson.id, prepareEnv);
  }

  function renderSidebar() {
    const trackLessons = getTrackLessons(state.currentTrack);
    if (!trackLessons.length) {
      elLessonNav.innerHTML = '<div class="loading-state">该阶段暂无课程数据</div>';
      return;
    }

    const groups = [];
    const groupMap = new Map();
    for (const lesson of trackLessons) {
      const mod = lesson.module || '课程列表';
      if (!groupMap.has(mod)) {
        const g = { module: mod, lessons: [] };
        groupMap.set(mod, g);
        groups.push(g);
      }
      groupMap.get(mod).lessons.push(lesson);
    }

    elLessonNav.innerHTML = groups
      .map((g) => {
        const itemsHtml = g.lessons
          .map((l) => {
            const isActive = l.id === state.currentLessonId;
            const prog = getLessonProgress(l);
            const classes = ['lesson-item'];
            if (isActive) classes.push('active');
            if (prog.allDone) classes.push('completed');
            const iconText = prog.allDone ? '✓' : String(l.order);

            let badgeClass = 'lesson-ex-badge';
            let badgeText = `${prog.done}/${prog.total}`;
            if (prog.allDone) {
              badgeClass += ' done';
              badgeText = `✓ ${prog.done}/${prog.total}`;
            } else if (prog.done > 0) {
              badgeClass += ' partial';
            }

            return `
              <button class="${classes.join(' ')}" data-lesson-id="${escapeHtml(l.id)}">
                <span class="lesson-status-icon">${escapeHtml(iconText)}</span>
                <span class="lesson-item-title">${escapeHtml(l.title)}</span>
                ${prog.total > 0 ? `<span class="${badgeClass}">${escapeHtml(badgeText)}</span>` : ''}
              </button>
            `;
          })
          .join('');
        return `
          <div class="module-group">
            <div class="module-title">${escapeHtml(g.module)}</div>
            ${itemsHtml}
          </div>
        `;
      })
      .join('');

    elLessonNav.querySelectorAll('.lesson-item').forEach((btn) => {
      btn.addEventListener('click', () => {
        const id = btn.getAttribute('data-lesson-id');
        selectLesson(id, true);
      });
    });
  }

  function renderExerciseSection(lesson, nextLesson) {
    const container = document.getElementById('exercise-card-host');
    if (!container) return;

    const exercises = getLessonExercises(lesson);
    if (exercises.length === 0) {
      container.innerHTML = '';
      return;
    }

    let exIdx = exercises.findIndex((e) => e.id === state.currentExerciseId);
    if (exIdx < 0) {
      exIdx = 0;
      state.currentExerciseId = exercises[0].id;
    }
    const ex = exercises[exIdx];
    const nextEx = exIdx < exercises.length - 1 ? exercises[exIdx + 1] : null;
    const isExPassed = state.completedExercises.has(ex.id);
    const diffMeta = getDifficultyMeta(ex.difficulty);
    const prog = getLessonProgress(lesson);
    const hasExSetup = Array.isArray(ex.setup_commands) && ex.setup_commands.length > 0;

    const pillsHtml = exercises
      .map((item, idx) => {
        const dm = getDifficultyMeta(item.difficulty);
        const passed = state.completedExercises.has(item.id);
        const active = item.id === ex.id;
        const cls = ['ex-pill'];
        if (active) cls.push('active');
        if (passed) cls.push('passed');
        return `
          <button class="${cls.join(' ')}" data-ex-id="${escapeHtml(item.id)}" title="${escapeHtml(item.title || `题 ${idx + 1}`)} (${escapeHtml(dm.label)})">
            <span class="diff-dot ${dm.dotClass}"></span>
            <span>题 ${idx + 1}</span>
            ${passed ? '<span>✓</span>' : ''}
          </button>
        `;
      })
      .join('');

    container.innerHTML = `
      <div class="exercise-card">
        <div class="exercise-top-row">
          <span class="exercise-badge">🎯 本课实战题库（已完成 ${prog.done} / ${prog.total} 题）</span>
          ${hasExSetup ? '<button id="btn-reprepare-ex" class="btn btn-xs btn-ghost" title="重新执行本题专属前置命令">🔄 重新准备本题环境</button>' : ''}
        </div>

        <div class="exercise-pills" role="tablist" aria-label="本课习题列表">
          ${pillsHtml}
        </div>

        <div class="exercise-detail-head">
          <div class="exercise-title-group">
            <h3 class="exercise-title">题 ${exIdx + 1}：${escapeHtml(ex.title || '实战练习')}</h3>
            <span class="diff-badge ${diffMeta.badgeClass}">${escapeHtml(diffMeta.label)}</span>
            ${isExPassed ? '<span class="meta-pill meta-pill-done">✓ 已通过</span>' : ''}
          </div>
        </div>

        <div class="exercise-prompt md-body">${renderMarkdown(ex.prompt)}</div>

        ${
          ex.expected
            ? `
              <div class="exercise-expected">
                <div class="exercise-expected-title">期望结果示例</div>
                <pre>${escapeHtml(ex.expected)}</pre>
              </div>
            `
            : ''
        }

        <div class="exercise-toolbar">
          <button id="btn-verify" class="btn btn-success">✓ 检查本题</button>
          ${ex.hint ? '<button id="btn-toggle-hint" class="btn btn-amber">💡 查看提示</button>' : ''}
          ${ex.solution ? '<button id="btn-toggle-solution" class="btn btn-ghost">🔑 查看参考答案</button>' : ''}
          ${
            nextEx
              ? `<button id="btn-next-ex" class="btn btn-primary" style="margin-left:auto;">下一题 →</button>`
              : nextLesson
                ? `<button id="btn-next-ex-lesson" class="btn btn-primary" style="margin-left:auto;">下一课 →</button>`
                : ''
          }
        </div>

        <div id="verify-result" class="verify-result hidden"></div>

        ${
          ex.hint
            ? `
              <div id="hint-box" class="collapsible-box hint-box hidden">
                <div class="md-body"><strong>💡 思路提示：</strong>${renderInlineMd(ex.hint)}</div>
              </div>
            `
            : ''
        }

        ${
          ex.solution
            ? `
              <div id="solution-box" class="collapsible-box hidden">
                <div class="solution-head">
                  <span>🔑 参考答案</span>
                  <div class="solution-actions">
                    <button id="btn-run-solution" class="btn btn-primary btn-xs">▶ 一键运行答案</button>
                    <button id="btn-fill-solution" class="btn btn-xs">📋 填入终端</button>
                  </div>
                </div>
                <pre class="solution-code">${escapeHtml(ex.solution)}</pre>
              </div>
            `
            : ''
        }
      </div>
    `;

    container.querySelectorAll('.ex-pill').forEach((pill) => {
      pill.addEventListener('click', () => {
        const targetExId = pill.getAttribute('data-ex-id');
        selectExercise(lesson, nextLesson, targetExId, true);
      });
    });

    const btnReprepareEx = document.getElementById('btn-reprepare-ex');
    if (btnReprepareEx) {
      btnReprepareEx.addEventListener('click', () => {
        prepareExerciseInTerminal(lesson.id, ex.id);
        focusTerminal();
        showToast(`已重新准备「题 ${exIdx + 1}」环境`);
      });
    }

    const btnVerify = document.getElementById('btn-verify');
    if (btnVerify) {
      btnVerify.addEventListener('click', () => verifyCurrentExercise(lesson, ex, nextEx, nextLesson));
    }

    const btnHint = document.getElementById('btn-toggle-hint');
    const hintBox = document.getElementById('hint-box');
    if (btnHint && hintBox) {
      btnHint.addEventListener('click', () => hintBox.classList.toggle('hidden'));
    }

    const btnSolution = document.getElementById('btn-toggle-solution');
    const solutionBox = document.getElementById('solution-box');
    if (btnSolution && solutionBox) {
      btnSolution.addEventListener('click', () => solutionBox.classList.toggle('hidden'));
    }

    const btnRunSolution = document.getElementById('btn-run-solution');
    if (btnRunSolution && ex.solution) {
      btnRunSolution.addEventListener('click', () => {
        sendTerminalInput(ex.solution + '\n');
        focusTerminal();
        showToast('已在终端运行参考答案，稍后点击“检查本题”即可验证');
      });
    }

    const btnFillSolution = document.getElementById('btn-fill-solution');
    if (btnFillSolution && ex.solution) {
      btnFillSolution.addEventListener('click', () => {
        sendTerminalInput(ex.solution);
        focusTerminal();
        showToast('已将参考答案填入终端，可编辑后按 Enter 执行');
      });
    }

    const btnNextEx = document.getElementById('btn-next-ex');
    if (btnNextEx && nextEx) {
      btnNextEx.addEventListener('click', () => selectExercise(lesson, nextLesson, nextEx.id, true));
    }
    const btnNextExLesson = document.getElementById('btn-next-ex-lesson');
    if (btnNextExLesson && nextLesson) {
      btnNextExLesson.addEventListener('click', () => selectLesson(nextLesson.id, true));
    }
  }

  function selectExercise(lesson, nextLesson, exerciseId, triggerSetup = true) {
    const exercises = getLessonExercises(lesson);
    const ex = exercises.find((e) => e.id === exerciseId);
    if (!ex) return;

    state.currentExerciseId = ex.id;
    renderExerciseSection(lesson, nextLesson);

    if (triggerSetup && Array.isArray(ex.setup_commands) && ex.setup_commands.length > 0) {
      prepareExerciseInTerminal(lesson.id, ex.id);
    }
  }

  function renderLesson(lesson) {
    const trackLessons = getTrackLessons(getLessonLevel(lesson));
    const idx = trackLessons.findIndex((l) => l.id === lesson.id);
    const prevLesson = idx > 0 ? trackLessons[idx - 1] : null;
    const nextLesson = idx >= 0 && idx < trackLessons.length - 1 ? trackLessons[idx + 1] : null;
    const prog = getLessonProgress(lesson);
    const trackMeta = getTrackMeta(getLessonLevel(lesson));

    const envBadges = Array.isArray(lesson.env_badges) ? lesson.env_badges : [];
    const sections = Array.isArray(lesson.sections) ? lesson.sections : [];
    const tryCommands = Array.isArray(lesson.try_commands) ? lesson.try_commands : [];

    const envBannerHtml = envBadges.length
      ? `
        <div class="env-banner">
          <div class="env-banner-title">
            <span>✨ 环境已自动就绪（已为你自动执行前置变量与目录准备，无需手打）</span>
          </div>
          <div class="env-badges">
            ${envBadges.map((b) => `<span class="env-badge">${escapeHtml(b)}</span>`).join('')}
          </div>
        </div>
      `
      : '';

    const sectionsHtml = sections
      .map(
        (sec) => `
          <article class="lesson-section">
            <h2>${escapeHtml(sec.heading)}</h2>
            <div class="md-body">${renderMarkdown(sec.body_md)}</div>
          </article>
        `
      )
      .join('');

    const tryHtml = tryCommands.length
      ? `
        <div class="block-heading">⚡ 动手试一试（点击直接发送到右侧真实终端）</div>
        <div class="try-list">
          ${tryCommands
            .map(
              (tc, i) => `
                <div class="try-card">
                  <div class="try-card-top">
                    <span class="try-label">${escapeHtml(tc.label || `示例 ${i + 1}`)}</span>
                    <div class="try-actions">
                      <button class="btn btn-primary btn-xs btn-run-try" data-try-idx="${i}">▶ 一键运行</button>
                      <button class="btn btn-xs btn-fill-try" data-try-idx="${i}">📋 填入终端</button>
                    </div>
                  </div>
                  <pre class="try-cmd">${escapeHtml(tc.cmd)}</pre>
                  ${tc.explain ? `<p class="try-explain">${renderInlineMd(tc.explain)}</p>` : ''}
                </div>
              `
            )
            .join('')}
        </div>
      `
      : '';

    const footerHtml = `
      <div class="lesson-footer">
        <button id="btn-prev-lesson" class="btn btn-ghost" ${prevLesson ? '' : 'disabled'}>
          ← ${prevLesson ? escapeHtml(prevLesson.title) : '已是本阶段第一课'}
        </button>
        <button id="btn-next-lesson" class="btn btn-primary" ${nextLesson ? '' : 'disabled'}>
          ${nextLesson ? `下一课：${escapeHtml(nextLesson.title)} →` : '已到本阶段最后一课 🎉'}
        </button>
      </div>
    `;

    elLessonContent.innerHTML = `
      <div class="lesson-header">
        <div class="lesson-meta">
          <span class="level-pill ${trackMeta.pillClass}">${escapeHtml(trackMeta.pillLabel)}</span>
          <span class="meta-pill">第 ${escapeHtml(lesson.order)} 课</span>
          <span class="meta-pill">${escapeHtml(lesson.module)}</span>
          ${lesson.estimated_minutes ? `<span class="meta-pill">⏱ 约 ${escapeHtml(lesson.estimated_minutes)} 分钟</span>` : ''}
          ${prog.allDone ? '<span class="meta-pill meta-pill-done">✓ 本课全部通过</span>' : `<span class="meta-pill">练习进度 ${prog.done}/${prog.total}</span>`}
        </div>
        <h1 class="lesson-title">${escapeHtml(lesson.title)}</h1>
        <p class="lesson-summary">${escapeHtml(lesson.summary || '')}</p>
      </div>
      ${envBannerHtml}
      ${sectionsHtml}
      ${tryHtml}
      <div id="exercise-card-host"></div>
      ${footerHtml}
    `;

    elLessonContent.querySelectorAll('.btn-run-try').forEach((btn) => {
      btn.addEventListener('click', () => {
        const i = Number(btn.getAttribute('data-try-idx'));
        const tc = tryCommands[i];
        if (tc && tc.cmd) {
          sendTerminalInput(tc.cmd + '\n');
          focusTerminal();
        }
      });
    });

    elLessonContent.querySelectorAll('.btn-fill-try').forEach((btn) => {
      btn.addEventListener('click', () => {
        const i = Number(btn.getAttribute('data-try-idx'));
        const tc = tryCommands[i];
        if (tc && tc.cmd) {
          sendTerminalInput(tc.cmd);
          focusTerminal();
          showToast('已填入终端，可直接编辑后按 Enter 运行');
        }
      });
    });

    renderExerciseSection(lesson, nextLesson);

    const btnPrev = document.getElementById('btn-prev-lesson');
    if (btnPrev && prevLesson) {
      btnPrev.addEventListener('click', () => selectLesson(prevLesson.id, true));
    }
    const btnNext = document.getElementById('btn-next-lesson');
    if (btnNext && nextLesson) {
      btnNext.addEventListener('click', () => selectLesson(nextLesson.id, true));
    }

    document.getElementById('lesson-pane').scrollTop = 0;
  }

  async function verifyCurrentExercise(lesson, ex, nextEx, nextLesson) {
    const btnVerify = document.getElementById('btn-verify');
    const resultEl = document.getElementById('verify-result');
    if (!btnVerify || !resultEl) return;

    btnVerify.disabled = true;
    btnVerify.textContent = '⏳ 正在校验...';

    try {
      const resp = await fetch('/api/verify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ lesson_id: lesson.id, exercise_id: ex.id }),
      });
      const data = await resp.json();

      if (data.passed) {
        state.completedExercises.add(ex.id);
        saveProgress();
        updateProgressUI();
        renderSidebar();
        renderExerciseSection(lesson, nextLesson);

        const freshResultEl = document.getElementById('verify-result');
        if (freshResultEl) {
          freshResultEl.classList.remove('hidden', 'verify-fail');
          freshResultEl.classList.add('verify-pass');
          freshResultEl.innerHTML = `
            <div class="verify-result-head">
              <span>🎉 恭喜！本题校验通过！</span>
              ${
                nextEx
                  ? `<button id="btn-pass-next-ex" class="btn btn-success btn-xs">下一题 →</button>`
                  : nextLesson
                    ? `<button id="btn-pass-next-lesson" class="btn btn-success btn-xs">本课全部完成，进入下一课 →</button>`
                    : ''
              }
            </div>
            ${data.output ? `<pre class="verify-output">${escapeHtml(data.output)}</pre>` : ''}
          `;
          const btnPassNextEx = document.getElementById('btn-pass-next-ex');
          if (btnPassNextEx && nextEx) {
            btnPassNextEx.addEventListener('click', () => selectExercise(lesson, nextLesson, nextEx.id, true));
          }
          const btnPassNextLesson = document.getElementById('btn-pass-next-lesson');
          if (btnPassNextLesson && nextLesson) {
            btnPassNextLesson.addEventListener('click', () => selectLesson(nextLesson.id, true));
          }
        }
        return;
      }

      resultEl.classList.remove('hidden', 'verify-pass');
      resultEl.classList.add('verify-fail');
      resultEl.innerHTML = `
        <div class="verify-result-head">
          <span>❌ 尚未通过，请检查终端输出后重试</span>
        </div>
        ${data.output ? `<pre class="verify-output">${escapeHtml(data.output)}</pre>` : ''}
        ${data.hint ? `<div style="margin-top:8px;font-size:12.5px;color:#fde68a;">💡 提示：${escapeHtml(data.hint)}</div>` : ''}
      `;
    } catch (err) {
      resultEl.classList.remove('hidden', 'verify-pass');
      resultEl.classList.add('verify-fail');
      resultEl.innerHTML = `
        <div class="verify-result-head"><span>⚠️ 校验请求失败</span></div>
        <pre class="verify-output">${escapeHtml(err.message || String(err))}</pre>
      `;
    } finally {
      const curBtn = document.getElementById('btn-verify');
      if (curBtn) {
        curBtn.disabled = false;
        curBtn.textContent = '✓ 检查本题';
      }
    }
  }

  function selectLesson(lessonId, prepareEnv = true) {
    const lesson = state.lessons.find((l) => l.id === lessonId);
    if (!lesson) return;

    const lv = getLessonLevel(lesson);
    state.currentTrack = lv;
    state.currentLessonId = lesson.id;
    state.lastLessonByTrack[lv] = lesson.id;

    const exercises = getLessonExercises(lesson);
    const firstUnpassed = exercises.find((e) => !state.completedExercises.has(e.id));
    const initialEx = firstUnpassed || exercises[0] || null;
    state.currentExerciseId = initialEx ? initialEx.id : null;

    saveNavigationState();
    updateProgressUI();
    renderSidebar();
    renderLesson(lesson);

    if (prepareEnv) {
      prepareLessonInTerminal(lesson.id);
      if (initialEx && Array.isArray(initialEx.setup_commands) && initialEx.setup_commands.length > 0) {
        setTimeout(() => prepareExerciseInTerminal(lesson.id, initialEx.id), 300);
      }
    }
  }

  // ---------- Split Pane Dragging ----------

  function initSplitResize() {
    let dragging = false;

    elSplitHandle.addEventListener('mousedown', (e) => {
      e.preventDefault();
      dragging = true;
      elSplitHandle.classList.add('dragging');
      document.body.style.cursor = 'col-resize';
    });

    window.addEventListener('mousemove', (e) => {
      if (!dragging) return;
      const totalWidth = window.innerWidth;
      const newTermWidth = Math.max(320, Math.min(totalWidth - 420, totalWidth - e.clientX));
      elTerminalPane.style.width = `${newTermWidth}px`;
      fitAndResizeTerminal();
    });

    window.addEventListener('mouseup', () => {
      if (!dragging) return;
      dragging = false;
      elSplitHandle.classList.remove('dragging');
      document.body.style.cursor = '';
      fitAndResizeTerminal();
    });
  }

  // ---------- Global Toolbar Event Listeners ----------

  function initToolbarEvents() {
    document.getElementById('btn-toggle-sidebar').addEventListener('click', () => {
      elSidebar.classList.toggle('collapsed');
      setTimeout(fitAndResizeTerminal, 220);
    });

    document.getElementById('btn-clear-progress').addEventListener('click', () => {
      if (state.completedExercises.size === 0) return;
      if (window.confirm('确定清空本地所有习题完成记录吗？')) {
        state.completedExercises.clear();
        saveProgress();
        updateProgressUI();
        renderSidebar();
        const cur = state.lessons.find((l) => l.id === state.currentLessonId);
        if (cur) renderLesson(cur);
        showToast('已重置学习进度');
      }
    });

    document.getElementById('btn-reset-lab').addEventListener('click', async () => {
      const btn = document.getElementById('btn-reset-lab');
      btn.disabled = true;
      try {
        await fetch('/api/init-lab', { method: 'POST' });
        if (state.currentLessonId) {
          prepareLessonInTerminal(state.currentLessonId);
        }
        showToast('已还原官方样本文件并重新注入本课环境（workspace 中你的文件已保留）', 3000);
      } catch {
        showToast('重置实验环境失败，请检查后端服务');
      } finally {
        btn.disabled = false;
      }
    });

    document.getElementById('btn-term-clear').addEventListener('click', () => {
      if (state.useFallbackTerminal) {
        elFallbackOutput.textContent = '';
      } else if (state.term) {
        state.term.clear();
      }
      sendTerminalInput('clear\n');
      focusTerminal();
    });

    document.getElementById('btn-term-reprepare').addEventListener('click', () => {
      if (state.currentLessonId) {
        prepareLessonInTerminal(state.currentLessonId);
        focusTerminal();
        showToast('已还原官方样本文件并重新注入本课环境（workspace 中你的文件已保留）', 3000);
      }
    });

    document.getElementById('btn-term-reconnect').addEventListener('click', () => {
      connectWebSocket(true);
    });

    if (elBtnLogout) {
      elBtnLogout.addEventListener('click', async () => {
        elBtnLogout.disabled = true;
        try {
          await fetch('/api/auth/logout', { method: 'POST' });
        } catch {
          // ignore network errors on logout
        }
        if (state.ws) {
          try {
            state.ws.onclose = null;
            state.ws.close();
          } catch {
            // ignore
          }
        }
        window.location.reload();
      });
    }
  }

  // ---------- Auth UI & Flow ----------

  function updateUserHeaderUI() {
    if (state.authenticated && state.user) {
      elUserChipName.textContent = `👤 ${state.user.username}`;
      elUserChip.classList.remove('hidden');
      if (elBtnClearProgress) elBtnClearProgress.classList.add('hidden');
    } else {
      elUserChip.classList.add('hidden');
      if (elBtnClearProgress) elBtnClearProgress.classList.remove('hidden');
    }
  }

  function setAuthMode(mode) {
    state.authMode = mode;
    const isRegister = mode === 'register';
    elAuthTabLogin.classList.toggle('active', !isRegister);
    elAuthTabLogin.setAttribute('aria-selected', String(!isRegister));
    elAuthTabRegister.classList.toggle('active', isRegister);
    elAuthTabRegister.setAttribute('aria-selected', String(isRegister));
    elAuthInviteWrap.classList.toggle('hidden', !isRegister);
    elAuthInviteCode.required = isRegister;
    elAuthPassword.autocomplete = isRegister ? 'new-password' : 'current-password';
    elAuthSubmitBtn.textContent = isRegister ? '注册并开启专属沙箱' : '登录并进入终端';
    elAuthError.classList.add('hidden');
    elAuthError.textContent = '';
  }

  function showAuthError(msg) {
    elAuthError.textContent = msg;
    elAuthError.classList.remove('hidden');
  }

  function initAuthModal() {
    elAuthTabLogin.addEventListener('click', () => setAuthMode('login'));
    elAuthTabRegister.addEventListener('click', () => setAuthMode('register'));

    elAuthForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      elAuthError.classList.add('hidden');
      elAuthSubmitBtn.disabled = true;

      const username = elAuthUsername.value.trim();
      const password = elAuthPassword.value;
      const invite_code = elAuthInviteCode.value.trim();
      const isRegister = state.authMode === 'register';
      const endpoint = isRegister ? '/api/auth/register' : '/api/auth/login';
      const body = isRegister ? { username, password, invite_code } : { username, password };

      try {
        const resp = await fetch(endpoint, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        });
        const data = await resp.json();
        if (!resp.ok || !data.ok) {
          showAuthError(data.error || (isRegister ? '注册失败，请检查输入信息' : '用户名或密码错误'));
          return;
        }

        state.authenticated = true;
        state.user = data.user || { username };
        state.completedExercises = new Set(Array.isArray(data.progress) ? data.progress : []);
        elAuthOverlay.classList.add('hidden');
        updateUserHeaderUI();
        showToast(isRegister ? `欢迎加入，${state.user.username}！专属 ~/lab 已就绪` : `欢迎回来，${state.user.username}！`);
        await startPlaygroundSession();
      } catch (err) {
        showAuthError(`请求失败：${err.message || String(err)}`);
      } finally {
        elAuthSubmitBtn.disabled = false;
      }
    });
  }

  async function startPlaygroundSession() {
    if (state.appStarted) return;
    state.appStarted = true;

    connectWebSocket(false);

    try {
      const resp = await fetch('/api/lessons');
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      state.lessons = Array.isArray(data.lessons) ? data.lessons : [];

      if (state.lessons.length > 0) {
        if (getTrackLessons(state.currentTrack).length === 0) {
          const firstNonEmpty = TRACKS.find((t) => getTrackLessons(t.key).length > 0);
          state.currentTrack = firstNonEmpty ? firstNonEmpty.key : 'intermediate';
        }
        selectTrack(state.currentTrack, true);
      } else {
        updateProgressUI();
        elLessonNav.innerHTML = '<div class="loading-state">未找到课程数据</div>';
        elLessonContent.innerHTML = '<div class="loading-state">课程目录为空，请检查后端数据文件。</div>';
      }
    } catch (err) {
      elLessonNav.innerHTML = '<div class="loading-state">加载失败</div>';
      elLessonContent.innerHTML = `
        <div class="loading-state">
          无法加载课程列表（${escapeHtml(err.message || err)}）。请确认 <code>server.py</code> 已运行。
        </div>
      `;
    }
  }

  // ---------- Bootstrap ----------

  async function bootstrap() {
    loadProgress();
    initTerminal();
    initSplitResize();
    initToolbarEvents();
    initAuthModal();

    // Check auth status BEFORE connecting WebSocket terminal
    try {
      const resp = await fetch('/api/auth/me');
      if (resp.ok) {
        const me = await resp.json();
        state.authRequired = Boolean(me.auth_required);
        state.authenticated = Boolean(me.authenticated);
        state.user = me.user || null;

        if (state.authenticated) {
          state.completedExercises = new Set(Array.isArray(me.progress) ? me.progress : []);
        }
        updateUserHeaderUI();

        if (state.authRequired && !state.authenticated) {
          setConnectionStatus('disconnected');
          elConnText.textContent = '待登录';
          setAuthMode('login');
          elAuthOverlay.classList.remove('hidden');
          elAuthUsername.focus();
          return;
        }
      }
    } catch {
      // Fallback to single-user local mode if /api/auth/me is unavailable
    }

    await startPlaygroundSession();
  }

  bootstrap();
})();
