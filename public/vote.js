(() => {
  // Persistent unique voter ID + lightweight device fingerprint (zero login/emails)
  let voterId = localStorage.getItem('dg_voter_id');
  if (!voterId) {
    voterId = 'v-' + Math.random().toString(36).slice(2) + Date.now().toString(36);
    localStorage.setItem('dg_voter_id', voterId);
  }

  function getDeviceFingerprint() {
    const tz = Intl.DateTimeFormat?.().resolvedOptions?.().timeZone || '';
    const lang = navigator.language || '';
    const plat = navigator.platform || '';
    const cores = navigator.hardwareConcurrency || '';
    const scr = `${window.screen?.width || 0}x${window.screen?.height || 0}x${window.devicePixelRatio || 1}`;
    return `${scr}|${tz}|${lang}|${plat}|${cores}`;
  }
  const deviceFp = getDeviceFingerprint();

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
  let submitting = false;
  const myChoiceByRound = {};
  const checkedRoundIds = new Set();
  const alreadyVotedNoticeByRound = {};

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

  async function checkAlreadyVoted(roundId) {
    if (checkedRoundIds.has(roundId)) return;
    checkedRoundIds.add(roundId);
    try {
      const res = await fetch('/api/vote/check', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ voter_id: voterId, fingerprint: deviceFp }),
      });
      const data = await res.json();
      if (data.already_voted && data.voted_option_id) {
        myChoiceByRound[roundId] = data.voted_option_id;
        alreadyVotedNoticeByRound[roundId] = 'You already voted in this round!';
        if (latestState) renderState(latestState);
      }
    } catch (_) {}
  }

  async function submitVote(roundId, optionId) {
    if (submitting || myChoiceByRound[roundId]) return;
    submitting = true;
    try {
      const res = await fetch('/api/vote', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ voter_id: voterId, fingerprint: deviceFp, option_id: optionId }),
      });
      const data = await res.json();
      if (res.status === 409 && data.already_voted) {
        myChoiceByRound[roundId] = data.voted_option_id || optionId;
        alreadyVotedNoticeByRound[roundId] = data.error || 'You already voted in this round!';
        if (data.state) renderState(data.state);
        else if (latestState) renderState(latestState);
      } else if (res.ok) {
        myChoiceByRound[roundId] = data.voted_option_id || optionId;
        alreadyVotedNoticeByRound[roundId] = 'Vote locked in! You already voted in this round.';
        if (data.state) renderState(data.state);
      }
    } catch (_) {
    } finally {
      submitting = false;
    }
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
      checkAlreadyVoted(r.id);

      const isOpen = vote.status === 'open';
      const chosen = myChoiceByRound[r.id];
      const hasVoted = Boolean(chosen);

      pollBadge.className = `poll-badge ${isOpen ? (hasVoted ? 'voted' : 'open') : 'closed'}`;
      pollBadge.textContent = !isOpen ? '🏁 RESULTS IN' : (hasVoted ? '✅ ALREADY VOTED' : '🗳️ VOTE OPEN');
      pollIcon.textContent = r.icon || '🗳️';
      pollTitle.textContent = r.title || 'CROWD VOTE';
      pollPrompt.textContent = r.message || '';

      if (!isOpen && vote.result_text) {
        pollVerdict.classList.remove('hidden');
        pollVerdict.classList.remove('already-voted-banner');
        pollVerdict.textContent = vote.result_text;
      } else if (isOpen && hasVoted) {
        pollVerdict.classList.remove('hidden');
        pollVerdict.classList.add('already-voted-banner');
        pollVerdict.textContent = `✅ ${alreadyVotedNoticeByRound[r.id] || 'You already voted in this round!'}`;
      } else {
        pollVerdict.classList.add('hidden');
        pollVerdict.classList.remove('already-voted-banner');
      }

      const total = vote.total_votes || 0;
      pollTotal.textContent = `${total} ${total === 1 ? 'vote' : 'votes'}`;
      pollStatusNote.textContent = !isOpen
        ? 'Voting closed — check the TV!'
        : (hasVoted ? 'One vote per person — waiting for results...' : 'Tap an option to lock in your vote!');

      const winners = new Set(vote.winners || []);

      pollOptions.innerHTML = '';
      (vote.options || []).forEach((opt) => {
        const count = (vote.counts && vote.counts[opt.id]) || 0;
        const pct = total > 0 ? Math.round((count / total) * 100) : 0;
        const btn = document.createElement('button');
        btn.className = 'opt-btn';
        if (chosen === opt.id) btn.classList.add('selected');
        if (!isOpen && winners.has(opt.label)) btn.classList.add('winner');
        btn.disabled = !isOpen || hasVoted;

        btn.innerHTML = `
          <div class="opt-fill" style="width: ${pct}%"></div>
          <span class="opt-label">${escapeHtml(opt.label)}</span>
          <span class="opt-right">
            ${chosen === opt.id ? '<span class="check-pill">✓ YOUR VOTE</span>' : ''}
            <span>${count} (${pct}%)</span>
          </span>
        `;
        if (isOpen && !hasVoted) {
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

  function formatMMSS(sec) {
    const s = Math.max(0, Math.ceil(sec));
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return `${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
  }

  function tick() {
    if (latestState && latestState.current_round && latestState.current_round.vote) {
      const r = latestState.current_round;
      const vote = r.vote;
      const now = serverNow();
      if (vote.status === 'open') {
        const rem = Math.max(0, vote.closes_at - now);
        pollTimer.textContent = formatMMSS(rem);
        const frac = vote.duration_seconds > 0 ? (rem / vote.duration_seconds) * 100 : 0;
        pollTimeFill.style.width = `${Math.min(100, Math.max(0, frac))}%`;
      } else {
        const remRes = typeof r.display_until === 'number' ? Math.max(0, Math.ceil(r.display_until - now)) : 0;
        pollTimer.textContent = remRes > 0 ? `RESULTS • ${remRes}s` : 'DONE';
        pollTimeFill.style.width = '0%';
        if (typeof r.display_until === 'number' && now >= r.display_until) {
          renderState(latestState);
        }
      }
    }
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);

  // Lightweight versioned polling (0 persistent sockets — rock-solid on 4G/5G & multi-tab Chrome)
  let lastStateVersion = null;
  let pollInFlight = false;

  async function fetchState(force = false) {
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

  fetchState(true);
  setInterval(() => fetchState(false), 1000);
})();
