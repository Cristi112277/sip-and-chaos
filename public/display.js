(() => {
  // ------------------------------------------------------------------
  // Web Audio Synthesizer (zero external audio files needed)
  // ------------------------------------------------------------------
  let audioCtx = null;
  let userSoundEnabled = false;

  function ensureAudio() {
    if (!audioCtx) {
      const AudioContextClass = window.AudioContext || window.webkitAudioContext;
      if (AudioContextClass) {
        audioCtx = new AudioContextClass();
      }
    }
    if (audioCtx && audioCtx.state === 'suspended') {
      audioCtx.resume();
    }
  }

  function canPlaySound() {
    return userSoundEnabled && latestState?.settings?.sound_enabled !== false;
  }

  function playTone(freq, duration, type = 'triangle', gainVal = 0.22, delay = 0) {
    if (!canPlaySound()) return;
    ensureAudio();
    if (!audioCtx) return;

    const now = audioCtx.currentTime + delay;
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);

    gain.gain.setValueAtTime(0.001, now);
    gain.gain.exponentialRampToValueAtTime(gainVal, now + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);

    osc.connect(gain);
    gain.connect(audioCtx.destination);
    osc.start(now);
    osc.stop(now + duration + 0.03);
  }

  function playSoloChime() {
    playTone(523.25, 0.22, 'triangle', 0.22, 0);
    playTone(659.25, 0.24, 'triangle', 0.22, 0.11);
    playTone(783.99, 0.45, 'triangle', 0.26, 0.22);
  }

  function playEventFanfare() {
    playTone(392.0, 0.18, 'sawtooth', 0.16, 0);
    playTone(523.25, 0.18, 'sawtooth', 0.18, 0.12);
    playTone(659.25, 0.18, 'sawtooth', 0.2, 0.24);
    playTone(783.99, 0.55, 'sawtooth', 0.22, 0.36);
  }

  function playTick(high = false) {
    playTone(high ? 980 : 640, 0.09, 'square', 0.14, 0);
  }

  function playBuzzer() {
    playTone(220, 0.55, 'sawtooth', 0.24, 0);
    playTone(164.8, 0.6, 'sawtooth', 0.24, 0.06);
  }

  // ------------------------------------------------------------------
  // Lightweight Confetti Engine
  // ------------------------------------------------------------------
  const canvas = document.getElementById('confetti-canvas');
  const ctx = canvas.getContext('2d');
  let particles = [];

  function resizeCanvas() {
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
  }
  window.addEventListener('resize', resizeCanvas);
  resizeCanvas();

  function burstConfetti(isEvent) {
    const colors = isEvent
      ? ['#ff4d4d', '#fbbf24', '#f472b6', '#38bdf8', '#34d399', '#ffffff']
      : ['#22d3ee', '#3b82f6', '#818cf8', '#f8fafc'];
    const count = isEvent ? 110 : 55;
    for (let i = 0; i < count; i++) {
      const angle = Math.random() * Math.PI * 2;
      const speed = 4 + Math.random() * 11;
      particles.push({
        x: canvas.width / 2,
        y: canvas.height * 0.42,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed - 4,
        size: 5 + Math.random() * 7,
        rot: Math.random() * Math.PI * 2,
        vrot: (Math.random() - 0.5) * 0.25,
        color: colors[Math.floor(Math.random() * colors.length)],
        alpha: 1,
      });
    }
  }

  function animateConfetti() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    for (let i = particles.length - 1; i >= 0; i--) {
      const p = particles[i];
      p.x += p.vx;
      p.y += p.vy;
      p.vy += 0.22;
      p.vx *= 0.985;
      p.rot += p.vrot;
      p.alpha -= 0.011;
      if (p.alpha <= 0 || p.y > canvas.height + 30) {
        particles.splice(i, 1);
        continue;
      }
      ctx.save();
      ctx.globalAlpha = p.alpha;
      ctx.translate(p.x, p.y);
      ctx.rotate(p.rot);
      ctx.fillStyle = p.color;
      ctx.fillRect(-p.size / 2, -p.size / 2, p.size, p.size * 0.6);
      ctx.restore();
    }
    requestAnimationFrame(animateConfetti);
  }
  animateConfetti();

  // ------------------------------------------------------------------
  // DOM Elements
  // ------------------------------------------------------------------
  const liveDot = document.getElementById('live-dot');
  const partyTitleEl = document.getElementById('party-title');
  const statusPill = document.getElementById('status-pill');
  const btnSound = document.getElementById('btn-sound');
  const soundIcon = document.getElementById('sound-icon');
  const soundLabel = document.getElementById('sound-label');
  const btnFullscreen = document.getElementById('btn-fullscreen');

  const curseBanner = document.getElementById('curse-banner');
  const curseIcon = document.getElementById('curse-icon');
  const curseText = document.getElementById('curse-text');

  const viewLobby = document.getElementById('view-lobby');
  const viewWaiting = document.getElementById('view-waiting');
  const viewRound = document.getElementById('view-round');
  const viewMinigame = document.getElementById('view-minigame');
  const mgBadge = document.getElementById('mg-badge');
  const mgSubbadge = document.getElementById('mg-subbadge');
  const mgStageBody = document.getElementById('mg-stage-body');

  const waitingEyebrow = document.getElementById('waiting-eyebrow');
  const waitingTitle = document.getElementById('waiting-title');
  const waitingTimerBig = document.getElementById('waiting-timer-big');
  const waitingSurpriseText = document.getElementById('waiting-surprise-text');
  const waitingLastRound = document.getElementById('waiting-last-round');
  const waitingLastIcon = document.getElementById('waiting-last-icon');
  const waitingLastText = document.getElementById('waiting-last-text');

  const lobbyPlayerCount = document.getElementById('lobby-player-count');
  const lobbyRoster = document.getElementById('lobby-roster');

  const roundTag = document.getElementById('round-tag');
  const categoryTag = document.getElementById('category-tag');
  const roundIcon = document.getElementById('round-icon');
  const roundSubtitle = document.getElementById('round-subtitle');
  const roundHeadline = document.getElementById('round-headline');
  const roundMessage = document.getElementById('round-message');

  const actionTimerBox = document.getElementById('action-timer-box');
  const actionPhaseLabel = document.getElementById('action-phase-label');
  const actionCountdownNum = document.getElementById('action-countdown-num');
  const actionBarFill = document.getElementById('action-bar-fill');
  const musicEq = document.getElementById('music-eq');
  const alertFlash = document.getElementById('alert-flash');

  const voteArena = document.getElementById('vote-arena');
  const tvVoteStatus = document.getElementById('tv-vote-status');
  const tvVoteCountdown = document.getElementById('tv-vote-countdown');
  const tvVoteTotal = document.getElementById('tv-vote-total');
  const tvVoteVerdict = document.getElementById('tv-vote-verdict');
  const tvVoteBars = document.getElementById('tv-vote-bars');
  const tvVoteQr = document.getElementById('tv-vote-qr');
  const tvVoteNetBadge = document.getElementById('tv-vote-net-badge');
  const tvVoteUrl = document.getElementById('tv-vote-url');

  const busArena = document.getElementById('bus-arena');
  const tvBusStatus = document.getElementById('tv-bus-status');
  const tvBusTimer = document.getElementById('tv-bus-timer');
  const tvBusSips = document.getElementById('tv-bus-sips');
  const tvBusPips = document.getElementById('tv-bus-pips');
  const tvBusCardSlot = document.getElementById('tv-bus-card-slot');
  const tvBusFeedback = document.getElementById('tv-bus-feedback');
  const tvBusQr = document.getElementById('tv-bus-qr');
  const tvBusNetBadge = document.getElementById('tv-bus-net-badge');
  const tvBusUrl = document.getElementById('tv-bus-url');

  const cornerQrDock = document.getElementById('corner-qr-dock');
  const dockQrImg = document.getElementById('dock-qr-img');
  const dockNetBadge = document.getElementById('dock-net-badge');
  const dockQrUrl = document.getElementById('dock-qr-url');

  const leaderboardStrip = document.getElementById('leaderboard-strip');
  const countdownWrap = document.getElementById('countdown-wrap');
  const countdownLabel = document.getElementById('countdown-label');
  const countdownTime = document.getElementById('countdown-time');
  const progressFill = document.getElementById('progress-fill');
  const surpriseWrap = document.getElementById('surprise-wrap');

  // ------------------------------------------------------------------
  // Controls
  // ------------------------------------------------------------------
  function updateSoundButton() {
    if (userSoundEnabled) {
      btnSound.classList.add('sound-on');
      soundIcon.textContent = '🔊';
      soundLabel.textContent = 'Sound On';
    } else {
      btnSound.classList.remove('sound-on');
      soundIcon.textContent = '🔇';
      soundLabel.textContent = 'Enable Sound';
    }
  }

  btnSound.addEventListener('click', () => {
    userSoundEnabled = !userSoundEnabled;
    if (userSoundEnabled) {
      ensureAudio();
      playTone(660, 0.14, 'triangle', 0.18);
    }
    updateSoundButton();
  });

  btnFullscreen.addEventListener('click', () => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  });

  // ------------------------------------------------------------------
  // State & Sync
  // ------------------------------------------------------------------
  let latestState = null;
  let serverOffsetSec = 0; // server_time - client_time
  let lastRoundId = null;
  let totalIntervalSec = 180;
  let lastBeepSecond = null;
  let playedBuzzerForRound = null;
  let currentVisualMode = 'lobby'; // 'lobby' | 'round' | 'waiting'

  function isRoundFinished(r, now) {
    if (!r) return true;
    if (typeof r.display_until === 'number' && now >= r.display_until) {
      return true;
    }
    return false;
  }

  function showWaitingView(state) {
    const switching = currentVisualMode !== 'waiting';
    currentVisualMode = 'waiting';
    setTheme('waiting');
    viewLobby.classList.add('hidden');
    viewRound.classList.add('hidden');
    viewRound.classList.remove('urgent-pulse');
    viewWaiting.classList.remove('hidden');

    if (switching) {
      viewWaiting.classList.remove('pop-in');
      void viewWaiting.offsetWidth;
      viewWaiting.classList.add('pop-in');
    }

    if (state.status === 'paused') {
      waitingEyebrow.textContent = 'PAUSED';
      waitingTitle.textContent = 'GAME ON HOLD';
    } else if (!state.current_round) {
      waitingEyebrow.textContent = 'GAME STARTED';
      waitingTitle.textContent = 'TURN UP THE MUSIC — FIRST CALLOUT SOON';
    } else {
      waitingEyebrow.textContent = `ROUND #${state.round_counter} COMPLETE`;
      waitingTitle.textContent = 'ENJOY THE MUSIC — NEXT UP IN';
    }

    const showCountdown = state.settings?.show_countdown !== false;
    waitingTimerBig.classList.toggle('hidden', !showCountdown);
    waitingSurpriseText.classList.toggle('hidden', showCountdown);

    if (state.current_round) {
      const r = state.current_round;
      waitingLastRound.classList.remove('hidden');
      waitingLastIcon.textContent = r.icon || '🍺';
      const summary =
        r.type === 'event'
          ? `${r.title}${r.target_players?.length ? ` (${r.target_players.join(', ')})` : ''}`
          : `${r.headline} took a drink`;
      waitingLastText.textContent = summary;
    } else {
      waitingLastRound.classList.add('hidden');
    }
  }

  function serverNow() {
    return Date.now() / 1000 + serverOffsetSec;
  }

  function formatMMSS(sec) {
    const s = Math.max(0, Math.ceil(sec));
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return `${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
  }

  const CATEGORY_LABELS = {
    solo: 'SOLO SHOT',
    music: 'MUSIC EVENT',
    vote: 'CROWD VOTE',
    bus: 'THE BUS',
    action: 'ACTION CHALLENGE',
    social: 'GROUP EVENT',
    duel: 'HEAD-TO-HEAD',
    curse: 'ACTIVE CURSE',
    chaos: 'CHAOS EVENT',
  };

  let lastQrUrl = '';
  let lastBusQrUrl = '';
  let playedVerdictForRound = null;
  let lastBusOutcomeKey = '';

  function syncQrWidgets(state) {
    const url = state.vote_url || `${window.location.origin}/vote`;
    const busUrl = state.bus_url || `${window.location.origin}/bus`;
    const isPublic = Boolean(state.is_public_vote_url);
    const tStatus = state.tunnel?.status || 'off';
    if (url !== lastQrUrl) {
      lastQrUrl = url;
      const qrSrc = `/api/qr.svg?url=${encodeURIComponent(url)}`;
      if (tvVoteQr) tvVoteQr.src = qrSrc;
      if (dockQrImg) dockQrImg.src = qrSrc;
    }
    if (busUrl !== lastBusQrUrl) {
      lastBusQrUrl = busUrl;
      if (tvBusQr) tvBusQr.src = `/api/qr.svg?url=${encodeURIComponent(busUrl)}`;
    }
    const shortUrl = url.replace(/^https?:\/\//, '');
    const shortBusUrl = busUrl.replace(/^https?:\/\//, '');
    if (tvVoteUrl) {
      tvVoteUrl.textContent = tStatus === 'starting' ? 'Opening 4G/5G link...' : shortUrl;
    }
    if (tvBusUrl) {
      tvBusUrl.textContent = tStatus === 'starting' ? 'Opening 4G/5G link...' : shortBusUrl;
    }
    if (dockQrUrl) dockQrUrl.textContent = shortUrl;

    const badgeText =
      tStatus === 'starting'
        ? '⏳ Opening 4G/5G...'
        : isPublic
        ? '🌐 4G/5G Ready'
        : '📶 Same Wi-Fi';
    [tvVoteNetBadge, tvBusNetBadge, dockNetBadge].forEach((el) => {
      if (!el) return;
      el.textContent = badgeText;
      el.classList.toggle('public', isPublic);
    });
  }

  function triggerRoomFlash() {
    if (!alertFlash) return;
    alertFlash.classList.remove('flash-go');
    void alertFlash.offsetWidth;
    alertFlash.classList.add('flash-go');
  }

  function setTheme(category) {
    document.body.className = `theme-${category || 'idle'}`;
  }

  let lastMinigameRenderKey = '';

  function renderPlayingCard(card) {
    if (!card) {
      return `<div class="playing-card back">🃏</div>`;
    }
    const sym = card.suit_symbol || card.suit || '';
    const isRed = sym === '♥' || sym === '♦' || card.color === 'red';
    return `
      <div class="playing-card ${isRed ? 'red' : ''}">
        <div class="card-rank">${escapeHtml(card.rank || '?')}</div>
        <div class="card-suit">${escapeHtml(sym)}</div>
      </div>`;
  }

  function renderMinigame(mg) {
    currentVisualMode = 'minigame';
    setTheme(mg.game_id === 'chaos_roulette' ? 'chaos' : mg.game_id === 'kings_cup' ? 'social' : mg.game_id === 'never_have_i_ever' ? 'duel' : 'music');
    viewLobby.classList.add('hidden');
    viewWaiting.classList.add('hidden');
    viewRound.classList.add('hidden');
    if (viewMinigame) viewMinigame.classList.remove('hidden');

    if (mgBadge) mgBadge.textContent = `${mg.icon || '🎮'} ${mg.name || 'MINI-GAME'}`;
    if (mgSubbadge) mgSubbadge.textContent = (mg.phase || 'LIVE').toUpperCase();

    const renderKey = JSON.stringify([mg.game_id, mg.phase, mg.current_card, mg.current_prompt, mg.spin_count, mg.cards_drawn, mg.cards_played, mg.message]);
    if (renderKey !== lastMinigameRenderKey && viewMinigame) {
      lastMinigameRenderKey = renderKey;
      viewMinigame.classList.remove('pop-in');
      void viewMinigame.offsetWidth;
      viewMinigame.classList.add('pop-in');
      playSoloChime();
    }

    if (!mgStageBody) return;
    if (mg.game_id === 'higher_or_lower') {
      const busUrl = latestState?.bus_url || `${window.location.origin}/bus`;
      const isPub = Boolean(latestState?.is_public_vote_url);
      const tStatus = latestState?.tunnel?.status || 'off';
      const qrSrc = `/api/qr.svg?url=${encodeURIComponent(busUrl)}`;
      const badgeTxt = tStatus === 'starting' ? '⏳ Opening 4G/5G...' : isPub ? '🌐 4G/5G Ready' : '📶 Same Wi-Fi';
      const target = mg.target_streak || 5;
      let pips = '';
      for (let i = 0; i < target; i++) {
        pips += `<div class="tv-pip ${i < (mg.streak || 0) ? 'filled' : ''}"></div>`;
      }
      const pName = mg.current_player?.name || 'Active Player';
      const remTime = mg.ends_at ? formatMMSS(Math.max(0, mg.ends_at - serverNow())) : '03:00';
      const fbCls =
        mg.last_outcome === 'escaped' ? 'win' : mg.last_outcome === 'correct' ? 'ok' : mg.last_outcome === 'wrong' || mg.last_outcome === 'mercy_cap' ? 'bad' : '';
      mgStageBody.innerHTML = `
        <div class="mg-player-pill">🚌 ${escapeHtml(pName)} IS ON THE BUS • ${mg.streak || 0}/${target} IN A ROW</div>
        <div class="bus-arena" style="width:100%; margin-top: 6px;">
          <div class="bus-main-col">
            <div class="vote-status-row">
              <span class="vote-status-pill ${mg.phase !== 'playing' ? 'closed' : ''}">${mg.phase === 'playing' ? '🚌 GUESS HIGHER OR LOWER' : '🏁 RIDE ENDED'}</span>
              <span class="vote-countdown" id="mg-bus-timer">${remTime}</span>
              <span class="vote-total">🍺 ${mg.total_sips || 0} / ${mg.max_sips || 30} sips • Next miss: ${mg.next_miss_sips || 1}</span>
            </div>
            <div class="tv-bus-pips">${pips}</div>
            <div class="bus-card-row">
              ${renderPlayingCard(mg.current_card)}
              <div class="tv-bus-feedback ${fbCls}">${escapeHtml(mg.message || 'Scan the QR & guess HIGHER or LOWER!')}</div>
            </div>
          </div>
          <div class="vote-qr-col">
            <img class="qr-img" src="${qrSrc}" alt="Scan to Play The Bus" />
            <div class="qr-caption">SCAN TO PLAY</div>
            <div class="net-badge ${isPub ? 'public' : ''}">${badgeTxt}</div>
            <div class="qr-url">${escapeHtml(tStatus === 'starting' ? 'Opening 4G/5G link...' : busUrl.replace(/^https?:\/\//, ''))}</div>
          </div>
        </div>
      `;
    } else if (mg.game_id === 'kings_cup') {
      const kings = Number(mg.kings_drawn || 0);
      const crowns = '👑'.repeat(kings) + '⚪'.repeat(Math.max(0, 4 - kings));
      const ruleTitle = mg.current_rule?.title || 'DRAW A CARD';
      const ruleDesc = mg.current_rule?.description || mg.message || 'Host draws the next card!';
      const drawerName = typeof mg.current_player === 'object' ? (mg.current_player?.name || 'Next Drawer') : (mg.current_player || 'Next Drawer');
      const thumbName = typeof mg.thumb_master === 'object' ? mg.thumb_master?.name : mg.thumb_master;
      mgStageBody.innerHTML = `
        <div class="mg-player-pill">👑 ${escapeHtml(drawerName)} • Kings: ${crowns} (${kings}/4)</div>
        ${renderPlayingCard(mg.current_card)}
        <h2 class="mg-prompt-big">${escapeHtml(ruleTitle)}</h2>
        <div class="mg-message-box">${escapeHtml(ruleDesc)}</div>
        <div class="mg-stats-row">
          <div class="mg-stat">🃏 Cards Left: ${mg.cards_remaining ?? 52}</div>
          ${thumbName ? `<div class="mg-stat">👍 Thumb Master: ${escapeHtml(thumbName)}</div>` : ''}
        </div>
      `;
    } else if (mg.game_id === 'never_have_i_ever') {
      mgStageBody.innerHTML = `
        <div class="mg-player-pill">🙊 ${escapeHtml((mg.current_vibe || mg.vibe_filter || 'ALL').toUpperCase())} • #${mg.prompts_seen || 0}</div>
        <h2 class="mg-prompt-big">${escapeHtml(mg.current_prompt || 'Ready for the first confession...')}</h2>
        <div class="mg-message-box">If you HAVE done it — take a sip! 🍺</div>
      `;
    } else if (mg.game_id === 'chaos_roulette') {
      const spin = mg.last_spin;
      const segs = mg.wheel_segments || [];
      const targetName = spin?.target_player?.name || '';
      mgStageBody.innerHTML = `
        ${targetName ? `<div class="mg-player-pill">🎯 TARGET: ${escapeHtml(targetName)}</div>` : ''}
        <div class="roulette-result-box">
          <div class="round-icon">${escapeHtml(spin?.icon || '🎡')}</div>
          <h2 class="mg-prompt-big">${escapeHtml(spin ? spin.label : 'READY TO SPIN!')}</h2>
          <div class="mg-message-box" style="margin: 12px auto 0;">${escapeHtml(spin?.message || mg.message || 'Hit Spin in Admin!')}</div>
        </div>
        <div class="roulette-slices">
          ${segs.map((s) => `<span class="roulette-slice ${spin && spin.segment_id === s.id ? 'active' : ''}">${escapeHtml(s.icon || '')} ${escapeHtml(s.label)}</span>`).join('')}
        </div>
      `;
    }
  }

  function renderState(state) {
    latestState = state;
    if (typeof state.server_time === 'number') {
      serverOffsetSec = state.server_time - Date.now() / 1000;
    }

    const title = state.settings?.party_title || 'SIP & CHAOS';
    partyTitleEl.textContent = title;
    document.title = `${title} — Party Display`;
    syncQrWidgets(state);

    // If a Mini-Game is active, show the dedicated Mini-Game stage!
    if (state.active_minigame) {
      statusPill.className = 'status-pill running';
      statusPill.textContent = 'MINI-GAME';
      curseBanner.classList.add('hidden');
      countdownWrap.classList.add('hidden');
      surpriseWrap.classList.add('hidden');
      if (cornerQrDock) cornerQrDock.classList.add('hidden');
      renderMinigame(state.active_minigame);
      return;
    }
    if (viewMinigame) viewMinigame.classList.add('hidden');

    // Status Pill
    statusPill.className = 'status-pill';
    if (state.status === 'running') {
      statusPill.textContent = 'LIVE';
      statusPill.classList.add('running');
    } else if (state.status === 'paused') {
      statusPill.textContent = 'PAUSED';
      statusPill.classList.add('paused');
    } else {
      statusPill.textContent = 'LOBBY';
    }

    // Active Curse Banner
    if (state.active_curse && state.status !== 'idle') {
      curseBanner.classList.remove('hidden');
      curseIcon.textContent = state.active_curse.icon || '🪞';
      curseText.textContent = state.active_curse.message || '';
    } else {
      curseBanner.classList.add('hidden');
    }

    // Estimate interval length for progress bar
    if (state.next_trigger_at && state.current_round?.triggered_at) {
      const span = state.next_trigger_at - state.current_round.triggered_at;
      if (span > 1) totalIntervalSec = span;
    } else if (state.settings?.interval_seconds) {
      totalIntervalSec = state.settings.interval_seconds;
    }

    // Switch main view
    const activePlayers = (state.players || []).filter((p) => p.active);
    const now = serverNow();
    if (state.status === 'idle') {
      currentVisualMode = 'lobby';
      setTheme('idle');
      viewLobby.classList.remove('hidden');
      viewWaiting.classList.add('hidden');
      viewRound.classList.add('hidden');

      lobbyPlayerCount.textContent = String(activePlayers.length);
      lobbyRoster.innerHTML = '';
      if (activePlayers.length === 0) {
        const empty = document.createElement('div');
        empty.className = 'player-chip empty';
        empty.textContent = 'No players added yet — open Admin to add your crew!';
        lobbyRoster.appendChild(empty);
      } else {
        activePlayers.forEach((p) => {
          const chip = document.createElement('div');
          chip.className = 'player-chip';
          chip.textContent = p.name;
          lobbyRoster.appendChild(chip);
        });
      }
      lastRoundId = null;
    } else if (!state.current_round || isRoundFinished(state.current_round, now)) {
      if (state.current_round && state.current_round.id !== lastRoundId) {
        lastRoundId = state.current_round.id;
      }
      showWaitingView(state);
    } else {
      const r = state.current_round;
      currentVisualMode = 'round';
      setTheme(r.category || 'solo');
      viewLobby.classList.add('hidden');
      viewWaiting.classList.add('hidden');
      viewRound.classList.remove('hidden');
      viewRound.classList.toggle('compact-arena', Boolean(r.vote || r.bus));

      roundTag.textContent = `ROUND #${r.round_number}`;
      categoryTag.textContent = CATEGORY_LABELS[r.category] || 'EVENT';
      roundIcon.textContent = r.icon || '🍺';
      roundSubtitle.textContent = r.subtitle || r.title || '';
      roundHeadline.textContent = r.headline || '';
      roundMessage.textContent = r.message || '';
      if (musicEq) {
        musicEq.classList.toggle('hidden', r.category !== 'music');
      }

      // Trigger reveal animation, room flash, confetti & sound only when a new round lands
      if (r.id !== lastRoundId) {
        lastRoundId = r.id;
        lastBeepSecond = null;
        playedBuzzerForRound = null;
        viewRound.classList.remove('pop-in');
        void viewRound.offsetWidth;
        viewRound.classList.add('pop-in');

        triggerRoomFlash();
        burstConfetti(r.type === 'event');
        if (r.type === 'event') {
          playEventFanfare();
        } else {
          playSoloChime();
        }
      }
    }

    if (cornerQrDock) {
      const showingVoteArena =
        currentVisualMode === 'round' &&
        Boolean(state.current_round && (state.current_round.vote || state.current_round.bus));
      const isAutoOnlyOff =
        state.settings?.auto_public_tunnel !== false && !state.is_public_vote_url;
      cornerQrDock.classList.toggle('hidden', showingVoteArena || isAutoOnlyOff);
    }

    // Render Live Bus Arena if current round is "GET ON THE BUS!"
    if (busArena && currentVisualMode === 'round' && state.current_round && state.current_round.bus) {
      const r = state.current_round;
      const b = r.bus;
      busArena.classList.remove('hidden');
      const isPlaying = b.status === 'playing';
      if (tvBusStatus) {
        tvBusStatus.textContent = isPlaying ? `🚌 ${b.player_name} — ${b.streak}/${b.target || 5} IN A ROW` : '🏁 BUS RIDE COMPLETE';
        tvBusStatus.classList.toggle('closed', !isPlaying);
      }
      if (tvBusSips) {
        const nm = b.next_miss_sips || 1;
        tvBusSips.textContent = `🍺 ${b.sips || 0} / ${b.max_sips || 30} sips • Next miss: ${nm} ${nm === 1 ? 'sip' : 'sips'}`;
      }
      if (tvBusPips) {
        const target = b.target || 5;
        let html = '';
        for (let i = 0; i < target; i++) {
          html += `<div class="tv-pip ${i < (b.streak || 0) ? 'filled' : ''}"></div>`;
        }
        tvBusPips.innerHTML = html;
      }
      if (tvBusCardSlot) {
        tvBusCardSlot.innerHTML = renderPlayingCard(b.current_card);
      }
      if (tvBusFeedback) {
        tvBusFeedback.textContent = b.status_text || '';
        tvBusFeedback.className = 'tv-bus-feedback';
        if (b.last_outcome === 'escaped') tvBusFeedback.classList.add('win');
        else if (b.last_outcome === 'correct') tvBusFeedback.classList.add('ok');
        else if (b.last_outcome === 'wrong' || b.last_outcome === 'mercy_cap') tvBusFeedback.classList.add('bad');
      }
      const outcomeKey = `${r.id}-${b.streak}-${b.sips}-${b.status}`;
      if (outcomeKey !== lastBusOutcomeKey && b.last_outcome) {
        lastBusOutcomeKey = outcomeKey;
        if (b.last_outcome === 'escaped') {
          burstConfetti(true);
          playEventFanfare();
        } else if (b.last_outcome === 'correct') {
          playSoloChime();
        } else if (b.last_outcome === 'wrong' || b.last_outcome === 'mercy_cap') {
          playBuzzer();
        }
      }
    } else if (busArena) {
      busArena.classList.add('hidden');
    }

    // Render Live Voting Arena if current round is a vote
    if (voteArena && currentVisualMode === 'round' && state.current_round && state.current_round.vote) {
      const r = state.current_round;
      const v = r.vote;
      voteArena.classList.remove('hidden');
      const isOpen = v.status === 'open';
      if (tvVoteStatus) {
        tvVoteStatus.textContent = isOpen ? '🗳️ VOTING OPEN' : '🏁 RESULTS IN!';
        tvVoteStatus.classList.toggle('closed', !isOpen);
      }
      const total = v.total_votes || 0;
      if (tvVoteTotal) tvVoteTotal.textContent = `${total} ${total === 1 ? 'vote' : 'votes'}`;

      if (!isOpen && v.result_text && tvVoteVerdict) {
        tvVoteVerdict.classList.remove('hidden');
        tvVoteVerdict.textContent = v.result_text;
        if (playedVerdictForRound !== r.id) {
          playedVerdictForRound = r.id;
          burstConfetti(true);
          playEventFanfare();
        }
      } else if (tvVoteVerdict) {
        tvVoteVerdict.classList.add('hidden');
      }

      const winners = new Set(v.winners || []);
      const sortedOpts = [...(v.options || [])].sort(
        (a, b) => ((v.counts && v.counts[b.id]) || 0) - ((v.counts && v.counts[a.id]) || 0)
      );
      if (tvVoteBars) {
        if (!tvVoteBars._scrollState || tvVoteBars._scrollState.roundId !== r.id) {
          tvVoteBars._scrollState = { roundId: r.id, pos: 0, pauseUntil: performance.now() + 1800, lastTs: performance.now() };
        }
        const savedPos = tvVoteBars._scrollState.pos || 0;
        tvVoteBars.innerHTML = sortedOpts
          .map((opt) => {
            const c = (v.counts && v.counts[opt.id]) || 0;
            const pct = total > 0 ? Math.round((c / total) * 100) : 0;
            const isWin = !isOpen && winners.has(opt.label);
            return `
              <div class="tv-bar-row ${isWin ? 'winner' : ''}">
                <div class="tv-bar-fill" style="width: ${pct}%"></div>
                <span class="tv-bar-name">${isWin ? '👑 ' : ''}${escapeHtml(opt.label)}</span>
                <span class="tv-bar-val">${c} (${pct}%)</span>
              </div>`;
          })
          .join('');
        tvVoteBars.scrollTop = savedPos;
      }
    } else if (voteArena) {
      voteArena.classList.add('hidden');
    }

    // Optional Leaderboard Strip
    if (state.settings?.show_leaderboard && activePlayers.length > 0 && state.status !== 'idle') {
      leaderboardStrip.classList.remove('hidden');
      const sorted = [...activePlayers].sort((a, b) => (b.drinks || 0) - (a.drinks || 0)).slice(0, 6);
      leaderboardStrip.innerHTML = sorted
        .map((p, idx) => {
          const medal = idx === 0 && p.drinks > 0 ? '👑 ' : '';
          return `<div class="lb-pill"><span>${medal}${escapeHtml(p.name)}</span><span class="lb-count">${p.drinks || 0} 🍺</span></div>`;
        })
        .join('');
    } else {
      leaderboardStrip.classList.add('hidden');
    }

    // Bottom countdown visibility
    if (state.status === 'idle') {
      countdownWrap.classList.add('hidden');
      surpriseWrap.classList.add('hidden');
    } else if (state.settings?.show_countdown === false) {
      countdownWrap.classList.add('hidden');
      surpriseWrap.classList.remove('hidden');
    } else {
      surpriseWrap.classList.add('hidden');
      countdownWrap.classList.remove('hidden');
    }
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  // ------------------------------------------------------------------
  // 60fps Timer & Action Countdown Ticker
  // ------------------------------------------------------------------
  function tickTimers() {
    if (latestState && latestState.status !== 'idle') {
      const now = serverNow();

      // 1. Next round countdown bar + big waiting countdown
      let formattedRem = '00:00';
      if (latestState.status === 'paused') {
        formattedRem = formatMMSS(latestState.remaining_seconds || 0);
        countdownLabel.textContent = 'GAME PAUSED';
        countdownTime.textContent = formattedRem;
        const pct = totalIntervalSec > 0 ? Math.min(100, Math.max(0, ((latestState.remaining_seconds || 0) / totalIntervalSec) * 100)) : 0;
        progressFill.style.width = `${pct}%`;
      } else if (latestState.next_trigger_at) {
        const rem = Math.max(0, latestState.next_trigger_at - now);
        formattedRem = formatMMSS(rem);
        countdownLabel.textContent = 'NEXT CALLOUT IN';
        countdownTime.textContent = formattedRem;
        const pct = totalIntervalSec > 0 ? Math.min(100, Math.max(0, (rem / totalIntervalSec) * 100)) : 0;
        progressFill.style.width = `${pct}%`;
      }
      waitingTimerBig.textContent = formattedRem;

      // 2. Auto-transition from active round card to Waiting Screen once event finishes
      const r = latestState.current_round;
      if (currentVisualMode === 'round' && isRoundFinished(r, now)) {
        showWaitingView(latestState);
        if (cornerQrDock) {
          const isAutoOnlyOff =
            latestState.settings?.auto_public_tunnel !== false && !latestState.is_public_vote_url;
          cornerQrDock.classList.toggle('hidden', isAutoOnlyOff);
        }
      }

      // 2b. Live voting & Bus countdowns
      if (currentVisualMode === 'round' && r && r.bus && tvBusTimer) {
        if (r.bus.status === 'playing' && r.bus.ends_at) {
          tvBusTimer.textContent = formatMMSS(Math.max(0, r.bus.ends_at - now));
        } else {
          tvBusTimer.textContent = 'DONE';
        }
      }
      if (currentVisualMode === 'minigame' && latestState.active_minigame?.game_id === 'higher_or_lower') {
        const mgTimerEl = document.getElementById('mg-bus-timer');
        const mg = latestState.active_minigame;
        if (mgTimerEl && mg.ends_at) {
          mgTimerEl.textContent = mg.phase === 'playing' ? formatMMSS(Math.max(0, mg.ends_at - now)) : 'DONE';
        }
      }
      if (currentVisualMode === 'round' && r && r.vote && tvVoteCountdown) {
        if (r.vote.status === 'open') {
          const rem = Math.max(0, r.vote.closes_at - now);
          tvVoteCountdown.textContent = formatMMSS(rem);
        } else if (typeof r.display_until === 'number') {
          const remRes = Math.max(0, Math.ceil(r.display_until - now));
          tvVoteCountdown.textContent = `RESULTS • ${remRes}s`;
        } else {
          tvVoteCountdown.textContent = 'CLOSED';
        }
      }

      // 2c. Slow auto-scroll on vote leaderboard when more voters/players than visible
      if (currentVisualMode === 'round' && r && r.vote && tvVoteBars) {
        const maxScroll = tvVoteBars.scrollHeight - tvVoteBars.clientHeight;
        if (maxScroll > 6) {
          if (!tvVoteBars._scrollState) {
            tvVoteBars._scrollState = { pos: 0, pauseUntil: performance.now() + 1800, lastTs: performance.now() };
          }
          const st = tvVoteBars._scrollState;
          const nowPerf = performance.now();
          const dt = Math.min(0.1, (nowPerf - st.lastTs) / 1000);
          st.lastTs = nowPerf;
          if (nowPerf >= st.pauseUntil) {
            st.pos += 24 * dt; // smooth 24 px/sec downward glide
            if (st.pos >= maxScroll) {
              st.pos = maxScroll;
              tvVoteBars.scrollTop = st.pos;
              st.pos = 0;
              st.pauseUntil = nowPerf + 2200; // pause at bottom before looping to top
            } else {
              tvVoteBars.scrollTop = st.pos;
            }
          }
        }
      }

      // 3. Timed Action Challenge (e.g., 3s prep -> 5s Touch Tag!)
      if (currentVisualMode === 'round' && r && r.action_seconds > 0 && r.action_start_at && r.action_end_at) {
        actionTimerBox.classList.remove('hidden');
        actionTimerBox.classList.remove('phase-prep', 'phase-active', 'phase-done');
        viewRound.classList.remove('urgent-pulse');

        if (now < r.action_start_at) {
          // Prep countdown
          const prepRem = Math.max(0, r.action_start_at - now);
          const secInt = Math.ceil(prepRem);
          actionTimerBox.classList.add('phase-prep');
          actionPhaseLabel.textContent = 'GET READY!';
          actionCountdownNum.textContent = String(secInt);
          const frac = r.prep_seconds > 0 ? (prepRem / r.prep_seconds) * 100 : 100;
          actionBarFill.style.width = `${Math.min(100, Math.max(0, frac))}%`;

          const beepKey = `prep-${r.id}-${secInt}`;
          if (lastBeepSecond !== beepKey) {
            lastBeepSecond = beepKey;
            playTick(false);
          }
        } else if (now < r.action_end_at) {
          // ACTIVE GO PHASE!
          const actRem = Math.max(0, r.action_end_at - now);
          const secInt = Math.ceil(actRem);
          actionTimerBox.classList.add('phase-active');
          viewRound.classList.add('urgent-pulse');
          actionPhaseLabel.textContent = 'GO! GO! GO!';
          actionCountdownNum.textContent = `${actRem.toFixed(1)}s`;
          const frac = (actRem / r.action_seconds) * 100;
          actionBarFill.style.width = `${Math.min(100, Math.max(0, frac))}%`;

          const beepKey = `act-${r.id}-${secInt}`;
          if (lastBeepSecond !== beepKey) {
            lastBeepSecond = beepKey;
            playTick(true);
          }
        } else {
          // Finished
          actionTimerBox.classList.add('phase-done');
          actionPhaseLabel.textContent = "TIME'S UP! DRINK!";
          actionCountdownNum.textContent = '0.0s';
          actionBarFill.style.width = '0%';

          if (playedBuzzerForRound !== r.id && now - r.action_end_at < 3.0) {
            playedBuzzerForRound = r.id;
            playBuzzer();
          }
        }
      } else {
        actionTimerBox.classList.add('hidden');
        viewRound.classList.remove('urgent-pulse');
      }
    }

    requestAnimationFrame(tickTimers);
  }
  requestAnimationFrame(tickTimers);

  // ------------------------------------------------------------------
  // Live Sync via BroadcastChannel + Lightweight Versioned Polling
  // (Uses 0 persistent HTTP sockets so Chrome never hits the 6-tab cap!)
  // ------------------------------------------------------------------
  let lastStateVersion = null;
  let pollInFlight = false;
  const syncChannel = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('sip_chaos_sync') : null;

  if (syncChannel) {
    syncChannel.onmessage = (ev) => {
      if (ev.data && ev.data.type === 'state' && ev.data.state) {
        if (typeof ev.data.state.state_version === 'number') {
          lastStateVersion = ev.data.state.state_version;
        }
        liveDot.classList.add('connected');
        renderState(ev.data.state);
      } else if (ev.data && ev.data.type === 'refresh') {
        pollState(true);
      }
    };
  }

  async function pollState(force = false) {
    if (pollInFlight) return;
    pollInFlight = true;
    try {
      const q = !force && lastStateVersion !== null ? `?since=${lastStateVersion}` : '';
      const res = await fetch(`/api/state${q}`, { cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const data = await res.json();
      liveDot.classList.add('connected');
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
      liveDot.classList.remove('connected');
    } finally {
      pollInFlight = false;
    }
  }

  pollState(true);
  setInterval(() => pollState(false), 750);
})();
