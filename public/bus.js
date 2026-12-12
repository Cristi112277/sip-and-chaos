(() => {
  const connDot = document.getElementById('conn-dot');
  const timerPill = document.getElementById('bus-timer-pill');
  const viewStandby = document.getElementById('view-standby');
  const viewBus = document.getElementById('view-bus');
  const riderPill = document.getElementById('rider-pill');
  const busPips = document.getElementById('bus-pips');
  const busStreakLabel = document.getElementById('bus-streak-label');
  const busCardSlot = document.getElementById('bus-card-slot');
  const busFeedback = document.getElementById('bus-feedback');
  const busButtons = document.getElementById('bus-buttons');
  const btnHigher = document.getElementById('btn-higher');
  const btnEqual = document.getElementById('btn-equal');
  const btnLower = document.getElementById('btn-lower');
  const busSips = document.getElementById('bus-sips');
  const busNextMiss = document.getElementById('bus-next-miss');

  let latestState = null;
  let serverOffsetSec = 0;
  let lastStateVersion = null;
  let lastCardKey = '';
  let pollInFlight = false;
  let busy = false;

  function serverNow() {
    return Date.now() / 1000 + serverOffsetSec;
  }

  function formatMMSS(sec) {
    const s = Math.max(0, Math.ceil(sec));
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return `${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function extractBus(state) {
    if (!state) return null;
    // Mini-game "The Bus" takes priority if active
    const mg = state.active_minigame;
    if (mg && mg.game_id === 'higher_or_lower') {
      return {
        status: mg.phase === 'playing' ? 'playing' : mg.phase,
        player_name: mg.current_player?.name || 'Player',
        target: mg.target_streak || 5,
        streak: mg.streak || 0,
        sips: mg.total_sips || 0,
        max_sips: mg.max_sips || 30,
        next_miss_sips: mg.next_miss_sips || 1,
        ends_at: mg.ends_at || null,
        current_card: mg.current_card,
        last_outcome: mg.last_outcome,
        status_text: mg.message || '',
      };
    }
    const r = state.current_round;
    if (state.status !== 'idle' && r && r.bus) {
      const expired = typeof r.display_until === 'number' && serverNow() >= r.display_until;
      if (!expired) {
        return {
          status: r.bus.status,
          player_name: r.bus.player_name || 'Player',
          target: r.bus.target || 5,
          streak: r.bus.streak || 0,
          sips: r.bus.sips || 0,
          max_sips: r.bus.max_sips || 30,
          next_miss_sips: r.bus.next_miss_sips || 1,
          ends_at: r.bus.ends_at || null,
          current_card: r.bus.current_card,
          last_outcome: r.bus.last_outcome,
          status_text: r.bus.status_text || '',
        };
      }
    }
    return null;
  }

  function renderState(state) {
    latestState = state;
    if (typeof state.server_time === 'number') {
      serverOffsetSec = state.server_time - Date.now() / 1000;
    }

    const bus = extractBus(state);
    if (!bus) {
      viewBus.classList.add('hidden');
      viewStandby.classList.remove('hidden');
      timerPill.textContent = 'STANDBY';
      return;
    }

    viewStandby.classList.add('hidden');
    viewBus.classList.remove('hidden');

    const isPlaying = bus.status === 'playing';
    riderPill.textContent = isPlaying
      ? `🚌 ${bus.player_name} IS ON THE BUS`
      : `🏁 ${bus.player_name} FINISHED THE BUS`;

    // 5-Step Progress Pips
    const target = bus.target || 5;
    let pipsHtml = '';
    for (let i = 0; i < target; i++) {
      pipsHtml += `<div class="pip ${i < bus.streak ? 'filled' : ''}"></div>`;
    }
    busPips.innerHTML = pipsHtml;
    busStreakLabel.textContent = `${bus.streak} / ${target} IN A ROW`;

    // Card (only re-animate when card changes)
    const c = bus.current_card;
    const sym = c ? (c.suit_symbol || c.suit || '') : '';
    const cardKey = c ? `${c.rank}${sym}-${bus.streak}-${bus.sips}` : 'none';
    if (cardKey !== lastCardKey) {
      lastCardKey = cardKey;
      if (c) {
        const isRed = sym === '♥' || sym === '♦' || c.color === 'red';
        busCardSlot.innerHTML = `
          <div class="playing-card ${isRed ? 'red' : ''}">
            <div class="rank">${escapeHtml(c.rank)}</div>
            <div class="suit">${escapeHtml(sym)}</div>
          </div>`;
      }
    }

    // Feedback box
    busFeedback.textContent = bus.status_text || 'Guess HIGHER or LOWER!';
    busFeedback.className = 'feedback-box';
    if (bus.last_outcome === 'escaped') busFeedback.classList.add('win');
    else if (bus.last_outcome === 'correct') busFeedback.classList.add('ok');
    else if (bus.last_outcome === 'wrong' || bus.last_outcome === 'mercy_cap') busFeedback.classList.add('bad');

    btnHigher.disabled = !isPlaying || busy;
    if (btnEqual) btnEqual.disabled = !isPlaying || busy;
    btnLower.disabled = !isPlaying || busy;
    busButtons.classList.toggle('hidden', !isPlaying);

    busSips.textContent = `${bus.sips} / ${bus.max_sips}`;
    const nm = bus.next_miss_sips || 1;
    busNextMiss.textContent = `${nm} ${nm === 1 ? 'sip' : 'sips'}`;
  }

  async function sendGuess(choice) {
    if (busy) return;
    busy = true;
    btnHigher.disabled = true;
    if (btnEqual) btnEqual.disabled = true;
    btnLower.disabled = true;
    try {
      const res = await fetch('/api/bus/guess', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ choice }),
      });
      const data = await res.json();
      if (res.ok && data.state) {
        if (typeof data.state.state_version === 'number') {
          lastStateVersion = data.state.state_version;
        }
        if (navigator.vibrate) {
          try { navigator.vibrate(40); } catch (_) {}
        }
        renderState(data.state);
      }
    } catch (_) {
    } finally {
      busy = false;
      if (latestState) renderState(latestState);
    }
  }

  btnHigher.addEventListener('click', () => sendGuess('higher'));
  if (btnEqual) btnEqual.addEventListener('click', () => sendGuess('equal'));
  btnLower.addEventListener('click', () => sendGuess('lower'));

  function tick() {
    const bus = extractBus(latestState);
    if (bus && bus.status === 'playing' && bus.ends_at) {
      const rem = Math.max(0, bus.ends_at - serverNow());
      timerPill.textContent = formatMMSS(rem);
    } else if (bus) {
      timerPill.textContent = 'DONE';
    }
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);

  async function pollState(force = false) {
    if (pollInFlight) return;
    pollInFlight = true;
    try {
      const q = !force && lastStateVersion !== null ? `?since=${lastStateVersion}` : '';
      const res = await fetch(`/api/state${q}`, { cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const data = await res.json();
      connDot.classList.add('ok');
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
      connDot.classList.remove('ok');
    } finally {
      pollInFlight = false;
    }
  }

  pollState(true);
  setInterval(() => pollState(false), 600);
})();
