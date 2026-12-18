(() => {
  'use strict';

  const LANG_KEY = 'llm-pulse-lang';
  const SVG_NS = 'http://www.w3.org/2000/svg';

  const BACKEND_LABELS = {
    vllm: 'vLLM',
    sglang: 'SGLang',
    llamacpp: 'llama.cpp',
    strata: 'Strata',
    ollama: 'Ollama',
    openai: 'OpenAI',
  };

  const I18N = {
    zh: {
      htmlLang: 'zh-CN',
      pageTitle: 'LLM Pulse · 实时监控',
      brand: 'LLM 实时监控',
      langBtn: '中 / EN',
      langTitle: '切换为英文 (L)',
      noEngine: '无在线 LLM 引擎',
      noEngineDesc: '自动扫描本机监听端口中（支持 vLLM / SGLang / llama.cpp / Strata / Ollama）',
      connecting: '连接中',
      disconnected: '连接已断开',
      paused: '已暂停',
      stale: (s) => `数据过期 (${s}s)`,
      badgeLive: '[实时]',
      badgePaused: '[已暂停]',
      badgeStale: '[陈旧]',
      badgeOffline: '[离线]',
      modelState: '模型状态',
      states: {
        Idle: '空闲',
        Reading: '读取中',
        Generating: '生成中',
        Queued: '排队中',
        Loaded: '已加载',
        Offline: '已离线',
      },
      statusGen: (tps) => `生成中 · ${tps} tok/s`,
      statusRead: (tps) => `读取中 · ${tps} tok/s`,
      statusQueued: (n) => `排队中 (${n})`,
      stateMeta: (run, q, outStr, inStr) => `运行 ${run} · 排队 ${q} · 累计输出 ${outStr} · 输入 ${inStr}`,
      cards: {
        speed: '生成速度',
        gpu: 'GPU 负载',
        mem: '统一内存',
        temp: 'GPU 温度',
        power: '实时功耗',
        cache: '缓存与投机',
        cpu: 'CPU 负载',
        disk: '磁盘读写',
      },
      speedSub: (pre, all) => `预填充 ${pre} · 全部引擎 ${all}`,
      memSubProcs: (gib, procs) => `GPU 分配 ${gib} GiB（${procs} 进程）`,
      memSubAvail: (gib) => `可用内存 ${gib} GiB`,
      tempSub: (mhz) => `核心频率 ${mhz} MHz`,
      powerSubUnified: '统一内存架构',
      powerSubLimit: (lim) => `功耗上限 ${lim} W`,
      powerSubDefault: 'NVIDIA GPU',
      vramTitle: '显存占用',
      barVram: 'GPU 显存',
      noTpsBackend: '该后端未暴露实时 tok/s',
      cacheHitVal: (pct) => `${pct}% 命中`,
      cacheKvVal: (pct) => `KV ${pct}%`,
      cacheSpecSub: (mul, pct) => `投机 ${mul}×（${pct}%）`,
      cachePrefixSub: (h, q) => `命中 ${h} / ${q}`,
      cacheGaugeSub: '实时缓存命中率',
      dailyTrunc: (shown, total) => ` · 近 ${shown}/${total} 天`,
      cacheNone: '无在线引擎',
      cpuSub: (cores, host) => `${cores} 核心 · ${host}`,
      diskSub: (w) => `写入 ${w} MiB/s`,
      bars: {
        kv: 'KV 缓存',
        ai: 'GPU 计算占用',
        ram: '系统统一内存',
      },
      barKvMeta: (run) => `运行中 ${run}`,
      barAiMeta: (used, total) => `${used} / ${total} GiB（共享内存）`,
      barVramMeta: (used, total) => `${used} / ${total} GiB`,
      barRamMeta: (used, total) => `${used} / ${total} GiB`,
      speedMeta: (peak, span) => (peak > 0 ? `峰值 ${peak} · 近 ${span}s` : `近 ${span}s`),
      pctMeta: '0–100%',
      tipAgo: (s, val, unit) => (s === 0 ? `此刻 · ${val}${unit}` : `${s}秒前 · ${val}${unit}`),
      customInvalid: '开始日期不能晚于结束日期',
      customError: '查询失败，请稍后重试',
      customLoading: '查询中…',
      tblBurstsTitle: '最近推理记录',
      tblBurstsSub: (n) => `采样估算吞吐 · ${n} 个引擎在线`,
      tblBurstsCols: ['时间', '模型', '状态', '输入', '缓存复用', '输出', '速度', '耗时'],
      burstStatus: {
        Live: '进行中',
        Done: '完成',
        Lost: '中断',
        Reset: '重置',
      },
      tblEnginesTitle: '在线引擎',
      tblEnginesSub: '发请求后自动切换为最近推理记录',
      tblEnginesCols: ['模型', '端口', '状态', '速度', '累计输入', '累计输出', 'KV 占比'],
      tblUsageTitle: '周期 Token 明细',
      tblUsageCols: ['模型', '输入', '缓存复用', '输出', '总计'],
      tblDailyTitle: '按天 Token 趋势',
      tblDailyCols: ['日期', '趋势', '输入', '缓存复用', '输出', '总计'],
      tblUsageEmpty: '该周期暂无记录（新推理请求会自动按小时落盘累计）',
      tblTabLive: '实时',
      tblTabModels: '按模型统计',
      tblTabDaily: '按天趋势',
      standbyTag: '待机',
      standbyTip: (url, when) => `按需待机 · ${url} · 上次在线 ${when}`,
      gpuAll: '全部',
      expCsvTip: '导出当前周期 CSV',
      expJsonTip: '导出当前周期 JSON',
      usageTitle: 'Token 累计',
      periods: {
        today: '今日',
        yesterday: '昨日',
        '7d': '7天',
        '30d': '30天',
        all: '全部',
        custom: '自定义',
      },
      ukTotal: '总计',
      ukOut: '输出',
      ukIn: '输入',
      ukCached: '缓存复用',
      btnPause: 'Space 暂停',
      btnResume: 'Space 继续',
      btnRefresh: 'r 立即刷新',
      hintKeys: 'T 切周期 · M 切明细 · L 切语言 · 1–3 切模型',
      footerRight: '只读监控 · 1秒刷新 · 终端命令: llm-pulse tui',
      na: '不可用',
    },
    en: {
      htmlLang: 'en',
      pageTitle: 'LLM Pulse',
      brand: 'LLM PULSE',
      langBtn: 'EN / 中',
      langTitle: 'Switch to Chinese (L)',
      noEngine: 'No LLM online',
      noEngineDesc: 'Auto-scanning local ports (vLLM / SGLang / llama.cpp / Strata / Ollama)',
      connecting: 'Connecting',
      disconnected: 'Disconnected',
      paused: 'Paused',
      stale: (s) => `Stale (${s}s)`,
      badgeLive: '[LIVE]',
      badgePaused: '[PAUSED]',
      badgeStale: '[STALE]',
      badgeOffline: '[OFFLINE]',
      modelState: 'Model state',
      states: {
        Idle: 'Idle',
        Reading: 'Prefill',
        Generating: 'Generating',
        Queued: 'Queued',
        Loaded: 'Loaded',
        Offline: 'Offline',
      },
      statusGen: (tps) => `Generating · ${tps} tok/s`,
      statusRead: (tps) => `Prefilling · ${tps} tok/s`,
      statusQueued: (n) => `Queued (${n})`,
      stateMeta: (run, q, outStr, inStr) => `Running ${run} · Queued ${q} · Out ${outStr} · In ${inStr}`,
      cards: {
        speed: 'Decode Speed',
        gpu: 'GPU Load',
        mem: 'Unified Memory',
        temp: 'GPU Temp',
        power: 'Power Draw',
        cache: 'Cache & Spec',
        cpu: 'CPU Load',
        disk: 'Disk I/O',
      },
      speedSub: (pre, all) => `prefill ${pre} · total ${all}`,
      memSubProcs: (gib, procs) => `GPU alloc ${gib} GiB (${procs} procs)`,
      memSubAvail: (gib) => `available ${gib} GiB`,
      tempSub: (mhz) => `SM clock ${mhz} MHz`,
      powerSubUnified: 'Unified memory SoC',
      powerSubLimit: (lim) => `of ${lim} W limit`,
      powerSubDefault: 'NVIDIA GPU',
      vramTitle: 'GPU VRAM',
      barVram: 'GPU VRAM',
      noTpsBackend: 'backend has no live tok/s',
      cacheHitVal: (pct) => `${pct}% hit`,
      cacheKvVal: (pct) => `KV ${pct}%`,
      cacheSpecSub: (mul, pct) => `spec ${mul}× (${pct}%)`,
      cachePrefixSub: (h, q) => `prefix ${h} / ${q}`,
      cacheGaugeSub: 'live cache hit rate',
      dailyTrunc: (shown, total) => ` · latest ${shown}/${total}d`,
      cacheNone: 'no active engine',
      cpuSub: (cores, host) => `${cores} cores · ${host}`,
      diskSub: (w) => `write ${w} MiB/s`,
      bars: {
        kv: 'KV Cache',
        ai: 'GPU Compute Alloc',
        ram: 'System Unified RAM',
      },
      barKvMeta: (run) => `running ${run}`,
      barAiMeta: (used, total) => `${used} / ${total} GiB (shared)`,
      barVramMeta: (used, total) => `${used} / ${total} GiB`,
      barRamMeta: (used, total) => `${used} / ${total} GiB`,
      speedMeta: (peak, span) => (peak > 0 ? `peak ${peak} · ${span}s` : `last ${span}s`),
      pctMeta: '0–100%',
      tipAgo: (s, val, unit) => (s === 0 ? `now · ${val}${unit}` : `${s}s ago · ${val}${unit}`),
      customInvalid: 'Start date must be on or before end date',
      customError: 'Failed to load custom range',
      customLoading: 'Loading…',
      tblBurstsTitle: 'Recent Bursts',
      tblBurstsSub: (n) => `sampled estimate · ${n} engines online`,
      tblBurstsCols: ['TIME', 'MODEL', 'STATUS', 'PROMPT', 'REUSED', 'OUTPUT', 'TOK/S', 'DUR'],
      burstStatus: {
        Live: 'Live',
        Done: 'Done',
        Lost: 'Lost',
        Reset: 'Reset',
      },
      tblEnginesTitle: 'Active Engines',
      tblEnginesSub: 'switches to recent bursts on traffic',
      tblEnginesCols: ['MODEL', 'PORT', 'STATE', 'TOK/S', 'PROMPT', 'OUTPUT', 'KV'],
      tblUsageTitle: 'Usage by Model',
      tblUsageCols: ['MODEL', 'PROMPT', 'CACHED', 'OUTPUT', 'TOTAL'],
      tblDailyTitle: 'Daily Token Trend',
      tblDailyCols: ['DATE', 'TREND', 'PROMPT', 'CACHED', 'OUTPUT', 'TOTAL'],
      tblUsageEmpty: 'No recorded tokens in this period yet',
      tblTabLive: 'Live',
      tblTabModels: 'By Model',
      tblTabDaily: 'Daily',
      standbyTag: 'standby',
      standbyTip: (url, when) => `Standby · ${url} · last seen ${when}`,
      gpuAll: 'ALL',
      expCsvTip: 'Export current period as CSV',
      expJsonTip: 'Export current period as JSON',
      usageTitle: 'Token Usage',
      periods: {
        today: 'Today',
        yesterday: 'Yesterday',
        '7d': '7D',
        '30d': '30D',
        all: 'All',
        custom: 'Custom',
      },
      ukTotal: 'Total',
      ukOut: 'Out',
      ukIn: 'In',
      ukCached: 'Cached',
      btnPause: 'Space Pause',
      btnResume: 'Space Resume',
      btnRefresh: 'r Refresh',
      hintKeys: 'T Period · M Breakdown · L Lang · 1–3 Model',
      footerRight: 'Read-only · 1s poll · Terminal: llm-pulse tui',
      na: 'N/A',
    },
  };

  function loadLang() {
    try {
      const q = new URLSearchParams(window.location.search).get('lang');
      if (q === 'zh' || q === 'en') return q;
      const saved = localStorage.getItem(LANG_KEY);
      if (saved === 'zh' || saved === 'en') return saved;
    } catch (_e) {
      // ignore storage errors
    }
    return 'zh';
  }

  const PERIOD_ORDER = ['today', 'yesterday', '7d', '30d', 'all'];
  const TABLE_MODES = ['live', 'models', 'daily'];
  let lang = loadLang();
  let selectedId = null;
  let selectedGpuIdx = -1; // -1 = aggregate all GPUs, >=0 = specific GPU index
  let selectedPeriod = 'today';
  let tableMode = 'live'; // 'live' | 'models' | 'daily'
  let dismissedAlertIds = new Set();
  let customUsageData = null;
  let customRangeKey = '';
  let customState = 'idle'; // 'idle' | 'loading' | 'ok' | 'invalid' | 'error'
  let customLastFetchMs = 0;
  let customFetchSeq = 0;
  let lastPollIntervalS = 1;
  let paused = false;
  let lastData = null;
  let inFlight = false;
  let pollSeq = 0;

  function t() {
    return I18N[lang] || I18N.zh;
  }

  function fmtNum(n) {
    if (n == null || Number.isNaN(n)) return '0';
    if (n >= 1e6) return (n / 1e6).toFixed(2) + 'M';
    if (n >= 1e4) return (n / 1e3).toFixed(1) + 'K';
    return Math.round(n).toLocaleString('en-US');
  }

  function setText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  }

  /* Signature SVG Wavy Progress Bar (Material-You / instrument waveform style) */
  function buildSinePath(totalWidth, period, amp, midY) {
    const half = period / 2;
    let d = `M 0 ${midY}`;
    for (let x = 0; x < totalWidth; x += period) {
      d += ` Q ${x + half / 2} ${midY - amp} ${x + half} ${midY}`;
      d += ` Q ${x + half + half / 2} ${midY + amp} ${x + period} ${midY}`;
    }
    return d;
  }

  const waveBars = new Map();

  function initWaveBars() {
    const configs = [
      { id: 'state-bar', width: 1200, period: 24, amp: 3.6 },
      { id: 'b-kv', width: 480, period: 24, amp: 3.4 },
      { id: 'b-ai', width: 480, period: 24, amp: 3.4 },
      { id: 'b-ram', width: 480, period: 24, amp: 3.4 },
    ];
    configs.forEach(({ id, width, period, amp }) => {
      const host = document.getElementById(id);
      if (!host) return;
      const h = 16;
      const mid = h / 2;
      const clipId = `clip-${id}`;

      const svg = document.createElementNS(SVG_NS, 'svg');
      svg.setAttribute('viewBox', `0 0 ${width} ${h}`);
      svg.setAttribute('preserveAspectRatio', 'none');

      const defs = document.createElementNS(SVG_NS, 'defs');
      const clip = document.createElementNS(SVG_NS, 'clipPath');
      clip.setAttribute('id', clipId);
      const clipRect = document.createElementNS(SVG_NS, 'rect');
      clipRect.setAttribute('x', '0');
      clipRect.setAttribute('y', '0');
      clipRect.setAttribute('width', '0');
      clipRect.setAttribute('height', String(h));
      clip.appendChild(clipRect);
      defs.appendChild(clip);
      svg.appendChild(defs);

      // Subtle hairline track for remaining unfilled portion
      const track = document.createElementNS(SVG_NS, 'line');
      track.setAttribute('class', 'wave-track');
      track.setAttribute('x1', '0');
      track.setAttribute('y1', String(mid));
      track.setAttribute('x2', String(width));
      track.setAttribute('y2', String(mid));
      svg.appendChild(track);

      // Clipped sine wave for filled portion (+extra period so horizontal flow loops seamlessly)
      const g = document.createElementNS(SVG_NS, 'g');
      g.setAttribute('clip-path', `url(#${clipId})`);
      const path = document.createElementNS(SVG_NS, 'path');
      path.setAttribute('class', 'wave-path');
      path.setAttribute('d', buildSinePath(width + period * 2, period, amp, mid));
      g.appendChild(path);
      svg.appendChild(g);

      // Crisp endpoint marker dot
      const dot = document.createElementNS(SVG_NS, 'circle');
      dot.setAttribute('class', 'wave-dot');
      dot.setAttribute('cx', '0');
      dot.setAttribute('cy', String(mid));
      dot.setAttribute('r', '3');
      dot.setAttribute('opacity', '0');
      svg.appendChild(dot);

      host.replaceChildren(svg);
      waveBars.set(id, { host, width, track, clipRect, dot });
    });
  }

  function setWaveBar(id, pct, tone = 'green', flowing = false) {
    const entry = waveBars.get(id);
    if (!entry) return;
    const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
    const fillX = (clamped / 100) * entry.width;
    entry.clipRect.setAttribute('width', fillX.toFixed(1));
    entry.track.setAttribute('x1', Math.min(entry.width, fillX + (clamped > 0 ? 6 : 0)).toFixed(1));
    entry.dot.setAttribute('cx', Math.max(3, Math.min(entry.width - 3, fillX)).toFixed(1));
    entry.dot.setAttribute('opacity', clamped > 0.5 && clamped < 99.5 ? '1' : '0');

    entry.host.setAttribute('aria-valuenow', String(Math.round(clamped)));
    entry.host.classList.toggle('amber', tone === 'amber');
    entry.host.classList.toggle('red', tone === 'red');
    entry.host.classList.toggle('flowing', Boolean(flowing) && clamped > 0);
  }

  function applyStaticCopy() {
    const d = t();
    document.documentElement.lang = d.htmlLang;
    document.title = d.pageTitle;
    setText('hdr-brand', d.brand);
    const langBtn = document.getElementById('btn-lang');
    if (langBtn) {
      langBtn.textContent = d.langBtn;
      langBtn.title = d.langTitle;
    }
    setText('lbl-model-state', d.modelState);
    setText('t-speed', d.cards.speed);
    setText('t-gpu', d.cards.gpu);
    setText('t-mem', d.cards.mem);
    setText('t-temp', d.cards.temp);
    setText('t-power', d.cards.power);
    setText('t-cache', d.cards.cache);
    setText('t-cpu', d.cards.cpu);
    setText('t-disk', d.cards.disk);
    setText('bn-kv', d.bars.kv);
    setText('bn-ai', d.bars.ai);
    setText('bn-ram', d.bars.ram);
    setText('lbl-usage-title', d.usageTitle);
    setText('uk-total', d.ukTotal);
    setText('uk-out', d.ukOut);
    setText('uk-in', d.ukIn);
    setText('uk-cached', d.ukCached);
    setText('tbl-tab-live', d.tblTabLive);
    setText('tbl-tab-models', d.tblTabModels);
    setText('tbl-tab-daily', d.tblTabDaily);
    const expCsv = document.getElementById('btn-exp-csv');
    const expJson = document.getElementById('btn-exp-json');
    if (expCsv) expCsv.title = d.expCsvTip;
    if (expJson) expJson.title = d.expJsonTip;
    document.querySelectorAll('#period-pills .pill').forEach((btn) => {
      const p = btn.dataset.period;
      if (p && d.periods[p]) btn.textContent = d.periods[p];
    });
    setText('btn-refresh', d.btnRefresh);
    setText('hint-keys', d.hintKeys);
    setText('footer-right', d.footerRight);
    updatePauseButton();
  }

  function renderSpark(el, values, fixedMax, unit = '') {
    if (!el) return;
    const d = t();
    const limit = Number(el.dataset.points) || 28;
    const raw = Array.isArray(values) && values.length ? values : Array(limit).fill(0);
    const arr = raw.length > limit ? raw.slice(-limit) : raw;
    const maxVal = fixedMax || Math.max(1, ...arr);
    if (el.childElementCount !== arr.length) {
      const frag = document.createDocumentFragment();
      for (let i = 0; i < arr.length; i++) {
        const slot = document.createElement('span');
        slot.className = 'spark-slot';
        const fill = document.createElement('span');
        fill.className = 'spark-fill zero';
        slot.appendChild(fill);
        frag.appendChild(slot);
      }
      el.replaceChildren(frag);
    }
    const slots = el.children;
    const n = arr.length;
    for (let i = 0; i < n; i++) {
      const v = Number(arr[i]) || 0;
      const slot = slots[i];
      const fill = slot.firstElementChild;
      const rawAgo = (n - 1 - i) * lastPollIntervalS;
      const ago = Number.isInteger(rawAgo) ? rawAgo : Number(rawAgo.toFixed(1));
      const disp = unit === '%' || unit === ' °C' ? Math.round(v) : v.toFixed(1);
      slot.title = d.tipAgo(ago, disp, unit);
      const alpha = (0.45 + (0.55 * (i + 1)) / n).toFixed(2);
      if (v <= 0) {
        fill.classList.add('zero');
        fill.style.height = '2px';
        fill.style.opacity = '1';
      } else {
        fill.classList.remove('zero');
        const pct = Math.max(10, Math.min(100, (v / maxVal) * 100));
        fill.style.height = pct.toFixed(0) + '%';
        fill.style.opacity = alpha;
      }
    }
  }

  function renderGauge(el, pct, tone = 'green', tipText = '') {
    if (!el) return;
    const slots = Number(el.dataset.segments) || 20;
    const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
    let filled = 0;
    if (clamped >= 99.5) filled = slots;
    else if (clamped > 0) filled = Math.min(slots - 1, Math.max(1, Math.round((clamped / 100) * slots)));

    el.className = 'gauge' + (tone && tone !== 'green' ? ' ' + tone : '');
    if (tipText) el.title = tipText;

    if (el.childElementCount !== slots) {
      const frag = document.createDocumentFragment();
      for (let i = 0; i < slots; i++) {
        const seg = document.createElement('span');
        seg.className = 'gauge-seg';
        frag.appendChild(seg);
      }
      el.replaceChildren(frag);
    }
    const segs = el.children;
    for (let i = 0; i < slots; i++) {
      segs[i].classList.toggle('on', i < filled);
    }
  }

  function fmtMs(ms) {
    const n = Number(ms);
    if (!Number.isFinite(n) || n < 0) return '--';
    return n >= 1000 ? `${(n / 1000).toFixed(2)}s` : `${Math.round(n)}ms`;
  }

  function renderTabs(engines, standby) {
    const box = document.getElementById('engine-tabs');
    if (!box) return;
    const d = t();
    const stList = Array.isArray(standby) ? standby : [];
    if (!engines.length && !stList.length) {
      box.replaceChildren();
      return;
    }
    if (engines.length && (!selectedId || !engines.some((e) => e.id === selectedId))) {
      const main = engines.find((e) => e.role === 'main') || engines[0];
      selectedId = main.id;
    }

    const frag = document.createDocumentFragment();
    engines.forEach((e, idx) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.dataset.engineId = e.id;
      const isActive = e.id === selectedId;
      btn.className = isActive ? 'tab active' : 'tab';
      btn.setAttribute('aria-pressed', isActive ? 'true' : 'false');
      btn.textContent = `${idx + 1} ${e.model_name}`;
      btn.addEventListener('click', () => {
        selectedId = e.id;
        if (lastData) render(lastData);
      });
      frag.appendChild(btn);
    });

    stList.slice(0, 4).forEach((s) => {
      const chip = document.createElement('span');
      chip.className = 'tab-standby';
      chip.textContent = `○ ${s.model_name} (${d.standbyTag})`;
      const when = s.last_seen_ts ? new Date(Number(s.last_seen_ts) * 1000).toLocaleTimeString() : '--';
      chip.title = d.standbyTip(s.url || '', when);
      frag.appendChild(chip);
    });
    box.replaceChildren(frag);
  }

  function renderAlerts(alerts) {
    const bar = document.getElementById('alert-bar');
    if (!bar) return;
    const list = Array.isArray(alerts) ? alerts : [];
    const activeIds = new Set(list.map((a) => a.id));
    dismissedAlertIds.forEach((id) => {
      if (!activeIds.has(id)) dismissedAlertIds.delete(id);
    });
    const visible = list.filter((a) => !dismissedAlertIds.has(a.id));
    if (!visible.length) {
      bar.className = 'alert-bar';
      return;
    }
    const isCrit = visible.some((a) => a.level === 'crit');
    bar.className = 'alert-bar show' + (isCrit ? ' crit' : '');
    const msg = visible.map((a) => (lang === 'zh' ? a.message_zh : a.message_en)).join('  ·  ');
    setText('alert-text', `▲ ${msg}`);
  }

  function renderGpuSelector(gpu) {
    const box = document.getElementById('gpu-pills');
    const meta = document.getElementById('m-gpu');
    const gpus = Array.isArray(gpu.gpus) ? gpu.gpus : [];
    if (gpus.length <= 1) {
      selectedGpuIdx = -1;
      if (box) box.className = 'gpu-pills';
      if (meta) meta.style.display = '';
      return gpu;
    }
    if (selectedGpuIdx >= gpus.length) selectedGpuIdx = -1;
    if (meta) meta.style.display = 'none';
    if (box) {
      box.className = 'gpu-pills show';
      const d = t();
      const frag = document.createDocumentFragment();
      const addPill = (label, idx) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'pill' + (selectedGpuIdx === idx ? ' active' : '');
        btn.textContent = label;
        btn.addEventListener('click', () => {
          selectedGpuIdx = idx;
          if (lastData) render(lastData);
        });
        frag.appendChild(btn);
      };
      addPill(d.gpuAll, -1);
      gpus.forEach((g, i) => addPill(`G${g.index != null ? g.index : i}`, i));
      box.replaceChildren(frag);
    }
    if (selectedGpuIdx >= 0 && gpus[selectedGpuIdx]) {
      return { ...gpus[selectedGpuIdx], available: true, gpu_count: gpus.length, gpus };
    }
    return gpu;
  }

  function buildTableHead(headers) {
    const thead = document.getElementById('tbl-head');
    if (!thead) return;
    const tr = document.createElement('tr');
    headers.forEach((h) => {
      const th = document.createElement('th');
      th.textContent = h;
      tr.appendChild(th);
    });
    thead.replaceChildren(tr);
  }

  function appendCell(tr, text, cls) {
    const td = document.createElement('td');
    if (cls) td.className = cls;
    td.textContent = text;
    tr.appendChild(td);
  }

  function activeUsageView(data) {
    const d = t();
    if (selectedPeriod === 'custom') {
      if (customState === 'invalid') {
        return { totals: null, byModel: [], daily: [], rangeLabel: d.customInvalid, emptyMsg: d.customInvalid };
      }
      if (customState === 'error') {
        return { totals: null, byModel: [], daily: [], rangeLabel: d.customError, emptyMsg: d.customError };
      }
      if (!customUsageData) {
        return { totals: null, byModel: [], daily: [], rangeLabel: d.customLoading, emptyMsg: d.customLoading };
      }
      return {
        totals: customUsageData.totals || { prompt: 0, cached: 0, output: 0, total: 0 },
        byModel: Array.isArray(customUsageData.by_model) ? customUsageData.by_model : [],
        daily: Array.isArray(customUsageData.daily) ? customUsageData.daily : [],
        rangeLabel: `${customUsageData.start_day || '...'} ~ ${customUsageData.end_day || '...'}`,
        emptyMsg: d.tblUsageEmpty,
      };
    }
    const usage = (data && data.usage) || {};
    const periods = usage.periods || {};
    const byModelMap = usage.by_model || {};
    const dailyMap = usage.daily || {};
    const p = periods[selectedPeriod] || { prompt: 0, cached: 0, output: 0, total: 0 };
    const rangeLabel = p.start_day && p.end_day
      ? (p.start_day === p.end_day ? p.start_day : `${p.start_day} ~ ${p.end_day}`)
      : (d.periods[selectedPeriod] || selectedPeriod);
    return {
      totals: p,
      byModel: Array.isArray(byModelMap[selectedPeriod]) ? byModelMap[selectedPeriod] : [],
      daily: Array.isArray(dailyMap[selectedPeriod]) ? dailyMap[selectedPeriod] : [],
      rangeLabel,
      emptyMsg: d.tblUsageEmpty,
    };
  }

  function renderUsageStrip(data) {
    document.querySelectorAll('#period-pills .pill').forEach((btn) => {
      const active = btn.dataset.period === selectedPeriod;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
    const cr = document.getElementById('custom-range');
    if (cr) cr.classList.toggle('open', selectedPeriod === 'custom');

    const view = activeUsageView(data);
    const tot = view.totals;
    if (!tot) {
      const fallback = customState === 'loading' ? '…' : '--';
      setText('uv-total', fallback);
      setText('uv-out', fallback);
      setText('uv-in', fallback);
      setText('uv-cached', fallback);
      return;
    }
    setText('uv-total', fmtNum(tot.total || 0));
    setText('uv-out', fmtNum(tot.output || 0));
    setText('uv-in', fmtNum(tot.prompt || 0));
    setText('uv-cached', fmtNum(tot.cached || 0));
  }

  function renderTable(engines, recent, data) {
    const d = t();
    const tbody = document.getElementById('tbl-body');
    if (!tbody) return;
    const frag = document.createDocumentFragment();

    const btnLive = document.getElementById('tbl-tab-live');
    const btnModels = document.getElementById('tbl-tab-models');
    const btnDaily = document.getElementById('tbl-tab-daily');
    if (btnLive) btnLive.classList.toggle('active', tableMode === 'live');
    if (btnModels) btnModels.classList.toggle('active', tableMode === 'models');
    if (btnDaily) btnDaily.classList.toggle('active', tableMode === 'daily');

    if (tableMode === 'daily') {
      const view = activeUsageView(data);
      const rows = view.daily.slice(-7).reverse();
      const truncNote = view.daily.length > rows.length ? d.dailyTrunc(rows.length, view.daily.length) : '';
      setText('tbl-title', d.tblDailyTitle);
      setText('tbl-sub', `${d.periods[selectedPeriod] || selectedPeriod} · ${view.rangeLabel}${truncNote}`);
      buildTableHead(d.tblDailyCols);
      if (rows.length === 0) {
        const tr = document.createElement('tr');
        const td = document.createElement('td');
        td.colSpan = 6;
        td.className = customState === 'invalid' || customState === 'error' ? 'st-warn' : 'st-idle';
        td.textContent = view.emptyMsg || d.tblUsageEmpty;
        tr.appendChild(td);
        frag.appendChild(tr);
      } else {
        const maxTot = Math.max(1, ...rows.map((r) => Number(r.total || 0)));
        rows.forEach((r) => {
          const tr = document.createElement('tr');
          appendCell(tr, String(r.day || '--'));
          const barTd = document.createElement('td');
          const wrap = document.createElement('span');
          wrap.className = 'daily-bar-wrap';
          const fill = document.createElement('span');
          fill.className = 'daily-bar-fill';
          const pct = Math.max(4, Math.min(100, (Number(r.total || 0) / maxTot) * 100));
          fill.style.width = `${pct.toFixed(0)}%`;
          wrap.appendChild(fill);
          barTd.appendChild(wrap);
          tr.appendChild(barTd);
          appendCell(tr, fmtNum(r.prompt));
          appendCell(tr, fmtNum(r.cached));
          appendCell(tr, fmtNum(r.output), 'st-done');
          appendCell(tr, fmtNum(r.total));
          frag.appendChild(tr);
        });
      }
      tbody.replaceChildren(frag);
      return;
    }

    if (tableMode === 'models') {
      const view = activeUsageView(data);
      setText('tbl-title', d.tblUsageTitle);
      setText('tbl-sub', `${d.periods[selectedPeriod] || selectedPeriod} · ${view.rangeLabel}`);
      buildTableHead(d.tblUsageCols);
      if (view.byModel.length === 0) {
        const tr = document.createElement('tr');
        const td = document.createElement('td');
        td.colSpan = 5;
        td.className = customState === 'invalid' || customState === 'error' ? 'st-warn' : 'st-idle';
        td.textContent = view.emptyMsg || d.tblUsageEmpty;
        tr.appendChild(td);
        frag.appendChild(tr);
      } else {
        view.byModel.slice(0, 6).forEach((m) => {
          const tr = document.createElement('tr');
          appendCell(tr, String(m.model || '--'));
          appendCell(tr, fmtNum(m.prompt));
          appendCell(tr, fmtNum(m.cached));
          appendCell(tr, fmtNum(m.output), 'st-done');
          appendCell(tr, fmtNum(m.total));
          frag.appendChild(tr);
        });
      }
      tbody.replaceChildren(frag);
      return;
    }

    if (recent.length > 0) {
      setText('tbl-title', d.tblBurstsTitle);
      setText('tbl-sub', d.tblBurstsSub(engines.length));
      buildTableHead(d.tblBurstsCols);
      recent.slice(0, 6).forEach((r) => {
        const tr = document.createElement('tr');
        const stCls =
          r.status === 'Live' ? 'st-live' :
          r.status === 'Done' ? 'st-done' : 'st-warn';
        const baseSt = d.burstStatus[r.status] || String(r.status || '--');
        const conc = Number(r.concurrency || 1);
        const stLabel = conc > 1 ? `${baseSt} ×${conc}` : baseSt;
        appendCell(tr, String(r.time || '--'));
        appendCell(tr, String(r.model || '--'));
        appendCell(tr, stLabel, stCls);
        appendCell(tr, fmtNum(r.prompt));
        appendCell(tr, fmtNum(r.reused));
        appendCell(tr, fmtNum(r.output));
        appendCell(tr, Number(r.tok_s || 0).toFixed(1));
        appendCell(tr, `${Number(r.duration_s || 0).toFixed(1)} s`);
        frag.appendChild(tr);
      });
    } else {
      setText('tbl-title', d.tblEnginesTitle);
      setText('tbl-sub', d.tblEnginesSub);
      buildTableHead(d.tblEnginesCols);
      engines.forEach((e) => {
        const tr = document.createElement('tr');
        const port = String(e.url || '').split(':').pop() || '';
        const stCls =
          e.state === 'Generating' || e.state === 'Reading' ? 'st-live' :
          (e.state === 'Idle' || e.state === 'Loaded') ? 'st-done' : 'st-idle';
        const stLabel = d.states[e.state] || String(e.state || '--');
        appendCell(tr, String(e.model_name || '--'));
        appendCell(tr, port ? `:${port}` : '--');
        appendCell(tr, stLabel, stCls);
        appendCell(tr, Number(e.gen_tps || 0).toFixed(1));
        appendCell(tr, fmtNum(e.prompt_total));
        appendCell(tr, fmtNum(e.gen_total));
        appendCell(tr, `${Number(e.kv_pct || 0).toFixed(1)}%`);
        frag.appendChild(tr);
      });
    }
    tbody.replaceChildren(frag);
  }

  function render(data) {
    const d = t();
    lastData = data;
    const rawPoll = Number(data && data.poll_interval_s);
    if (Number.isFinite(rawPoll) && rawPoll > 0) lastPollIntervalS = rawPoll;
    const engines = Array.isArray(data.engines) ? data.engines : [];
    renderTabs(engines, data.standby_engines);
    renderAlerts(data.alerts);

    const eng = engines.find((e) => e.id === selectedId) || engines[0] || null;
    if (eng) {
      const bLabel = BACKEND_LABELS[eng.backend] || eng.backend || 'LLM';
      setText('hdr-endpoint', `${bLabel} · ${eng.url}`);
    } else {
      setText('hdr-endpoint', d.noEngine);
    }

    // Status pill & freshness
    const dot = document.getElementById('status-dot');
    const badge = document.getElementById('live-badge');
    const state = eng ? eng.state : 'Offline';

    if (paused) {
      dot.className = 'dot paused';
      badge.className = 'badge paused';
      badge.textContent = d.badgePaused;
      setText('status-text', d.paused);
    } else if (data.stale) {
      dot.className = 'dot err';
      badge.className = 'badge err';
      badge.textContent = d.badgeStale;
      setText('status-text', d.stale(Number(data.collector_age_s || 0).toFixed(0)));
    } else {
      badge.className = 'badge';
      badge.textContent = d.badgeLive;
      if (state === 'Generating') {
        dot.className = 'dot active';
        setText('status-text', d.statusGen(Number(eng.gen_tps || 0).toFixed(1)));
      } else if (state === 'Reading') {
        dot.className = 'dot active';
        setText('status-text', d.statusRead(Number(eng.prefill_tps || 0).toFixed(1)));
      } else if (state === 'Queued') {
        dot.className = 'dot paused';
        setText('status-text', d.statusQueued(eng.waiting));
      } else if (state === 'Loaded') {
        dot.className = 'dot active';
        setText('status-text', d.states.Loaded);
      } else {
        dot.className = 'dot idle';
        setText('status-text', eng ? d.states.Idle : d.states.Offline);
      }
    }

    // Model state strip + flowing wave bar
    document.querySelectorAll('.st').forEach((el) => {
      const key = el.dataset.st;
      const label = d.states[key] || key;
      const active = key === state;
      el.classList.toggle('on', active);
      el.textContent = active ? `[${label}]` : label;
    });

    const gpuRaw = data.gpu || {};
    const gpu = renderGpuSelector(gpuRaw);
    const metaEl = document.getElementById('state-meta');
    if (eng) {
      let metaStr = d.stateMeta(eng.running, eng.waiting, fmtNum(eng.gen_total), fmtNum(eng.prompt_total));
      if (eng.ttft_p50_ms != null) {
        metaStr += ` · TTFT ${fmtMs(eng.ttft_p50_ms)}`;
        if (metaEl) {
          metaEl.title = `TTFT P50 ${fmtMs(eng.ttft_p50_ms)}` + (eng.ttft_p95_ms != null ? ` / P95 ${fmtMs(eng.ttft_p95_ms)}` : '');
        }
      } else if (metaEl) {
        metaEl.title = '';
      }
      setText('state-meta', metaStr);
      const isBusy = state === 'Generating' || state === 'Reading';
      // State wave reflects live GPU compute activity while running (avoids duplicating bottom KV bar)
      const wavePct = isBusy ? Math.max(12, Math.min(100, Number(gpu.util_pct || 0) || Number(eng.kv_pct || 0) || 100)) : 0;
      setWaveBar('state-bar', wavePct, state === 'Queued' ? 'amber' : 'green', isBusy && !paused);
    } else {
      setText('state-meta', d.noEngineDesc);
      if (metaEl) metaEl.title = '';
      setWaveBar('state-bar', 0, 'green', false);
    }

    // Tier 1: Hero Metrics
    const h = data.history || {};
    const eh = eng && eng.history ? eng.history : { gen_tps: [], prefill_tps: [], kv_pct: [] };

    const speedEl = document.getElementById('v-speed');
    if (eng && eng.supports_tps === false) {
      setText('v-speed', '--');
      setText('u-speed', '');
      setText('s-speed', d.noTpsBackend);
      if (speedEl) speedEl.className = 'hero-val';
    } else {
      const tpsVal = Number(eng ? eng.gen_tps : 0);
      setText('v-speed', tpsVal.toFixed(1));
      setText('u-speed', 'tok/s');
      setText(
        's-speed',
        d.speedSub(Number(eng ? eng.prefill_tps : 0).toFixed(1), Number((data.aggregate || {}).gen_tps || 0).toFixed(1))
      );
      if (speedEl) speedEl.className = tpsVal > 0 ? 'hero-val accent' : 'hero-val';
    }
    const speedPeak = eh.gen_tps && eh.gen_tps.length ? Math.max(0, ...eh.gen_tps.map(Number)) : 0;
    const spanS = Math.max(1, Math.round(28 * lastPollIntervalS));
    setText('m-speed', d.speedMeta(speedPeak > 0 ? speedPeak.toFixed(1) : 0, spanS));
    setText('m-gpu', d.pctMeta);
    setText('m-mem', d.pctMeta);
    renderSpark(document.getElementById('sp-speed'), eh.gen_tps, 0, ' tok/s');

    const gpuUtil = Math.round(gpu.util_pct || 0);
    const gpuEl = document.getElementById('v-gpu');
    if (gpu.available) {
      setText('v-gpu', String(gpuUtil));
      setText('u-gpu', '%');
      if (gpuEl) gpuEl.className = gpuUtil >= 90 ? 'hero-val accent' : 'hero-val';
    } else {
      setText('v-gpu', d.na);
      setText('u-gpu', '');
      if (gpuEl) gpuEl.className = 'hero-val';
    }
    setText('s-gpu', gpu.name || d.na);
    renderGauge(document.getElementById('sp-gpu'), gpu.available ? (gpu.util_pct || 0) : 0, 'green', `${gpuUtil}%`);

    const mem = data.memory || {};
    const isUnified = mem.is_unified !== false;
    setText('t-mem', isUnified ? d.cards.mem : d.vramTitle);
    const memPctEl = document.getElementById('v-mem-pct');
    let activeMemPct = 0;
    if (!isUnified && (gpu.vram_used_gib != null && gpu.vram_total_gib ? true : (mem.compute_gib != null && mem.compute_total_gib))) {
      const vUsed = gpu.vram_used_gib != null ? Number(gpu.vram_used_gib) : Number(mem.compute_gib);
      const vTot = gpu.vram_total_gib ? Number(gpu.vram_total_gib) : Number(mem.compute_total_gib);
      activeMemPct = vTot > 0 ? (vUsed / vTot) * 100 : 0;
      const vpct = Math.round(activeMemPct);
      setText('v-mem-pct', String(vpct));
      if (memPctEl) memPctEl.className = vpct >= 90 ? 'hero-val amber' : 'hero-val';
      setText('v-mem', `${vUsed.toFixed(1)} / ${vTot.toFixed(0)} GiB`);
      setText('s-mem', `${gpu.compute_procs || 0} CUDA procs`);
    } else {
      activeMemPct = Number(mem.pct || 0);
      const rpct = Math.round(activeMemPct);
      setText('v-mem-pct', String(rpct));
      if (memPctEl) memPctEl.className = rpct >= 90 ? 'hero-val amber' : 'hero-val';
      setText('v-mem', `${Number(mem.used_gib || 0).toFixed(1)} / ${Number(mem.total_gib || 0).toFixed(0)} GiB`);
      setText(
        's-mem',
        mem.compute_gib != null
          ? d.memSubProcs(Number(mem.compute_gib).toFixed(1), gpu.compute_procs || 0)
          : d.memSubAvail(Number(mem.avail_gib || 0).toFixed(1))
      );
    }
    renderGauge(
      document.getElementById('sp-mem'),
      activeMemPct,
      activeMemPct >= 90 ? 'amber' : 'green',
      `${Math.round(activeMemPct)}%`
    );

    // Tier 2: Secondary Metrics
    const temp = gpu.temp_c;
    const spTemp = document.getElementById('sp-temp');
    const vTempEl = document.getElementById('v-temp');
    const tempTone = temp != null && temp >= 80 ? 'red' : 'amber';
    if (vTempEl) {
      vTempEl.className = 'card-val' + (temp != null && temp >= 80 ? ' red' : (temp != null && temp >= 75 ? ' amber' : ''));
    }
    setText('v-temp', temp != null ? `${Math.round(temp)} °C` : d.na);
    setText('s-temp', gpu.clock_sm_mhz ? d.tempSub(gpu.clock_sm_mhz) : (gpu.name || d.na));
    renderGauge(spTemp, temp != null ? (Number(temp) / 95) * 100 : 0, tempTone, temp != null ? `${Math.round(temp)} / 95 °C` : d.na);

    const pwrLimit = Number(gpu.power_limit_w || 140);
    setText('v-power', gpu.power_w != null ? `${Number(gpu.power_w).toFixed(1)} W` : d.na);
    setText(
      's-power',
      gpu.power_limit_w
        ? d.powerSubLimit(Math.round(gpu.power_limit_w))
        : (isUnified ? d.powerSubUnified : d.powerSubDefault)
    );
    renderGauge(
      document.getElementById('sp-power'),
      gpu.power_w != null ? (Number(gpu.power_w) / pwrLimit) * 100 : 0,
      'green',
      gpu.power_w != null ? `${Number(gpu.power_w).toFixed(1)} / ${Math.round(pwrLimit)} W` : d.na
    );

    let cacheGaugePct = 0;
    let cacheGaugeTone = 'green';
    if (eng) {
      const hasPrefix = Boolean(eng.has_prefix_hit_pct) || eng.prefix_queries > 0;
      const hitText = hasPrefix
        ? d.cacheHitVal(Number(eng.prefix_hit_pct).toFixed(1))
        : d.cacheKvVal(Number(eng.kv_pct).toFixed(1));
      cacheGaugePct = hasPrefix ? Number(eng.prefix_hit_pct || 0) : Number(eng.kv_pct || 0);
      cacheGaugeTone = !hasPrefix && cacheGaugePct >= 85 ? 'amber' : 'green';
      setText('v-cache', hitText);
      setText('m-cache', `KV ${Number(eng.kv_pct || 0).toFixed(0)}%`);
      setText(
        's-cache',
        eng.spec_active
          ? d.cacheSpecSub(Number(eng.spec_per_draft).toFixed(2), Number(eng.spec_accept_pct).toFixed(0))
          : (eng.prefix_queries > 0 ? d.cachePrefixSub(fmtNum(eng.prefix_hits), fmtNum(eng.prefix_queries)) : (hasPrefix ? d.cacheGaugeSub : d.cachePrefixSub(0, 0)))
      );
    } else {
      setText('v-cache', '--');
      setText('m-cache', 'KV --');
      setText('s-cache', d.cacheNone);
    }
    renderGauge(document.getElementById('sp-kv'), cacheGaugePct, cacheGaugeTone, `${cacheGaugePct.toFixed(1)}%`);

    const cpu = data.cpu || {};
    const cpuPct = Number(cpu.pct || 0);
    setText('v-cpu', `${Math.round(cpuPct)}%`);
    setText('s-cpu', d.cpuSub(cpu.cores || 20, data.host || 'linux'));
    renderGauge(document.getElementById('sp-cpu'), cpuPct, cpuPct >= 90 ? 'amber' : 'green', `${Math.round(cpuPct)}%`);

    const disk = data.disk || {};
    setText('v-disk', `${Number(disk.read_mibs || 0).toFixed(1)} MiB/s`);
    setText('s-disk', d.diskSub(Number(disk.write_mibs || 0).toFixed(1)));
    renderSpark(document.getElementById('sp-disk'), h.disk_total, 0, ' MiB/s');

    // Bottom left wavy progress bars with bold percentage callouts
    const kvPct = eng ? Number(eng.kv_pct || 0) : 0;
    const kvPctEl = document.getElementById('bp-kv');
    setText('bp-kv', `${kvPct.toFixed(1)}%`);
    if (kvPctEl) kvPctEl.className = kvPct >= 85 ? 'bar-pct amber' : 'bar-pct accent';
    setText('b-kv-text', d.barKvMeta(eng ? eng.running : 0));
    setWaveBar('b-kv', kvPct, kvPct >= 85 ? 'amber' : 'green', false);

    setText('bn-ai', isUnified ? d.bars.ai : d.barVram);
    const hasGpuVram = !isUnified && gpu.vram_used_gib != null && gpu.vram_total_gib;
    if (hasGpuVram || (mem.compute_gib != null && mem.compute_pct != null)) {
      const usedG = hasGpuVram ? Number(gpu.vram_used_gib) : Number(mem.compute_gib);
      const denom = hasGpuVram ? Number(gpu.vram_total_gib) : Number(mem.compute_total_gib || mem.total_gib || 0);
      const cp = hasGpuVram ? (denom > 0 ? (usedG / denom) * 100 : 0) : Number(mem.compute_pct);
      setText('bp-ai', `${cp.toFixed(0)}%`);
      setText(
        'b-ai-text',
        isUnified
          ? d.barAiMeta(usedG.toFixed(1), denom.toFixed(1))
          : d.barVramMeta(usedG.toFixed(1), denom.toFixed(1))
      );
      setWaveBar('b-ai', cp, cp >= 90 ? 'amber' : 'green', false);
    } else {
      setText('bp-ai', d.na);
      setText('b-ai-text', '');
      setWaveBar('b-ai', 0, 'green', false);
    }

    const ramPct = Number(mem.pct || 0);
    const ramPctEl = document.getElementById('bp-ram');
    setText('bp-ram', `${ramPct.toFixed(0)}%`);
    if (ramPctEl) ramPctEl.className = ramPct >= 90 ? 'bar-pct amber' : 'bar-pct';
    setText('b-ram-text', d.barRamMeta(Number(mem.used_gib || 0).toFixed(1), Number(mem.total_gib || 0).toFixed(1)));
    setWaveBar('b-ram', ramPct, ramPct >= 90 ? 'amber' : 'green', false);

    renderUsageStrip(data);
    renderTable(engines, Array.isArray(data.recent_bursts) ? data.recent_bursts : [], data);
  }

  async function poll(force = false) {
    if (paused && !force) return;
    if (inFlight) return;
    inFlight = true;
    const seq = ++pollSeq;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 3000);
    try {
      const res = await fetch('/api/metrics', { cache: 'no-store', signal: ctrl.signal });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const data = await res.json();
      if (seq === pollSeq && (!paused || force)) {
        render(data);
        maybeRefreshCustomUsage(data);
      }
    } catch (_err) {
      if (seq === pollSeq && (!paused || force)) {
        const d = t();
        document.getElementById('status-dot').className = 'dot err';
        const badge = document.getElementById('live-badge');
        badge.className = 'badge err';
        badge.textContent = d.badgeOffline;
        setText('status-text', d.disconnected);
      }
    } finally {
      clearTimeout(timer);
      inFlight = false;
    }
  }

  function updatePauseButton() {
    const d = t();
    const btn = document.getElementById('btn-pause');
    if (!btn) return;
    btn.textContent = paused ? d.btnResume : d.btnPause;
    btn.setAttribute('aria-pressed', paused ? 'true' : 'false');
  }

  function togglePause() {
    paused = !paused;
    if (paused) ++pollSeq;
    updatePauseButton();
    if (lastData) render(lastData);
    if (!paused) poll(true);
  }

  function manualRefresh() {
    paused = false;
    updatePauseButton();
    poll(true);
    if (selectedPeriod === 'custom') fetchCustomUsage(false);
  }

  function toggleLang() {
    lang = lang === 'zh' ? 'en' : 'zh';
    try {
      localStorage.setItem(LANG_KEY, lang);
    } catch (_e) {
      // ignore storage errors
    }
    applyStaticCopy();
    if (lastData) render(lastData);
  }

  function maybeRefreshCustomUsage(data) {
    if (selectedPeriod !== 'custom' || customState === 'invalid') return;
    const to = document.getElementById('date-to');
    const todayStr = (data && data.usage && data.usage.today_day) || '';
    if (!to || !to.value || !todayStr) return;
    if (to.value >= todayStr && Date.now() - customLastFetchMs >= 5000) {
      fetchCustomUsage(true);
    }
  }

  async function fetchCustomUsage(silent = false) {
    const f = document.getElementById('date-from');
    const to = document.getElementById('date-to');
    if (!f || !to || !f.value || !to.value) return;
    const key = `${f.value}..${to.value}`;
    const seq = ++customFetchSeq;
    if (f.value > to.value) {
      customUsageData = null;
      customRangeKey = key;
      customState = 'invalid';
      if (lastData) render(lastData);
      return;
    }
    if (!silent || key !== customRangeKey) {
      customUsageData = null;
      customRangeKey = key;
      customState = 'loading';
      if (lastData) render(lastData);
    }
    try {
      const res = await fetch(
        `/api/usage?from=${encodeURIComponent(f.value)}&to=${encodeURIComponent(to.value)}`,
        { cache: 'no-store' }
      );
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const json = await res.json();
      if (seq === customFetchSeq) {
        customUsageData = json;
        customRangeKey = key;
        customState = 'ok';
        customLastFetchMs = Date.now();
        if (lastData) render(lastData);
      }
    } catch (_e) {
      if (seq === customFetchSeq) {
        customUsageData = null;
        customState = 'error';
        if (lastData) render(lastData);
      }
    }
  }

  function selectPeriod(p) {
    selectedPeriod = p;
    if (p === 'custom') {
      const f = document.getElementById('date-from');
      const to = document.getElementById('date-to');
      const todayStr = (lastData && lastData.usage && lastData.usage.today_day) || new Date().toISOString().slice(0, 10);
      if (f && !f.value) f.value = todayStr;
      if (to && !to.value) to.value = todayStr;
      fetchCustomUsage(false);
    } else {
      ++customFetchSeq;
    }
    if (lastData) render(lastData);
  }

  function cyclePeriod() {
    const idx = PERIOD_ORDER.indexOf(selectedPeriod);
    selectPeriod(PERIOD_ORDER[(idx + 1) % PERIOD_ORDER.length]);
  }

  function exportUsage(fmt) {
    const view = tableMode === 'daily' ? 'daily' : 'models';
    let qs = `format=${encodeURIComponent(fmt)}&view=${encodeURIComponent(view)}`;
    if (selectedPeriod === 'custom') {
      const f = document.getElementById('date-from');
      const to = document.getElementById('date-to');
      if (!f || !to || !f.value || !to.value || f.value > to.value) return;
      qs += `&from=${encodeURIComponent(f.value)}&to=${encodeURIComponent(to.value)}`;
    } else {
      qs += `&period=${encodeURIComponent(selectedPeriod)}`;
    }
    window.location.href = `/api/usage/export?${qs}`;
  }

  initWaveBars();
  applyStaticCopy();
  document.getElementById('btn-pause').addEventListener('click', togglePause);
  document.getElementById('btn-refresh').addEventListener('click', manualRefresh);
  document.getElementById('btn-lang').addEventListener('click', toggleLang);
  const alertDismiss = document.getElementById('alert-dismiss');
  if (alertDismiss) {
    alertDismiss.addEventListener('click', () => {
      const active = lastData && Array.isArray(lastData.alerts) ? lastData.alerts : [];
      active.forEach((a) => dismissedAlertIds.add(a.id));
      renderAlerts(active);
    });
  }
  const btnExpCsv = document.getElementById('btn-exp-csv');
  const btnExpJson = document.getElementById('btn-exp-json');
  if (btnExpCsv) btnExpCsv.addEventListener('click', () => exportUsage('csv'));
  if (btnExpJson) btnExpJson.addEventListener('click', () => exportUsage('json'));
  document.querySelectorAll('#period-pills .pill').forEach((btn) => {
    btn.addEventListener('click', () => selectPeriod(btn.dataset.period));
  });
  const dateFrom = document.getElementById('date-from');
  const dateTo = document.getElementById('date-to');
  if (dateFrom) dateFrom.addEventListener('change', () => fetchCustomUsage(false));
  if (dateTo) dateTo.addEventListener('change', () => fetchCustomUsage(false));
  const tblLiveBtn = document.getElementById('tbl-tab-live');
  const tblModelsBtn = document.getElementById('tbl-tab-models');
  const tblDailyBtn = document.getElementById('tbl-tab-daily');
  if (tblLiveBtn) tblLiveBtn.addEventListener('click', () => { tableMode = 'live'; if (lastData) render(lastData); });
  if (tblModelsBtn) tblModelsBtn.addEventListener('click', () => { tableMode = 'models'; if (lastData) render(lastData); });
  if (tblDailyBtn) tblDailyBtn.addEventListener('click', () => { tableMode = 'daily'; if (lastData) render(lastData); });

  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const tag = e.target && e.target.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (e.target && e.target.isContentEditable)) return;
    if (e.code === 'Space') {
      if (tag === 'BUTTON' || tag === 'A') return;
      e.preventDefault();
      togglePause();
    } else if (e.key === 'r' || e.key === 'R') {
      e.preventDefault();
      manualRefresh();
    } else if (e.key === 'l' || e.key === 'L') {
      e.preventDefault();
      toggleLang();
    } else if (e.key === 't' || e.key === 'T') {
      e.preventDefault();
      cyclePeriod();
    } else if (e.key === 'm' || e.key === 'M') {
      e.preventDefault();
      const idx = TABLE_MODES.indexOf(tableMode);
      tableMode = TABLE_MODES[(idx + 1) % TABLE_MODES.length];
      if (lastData) render(lastData);
    } else if ((e.key === 'g' || e.key === 'G') && lastData && lastData.gpu && Array.isArray(lastData.gpu.gpus) && lastData.gpu.gpus.length > 1) {
      e.preventDefault();
      selectedGpuIdx = selectedGpuIdx >= lastData.gpu.gpus.length - 1 ? -1 : selectedGpuIdx + 1;
      render(lastData);
    } else if (e.key >= '1' && e.key <= '9' && lastData && Array.isArray(lastData.engines)) {
      const idx = Number(e.key) - 1;
      if (lastData.engines[idx]) {
        selectedId = lastData.engines[idx].id;
        render(lastData);
      }
    }
  });

  poll(true);
  setInterval(() => poll(false), 1000);
})();
