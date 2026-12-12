(() => {
  // ------------------------------------------------------------------
  // Toast & API Helpers
  // ------------------------------------------------------------------
  const toastContainer = document.getElementById('toast-container');

  function toast(msg, type = 'success') {
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.textContent = msg;
    toastContainer.appendChild(el);
    setTimeout(() => el.remove(), 3200);
  }

  async function api(path, options = {}) {
    const opts = {
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
      ...options,
    };
    if (opts.body && typeof opts.body !== 'string') {
      opts.body = JSON.stringify(opts.body);
    }
    const res = await fetch(path, opts);
    const data = await res.json().catch(() => ({}));
    if (res.status === 401 && path !== '/api/login') {
      showLogin();
      throw new Error(data.error || 'Session expired. Please log in again.');
    }
    if (!res.ok) {
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    // If mutation returned updated state, apply immediately and push to TV tabs in <1ms
    if (opts.method && opts.method !== 'GET') {
      const nextState = data.state || (data.status && data.settings ? data : null);
      if (nextState) {
        if (typeof nextState.state_version === 'number') {
          lastStateVersion = nextState.state_version;
        }
        renderState(nextState);
        notifyOtherTabs(nextState);
      } else {
        notifyOtherTabs(null);
      }
    }
    return data;
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  // ------------------------------------------------------------------
  // DOM Elements
  // ------------------------------------------------------------------
  const loginView = document.getElementById('login-view');
  const dashboardView = document.getElementById('dashboard-view');
  const loginForm = document.getElementById('login-form');
  const loginError = document.getElementById('login-error');

  const dashStatusPill = document.getElementById('dash-status-pill');
  const liveCurrentText = document.getElementById('live-current-text');
  const metaActivePlayers = document.getElementById('meta-active-players');
  const metaRound = document.getElementById('meta-round');
  const metaCountdown = document.getElementById('meta-countdown');
  const adminCurseRow = document.getElementById('admin-curse-row');
  const adminCurseText = document.getElementById('admin-curse-text');
  const btnClearCurse = document.getElementById('btn-clear-curse');

  const btnStart = document.getElementById('btn-start');
  const btnPause = document.getElementById('btn-pause');
  const btnResume = document.getElementById('btn-resume');
  const btnTriggerNow = document.getElementById('btn-trigger-now');
  const btnTriggerEvent = document.getElementById('btn-trigger-event');
  const btnCloseVote = document.getElementById('btn-close-vote');
  const btnFinishRound = document.getElementById('btn-finish-round');
  const btnStop = document.getElementById('btn-stop');
  const btnLogout = document.getElementById('btn-logout');

  const tunnelStatusPill = document.getElementById('tunnel-status-pill');
  const tunnelVoteLink = document.getElementById('tunnel-vote-link');
  const btnCopyVoteLink = document.getElementById('btn-copy-vote-link');
  const tunnelErrorMsg = document.getElementById('tunnel-error-msg');
  const btnTunnelStart = document.getElementById('btn-tunnel-start');
  const btnTunnelStop = document.getElementById('btn-tunnel-stop');

  const tabPlayerCount = document.getElementById('tab-player-count');
  const tabEventCount = document.getElementById('tab-event-count');

  const addPlayerForm = document.getElementById('add-player-form');
  const playerInput = document.getElementById('player-input');
  const playersList = document.getElementById('players-list');
  const btnResetStats = document.getElementById('btn-reset-stats');

  const settingsForm = document.getElementById('settings-form');
  const setPartyTitle = document.getElementById('set-party-title');
  const fixedIntervalGroup = document.getElementById('fixed-interval-group');
  const randomIntervalGroup = document.getElementById('random-interval-group');
  const setFixedMin = document.getElementById('set-fixed-min');
  const setFixedSec = document.getElementById('set-fixed-sec');
  const setMinMin = document.getElementById('set-min-min');
  const setMinSec = document.getElementById('set-min-sec');
  const setMaxMin = document.getElementById('set-max-min');
  const setMaxSec = document.getElementById('set-max-sec');
  const setDisplayDuration = document.getElementById('set-display-duration');
  const setVoteDuration = document.getElementById('set-vote-duration');
  const setVoteResult = document.getElementById('set-vote-result');
  const setEventChance = document.getElementById('set-event-chance');

  const mgActivePanel = document.getElementById('mg-active-panel');
  const mgAdminTitle = document.getElementById('mg-admin-title');
  const mgAdminSummary = document.getElementById('mg-admin-summary');
  const mgAdminControls = document.getElementById('mg-admin-controls');
  const mgCatalogGrid = document.getElementById('mg-catalog-grid');
  const btnMgStop = document.getElementById('btn-mg-stop');
  const eventChanceVal = document.getElementById('event-chance-val');
  const setAvoidRepeat = document.getElementById('set-avoid-repeat');
  const setShowCountdown = document.getElementById('set-show-countdown');
  const setShowLeaderboard = document.getElementById('set-show-leaderboard');
  const setSoundEnabled = document.getElementById('set-sound-enabled');
  const setAutoTunnel = document.getElementById('set-auto-tunnel');

  const addEventForm = document.getElementById('add-event-form');
  const eventsList = document.getElementById('events-list');
  const historyList = document.getElementById('history-list');
  const credsForm = document.getElementById('creds-form');

  // ------------------------------------------------------------------
  // State & Zero-Socket Sync (BroadcastChannel + Versioned Polling)
  // ------------------------------------------------------------------
  let currentState = null;
  let serverOffsetSec = 0;
  let lastStateVersion = null;
  let pollTimer = null;
  let pollInFlight = false;
  let settingsInitialized = false;
  const syncChannel = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('sip_chaos_sync') : null;

  function notifyOtherTabs(stateObj) {
    if (!syncChannel) return;
    try {
      if (stateObj && typeof stateObj === 'object' && stateObj.status) {
        syncChannel.postMessage({ type: 'state', state: stateObj });
      } else {
        syncChannel.postMessage({ type: 'refresh' });
      }
    } catch (_) {}
  }

  function stopPolling() {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  async function pollState(force = false) {
    if (pollInFlight || dashboardView.classList.contains('hidden')) return;
    pollInFlight = true;
    try {
      const q = !force && lastStateVersion !== null ? `?since=${lastStateVersion}` : '';
      const res = await fetch(`/api/state${q}`, { cache: 'no-store' });
      if (!res.ok) return;
      const data = await res.json();
      if (data.unchanged) {
        if (typeof data.server_time === 'number') {
          serverOffsetSec = data.server_time - Date.now() / 1000;
        }
        return;
      }
      if (typeof data.state_version === 'number') {
        lastStateVersion = data.state_version;
      }
      renderState(data);
    } catch (_) {
    } finally {
      pollInFlight = false;
    }
  }

  function showLogin() {
    stopPolling();
    dashboardView.classList.add('hidden');
    loginView.classList.remove('hidden');
    document.getElementById('login-username').focus();
  }

  function showDashboard() {
    loginView.classList.add('hidden');
    dashboardView.classList.remove('hidden');
    stopPolling();
    pollTimer = setInterval(() => pollState(false), 900);
  }

  // ------------------------------------------------------------------
  // Auth
  // ------------------------------------------------------------------
  loginForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    loginError.classList.add('hidden');
    const username = document.getElementById('login-username').value;
    const password = document.getElementById('login-password').value;
    try {
      await api('/api/login', { method: 'POST', body: { username, password } });
      document.getElementById('login-password').value = '';
      settingsInitialized = false;
      showDashboard();
      const state = await api('/api/state');
      renderState(state);
      toast('Welcome back, host!');
    } catch (err) {
      loginError.textContent = err.message;
      loginError.classList.remove('hidden');
    }
  });

  btnLogout.addEventListener('click', async () => {
    try {
      await api('/api/logout', { method: 'POST' });
    } catch (_) {}
    showLogin();
  });

  // ------------------------------------------------------------------
  // Tabs
  // ------------------------------------------------------------------
  document.querySelectorAll('.tab').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.tab').forEach((t) => t.classList.remove('active'));
      document.querySelectorAll('.tab-panel').forEach((p) => p.classList.remove('active'));
      btn.classList.add('active');
      document.getElementById(btn.dataset.tab).classList.add('active');
    });
  });

  // ------------------------------------------------------------------
  // Live Controls
  // ------------------------------------------------------------------
  btnStart.addEventListener('click', async () => {
    try {
      await api('/api/game/start', { method: 'POST', body: { immediate: true } });
      toast('Party started! Let the chaos begin!');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  btnPause.addEventListener('click', async () => {
    try {
      await api('/api/game/pause', { method: 'POST' });
      toast('Game paused.');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  btnResume.addEventListener('click', async () => {
    try {
      await api('/api/game/resume', { method: 'POST' });
      toast('Game resumed!');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  btnStop.addEventListener('click', async () => {
    try {
      await api('/api/game/stop', { method: 'POST' });
      toast('Returned to lobby.');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  btnTriggerNow.addEventListener('click', async () => {
    try {
      await api('/api/game/trigger', { method: 'POST', body: {} });
      toast('Triggered next round!');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  btnTriggerEvent.addEventListener('click', async () => {
    try {
      await api('/api/game/trigger', { method: 'POST', body: { force_type: 'event' } });
      toast('Random event unleashed!');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  btnFinishRound.addEventListener('click', async () => {
    try {
      await api('/api/game/finish-round', { method: 'POST' });
      toast('Switched TV to waiting screen.');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  btnCloseVote.addEventListener('click', async () => {
    try {
      await api('/api/game/close-vote', { method: 'POST' });
      toast('Vote closed! Verdict displayed on TV!');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  btnTunnelStart.addEventListener('click', async () => {
    try {
      btnTunnelStart.disabled = true;
      btnTunnelStart.textContent = '⏳ Connecting...';
      await api('/api/tunnel/start', { method: 'POST', body: { provider: 'auto' } });
      toast('Starting public 4G/5G link — QR code will update in a few seconds!');
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      btnTunnelStart.disabled = false;
      btnTunnelStart.textContent = '🌐 Enable Public 4G/5G Link';
    }
  });

  btnTunnelStop.addEventListener('click', async () => {
    try {
      await api('/api/tunnel/stop', { method: 'POST' });
      toast('Public tunnel stopped.');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  btnCopyVoteLink.addEventListener('click', () => {
    const url = currentState?.vote_url;
    if (!url) return;
    navigator.clipboard?.writeText(url).then(
      () => toast('Voting link copied!'),
      () => toast(url)
    );
  });

  btnClearCurse.addEventListener('click', async () => {
    try {
      await api('/api/game/clear-curse', { method: 'POST' });
      toast('Curse lifted!');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  // ------------------------------------------------------------------
  // Players CRUD
  // ------------------------------------------------------------------
  addPlayerForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const raw = playerInput.value.trim();
    if (!raw) return;
    const names = raw
      .split(/[\n,]+/)
      .map((s) => s.trim())
      .filter(Boolean);
    if (names.length === 0) return;

    try {
      if (names.length === 1) {
        await api('/api/players', { method: 'POST', body: { name: names[0] } });
        toast(`Added ${names[0]}!`);
      } else {
        const res = await api('/api/players', { method: 'POST', body: { names } });
        toast(`Added ${res.added.length} players!`);
      }
      playerInput.value = '';
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  btnResetStats.addEventListener('click', async () => {
    if (!confirm('Reset all drink counters and round history?')) return;
    try {
      await api('/api/game/reset', { method: 'POST' });
      toast('Stats and history reset.');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  // ------------------------------------------------------------------
  // Settings Form
  // ------------------------------------------------------------------
  function syncIntervalModeUI() {
    const mode = document.querySelector('input[name="interval_mode"]:checked')?.value || 'fixed';
    fixedIntervalGroup.classList.toggle('hidden', mode !== 'fixed');
    randomIntervalGroup.classList.toggle('hidden', mode !== 'random');
  }

  document.querySelectorAll('input[name="interval_mode"]').forEach((r) => {
    r.addEventListener('change', syncIntervalModeUI);
  });

  setEventChance.addEventListener('input', () => {
    eventChanceVal.textContent = `${setEventChance.value}%`;
  });

  document.querySelectorAll('[data-preset-sec]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const total = parseInt(btn.dataset.presetSec, 10);
      setFixedMin.value = String(Math.floor(total / 60));
      setFixedSec.value = String(total % 60);
    });
  });

  document.querySelectorAll('[data-disp-sec]').forEach((btn) => {
    btn.addEventListener('click', () => {
      setDisplayDuration.value = String(parseInt(btn.dataset.dispSec, 10));
    });
  });

  document.querySelectorAll('[data-vote-sec]').forEach((btn) => {
    btn.addEventListener('click', () => {
      setVoteDuration.value = String(parseInt(btn.dataset.voteSec, 10));
    });
  });

  document.querySelectorAll('[data-vote-res]').forEach((btn) => {
    btn.addEventListener('click', () => {
      if (setVoteResult) setVoteResult.value = String(parseInt(btn.dataset.voteRes, 10));
    });
  });

  if (btnMgStop) {
    btnMgStop.addEventListener('click', async () => {
      try {
        await api('/api/minigame/stop', { method: 'POST' });
        toast('Returned TV to Sip & Chaos!');
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  settingsForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const mode = document.querySelector('input[name="interval_mode"]:checked')?.value || 'fixed';
    const fixedTotal = (parseInt(setFixedMin.value, 10) || 0) * 60 + (parseInt(setFixedSec.value, 10) || 0);
    const minTotal = (parseInt(setMinMin.value, 10) || 0) * 60 + (parseInt(setMinSec.value, 10) || 0);
    const maxTotal = (parseInt(setMaxMin.value, 10) || 0) * 60 + (parseInt(setMaxSec.value, 10) || 0);

    try {
      await api('/api/settings', {
        method: 'PUT',
        body: {
          party_title: setPartyTitle.value.trim() || 'SIP & CHAOS',
          interval_mode: mode,
          interval_seconds: Math.max(5, fixedTotal),
          interval_min_seconds: Math.max(5, minTotal),
          interval_max_seconds: Math.max(5, maxTotal),
          display_duration_seconds: Math.max(0, parseInt(setDisplayDuration.value, 10) || 0),
          vote_duration_seconds: Math.max(15, parseInt(setVoteDuration.value, 10) || 90),
          vote_result_seconds: Math.max(5, parseInt(setVoteResult?.value, 10) || 30),
          event_chance: parseInt(setEventChance.value, 10),
          avoid_back_to_back: setAvoidRepeat.checked,
          show_countdown: setShowCountdown.checked,
          show_leaderboard: setShowLeaderboard.checked,
          sound_enabled: setSoundEnabled.checked,
          auto_public_tunnel: setAutoTunnel.checked,
        },
      });
      toast('Settings saved & synced to TV!');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  // ------------------------------------------------------------------
  // Custom Events Form
  // ------------------------------------------------------------------
  document.querySelectorAll('.insert-token').forEach((btn) => {
    btn.addEventListener('click', () => {
      const ta = document.getElementById('evt-desc');
      ta.value = `${ta.value}${ta.value && !ta.value.endsWith(' ') ? ' ' : ''}${btn.dataset.token}`;
      ta.focus();
    });
  });

  addEventForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      await api('/api/events', {
        method: 'POST',
        body: {
          icon: document.getElementById('evt-icon').value.trim() || '🎲',
          title: document.getElementById('evt-title').value.trim(),
          category: document.getElementById('evt-category').value,
          description: document.getElementById('evt-desc').value.trim(),
          prep_seconds: parseInt(document.getElementById('evt-prep').value, 10) || 0,
          action_seconds: parseInt(document.getElementById('evt-action').value, 10) || 0,
        },
      });
      addEventForm.reset();
      document.getElementById('evt-icon').value = '🔥';
      document.getElementById('evt-prep').value = '0';
      document.getElementById('evt-action').value = '0';
      toast('Custom event added to the deck!');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  // ------------------------------------------------------------------
  // Credentials Form
  // ------------------------------------------------------------------
  credsForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      await api('/api/auth/credentials', {
        method: 'POST',
        body: {
          current_password: document.getElementById('cred-current').value,
          new_username: document.getElementById('cred-new-user').value.trim() || null,
          new_password: document.getElementById('cred-new-pass').value || null,
        },
      });
      credsForm.reset();
      toast('Admin login credentials updated!');
    } catch (err) {
      toast(err.message, 'error');
    }
  });

  // ------------------------------------------------------------------
  // Render State
  // ------------------------------------------------------------------
  function hydrateSettingsForm(s) {
    setPartyTitle.value = s.party_title || 'SIP & CHAOS';
    const modeRadio = document.querySelector(`input[name="interval_mode"][value="${s.interval_mode || 'fixed'}"]`);
    if (modeRadio) modeRadio.checked = true;
    syncIntervalModeUI();

    const fSec = s.interval_seconds ?? 180;
    setFixedMin.value = String(Math.floor(fSec / 60));
    setFixedSec.value = String(fSec % 60);

    const lo = s.interval_min_seconds ?? 120;
    setMinMin.value = String(Math.floor(lo / 60));
    setMinSec.value = String(lo % 60);

    const hi = s.interval_max_seconds ?? 300;
    setMaxMin.value = String(Math.floor(hi / 60));
    setMaxSec.value = String(hi % 60);

    setDisplayDuration.value = String(s.display_duration_seconds ?? 15);
    setVoteDuration.value = String(s.vote_duration_seconds ?? 90);
    if (setVoteResult) setVoteResult.value = String(s.vote_result_seconds ?? 30);
    setEventChance.value = String(s.event_chance ?? 40);
    eventChanceVal.textContent = `${s.event_chance ?? 40}%`;
    setAvoidRepeat.checked = s.avoid_back_to_back !== false;
    setShowCountdown.checked = s.show_countdown !== false;
    setShowLeaderboard.checked = Boolean(s.show_leaderboard);
    setSoundEnabled.checked = s.sound_enabled !== false;
    setAutoTunnel.checked = s.auto_public_tunnel !== false;
  }

  function renderState(state) {
    currentState = state;
    if (typeof state.server_time === 'number') {
      serverOffsetSec = state.server_time - Date.now() / 1000;
    }

    if (!settingsInitialized && state.settings) {
      hydrateSettingsForm(state.settings);
      settingsInitialized = true;
    }

    // Status Pill & Controls
    dashStatusPill.className = 'pill';
    if (state.status === 'running') {
      dashStatusPill.textContent = 'LIVE';
      dashStatusPill.classList.add('pill-running');
    } else if (state.status === 'paused') {
      dashStatusPill.textContent = 'PAUSED';
      dashStatusPill.classList.add('pill-paused');
    } else {
      dashStatusPill.textContent = 'LOBBY';
      dashStatusPill.classList.add('pill-idle');
    }

    btnStart.classList.toggle('hidden', state.status !== 'idle');
    btnPause.classList.toggle('hidden', state.status !== 'running');
    btnResume.classList.toggle('hidden', state.status !== 'paused');
    btnStop.classList.toggle('hidden', state.status === 'idle');
    btnFinishRound.classList.toggle('hidden', state.status === 'idle' || !state.current_round);
    const hasOpenVote = Boolean(state.current_round?.vote && state.current_round.vote.status === 'open');
    btnCloseVote.classList.toggle('hidden', !hasOpenVote);

    // Public Tunnel Status
    const t = state.tunnel || { status: 'off' };
    const voteUrl = state.vote_url || `${window.location.origin}/vote`;
    tunnelVoteLink.href = voteUrl;
    tunnelVoteLink.textContent = voteUrl;

    tunnelStatusPill.className = 'pill';
    if (t.status === 'connected' || t.status === 'manual') {
      tunnelStatusPill.textContent = t.auto_managed ? '4G/5G LIVE (AUTO-CLOSES)' : '4G/5G PUBLIC LIVE';
      tunnelStatusPill.classList.add('pill-running');
    } else if (t.status === 'starting') {
      tunnelStatusPill.textContent = 'CONNECTING...';
      tunnelStatusPill.classList.add('pill-paused');
    } else if (t.status === 'error') {
      tunnelStatusPill.textContent = 'TUNNEL ERROR';
      tunnelStatusPill.classList.add('pill-idle');
    } else {
      tunnelStatusPill.textContent =
        state.settings?.auto_public_tunnel !== false ? 'AUTO ON VOTE EVENTS' : 'LOCAL WI-FI ONLY';
      tunnelStatusPill.classList.add('pill-idle');
    }
    btnTunnelStart.classList.toggle('hidden', t.status === 'connected' || t.status === 'starting');
    btnTunnelStop.classList.toggle('hidden', t.status !== 'connected' && t.status !== 'starting');
    if (t.error) {
      tunnelErrorMsg.textContent = t.error;
      tunnelErrorMsg.classList.remove('hidden');
    } else {
      tunnelErrorMsg.classList.add('hidden');
    }

    // Live Summary
    if (state.status === 'idle') {
      liveCurrentText.textContent = 'Waiting in Lobby — Add players & hit Start!';
    } else if (state.current_round) {
      const r = state.current_round;
      liveCurrentText.textContent = `${r.icon || '🍺'} ${r.headline} — ${r.message}`;
    } else {
      liveCurrentText.textContent = 'Game running — waiting for first callout...';
    }

    metaActivePlayers.textContent = String(state.active_player_count || 0);
    metaRound.textContent = String(state.round_counter || 0);

    if (state.active_curse && state.status !== 'idle') {
      adminCurseRow.classList.remove('hidden');
      adminCurseText.textContent = state.active_curse.message;
    } else {
      adminCurseRow.classList.add('hidden');
    }

    // Render Players
    const players = state.players || [];
    tabPlayerCount.textContent = String(players.length);
    if (players.length === 0) {
      playersList.innerHTML = `<div class="empty-state">No players yet! Add your friends on the left to get started.</div>`;
    } else {
      playersList.innerHTML = players
        .map(
          (p) => `
          <div class="player-item ${p.active ? '' : 'benched'}">
            <div class="player-info">
              <span class="player-name">${escapeHtml(p.name)}</span>
              <span class="drink-badge">🍺 ${p.drinks || 0}</span>
              ${p.active ? '' : '<span class="muted-sm">(benched)</span>'}
            </div>
            <div class="player-actions">
              <button class="btn btn-xs btn-ghost js-force-player" data-id="${p.id}" title="Make ${escapeHtml(p.name)} drink now!">🍺</button>
              <button class="btn btn-xs btn-ghost js-toggle-player" data-id="${p.id}" data-active="${p.active ? '1' : '0'}">${p.active ? 'Bench' : 'Activate'}</button>
              <button class="btn btn-xs btn-danger-outline js-del-player" data-id="${p.id}" title="Remove player">✕</button>
            </div>
          </div>`
        )
        .join('');

      playersList.querySelectorAll('.js-force-player').forEach((btn) => {
        btn.addEventListener('click', async () => {
          try {
            await api('/api/game/trigger', {
              method: 'POST',
              body: { force_type: 'player', force_player_id: btn.dataset.id },
            });
            toast('Target locked! Drink triggered!');
          } catch (err) {
            toast(err.message, 'error');
          }
        });
      });

      playersList.querySelectorAll('.js-toggle-player').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const isActive = btn.dataset.active === '1';
          try {
            await api(`/api/players/${btn.dataset.id}`, {
              method: 'PATCH',
              body: { active: !isActive },
            });
          } catch (err) {
            toast(err.message, 'error');
          }
        });
      });

      playersList.querySelectorAll('.js-del-player').forEach((btn) => {
        btn.addEventListener('click', async () => {
          try {
            await api(`/api/players/${btn.dataset.id}`, { method: 'DELETE' });
          } catch (err) {
            toast(err.message, 'error');
          }
        });
      });
    }

    // Render Events
    const events = state.events || [];
    const enabledCount = events.filter((e) => e.enabled).length;
    tabEventCount.textContent = `${enabledCount}/${events.length}`;
    eventsList.innerHTML = events
      .map((ev) => {
        const timerText =
          ev.action_seconds > 0
            ? `<span class="timer-badge">⏱ ${ev.prep_seconds ? `${ev.prep_seconds}s prep + ` : ''}${ev.action_seconds}s timer</span>`
            : '';
        return `
        <div class="event-item ${ev.enabled ? '' : 'disabled'}">
          <div class="event-main">
            <div class="event-header">
              <span>${escapeHtml(ev.icon || '🎲')}</span>
              <span class="event-title">${escapeHtml(ev.title)}</span>
              <span class="cat-badge cat-${escapeHtml(ev.category)}">${escapeHtml(ev.category)}</span>
              ${timerText}
            </div>
            <div class="event-desc">${escapeHtml(ev.description)}</div>
          </div>
          <div class="event-actions">
            <button class="btn btn-xs btn-accent js-fire-event" data-id="${ev.id}" title="Trigger this event right now!">⚡</button>
            <input type="checkbox" class="js-toggle-event" data-id="${ev.id}" ${ev.enabled ? 'checked' : ''} title="Enable / Disable" />
            ${
              ev.builtin
                ? ''
                : `<button class="btn btn-xs btn-danger-outline js-del-event" data-id="${ev.id}" title="Delete custom event">✕</button>`
            }
          </div>
        </div>`;
      })
      .join('');

    eventsList.querySelectorAll('.js-fire-event').forEach((btn) => {
      btn.addEventListener('click', async () => {
        try {
          await api('/api/game/trigger', {
            method: 'POST',
            body: { force_event_id: btn.dataset.id },
          });
          toast('Event fired on TV!');
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    });

    eventsList.querySelectorAll('.js-toggle-event').forEach((cb) => {
      cb.addEventListener('change', async () => {
        try {
          await api(`/api/events/${cb.dataset.id}`, {
            method: 'PATCH',
            body: { enabled: cb.checked },
          });
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    });

    eventsList.querySelectorAll('.js-del-event').forEach((btn) => {
      btn.addEventListener('click', async () => {
        try {
          await api(`/api/events/${btn.dataset.id}`, { method: 'DELETE' });
          toast('Custom event deleted.');
        } catch (err) {
          toast(err.message, 'error');
        }
      });
    });

    // Render Mini-Games Catalog & Active Controller
    if (mgCatalogGrid) {
      const catalog = state.mini_games_catalog || [];
      const activeMg = state.active_minigame;
      mgCatalogGrid.innerHTML = catalog
        .map(
          (g) => `
          <div class="panel" style="background: var(--panel-alt);">
            <div class="row-between mb-sm">
              <h3>${escapeHtml(g.icon || '🎮')} ${escapeHtml(g.name)}</h3>
              <button class="btn btn-xs ${activeMg && activeMg.game_id === g.id ? 'btn-success' : 'btn-primary'} js-launch-mg" data-id="${escapeHtml(g.id)}">
                ${activeMg && activeMg.game_id === g.id ? '● Active' : '▶ Launch on TV'}
              </button>
            </div>
            <p class="muted-sm">${escapeHtml(g.description || '')}</p>
          </div>`
        )
        .join('');

      mgCatalogGrid.querySelectorAll('.js-launch-mg').forEach((btn) => {
        btn.addEventListener('click', async () => {
          try {
            await api('/api/minigame/start', { method: 'POST', body: { game_id: btn.dataset.id } });
            toast('Mini-game launched on TV!');
          } catch (err) {
            toast(err.message, 'error');
          }
        });
      });

      if (activeMg && mgActivePanel) {
        mgActivePanel.classList.remove('hidden');
        mgAdminTitle.textContent = `${activeMg.icon || '🎮'} ${activeMg.name}`;
        mgAdminSummary.textContent =
          activeMg.current_prompt ||
          activeMg.current_rule?.title ||
          activeMg.last_spin?.prompt ||
          activeMg.message ||
          'Live on TV!';

        const ACTION_BTNS = {
          higher_or_lower: [
            { label: '▲ Higher', action: 'guess', payload: { guess: 'higher' }, cls: 'btn-success' },
            { label: '= Same', action: 'guess', payload: { guess: 'same' }, cls: 'btn-accent' },
            { label: '▼ Lower', action: 'guess', payload: { guess: 'lower' }, cls: 'btn-warning' },
            { label: '💰 Cash Out', action: 'cash_out', payload: {}, cls: 'btn-primary' },
            { label: '➡ Next Turn', action: 'next_turn', payload: {}, cls: 'btn-ghost' },
            { label: '🔄 Reset Deck', action: 'reset', payload: {}, cls: 'btn-ghost' },
          ],
          kings_cup: [
            { label: '🃏 Draw Next Card', action: 'draw', payload: {}, cls: 'btn-primary btn-lg' },
            { label: '🔄 New Deck', action: 'reset', payload: {}, cls: 'btn-ghost' },
          ],
          never_have_i_ever: [
            { label: '➡ Next Confession', action: 'next', payload: {}, cls: 'btn-primary btn-lg' },
            { label: '🔥 Chaotic Only', action: 'set_vibe', payload: { vibe: 'chaotic' }, cls: 'btn-accent' },
            { label: '😎 Chill Only', action: 'set_vibe', payload: { vibe: 'chill' }, cls: 'btn-ghost' },
            { label: '🎲 All Vibes', action: 'set_vibe', payload: { vibe: 'all' }, cls: 'btn-ghost' },
          ],
          chaos_roulette: [
            { label: '🎡 SPIN THE WHEEL!', action: 'spin', payload: {}, cls: 'btn-accent btn-lg' },
            { label: '🔄 Reset Stats', action: 'reset', payload: {}, cls: 'btn-ghost' },
          ],
        };

        const defs = ACTION_BTNS[activeMg.game_id] || [];
        mgAdminControls.innerHTML = '';
        defs.forEach((d) => {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = `btn ${d.cls}`;
          b.textContent = d.label;
          b.addEventListener('click', async () => {
            try {
              await api('/api/minigame/action', {
                method: 'POST',
                body: { action: d.action, payload: d.payload },
              });
            } catch (err) {
              toast(err.message, 'error');
            }
          });
          mgAdminControls.appendChild(b);
        });
      } else if (mgActivePanel) {
        mgActivePanel.classList.add('hidden');
      }
    }

    // Render History
    const history = state.history || [];
    if (history.length === 0) {
      historyList.innerHTML = `<div class="empty-state">No rounds played yet tonight.</div>`;
    } else {
      historyList.innerHTML = history
        .map((h) => {
          const dt = h.triggered_at ? new Date(h.triggered_at * 1000).toLocaleTimeString() : '';
          return `
          <div class="history-item">
            <div class="history-top">
              <strong>Round #${h.round_number} • ${escapeHtml(h.type === 'event' ? h.title : 'Solo Drink')}</strong>
              <span>${dt}</span>
            </div>
            <div class="history-msg">${escapeHtml(h.icon || '🍺')} <strong>${escapeHtml(h.headline)}</strong> — ${escapeHtml(h.message)}</div>
          </div>`;
        })
        .join('');
    }
  }

  // Live countdown ticker in admin header
  function tickAdminCountdown() {
    if (currentState) {
      if (currentState.status === 'running' && currentState.next_trigger_at) {
        const now = Date.now() / 1000 + serverOffsetSec;
        const rem = Math.max(0, Math.ceil(currentState.next_trigger_at - now));
        const m = Math.floor(rem / 60);
        const s = rem % 60;
        metaCountdown.textContent = `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
      } else if (currentState.status === 'paused' && typeof currentState.remaining_seconds === 'number') {
        const rem = Math.max(0, Math.ceil(currentState.remaining_seconds));
        const m = Math.floor(rem / 60);
        const s = rem % 60;
        metaCountdown.textContent = `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')} (paused)`;
      } else {
        metaCountdown.textContent = '--:--';
      }
    }
    setTimeout(tickAdminCountdown, 250);
  }
  tickAdminCountdown();

  // ------------------------------------------------------------------
  // Boot Check
  // ------------------------------------------------------------------
  api('/api/me')
    .then(async (me) => {
      if (me.authenticated) {
        const state = await api('/api/state');
        renderState(state);
        showDashboard();
      } else {
        showLogin();
      }
    })
    .catch(() => showLogin());
})();
