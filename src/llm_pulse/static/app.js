(() => {
  'use strict';

  const LANG_KEY = 'llm-pulse-lang';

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
      barVramText: (used, total, pct) => `${used} / ${total} GiB · ${pct}%`,
      noTpsBackend: '该后端未暴露实时 tok/s',
      cacheHitVal: (pct) => `${pct} % 命中`,
      cacheKvVal: (pct) => `KV ${pct} %`,
      cacheSpecSub: (mul, pct) => `累计投机 ${mul}×（接受率 ${pct}%）`,
      cachePrefixSub: (h, q) => `累计命中 ${h} / ${q}`,
      cacheNone: '无在线引擎',
      cpuSub: (cores, host) => `${cores} 核心 · ${host}`,
      diskSub: (w) => `写入 ${w} MiB/s`,
      bars: {
        kv: 'KV 缓存',
        ai: 'GPU 计算占用',
        ram: '系统统一内存',
      },
      barKvText: (pct, run) => `${pct} % · 运行中 ${run}`,
      barAiText: (used, total, pct) => `${used} / ${total} GiB · ${pct}%（共享内存）`,
      barRamText: (used, total, pct) => `${used} / ${total} GiB · ${pct}%`,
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
      btnPause: 'Space 暂停',
      btnResume: 'Space 继续',
      btnRefresh: 'r 立即刷新',
      hintKeys: 'L 切换语言 · 1–3 切换模型',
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
      barVramText: (used, total, pct) => `${used} / ${total} GiB · ${pct}%`,
      noTpsBackend: 'backend has no live tok/s',
      cacheHitVal: (pct) => `${pct} % hit`,
      cacheKvVal: (pct) => `KV ${pct} %`,
      cacheSpecSub: (mul, pct) => `cum. spec ${mul}× (${pct}% accept)`,
      cachePrefixSub: (h, q) => `cum. prefix ${h} / ${q}`,
      cacheNone: 'no active engine',
      cpuSub: (cores, host) => `${cores} cores · ${host}`,
      diskSub: (w) => `write ${w} MiB/s`,
      bars: {
        kv: 'KV Cache',
        ai: 'GPU Compute Alloc',
        ram: 'System Unified RAM',
      },
      barKvText: (pct, run) => `${pct} % · running ${run}`,
      barAiText: (used, total, pct) => `${used} / ${total} GiB · ${pct}% (shared)`,
      barRamText: (used, total, pct) => `${used} / ${total} GiB · ${pct}%`,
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
      btnPause: 'Space Pause',
      btnResume: 'Space Resume',
      btnRefresh: 'r Refresh',
      hintKeys: 'L Language · 1–3 Switch model',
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

  let lang = loadLang();
  let selectedId = null;
  let paused = false;
  let lastData = null;
  let inFlight = false;
  let pollSeq = 0;
  let pulsePhase = 0;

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
    setText('btn-refresh', d.btnRefresh);
    setText('hint-keys', d.hintKeys);
    setText('footer-right', d.footerRight);
    updatePauseButton();
  }

  function initSegBars() {
    document.querySelectorAll('.seg-bar[data-segs]').forEach((bar) => {
      const count = Number(bar.dataset.segs) || 30;
      const frag = document.createDocumentFragment();
      for (let i = 0; i < count; i++) {
        const cell = document.createElement('span');
        cell.className = 'seg-cell';
        frag.appendChild(cell);
      }
      bar.replaceChildren(frag);
    });
  }

  function setSegBar(id, pct, tone = 'green', indeterminate = false) {
    const bar = document.getElementById(id);
    if (!bar) return;
    const cells = bar.children;
    const n = cells.length;
    if (!n) return;
    const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
    bar.setAttribute('aria-valuenow', String(Math.round(clamped)));

    if (indeterminate) {
      const span = Math.max(4, Math.floor(n * 0.14));
      const head = pulsePhase % n;
      for (let i = 0; i < n; i++) {
        const dist = (i - head + n) % n;
        cells[i].className = dist < span ? 'seg-cell pulse' : 'seg-cell';
      }
      return;
    }

    const filled = Math.round((clamped / 100) * n);
    const onCls = tone === 'amber' ? 'seg-cell on amber' : (tone === 'red' ? 'seg-cell on red' : 'seg-cell on');
    for (let i = 0; i < n; i++) {
      cells[i].className = i < filled ? onCls : 'seg-cell';
    }
  }

  function renderSpark(el, values, fixedMax) {
    if (!el) return;
    const arr = Array.isArray(values) && values.length ? values : Array(28).fill(0);
    const maxVal = fixedMax || Math.max(1, ...arr);
    if (el.childElementCount !== arr.length) {
      const frag = document.createDocumentFragment();
      for (let i = 0; i < arr.length; i++) {
        const s = document.createElement('span');
        s.className = 'spark-bar zero';
        frag.appendChild(s);
      }
      el.replaceChildren(frag);
    }
    const bars = el.children;
    for (let i = 0; i < arr.length; i++) {
      const v = Number(arr[i]) || 0;
      const bar = bars[i];
      if (v <= 0) {
        bar.classList.add('zero');
        bar.style.height = '2px';
      } else {
        bar.classList.remove('zero');
        const pct = Math.max(10, Math.min(100, (v / maxVal) * 100));
        bar.style.height = pct.toFixed(0) + '%';
      }
    }
  }

  function renderTabs(engines) {
    const box = document.getElementById('engine-tabs');
    if (!box) return;
    if (!engines.length) {
      box.replaceChildren();
      return;
    }
    if (!selectedId || !engines.some((e) => e.id === selectedId)) {
      const main = engines.find((e) => e.role === 'main') || engines[0];
      selectedId = main.id;
    }

    const existing = new Map();
    Array.from(box.children).forEach((btn) => {
      if (btn.dataset && btn.dataset.engineId) existing.set(btn.dataset.engineId, btn);
    });
    const wantedIds = new Set(engines.map((e) => e.id));
    existing.forEach((btn, id) => {
      if (!wantedIds.has(id)) btn.remove();
    });

    engines.forEach((e, idx) => {
      let btn = existing.get(e.id);
      if (!btn) {
        btn = document.createElement('button');
        btn.type = 'button';
        btn.dataset.engineId = e.id;
        btn.addEventListener('click', () => {
          selectedId = e.id;
          if (lastData) render(lastData);
        });
        box.appendChild(btn);
      }
      const isActive = e.id === selectedId;
      btn.className = isActive ? 'tab active' : 'tab';
      btn.setAttribute('aria-pressed', isActive ? 'true' : 'false');
      const label = `${idx + 1} ${e.model_name}`;
      if (btn.textContent !== label) btn.textContent = label;
    });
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

  function renderTable(engines, recent) {
    const d = t();
    const tbody = document.getElementById('tbl-body');
    if (!tbody) return;
    const frag = document.createDocumentFragment();

    if (recent.length > 0) {
      setText('tbl-title', d.tblBurstsTitle);
      setText('tbl-sub', d.tblBurstsSub(engines.length));
      buildTableHead(d.tblBurstsCols);
      recent.slice(0, 6).forEach((r) => {
        const tr = document.createElement('tr');
        const stCls =
          r.status === 'Live' ? 'st-live' :
          r.status === 'Done' ? 'st-done' : 'st-warn';
        const stLabel = d.burstStatus[r.status] || String(r.status || '--');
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
          e.state === 'Idle' ? 'st-done' : 'st-idle';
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

  const BACKEND_LABELS = {
    vllm: 'vLLM',
    sglang: 'SGLang',
    llamacpp: 'llama.cpp',
    strata: 'Strata',
    ollama: 'Ollama',
  };

  function render(data) {
    const d = t();
    lastData = data;
    pulsePhase += 3;
    const engines = Array.isArray(data.engines) ? data.engines : [];
    renderTabs(engines);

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
      } else {
        dot.className = 'dot idle';
        setText('status-text', eng ? d.states.Idle : d.states.Offline);
      }
    }

    // Model state strip
    document.querySelectorAll('.st').forEach((el) => {
      const key = el.dataset.st;
      const label = d.states[key] || key;
      const active = key === state;
      el.classList.toggle('on', active);
      el.textContent = active ? `[${label}]` : label;
    });

    if (eng) {
      setText('state-meta', d.stateMeta(eng.running, eng.waiting, fmtNum(eng.gen_total), fmtNum(eng.prompt_total)));
      const isBusy = state === 'Generating' || state === 'Reading';
      if (isBusy && eng.kv_pct < 2.0) {
        setSegBar('state-bar', 0, 'green', true);
      } else {
        setSegBar('state-bar', eng.kv_pct, eng.kv_pct >= 85 ? 'amber' : 'green', false);
      }
    } else {
      setText('state-meta', d.noEngineDesc);
      setSegBar('state-bar', 0, 'green', false);
    }

    // 8 Metric cards
    const h = data.history || {};
    const eh = eng && eng.history ? eng.history : { gen_tps: [], prefill_tps: [], kv_pct: [] };

    if (eng && eng.supports_tps === false) {
      setText('v-speed', '--');
      setText('s-speed', d.noTpsBackend);
    } else {
      setText('v-speed', `${Number(eng ? eng.gen_tps : 0).toFixed(1)} tok/s`);
      setText(
        's-speed',
        d.speedSub(Number(eng ? eng.prefill_tps : 0).toFixed(1), Number((data.aggregate || {}).gen_tps || 0).toFixed(1))
      );
    }
    renderSpark(document.getElementById('sp-speed'), eh.gen_tps, 0);

    const gpu = data.gpu || {};
    setText('v-gpu', gpu.available ? `${Math.round(gpu.util_pct || 0)} %` : d.na);
    setText('s-gpu', gpu.name || d.na);
    renderSpark(document.getElementById('sp-gpu'), h.gpu_util, 100);

    const mem = data.memory || {};
    const isUnified = mem.is_unified !== false;
    setText('t-mem', isUnified ? d.cards.mem : d.vramTitle);
    if (!isUnified && mem.compute_gib != null && mem.compute_total_gib) {
      setText('v-mem', `${Number(mem.compute_gib).toFixed(1)} / ${Number(mem.compute_total_gib).toFixed(0)} GiB`);
      setText('s-mem', `${gpu.compute_procs || 0} CUDA procs`);
    } else {
      setText('v-mem', `${Number(mem.used_gib || 0).toFixed(1)} / ${Number(mem.total_gib || 0).toFixed(0)} GiB`);
      setText(
        's-mem',
        mem.compute_gib != null
          ? d.memSubProcs(Number(mem.compute_gib).toFixed(1), gpu.compute_procs || 0)
          : d.memSubAvail(Number(mem.avail_gib || 0).toFixed(1))
      );
    }
    renderSpark(document.getElementById('sp-mem'), h.mem_pct, 100);

    const temp = gpu.temp_c;
    const spTemp = document.getElementById('sp-temp');
    if (spTemp) {
      spTemp.className = 'spark ' + (temp != null && temp >= 80 ? 'red' : 'amber');
    }
    setText('v-temp', temp != null ? `${Math.round(temp)} °C` : d.na);
    setText('s-temp', gpu.clock_sm_mhz ? d.tempSub(gpu.clock_sm_mhz) : (gpu.name || d.na));
    renderSpark(spTemp, h.gpu_temp, 95);

    setText('v-power', gpu.power_w != null ? `${Number(gpu.power_w).toFixed(1)} W` : d.na);
    setText(
      's-power',
      gpu.power_limit_w
        ? d.powerSubLimit(Math.round(gpu.power_limit_w))
        : (isUnified ? d.powerSubUnified : d.powerSubDefault)
    );
    renderSpark(document.getElementById('sp-power'), h.gpu_power, gpu.power_limit_w || 140);

    if (eng) {
      const hitText = eng.prefix_queries > 0
        ? d.cacheHitVal(Number(eng.prefix_hit_pct).toFixed(1))
        : d.cacheKvVal(Number(eng.kv_pct).toFixed(1));
      setText('v-cache', hitText);
      setText(
        's-cache',
        eng.spec_active
          ? d.cacheSpecSub(Number(eng.spec_per_draft).toFixed(2), Number(eng.spec_accept_pct).toFixed(0))
          : d.cachePrefixSub(fmtNum(eng.prefix_hits), fmtNum(eng.prefix_queries))
      );
    } else {
      setText('v-cache', '--');
      setText('s-cache', d.cacheNone);
    }
    renderSpark(document.getElementById('sp-kv'), eh.kv_pct, 100);

    const cpu = data.cpu || {};
    setText('v-cpu', `${Math.round(cpu.pct || 0)} %`);
    setText('s-cpu', d.cpuSub(cpu.cores || 20, data.host || 'gb10'));
    renderSpark(document.getElementById('sp-cpu'), h.cpu_pct, 100);

    const disk = data.disk || {};
    setText('v-disk', `${Number(disk.read_mibs || 0).toFixed(1)} MiB/s`);
    setText('s-disk', d.diskSub(Number(disk.write_mibs || 0).toFixed(1)));
    renderSpark(document.getElementById('sp-disk'), h.disk_total, 0);

    // Bottom left segmented bars
    const kvPct = eng ? Number(eng.kv_pct || 0) : 0;
    setText('b-kv-text', d.barKvText(kvPct.toFixed(1), eng ? eng.running : 0));
    setSegBar('b-kv', kvPct, kvPct >= 85 ? 'amber' : 'green', false);

    setText('bn-ai', isUnified ? d.bars.ai : d.barVram);
    if (mem.compute_gib != null && mem.compute_pct != null) {
      const denom = mem.compute_total_gib || mem.total_gib || 0;
      setText(
        'b-ai-text',
        isUnified
          ? d.barAiText(Number(mem.compute_gib).toFixed(1), Number(denom).toFixed(1), Number(mem.compute_pct).toFixed(0))
          : d.barVramText(Number(mem.compute_gib).toFixed(1), Number(denom).toFixed(1), Number(mem.compute_pct).toFixed(0))
      );
      setSegBar('b-ai', mem.compute_pct, 'green', false);
    } else {
      setText('b-ai-text', d.na);
      setSegBar('b-ai', 0, 'green', false);
    }

    const ramPct = Number(mem.pct || 0);
    setText(
      'b-ram-text',
      d.barRamText(Number(mem.used_gib || 0).toFixed(1), Number(mem.total_gib || 0).toFixed(1), ramPct.toFixed(0))
    );
    setSegBar('b-ram', ramPct, ramPct >= 90 ? 'amber' : 'green', false);

    renderTable(engines, Array.isArray(data.recent_bursts) ? data.recent_bursts : []);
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
    updatePauseButton();
    if (lastData) render(lastData);
    if (!paused) poll(true);
  }

  function manualRefresh() {
    paused = false;
    updatePauseButton();
    poll(true);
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

  initSegBars();
  applyStaticCopy();
  document.getElementById('btn-pause').addEventListener('click', togglePause);
  document.getElementById('btn-refresh').addEventListener('click', manualRefresh);
  document.getElementById('btn-lang').addEventListener('click', toggleLang);

  document.addEventListener('keydown', (e) => {
    if (e.target && (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA')) return;
    if (e.code === 'Space') {
      e.preventDefault();
      togglePause();
    } else if (e.key === 'r' || e.key === 'R') {
      e.preventDefault();
      manualRefresh();
    } else if (e.key === 'l' || e.key === 'L') {
      e.preventDefault();
      toggleLang();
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
