(() => {
  const connDot = document.getElementById('connDot');
  const lastUpdated = document.getElementById('lastUpdated');
  const togglePollBtn = document.getElementById('togglePollBtn');
  const hwBox = document.getElementById('hwBox');
  const jobsBox = document.getElementById('jobsBox');
  const logsBox = document.getElementById('logsBox');
  const activeJobLabel = document.getElementById('activeJobLabel');
  const stageEls = Array.from(document.querySelectorAll('#stageFlow .stage'));
  const filterBtns = Array.from(document.querySelectorAll('.filter-btn'));

  let isLive = true;
  let logFilter = 'ALL';
  let cachedLogs = [];
  let timerId = null;

  const esc = (s) =>
    String(s ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');

  function renderKv(pairs) {
    return pairs
      .map(([k, v]) => `<div class="kv"><span class="k">${esc(k)}</span><span>${esc(v)}</span></div>`)
      .join('');
  }

  function renderStages(job) {
    const order = ['stage1_extracting', 'stage2_transcribing', 'stage3_curating', 'stage4_rendering'];
    const st = job?.status || '';
    const idx = order.indexOf(st);
    const done = st === 'completed';
    const failed = st === 'failed';
    activeJobLabel.textContent = job ? `${job.file_name} (${job.progress || 0}%)` : 'No active job';

    stageEls.forEach((el, i) => {
      el.classList.remove('active', 'done', 'failed');
      if (done) el.classList.add('done');
      else if (failed && i === Math.max(0, idx)) el.classList.add('failed');
      else if (i < idx) el.classList.add('done');
      else if (i === idx) el.classList.add('active');
    });
  }

  function renderLogs() {
    const rows = cachedLogs.filter((l) => logFilter === 'ALL' || (l.level || 'INFO') === logFilter);
    if (!rows.length) {
      logsBox.innerHTML = '<div class="muted">No matching backend logs.</div>';
      return;
    }
    logsBox.innerHTML = rows
      .slice(-100)
      .reverse()
      .map((l) => {
        const ts = (l.timestamp || '').split('T')[1]?.slice(0, 8) || '';
        const lvl = l.level || 'INFO';
        return `<div class="log-row"><span class="ts">${esc(ts)}</span><span class="lvl lvl-${esc(lvl)}">${esc(lvl)}</span><span>${esc(l.message)}</span></div>`;
      })
      .join('');
  }

  async function refresh() {
    try {
      const [statusRes, jobsRes] = await Promise.all([
        fetch('/api/system/status', { cache: 'no-store' }),
        fetch('/api/jobs', { cache: 'no-store' }),
      ]);
      if (!statusRes.ok || !jobsRes.ok) throw new Error('API error');
      const status = await statusRes.json();
      const jobs = await jobsRes.json();

      connDot.classList.remove('off');
      lastUpdated.textContent = `Updated ${new Date().toLocaleTimeString()}`;

      const hw = status.hardware || {};
      const st = status.storage || {};
      const integ = status.integrations || {};
      hwBox.innerHTML = renderKv([
        ['Encoder', hw.encoder_label || status.ffmpeg?.encoder || 'Unknown'],
        ['Accel Mode', hw.accel_mode || 'unknown'],
        ['Parallel Workers', hw.max_parallel_renders ?? '?'],
        ['CPU', hw.cpu ? `${hw.cpu.name} (${hw.cpu.cores}C/${hw.cpu.threads}T)` : 'Unknown'],
        ['RAM', hw.ram ? `${hw.ram.total_gb} GB` : 'Unknown'],
        ['Whisper', `${status.gpu?.whisper_model || 'small'} / ${status.gpu?.whisper_compute_type || 'int8'}`],
        ['Gemini AI', integ.gemini_configured ? 'Configured' : 'Offline Local Mode'],
        ['Disk Free', `${st.free_space_gb ?? 0} GB`],
        ['Outputs', st.output_dir || 'outputs/'],
      ]);

      if (!Array.isArray(jobs) || jobs.length === 0) {
        jobsBox.innerHTML = '<div class="muted">No active jobs right now.</div>';
        renderStages(null);
        cachedLogs = [];
        renderLogs();
        return;
      }

      const active = jobs.find((j) => !['completed', 'failed'].includes(j.status)) || jobs[0];
      const detailRes = await fetch(`/api/jobs/${encodeURIComponent(active.id)}`, { cache: 'no-store' });
      const detail = detailRes.ok ? await detailRes.json() : active;

      renderStages(detail);
      cachedLogs = Array.isArray(detail.logs) ? detail.logs : [];
      renderLogs();

      jobsBox.innerHTML = jobs
        .slice(0, 6)
        .map((j) => {
          const isDetail = j.id === detail.id && Array.isArray(detail.clips);
          const counts = { ready: 0, rendering: 0, pending: 0, failed: 0 };
          if (isDetail) {
            detail.clips.forEach((c) => {
              const s = c.render_status || 'pending';
              counts[s] = (counts[s] || 0) + 1;
            });
          }
          const barClass = j.status === 'completed' ? 'done' : j.status === 'failed' ? 'failed' : '';
          return `
            <div class="job-card">
              <div class="kv"><span class="k">${esc(j.status)}</span><span>${esc(j.progress || 0)}%</span></div>
              <div class="mono" style="font-size:12px; margin-top:2px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;" title="${esc(j.file_name)}">${esc(j.file_name)}</div>
              <div class="muted" style="font-size:11px; margin-top:2px;">${esc(j.current_step || '')}</div>
              <div class="bar"><div class="${barClass}" style="width:${Math.max(2, Number(j.progress) || 0)}%"></div></div>
              <div class="badges">
                <span class="badge">${esc(j.content_type || 'video')}</span>
                <span class="badge">${esc(j.layout || 'auto')}</span>
                <span class="badge">${esc(j.subtitle_style || 'none')}</span>
                ${isDetail ? `
                  <span class="badge ready">ready ${counts.ready}</span>
                  <span class="badge rendering">rendering ${counts.rendering}</span>
                  <span class="badge">pending ${counts.pending}</span>
                  ${counts.failed ? `<span class="badge failed">failed ${counts.failed}</span>` : ''}
                ` : `<span class="badge">clips ${esc(j.clip_count || 0)}</span>`}
              </div>
              ${j.error_message ? `<div style="color:var(--red); font-size:11px; margin-top:6px;">${esc(j.error_message)}</div>` : ''}
            </div>
          `;
        })
        .join('');
    } catch {
      connDot.classList.add('off');
      lastUpdated.textContent = 'Backend unreachable';
    }
  }

  togglePollBtn.addEventListener('click', () => {
    isLive = !isLive;
    togglePollBtn.textContent = isLive ? 'Live (2s)' : 'Paused';
    togglePollBtn.classList.toggle('active', isLive);
    if (isLive) {
      refresh();
      timerId = window.setInterval(refresh, 2000);
    } else if (timerId) {
      window.clearInterval(timerId);
      timerId = null;
    }
  });

  filterBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      logFilter = btn.dataset.lvl || 'ALL';
      filterBtns.forEach((b) => b.classList.toggle('active', b === btn));
      renderLogs();
    });
  });

  refresh();
  timerId = window.setInterval(refresh, 2000);
})();
