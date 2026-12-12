(() => {
  // Persistent unique voter ID per phone browser (1 vote per round)
  let voterId = localStorage.getItem('dg_voter_id');
  if (!voterId) {
    voterId = 'v-' + Math.random().toString(36).slice(2) + Date.now().toString(36);
    localStorage.setItem('dg_voter_id', voterId);
  }

  const connDot = document.getElementById('conn-dot');
  const partyTitleEl = document.getElementById('vote-party-title');
  const viewStandby = document.getElementById('view-standby');
  const standbyTitle = document.getElementById('standby-title');
  const standbyNowCard = document.getElementById('standby-now-card');
  const standbyNowText = document.getElementById('standby-now-text');

  const viewPoll = document.getElementById('view-poll');
  const pollBadge = document.getElementById('poll-badge');
  const pollTimer = document.getElementById('poll-timer');
  const pollIcon = document.getElementById('poll-icon');
  const pollTitle = document.getElementById('poll-title');
  const pollPrompt = document.getElementById('poll-prompt');
  const pollTimeFill = document.getElementById('poll-time-fill');
  const pollVerdict = document.getElementById('poll-verdict');
  const pollOptions = document.getElementById('poll-options');
  const pollStatusNote = document.getElementById('poll-status-note');
  const pollTotal = document.getElementById('poll-total');

  let latestState = null;
  let serverOffsetSec = 0;
  let lastVoteRoundId = null;
  const myChoiceByRound = {};

  function serverNow() {
    return Date.now() / 1000 + serverOffsetSec;
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  async function submitVote(roundId, optionId) {
    myChoiceByRound[roundId] = optionId;
    if (latestState) renderState(latestState);
    try {
      const res = await fetch('/api/vote', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ voter_id: voterId, option_id: optionId }),
      });
      const data = await res.json();
      if (res.ok && data.state) {
        renderState(data.state);
      }
    } catch (_) {}
  }

  function renderState(state) {
    latestState = state;
    if (typeof state.server_time === 'number') {
      serverOffsetSec = state.server_time - Date.now() / 1000;
    }

    const title = state.settings?.party_title || 'SIP & CHAOS';
    partyTitleEl.textContent = title;

    const r = state.current_round;
    const now = serverNow();
    const vote = r && r.vote ? r.vote : null;
    const roundExpired = r && typeof r.display_until === 'number' && now >= r.display_until;

    if (state.status !== 'idle' && vote && !roundExpired) {
      viewStandby.classList.add('hidden');
      viewPoll.classList.remove('hidden');

      if (r.id !== lastVoteRoundId) {
        lastVoteRoundId = r.id;
        if (navigator.vibrate) {
          try { navigator.vibrate([120, 70, 140]); } catch (_) {}
        }
      }

      const isOpen = vote.status === 'open';
      pollBadge.className = `poll-badge ${isOpen ? 'open' : 'closed'}`;
      pollBadge.textContent = isOpen ? '🗳️ VOTE OPEN' : '🏁 RESULTS IN';
      pollIcon.textContent = r.icon || '🗳️';
      pollTitle.textContent = r.title || 'CROWD VOTE';
      pollPrompt.textContent = r.message || '';

      if (!isOpen && vote.result_text) {
        pollVerdict.classList.remove('hidden');
        pollVerdict.textContent = vote.result_text;
      } else {
        pollVerdict.classList.add('hidden');
      }

      const total = vote.total_votes || 0;
      pollTotal.textContent = `${total} ${total === 1 ? 'vote' : 'votes'}`;
      pollStatusNote.textContent = isOpen
        ? (myChoiceByRound[r.id] ? 'Vote counted! Tap another to switch.' : 'Tap an option to cast your vote!')
        : 'Voting closed — check the TV!';

      const chosen = myChoiceByRound[r.id];
      const winners = new Set(vote.winners || []);

      pollOptions.innerHTML = '';
      (vote.options || []).forEach((opt) => {
        const count = (vote.counts && vote.counts[opt.id]) || 0;
        const pct = total > 0 ? Math.round((count / total) * 100) : 0;
        const btn = document.createElement('button');
        btn.className = 'opt-btn';
        if (chosen === opt.id) btn.classList.add('selected');
        if (!isOpen && winners.has(opt.label)) btn.classList.add('winner');
        btn.disabled = !isOpen;

        btn.innerHTML = `
          <div class="opt-fill" style="width: ${pct}%"></div>
          <span class="opt-label">${escapeHtml(opt.label)}</span>
          <span class="opt-right">
            ${chosen === opt.id ? '<span class="check-pill">✓ VOTED</span>' : ''}
            <span>${count} (${pct}%)</span>
          </span>
        `;
        if (isOpen) {
          btn.addEventListener('click', () => submitVote(r.id, opt.id));
        }
        pollOptions.appendChild(btn);
      });
    } else {
      viewPoll.classList.add('hidden');
      viewStandby.classList.remove('hidden');
      standbyTitle.textContent = state.status === 'idle' ? 'PARTY STARTING SOON' : 'KEEP VIBING!';

      if (state.status !== 'idle' && r && !roundExpired) {
        standbyNowCard.classList.remove('hidden');
        standbyNowText.textContent = `${r.icon || '🍺'} ${r.headline} — ${r.message}`;
      } else {
        standbyNowCard.classList.add('hidden');
      }
    }
  }

  function tick() {
    if (latestState && latestState.current_round && latestState.current_round.vote) {
      const r = latestState.current_round;
      const vote = r.vote;
      const now = serverNow();
      if (vote.status === 'open') {
        const rem = Math.max(0, vote.closes_at - now);
        pollTimer.textContent = `${Math.ceil(rem)}s`;
        const frac = vote.duration_seconds > 0 ? (rem / vote.duration_seconds) * 100 : 0;
        pollTimeFill.style.width = `${Math.min(100, Math.max(0, frac))}%`;
      } else {
        pollTimer.textContent = 'DONE';
        pollTimeFill.style.width = '0%';
        if (typeof r.display_until === 'number' && now >= r.display_until) {
          renderState(latestState);
        }
      }
    }
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);

  // SSE with resilient cellular fallback polling
  let sseConnected = false;
  function connectSSE() {
    const es = new EventSource('/api/stream');
    es.addEventListener('open', () => {
      sseConnected = true;
      connDot.classList.add('ok');
    });
    es.addEventListener('state', (ev) => {
      try { renderState(JSON.parse(ev.data)); } catch (_) {}
    });
    es.addEventListener('error', () => {
      sseConnected = false;
      connDot.classList.remove('ok');
      es.close();
      setTimeout(connectSSE, 2500);
    });
  }

  async function fetchState() {
    try {
      const res = await fetch('/api/state', { cache: 'no-store' });
      if (res.ok) {
        connDot.classList.add('ok');
        renderState(await res.json());
      }
    } catch (_) {}
  }

  fetchState();
  connectSSE();
  setInterval(() => {
    if (!sseConnected) fetchState();
  }, 3000);
})();
