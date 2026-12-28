/* ==========================================================================
   精琢 V1.2.5 · 命理画卷前端逻辑
   - 莫奈《睡莲》印象派动态水光画布
   - 八字排盘（6tail / lunar-python）
   - 紫微斗数 · 天地人三盘（SylarLong / iztro v2.6.5）
   ========================================================================== */

(() => {
  'use strict';

  const nowInit = new Date();

  const state = {
    mode: 'bazi', // 'bazi' | 'ziwei'
    // 八字状态
    chart: null,
    chartSignature: '',
    plainText: '',
    activeDaYunIndex: 0,
    activeLiuNianIndex: 0,
    liuYueReqId: 0,
    leapMonthOfYear: 0,
    // 紫微状态
    zwPlate: 'heaven', // 'heaven' | 'earth' | 'human'
    zwAstrolabe: null,
    zwHoroscope: null,
    zwSelectedPalaceIdx: null,
    zwHoroYear: nowInit.getFullYear(),
    zwHoroMonth: nowInit.getMonth() + 1,
    zwShowSelfMut: true,
    zwShowFly: true,
    zwShowLines: true,
    zwShowHoro: true,
    zwSelfMutagens: null,
    zwPlainText: '',
    zwBirthSolarYear: 1996,
    // 四柱反推状态
    revLastResult: null,
    // 最近一次排盘快照（用于 AI 回答收藏时准确关联命主资料）
    lastPayload: null,
    lastReversePillars: null,
  };

  // =========================================================================
  // 1. 莫奈《睡莲》印象派水光画布引擎
  // =========================================================================
  function initMonetPondCanvas() {
    const canvas = document.getElementById('monet-pond-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let width = 0;
    let height = 0;
    let dpr = Math.min(window.devicePixelRatio || 1, 2);
    let strokes = [];
    let pads = [];
    let blossoms = [];

    function seedScene() {
      const strokePalette = [
        'rgba(130, 178, 174, 0.22)',
        'rgba(147, 181, 209, 0.20)',
        'rgba(176, 168, 211, 0.19)',
        'rgba(153, 188, 162, 0.18)',
        'rgba(235, 200, 209, 0.18)',
        'rgba(248, 241, 224, 0.24)',
        'rgba(104, 152, 164, 0.14)',
      ];
      strokes = [];
      const strokeCount = Math.min(95, Math.max(48, Math.floor((width * height) / 19000)));
      for (let i = 0; i < strokeCount; i++) {
        strokes.push({
          x: Math.random() * width,
          y: Math.random() * height,
          len: 55 + Math.random() * 140,
          thick: 6 + Math.random() * 16,
          color: strokePalette[i % strokePalette.length],
          phase: Math.random() * Math.PI * 2,
          speed: 0.25 + Math.random() * 0.45,
          amp: 6 + Math.random() * 14,
        });
      }

      const anchors = [
        { rx: 0.08, ry: 0.16, r: 52, rot: 0.4, flower: true },
        { rx: 0.15, ry: 0.22, r: 34, rot: 1.9, flower: false },
        { rx: 0.05, ry: 0.56, r: 44, rot: 2.6, flower: false },
        { rx: 0.11, ry: 0.84, r: 58, rot: 0.9, flower: true },
        { rx: 0.19, ry: 0.90, r: 36, rot: 4.1, flower: false },
        { rx: 0.92, ry: 0.14, r: 56, rot: 3.3, flower: true },
        { rx: 0.85, ry: 0.21, r: 32, rot: 5.1, flower: false },
        { rx: 0.95, ry: 0.52, r: 46, rot: 1.4, flower: false },
        { rx: 0.89, ry: 0.82, r: 62, rot: 2.2, flower: true },
        { rx: 0.81, ry: 0.88, r: 38, rot: 4.8, flower: false },
      ];

      pads = anchors.map((a, idx) => ({
        baseX: a.rx * width,
        baseY: a.ry * height,
        rx: a.r * (width < 768 ? 0.68 : 1),
        ry: a.r * 0.54 * (width < 768 ? 0.68 : 1),
        rot: a.rot,
        phase: idx * 0.9,
        hue: idx % 2 === 0 ? 'rgba(116, 162, 138, 0.34)' : 'rgba(98, 148, 132, 0.28)',
        rim: 'rgba(170, 206, 184, 0.36)',
      }));

      const flowerColors = [
        { outer: 'rgba(229, 168, 182, 0.58)', inner: 'rgba(252, 234, 238, 0.82)' },
        { outer: 'rgba(218, 180, 205, 0.54)', inner: 'rgba(255, 249, 241, 0.84)' },
        { outer: 'rgba(239, 185, 193, 0.56)', inner: 'rgba(255, 250, 244, 0.85)' },
        { outer: 'rgba(206, 188, 224, 0.52)', inner: 'rgba(253, 246, 248, 0.84)' },
      ];

      blossoms = anchors
        .filter((a) => a.flower)
        .map((a, idx) => ({
          baseX: a.rx * width + (idx % 2 === 0 ? 12 : -12),
          baseY: a.ry * height - 8,
          size: (width < 768 ? 17 : 24) + (idx % 2) * 5,
          phase: idx * 1.4,
          palette: flowerColors[idx % flowerColors.length],
        }));
    }

    function resize() {
      width = window.innerWidth;
      height = window.innerHeight;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      seedScene();
      drawFrame(0);
    }

    function drawLilyPad(p, t) {
      const dx = Math.sin(t * 0.45 + p.phase) * 5;
      const dy = Math.cos(t * 0.35 + p.phase) * 3;
      ctx.save();
      ctx.translate(p.baseX + dx, p.baseY + dy);
      ctx.rotate(Math.sin(t * 0.25 + p.phase) * 0.05);

      ctx.beginPath();
      ctx.ellipse(3, 6, p.rx * 1.04, p.ry * 1.04, 0, 0, Math.PI * 2);
      ctx.fillStyle = 'rgba(67, 108, 114, 0.11)';
      ctx.fill();

      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.ellipse(0, 0, p.rx, p.ry, 0, p.rot + 0.28, p.rot + Math.PI * 2 - 0.16);
      ctx.closePath();
      ctx.fillStyle = p.hue;
      ctx.fill();
      ctx.strokeStyle = p.rim;
      ctx.lineWidth = 1.2;
      ctx.stroke();
      ctx.restore();
    }

    function drawBlossom(b, t) {
      const dx = Math.sin(t * 0.45 + b.phase) * 5;
      const dy = Math.cos(t * 0.38 + b.phase) * 3;
      ctx.save();
      ctx.translate(b.baseX + dx, b.baseY + dy);

      const rippleR = b.size * (1.55 + 0.28 * Math.sin(t * 0.7 + b.phase));
      ctx.beginPath();
      ctx.ellipse(0, 5, rippleR, rippleR * 0.42, 0, 0, Math.PI * 2);
      ctx.strokeStyle = 'rgba(255, 252, 245, 0.35)';
      ctx.lineWidth = 1;
      ctx.stroke();

      for (let i = 0; i < 7; i++) {
        const angle = (Math.PI * 2 * i) / 7 + Math.sin(t * 0.2 + b.phase) * 0.06;
        ctx.save();
        ctx.rotate(angle);
        ctx.beginPath();
        ctx.ellipse(b.size * 0.46, 0, b.size * 0.5, b.size * 0.21, 0, 0, Math.PI * 2);
        ctx.fillStyle = b.palette.outer;
        ctx.fill();
        ctx.restore();
      }

      for (let i = 0; i < 6; i++) {
        const angle = (Math.PI * 2 * i) / 6 + 0.3;
        ctx.save();
        ctx.rotate(angle);
        ctx.beginPath();
        ctx.ellipse(b.size * 0.28, 0, b.size * 0.32, b.size * 0.15, 0, 0, Math.PI * 2);
        ctx.fillStyle = b.palette.inner;
        ctx.fill();
        ctx.restore();
      }

      const grad = ctx.createRadialGradient(0, 0, 1, 0, 0, b.size * 0.25);
      grad.addColorStop(0, 'rgba(244, 206, 114, 0.92)');
      grad.addColorStop(1, 'rgba(235, 190, 96, 0)');
      ctx.beginPath();
      ctx.arc(0, 0, b.size * 0.25, 0, Math.PI * 2);
      ctx.fillStyle = grad;
      ctx.fill();
      ctx.restore();
    }

    function drawFrame(t) {
      ctx.clearRect(0, 0, width, height);
      for (let i = 0; i < strokes.length; i++) {
        const s = strokes[i];
        const drift = Math.sin(t * s.speed + s.phase) * s.amp;
        ctx.beginPath();
        ctx.ellipse(s.x + drift, s.y, s.len * 0.5, s.thick * 0.5, 0, 0, Math.PI * 2);
        ctx.fillStyle = s.color;
        ctx.fill();
      }
      for (let i = 0; i < pads.length; i++) drawLilyPad(pads[i], t);
      for (let i = 0; i < blossoms.length; i++) drawBlossom(blossoms[i], t);
    }

    resize();
    window.addEventListener('resize', () => {
      resize();
      if (state.mode === 'ziwei') drawZiweiLines();
    });

    if (!reducedMotion) {
      let lastTs = 0;
      const start = performance.now();
      const loop = (now) => {
        if (!document.hidden && now - lastTs > 36) {
          lastTs = now;
          drawFrame((now - start) / 1000);
        }
        requestAnimationFrame(loop);
      };
      requestAnimationFrame(loop);
    }
  }

  // =========================================================================
  // 2. DOM 引用与通用工具
  // =========================================================================
  const el = {
    name: document.getElementById('inputName'),
    year: document.getElementById('inputYear'),
    month: document.getElementById('inputMonth'),
    day: document.getElementById('inputDay'),
    hour: document.getElementById('inputHour'),
    minute: document.getElementById('inputMinute'),
    hourUnknown: document.getElementById('hourUnknown'),
    leapWrap: document.getElementById('leapMonthWrap'),
    leapCheckbox: document.getElementById('isLeapMonth'),
    leapChipText: document.getElementById('leapChipText'),
    btnToggleAdvanced: document.getElementById('btnToggleAdvanced'),
    advancedDrawer: document.getElementById('advancedDrawer'),
    advancedSummaryText: document.getElementById('advancedSummaryText'),
    btnSubmit: document.getElementById('btnSubmit'),
    btnNow: document.getElementById('btnNow'),
    btnCopyText: document.getElementById('btnCopyText'),
    btnPrint: document.getElementById('btnPrint'),
    errorBanner: document.getElementById('errorBanner'),
    emptyState: document.getElementById('emptyState'),
    chartCanvas: document.getElementById('chartCanvas'),
    ziweiCanvas: document.getElementById('ziweiCanvas'),
    toast: document.getElementById('toast'),
    // 紫微控件
    zwHoroYear: document.getElementById('zwHoroYear'),
    zwHoroMonth: document.getElementById('zwHoroMonth'),
    zwPrevYear: document.getElementById('zwPrevYear'),
    zwNextYear: document.getElementById('zwNextYear'),
    zwTodayBtn: document.getElementById('zwTodayBtn'),
    zwShowSelfMut: document.getElementById('zwShowSelfMut'),
    zwShowFly: document.getElementById('zwShowFly'),
    zwShowLines: document.getElementById('zwShowLines'),
    zwShowHoro: document.getElementById('zwShowHoro'),
    // 四柱反推控件
    dateInputRow: document.getElementById('dateInputRow'),
    reverseInputPanel: document.getElementById('reverseInputPanel'),
    revSizhuText: document.getElementById('revSizhuText'),
    revYearHint: document.getElementById('revYearHint'),
    revYearGz: document.getElementById('revYearGz'),
    revMonthGz: document.getElementById('revMonthGz'),
    revDayGz: document.getElementById('revDayGz'),
    revHourGz: document.getElementById('revHourGz'),
    btnReverseSizhu: document.getElementById('btnReverseSizhu'),
    reverseResultsPanel: document.getElementById('reverseResultsPanel'),
    revResultsSummary: document.getElementById('revResultsSummary'),
    revResultsSectBadge: document.getElementById('revResultsSectBadge'),
    revCandidatesGrid: document.getElementById('revCandidatesGrid'),
    reverseNoticeBanner: document.getElementById('reverseNoticeBanner'),
    revNoticeText: document.getElementById('revNoticeText'),
    btnBackToReverse: document.getElementById('btnBackToReverse'),
    btnDismissRevNotice: document.getElementById('btnDismissRevNotice'),
    // 命例通讯录控件
    saveToContacts: document.getElementById('saveToContacts'),
    saveToContactsReverse: document.getElementById('saveToContactsReverse'),
    btnOpenContacts: document.getElementById('btnOpenContacts'),
    contactsCountBadge: document.getElementById('contactsCountBadge'),
    contactsModal: document.getElementById('contactsModal'),
    contactsDrawer: document.getElementById('contactsDrawer'),
    btnCloseContacts: document.getElementById('btnCloseContacts'),
    contactsTotalPill: document.getElementById('contactsTotalPill'),
    contactsSearchInput: document.getElementById('contactsSearchInput'),
    btnClearContactsSearch: document.getElementById('btnClearContactsSearch'),
    contactsList: document.getElementById('contactsList'),
  };

  let toastTimer = null;
  function showToast(msg) {
    el.toast.textContent = msg;
    el.toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.toast.classList.remove('show'), 2300);
  }

  function showError(msg) {
    if (!msg) {
      el.errorBanner.hidden = true;
      el.errorBanner.textContent = '';
    } else {
      el.errorBanner.textContent = msg;
      el.errorBanner.hidden = false;
    }
    updateCanvasVisibility();
  }

  function getSelectedRadio(name) {
    const checked = document.querySelector(`input[name="${name}"]:checked`);
    return checked ? checked.value : '';
  }

  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function colorizedGanZhi(gan, ganWx, zhi, zhiWx) {
    return `<span class="wx-text-${escapeHtml(ganWx)}">${escapeHtml(gan)}</span><span class="wx-text-${escapeHtml(zhiWx)}">${escapeHtml(zhi)}</span>`;
  }

  function hourToTimeIndex(hour) {
    const h = ((Number(hour) % 24) + 24) % 24;
    if (h === 0) return 0;
    if (h === 23) return 12;
    return Math.floor((h + 1) / 2);
  }

  // =========================================================================
  // 3. 模式切换（八字排盘 <-> 紫微斗数 · 天地人三盘）
  // =========================================================================
  function switchMode(newMode) {
    state.mode = newMode === 'ziwei' ? 'ziwei' : 'bazi';

    document.querySelectorAll('.mode-tab').forEach((btn) => {
      const active = btn.dataset.mode === state.mode;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });

    if (state.mode === 'ziwei' && state.chart && !state.zwAstrolabe && !isHourUnknown()) {
      computeAndRenderZiwei(false);
    }
    updateCanvasVisibility();
    if (state.mode === 'ziwei' && state.zwAstrolabe) {
      requestAnimationFrame(() => drawZiweiLines());
    }
  }

  // 统一控制两套盘与空状态的显隐：未起盘或出错时旧盘一律隐藏
  // 当前这张盘是否「时辰不确定」
  function isHourUnknown() {
    return Boolean(state.lastPayload && state.lastPayload.hour_known === false);
  }

  function setHourUnknown(flag) {
    if (!el.hourUnknown) return;
    el.hourUnknown.checked = Boolean(flag);
    [el.hour, el.minute].forEach((inp) => {
      inp.disabled = Boolean(flag);
      if (inp.parentElement) inp.parentElement.classList.toggle('is-disabled', Boolean(flag));
    });
  }

  // 时辰不确定时：AI 范围固定为仅解八字
  function syncAiScopeLock() {
    const lock = isHourUnknown();
    const bazi = document.getElementById('aiScopeBazi');
    if (lock && bazi) bazi.checked = true;
    ['aiScopeBoth', 'aiScopeZiwei'].forEach((id) => {
      const inp = document.getElementById(id);
      if (!inp) return;
      inp.disabled = lock;
      const lab = document.querySelector(`label[for="${id}"]`);
      if (lab) lab.classList.toggle('is-locked', lock);
    });
    if (!lock) {
      const both = document.getElementById('aiScopeBoth');
      const bz = document.getElementById('aiScopeBazi');
      if (bz && bz.checked && both && state.aiScopeWasLocked) both.checked = true;
    }
    state.aiScopeWasLocked = lock;
  }

  function updateCanvasVisibility() {
    const hasChart = Boolean(state.chart);
    const unk = hasChart && isHourUnknown();
    el.chartCanvas.hidden = !(state.mode === 'bazi' && hasChart);
    el.ziweiCanvas.hidden = !(state.mode === 'ziwei' && hasChart && state.zwAstrolabe && !unk);
    const zuc = document.getElementById('ziweiUnknownCard');
    if (zuc) zuc.hidden = !(state.mode === 'ziwei' && unk);
    if (el.emptyState) {
      const errShown = el.errorBanner && !el.errorBanner.hidden;
      el.emptyState.hidden = hasChart || errShown;
    }
  }

  // =========================================================================
  // 岁运时间轴 × 结论卡（数据来自 /api/paipan 的 risk_timeline，缺失则不显示）
  // =========================================================================
  const TL_RULES = {
    S1: { domain: 'body', plain: '以前老数据里，碰上这种年份，生病或磕碰受伤的记录多一点。' },
    S2: { domain: 'money', plain: '以前老数据里，碰上这种年份，花大钱或破财的记录多一点（只针对一部分命盘格局）。' },
    K9: { domain: 'work', plain: '以前老数据里，对男性来说，碰上这种年份，换岗丢工作、降职或破财的记录多一点。' },
  };
  const TL_DOMAIN = {
    body: ['身体', '身体与意外'],
    money: ['钱财', '钱财与花销'],
    work: ['工作/破财', '工作变动与破财'],
    love: ['感情', '感情（老数据只数了结婚，分不出好坏）'],
    romance: ['恋爱/同居', '恋爱与同居'],
  };
  const TL_DOMAIN_ORDER = ['body', 'money', 'work', 'love', 'romance'];
  const tl = { items: [], pageStart: 0, sel: null, thisYear: new Date().getFullYear() };

  function tlText(v) {
    return typeof v === 'string' ? v : '';
  }

  // 整理信号：只显示 primary / aux；tier 缺失或异常时 S1/S2/K9 按 primary，其余按 aux
  // 时辰不确定时只保留只看日柱和流年的信号
  const TL_HOUR_FREE_IDS = new Set(['S1', 'K9', 'B9', 'liunian_cai_branch', 'M-02']);

  function tlCleanSignals(sigs, age) {
    if (!Array.isArray(sigs)) return [];
    const hourUnk = isHourUnknown();
    const out = [];
    sigs.forEach((sg) => {
      if (!sg || typeof sg !== 'object') return;
      const id = tlText(sg.id);
      if (hourUnk && !TL_HOUR_FREE_IDS.has(id)) return;
      const rule = TL_RULES[id];
      const domain = TL_DOMAIN[sg.domain] ? sg.domain : (rule ? rule.domain : '');
      if (!domain) return;
      // 18 岁以下不显示钱财、事业、感情类信号
      if (age !== null && age < 18 && domain !== 'body') return;
      const tier = sg.tier === 'primary' || sg.tier === 'aux' ? sg.tier : (rule ? 'primary' : 'aux');
      const ratio = sg.ratio === null || sg.ratio === '' || typeof sg.ratio === 'boolean' ? NaN : Number(sg.ratio);
      let plain = tlText(sg.plain).trim();
      if (!plain) {
        plain = rule ? rule.plain : `这一年在${TL_DOMAIN[domain][1]}这块有一条补充参考。`;
      }
      const sub = Array.isArray(sg.sub_notes) ? sg.sub_notes : (typeof sg.sub_notes === 'string' ? [sg.sub_notes] : []);
      out.push({
        id,
        domain,
        group: domain,
        hide: false,
        subNotes: sub
          .map((x) => {
            if (typeof x === 'string') return x;
            if (x && typeof x === 'object') {
              return [tlText(x.title), tlText(x.detail)].filter(Boolean).join('：');
            }
            return '';
          })
          .filter((x) => x.trim()),
        tier,
        ratio: Number.isFinite(ratio) && ratio > 0 ? ratio : null,
        ratioLabel: tlText(sg.ratio_label).trim(),
        plain,
        scope: tlText(sg.scope),
        basis: tlText(sg.basis),
        guardrail: tlText(sg.guardrail),
        crossNote: tlText(sg.cross_corpus_note).trim(),
      });
    });
    return out;
  }

  function tlTrimRatio(x) {
    return String(Math.round(x * 100) / 100);
  }

  function clearTimeline() {
    tl.items = [];
    tl.sel = null;
    const card = document.getElementById('timelineCard');
    if (card) {
      card.hidden = true;
      document.getElementById('tlWater').textContent = '';
      document.getElementById('tlCard').textContent = '';
      document.getElementById('tlRange').textContent = '';
    }
    const myth = document.getElementById('mythCard');
    if (myth) {
      myth.hidden = true;
      document.getElementById('mythList').textContent = '';
    }
  }

  // 男命同年合并：财支+M-02 只留一张婚恋卡；B9 与 S2/K9 同年时 B9 不单独成行（依据仍放“查看依据”，不叠加倍数）
  function tlApplyMerge(signals) {
    const male = !(state.lastPayload && state.lastPayload.gender === '女');
    if (!male) return;
    const has = (id) => signals.some((x) => x.id === id);
    if (has('M-02')) {
      signals.forEach((x) => { if (x.id === 'liunian_cai_branch') x.hide = true; });
    }
    // 同年有 K9：只出 K9 一条财务/事业提示，S2、B9 并进依据；没有 K9 时 B9 并进 S2
    if (has('K9')) {
      signals.forEach((x) => { if (x.id === 'S2' || x.id === 'B9') x.hide = true; });
    } else if (has('B9') && has('S2')) {
      signals.forEach((x) => { if (x.id === 'B9') x.hide = true; });
    }
  }

  // 紫微 M-05（飞D恋爱/同居提示）：只读 buildZiweiThreePlateBundle 的导出，不改命中逻辑
  function tlM05Signal(entry) {
    return {
      id: 'M-05',
      domain: 'love',
      group: 'romance',
      hide: false,
      subNotes: [],
      tier: 'aux',
      ratio: null,
      ratioLabel: '',
      plain: '以前老数据里，这种年份谈恋爱或同居的记录多一点，但分不出好坏；不是看领证结婚，这条证据也比较弱。',
      scope: '',
      basis: `紫微二四为肩体→用飞D：大子飞忌入流兄，或大兄飞忌入流子（19–42 岁口径）。本年命中：${entry.hits.join('、')}（约 ${entry.age} 岁）。原记录 1.45 倍（留出 1.71 倍）。4420 人年是整组规则的样本，M-05 单项样本量没有单列。`,
      guardrail: '只看谈恋爱或同居，不预测领证结婚；这条证据偏弱，还没在别的数据里复查过。',
    };
  }

  function tlCleanNotes(raw) {
    const map = new Map();
    if (!Array.isArray(raw)) return map;
    raw.forEach((n) => {
      if (!n || typeof n !== 'object') return;
      const year = parseInt(n.year, 10);
      if (!Number.isInteger(year)) return;
      const str = (v) => (typeof v === 'string' ? v.trim() : '');
      const details = Array.isArray(n.details) ? n.details.map(str).filter(Boolean) : [];
      const note = {
        theme: str(n.theme),
        summary: str(n.summary),
        details,
        tag: str(n.evidence_tag) || '传统视角 · 未经统计验证',
        hourNote: str(n.hour_note),
        actionHint: str(n.action_hint),
      };
      if (note.theme || note.summary || details.length || note.hourNote || note.actionHint) map.set(year, note);
    });
    return map;
  }

  // 十年大运底色带：字段缺失时返回空表，页面照常
  function tlCleanBands(raw) {
    const map = new Map();
    if (!Array.isArray(raw)) return map;
    const str = (v) => (typeof v === 'string' ? v.trim() : '');
    raw.forEach((b) => {
      if (!b || typeof b !== 'object') return;
      const year = parseInt(b.year, 10);
      if (!Number.isInteger(year)) return;
      const start = parseInt(b.dayun_start_year, 10);
      const end = parseInt(b.dayun_end_year, 10);
      map.set(year, {
        ganzhi: str(b.dayun_ganzhi),
        start: Number.isInteger(start) ? start : null,
        end: Number.isInteger(end) ? end : null,
        isSwitch: b.is_dayun_switch === true,
        theme: str(b.theme),
        summary: str(b.summary),
        hourNote: str(b.hour_note),
      });
    });
    return map;
  }

  // 辟谣安抚卡：数组为空或缺失时整块隐藏
  function renderMythBusters(raw) {
    const box = document.getElementById('mythCard');
    if (!box) return;
    const list = document.getElementById('mythList');
    list.textContent = '';
    box.hidden = true;
    if (!Array.isArray(raw)) return;
    const str = (v) => (typeof v === 'string' ? v.trim() : '');
    raw.forEach((m) => {
      if (!m || typeof m !== 'object') return;
      const myth = str(m.myth);
      const truth = str(m.truth);
      if (!myth && !truth) return;
      const item = tlEl('article', 'myth-item');
      if (str(m.label)) item.appendChild(tlEl('span', 'myth-label', str(m.label)));
      if (myth) item.appendChild(tlEl('p', 'myth-say', myth));
      if (truth) item.appendChild(tlEl('p', 'myth-truth', truth));
      if (str(m.scope_note)) item.appendChild(tlEl('p', 'myth-fine', str(m.scope_note)));
      if (str(m.dynamic_distinction)) item.appendChild(tlEl('p', 'myth-fine', str(m.dynamic_distinction)));
      if (str(m.source_ref)) item.appendChild(tlEl('p', 'myth-src', str(m.source_ref)));
      list.appendChild(item);
    });
    box.hidden = list.children.length === 0;
  }

  function renderTimeline(raw, m05, notesRaw, bandsRaw) {
    clearTimeline();
    if (!Array.isArray(raw) || raw.length === 0) return;
    const items = [];
    raw.forEach((it) => {
      if (!it || typeof it !== 'object') return;
      const year = parseInt(it.year, 10);
      if (!Number.isInteger(year)) return;
      const age = it.age === null || it.age === undefined || it.age === '' ? NaN : Number(it.age);
      items.push({
        year,
        ganzhi: tlText(it.ganzhi),
        age: Number.isFinite(age) ? age : null,
        signals: tlCleanSignals(it.signals, Number.isFinite(age) ? age : null),
        crossNote: tlText(it.cross_corpus_note).trim(),
      });
    });
    if (items.length === 0) return;
    if (Array.isArray(m05) && !isHourUnknown()) {
      m05.forEach((e) => {
        const target = items.find((x) => x.year === e.year);
        if (target && !target.signals.some((x) => x.id === 'M-05')) target.signals.push(tlM05Signal(e));
      });
    }
    items.forEach((x) => tlApplyMerge(x.signals));
    const notes = tlCleanNotes(notesRaw);
    items.forEach((x) => { x.note = notes.get(x.year) || null; });
    const bands = tlCleanBands(bandsRaw);
    items.forEach((x) => { x.band = bands.get(x.year) || null; });
    items.sort((a, b) => a.year - b.year);
    tl.items = items;
    tl.thisYear = new Date().getFullYear();
    // 页起点：当年开始；当年不在数据里就取最接近的一年
    const years = items.map((x) => x.year);
    tl.pageStart = years.includes(tl.thisYear)
      ? tl.thisYear
      : (years.find((y) => y > tl.thisYear) ?? years[years.length - 1]);
    tl.sel = years.includes(tl.thisYear) ? tl.thisYear : tl.pageStart;
    document.getElementById('timelineCard').hidden = false;
    drawTimeline();
  }

  function tlPageItems() {
    return tl.items.filter((x) => x.year >= tl.pageStart && x.year < tl.pageStart + 10);
  }

  // 相邻两段大运交替用两种底色
  function tlBandTone(b) {
    const starts = [...new Set(tl.items.filter((x) => x.band && x.band.start !== null).map((x) => x.band.start))].sort((p, q) => p - q);
    const k = Math.max(0, starts.indexOf(b.start));
    return k % 2 === 0 ? 'band-a' : 'band-b';
  }

  function tlEl(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }

  function drawTimeline() {
    const water = document.getElementById('tlWater');
    const card = document.getElementById('tlCard');
    const page = tlPageItems();
    if (!page.some((x) => x.year === tl.sel)) {
      tl.sel = page.some((x) => x.year === tl.thisYear) ? tl.thisYear : (page.length ? page[0].year : null);
    }
    water.textContent = '';
    page.forEach((it) => {
      const doms = TL_DOMAIN_ORDER.filter((d) => it.signals.some((sg) => !sg.hide && sg.group === d));
      const btn = tlEl('button', 'tl-yr');
      btn.type = 'button';
      btn.dataset.year = String(it.year);
      if (it.band) {
        btn.classList.add('has-band', tlBandTone(it.band));
        if (it.band.isSwitch) {
          btn.classList.add('is-switch');
          btn.appendChild(tlEl('span', 'tl-switch', '换大运'));
        }
      }
      btn.setAttribute('aria-pressed', String(it.year === tl.sel));
      const ageTxt = it.age === null ? '' : `${it.age}岁`;
      btn.setAttribute(
        'aria-label',
        `${it.year}年 ${it.ganzhi} ${ageTxt} ${it.note && it.note.theme ? it.note.theme + ' ' : ''}${doms.length ? doms.map((d) => TL_DOMAIN[d][1]).join('、') + '有数据参考' : '这一年没亮数据提示'}`
      );
      if (it.year === tl.thisYear) btn.appendChild(tlEl('span', 'tl-now', '今'));
      btn.appendChild(tlEl('span', 'tl-pad', it.ganzhi || '—'));
      btn.appendChild(tlEl('span', 'tl-y', String(it.year)));
      btn.appendChild(tlEl('span', 'tl-age', ageTxt));
      if (it.note && it.note.theme) btn.appendChild(tlEl('span', 'tl-theme', it.note.theme));
      if (it.band && it.band.ganzhi && (it.band.isSwitch || it.year === page[0].year)) {
        btn.appendChild(tlEl('span', 'tl-dy', `${it.band.ganzhi}运`));
      }
      doms.forEach((d) => {
        const hasPrimary = it.signals.some((sg) => !sg.hide && sg.group === d && sg.tier === 'primary');
        btn.appendChild(tlEl('span', `tl-tag tl-${d === 'romance' ? 'love' : d}${hasPrimary ? '' : ' is-aux'}`, TL_DOMAIN[d][0]));
      });
      btn.addEventListener('click', () => {
        tl.sel = it.year;
        drawTimeline();
      });
      water.appendChild(btn);
    });

    document.getElementById('tlRange').textContent = `${tl.pageStart} – ${tl.pageStart + 9}`;
    const minY = tl.items[0].year;
    const maxY = tl.items[tl.items.length - 1].year;
    document.getElementById('tlPrev').disabled = tl.pageStart <= minY;
    document.getElementById('tlNext').disabled = tl.pageStart + 10 > maxY;

    card.textContent = '';
    const cur = page.find((x) => x.year === tl.sel);
    if (!cur) {
      card.appendChild(tlEl('p', 'tl-quiet', '这几年暂时没有数据参考。'));
      return;
    }
    const ageTxt = cur.age === null ? '' : ` · ${cur.age}岁`;
    card.appendChild(tlEl('h3', 'tl-card-title', `${cur.year} ${cur.ganzhi}${ageTxt}`));
    if (cur.signals.filter((sg) => !sg.hide).length === 0) {
      card.appendChild(tlEl('p', 'tl-quiet', '这一年没亮数据提示（不代表没好事，也不代表没坏事）'));
      tlAppendBand(card, cur.band);
      tlAppendNote(card, cur.note);
      tlAppendAsk(card, cur);
      return;
    }
    TL_DOMAIN_ORDER.forEach((d) => {
      const group = cur.signals
        .filter((sg) => !sg.hide && sg.group === d)
        .sort((a, b) => (a.tier === b.tier ? 0 : a.tier === 'primary' ? -1 : 1));
      if (!group.length) return;
      const box = tlEl('div', 'tl-sig');
      const cls = d === 'romance' ? 'love' : d;
      box.appendChild(tlEl('div', `tl-sig-name tl-${cls}`, TL_DOMAIN[d][1]));
      group.forEach((sg) => {
        const row = tlEl('div', `tl-row${sg.tier === 'aux' ? ' is-aux' : ''}`);
        row.appendChild(
          tlEl('span', `tl-chip tl-${cls}${sg.tier === 'aux' ? ' is-aux' : ''}`, sg.tier === 'aux' ? '补充参考' : '数据参考')
        );
        row.appendChild(tlEl('div', 'tl-plain', sg.plain));
        if (sg.scope) {
          row.appendChild(tlEl('div', 'tl-fine', sg.scope));
        }
        if (sg.tier === 'aux') row.appendChild(tlEl('div', 'tl-fine tl-weak', '这条证据偏弱'));
        box.appendChild(row);
      });
      card.appendChild(box);
    });
    const det = document.createElement('details');
    det.appendChild(tlEl('summary', '', '查看数据依据'));
    // 同一条信号里重复的句子只留一次
    const seen = new Set();
    const sentKey = (id, t) => `${id}|${t.trim()}`;
    const addP = (sg, cls, text) => {
      if (!text) return;
      const parts = String(text).match(/[^。]+。?/g) || [];
      const keep = parts.filter((t) => {
        const k = sentKey(sg.id, t.trim());
        if (seen.has(k)) return false;
        seen.add(k);
        return true;
      });
      const out = keep.join('').trim();
      if (out) det.appendChild(tlEl('p', cls, out));
    };
    cur.signals.forEach((sg) => {
      if (sg.hide) {
        // 被合并的信号：把它自己的说明和比值放进依据，不丢来源
        det.appendChild(tlEl('p', 'tl-merged', `并入一起看的另一条参考（${sg.id}）：${sg.plain}`));
        if (sg.ratio !== null) addP(sg, '', `老数据观察/期望比 ${tlTrimRatio(sg.ratio)}（非个人概率）。${sg.scope}`);
      }
      if (sg.ratio !== null && sg.ratioLabel) addP(sg, '', sg.ratioLabel);
      addP(sg, '', sg.basis);
      addP(sg, '', sg.guardrail);
      addP(sg, '', sg.crossNote);
      (sg.subNotes || []).forEach((n) => addP(sg, '', n));
    });
    if (cur.crossNote) addP({ id: 'year' }, '', cur.crossNote);
    card.appendChild(det);
    tlAppendBand(card, cur.band);
    tlAppendNote(card, cur.note);
    tlAppendAsk(card, cur);
  }

  // 年份卡：这十年的大运主题
  function tlAppendBand(card, b) {
    if (!b || !(b.theme || b.summary || b.hourNote || b.ganzhi)) return;
    const box = tlEl('div', 'tl-dayun');
    box.appendChild(tlEl('span', 'tl-trad-tag', '传统视角 · 未经统计验证'));
    const range = b.start !== null && b.end !== null ? `${b.start}–${b.end}` : '';
    const head = [b.ganzhi ? `${b.ganzhi}运` : '', range].filter(Boolean).join(' · ');
    if (head || b.isSwitch) {
      const h = tlEl('div', 'tl-dayun-head', head || '十年大运');
      if (b.isSwitch) h.appendChild(tlEl('span', 'tl-dayun-sw', '这一年换大运'));
      box.appendChild(h);
    }
    if (b.theme) box.appendChild(tlEl('div', 'tl-dayun-theme', `这十年：${b.theme}`));
    if (b.summary) box.appendChild(tlEl('p', 'tl-dayun-sum', b.summary));
    if (b.hourNote) box.appendChild(tlEl('p', 'tl-trad-hour', b.hourNote));
    card.appendChild(box);
  }

  // 草稿里不放百分号、几成、大赛分数
  function tlSafeLine(t) {
    return typeof t === 'string' && t.trim() && !/[%％]|几成|大赛|得分|分数/.test(t) ? t.trim().replace(/[。；;.\s]+$/, '') : '';
  }

  const TL_ASK_MARK = '这一年实际发生的事（先写，没有就写没有）：';

  function tlBuildAskDraft(cur) {
    const age = cur.age === null ? '' : `，${cur.age}岁`;
    const lines = [];
    lines.push(`帮我聊聊 ${cur.year} 年（${cur.ganzhi || '干支未知'}${age}）。`);
    lines.push('');
    lines.push(TL_ASK_MARK);
    lines.push('');
    lines.push('');
    // 命盘事实：只放干支、十神、大运干支、原局旺衰、合冲刑害
    const facts = cur.note ? cur.note.details.map(tlSafeLine).filter(Boolean) : [];
    if (facts.length) {
      lines.push('【这一年的排盘信息】');
      facts.forEach((t) => lines.push(`- ${t}`));
      lines.push('');
    }
    // 时间轴的统计提示：命中的提示原句 + 只是老数据参考的说明
    const hits = cur.signals.filter((sg) => !sg.hide).map((sg) => tlSafeLine(sg.plain)).filter(Boolean);
    const notes = [];
    cur.signals.forEach((sg) => { const c = tlSafeLine(sg.crossNote); if (c && !notes.includes(c)) notes.push(c); });
    const yc = tlSafeLine(cur.crossNote);
    if (yc && !notes.includes(yc)) notes.push(yc);
    if (hits.length) {
      lines.push('【时间轴上的数据提示】');
      hits.forEach((t) => lines.push(`- ${t}。`));
      lines.push('这些只是老数据里的参考，分不出好事坏事。');
      notes.forEach((t) => lines.push(`${t}。`));
    } else {
      lines.push('【时间轴上的数据提示】这一年没亮数据提示。');
    }
    lines.push('');
    lines.push('请按我上面写的实际事来聊。提示对不上就直说，别硬圆；好话坏话都讲，看不出来就直说。');
    return lines.join('\n');
  }

  function tlAppendAsk(card, cur) {
    const row = tlEl('div', 'tl-ask');
    const btn = tlEl('button', 'tl-ask-btn', '细问 AI 这一年');
    btn.type = 'button';
    btn.addEventListener('click', () => {
      const preset = getActivePreset();
      if (!(aiState.apiKey || aiState.hasEnvKey || (preset && preset.has_server_key))) {
        aiEl.configDrawer.hidden = false;
        aiEl.apiKey.focus();
        showToast('请先在「API 设置」中填入 Qwen API Key，或选用阿里云 Token 套餐预设');
        return;
      }
      const ta = aiEl.userInput;
      ta.value = tlBuildAskDraft(cur);
      const caret = ta.value.indexOf(TL_ASK_MARK) + TL_ASK_MARK.length + 1;
      ta.style.height = 'auto';
      ta.style.height = `${Math.min(ta.scrollHeight + 2, 320)}px`;
      ta.scrollIntoView({ behavior: 'smooth', block: 'center' });
      ta.focus({ preventScroll: true });
      ta.setSelectionRange(caret, caret);
      ta.scrollTop = 0;
      showToast('先在“这一年实际发生的事”下面写两句你的真实经历，再点发送');
    });
    row.appendChild(btn);
    card.appendChild(row);
  }

  // 下层：传统视角（服务端字符串一律 textContent）
  function tlAppendNote(card, note) {
    if (!note) return;
    const box = tlEl('div', 'tl-trad');
    box.appendChild(tlEl('span', 'tl-trad-tag', note.tag));
    if (note.theme) box.appendChild(tlEl('div', 'tl-trad-theme', note.theme));
    if (note.summary) box.appendChild(tlEl('p', 'tl-trad-sum', note.summary));
    if (note.details.length) {
      const d = document.createElement('details');
      d.className = 'tl-trad-more';
      d.appendChild(tlEl('summary', '', '看看排盘依据'));
      note.details.forEach((t) => d.appendChild(tlEl('p', '', t)));
      box.appendChild(d);
    }
    if (note.actionHint) box.appendChild(tlEl('p', 'tl-trad-act', `生活上可以：${note.actionHint}`));
    if (note.hourNote) box.appendChild(tlEl('p', 'tl-trad-hour', note.hourNote));
    card.appendChild(box);
  }

  function bindTimeline() {
    document.getElementById('tlPrev').addEventListener('click', () => {
      tl.pageStart -= 10;
      drawTimeline();
    });
    document.getElementById('tlNext').addEventListener('click', () => {
      tl.pageStart += 10;
      drawTimeline();
    });
  }

  // 清除当前命盘（出错时调用，避免旧盘被当成这次的结果）
  function clearCurrentChart() {
    state.chart = null;
    state.chartSignature = '';
    state.plainText = '';
    state.baziAiDigest = '';
    state.zwAstrolabe = null;
    state.zwHoroscope = null;
    state.zwPlainText = '';
    state.lastPayload = null;
    state.lastReversePillars = null;
    state.backendHourKnown = true;
    clearTimeline();
    syncAiScopeLock();
    updateCanvasVisibility();
  }

  // 日期校验（公历含闰年；农历仅校验范围，是否存在交服务端）
  function validateDateFields(p) {
    const { year, month, day, hour, minute } = p;
    if ([year, month, day, hour, minute].some((n) => !Number.isInteger(n))) {
      return '请填写完整的出生年、月、日、时（时辰不知道可勾选“时辰不确定”，分钟不确定可留空）。';
    }
    if (year < 1900 || year > 2099) return '出生年份须在 1900–2099 之间。';
    if (month < 1 || month > 12) return '月份须在 1–12 之间。';
    if (hour < 0 || hour > 23) return '小时须在 0–23 之间。';
    if (minute < 0 || minute > 59) return '分钟须在 0–59 之间。';
    if (p.cal_type === 'lunar') {
      if (day < 1 || day > 30) return '农历日期须在 1–30 之间。';
    } else {
      const leap = (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
      const dim = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1];
      if (day < 1 || day > dim) {
        return `${year} 年 ${month} 月只有 ${dim} 天，没有 ${day} 日${month === 2 && day === 29 ? '（该年不是闰年）' : ''}。`;
      }
    }
    return '';
  }

  // 服务端英文错误转中文
  function translateServerError(msg, payload) {
    const m = String(msg || '').trim();
    if (!m) return '排盘失败，请检查日期是否有效。';
    if (/[\u4e00-\u9fa5]/.test(m)) return m;
    let r;
    const lunar = payload && payload.cal_type === 'lunar';
    if ((r = m.match(/only (\d+) days in lunar year (-?\d+) month (-?\d+)/i))) {
      return `农历 ${r[2]} 年${Math.abs(r[3])}月只有 ${r[1]} 天，没有你填的这一天，请检查农历日期。`;
    }
    if ((r = m.match(/wrong lunar year (\d+) month (-?\d+)/i))) {
      return `农历 ${r[1]} 年没有${Number(r[2]) < 0 ? '闰' : ''}${Math.abs(r[2])}月，请检查农历月份或闰月选项。`;
    }
    if ((r = m.match(/wrong lunar year/i))) return '农历年份无效，请检查后重试。';
    if ((r = m.match(/wrong month (-?\d+)/i))) return `${lunar ? '农历' : ''}月份 ${r[1]} 无效，须在 1–12 之间。`;
    if ((r = m.match(/wrong day (-?\d+)/i))) {
      return lunar ? `农历日期 ${r[1]} 日不存在，请检查。` : `${r[1]} 日在该月不存在，请检查日期。`;
    }
    if (/wrong hour|wrong minute|wrong second/i.test(m)) return '时间无效，小时须在 0–23、分钟须在 0–59。';
    if (/wrong year|year/i.test(m) && /range|wrong|invalid/i.test(m)) return '出生年份超出可排范围（1900–2099）。';
    if (/invalid literal for int|NoneType|KeyError|not convertible/i.test(m)) return '请填写完整的出生年、月、日。';
    return '日期或参数无效，无法排盘，请检查后重试。';
  }

  // =========================================================================
  // 4. 历法输入模式切换、农历闰月查询与流派摘要
  // =========================================================================
  function hideReverseNotice() {
    if (el.reverseNoticeBanner) {
      el.reverseNoticeBanner.hidden = true;
    }
  }

  function syncInputModeUI() {
    const calType = getSelectedRadio('cal_type');
    const isReverse = calType === 'reverse';
    if (el.dateInputRow) el.dateInputRow.hidden = isReverse;
    if (el.reverseInputPanel) el.reverseInputPanel.hidden = !isReverse;
    if (isReverse || calType === 'lunar') {
      hideReverseNotice();
    }
    showError('');
    syncLeapMonthHint();
  }

  async function syncLeapMonthHint() {
    const calType = getSelectedRadio('cal_type');
    if (calType !== 'lunar') {
      el.leapWrap.style.display = 'none';
      el.leapCheckbox.checked = false;
      return;
    }

    el.leapWrap.style.display = 'flex';
    const year = parseInt(el.year.value, 10);
    if (Number.isNaN(year) || year < 1901 || year > 2099) {
      state.leapMonthOfYear = 0;
      el.leapChipText.textContent = '闰月';
      return;
    }

    try {
      const resp = await fetch(`/api/leap-month?year=${year}`);
      const data = await resp.json();
      const lm = Number(data.leap_month || 0);
      state.leapMonthOfYear = lm;
      if (lm > 0) {
        el.leapCheckbox.disabled = false;
        el.leapChipText.textContent = `闰${lm}月`;
      } else {
        el.leapCheckbox.checked = false;
        el.leapCheckbox.disabled = true;
        el.leapChipText.textContent = '当年无闰月';
      }
    } catch {
      el.leapCheckbox.disabled = false;
      el.leapChipText.textContent = '闰月';
    }
  }

  function updateAdvancedSummary() {
    const sect = getSelectedRadio('sect');
    const yunSect = getSelectedRadio('yun_sect');
    const zwAlgo = getSelectedRadio('ziwei_algo');
    const sLabel = sect === '1' ? '晚子时次日' : '晚子时当日';
    const yLabel = yunSect === '2' ? '精确分钟起运' : '传统起运';
    const zLabel = zwAlgo === 'default' ? '紫微全书' : '紫微中州';
    el.advancedSummaryText.textContent = `${sLabel} · ${yLabel} · ${zLabel}`;
  }

  // =========================================================================
  // 5. 统一排盘入口（同步推演八字与紫微天地人三盘）
  // =========================================================================
  function getFormPayload() {
    const year = parseInt(el.year.value, 10);
    const month = parseInt(el.month.value, 10);
    const day = parseInt(el.day.value, 10);
    const hourKnown = !(el.hourUnknown && el.hourUnknown.checked);
    const hour = hourKnown ? parseInt(el.hour.value, 10) : 12;
    const minute = !hourKnown || String(el.minute.value).trim() === '' ? 0 : parseInt(el.minute.value, 10);

    const rawCalType = getSelectedRadio('cal_type') || 'solar';
    const effectiveCalType = rawCalType === 'lunar' ? 'lunar' : 'solar';

    const dateErr = validateDateFields({ year, month, day, hour, minute, cal_type: effectiveCalType });
    if (dateErr) throw new Error(dateErr);

    return {
      name: el.name.value.trim(),
      gender: getSelectedRadio('gender') || '男',
      cal_type: effectiveCalType,
      year,
      month,
      day,
      hour,
      minute,
      hour_known: hourKnown,
      is_leap_month: effectiveCalType === 'lunar' && el.leapCheckbox.checked,
      sect: parseInt(getSelectedRadio('sect') || '2', 10),
      yun_sect: parseInt(getSelectedRadio('yun_sect') || '1', 10),
      ziwei_algo: getSelectedRadio('ziwei_algo') || 'zhongzhou',
    };
  }

  function getPayloadSignature(payload) {
    return [
      payload.cal_type,
      payload.year,
      payload.month,
      payload.day,
      payload.hour_known === false ? 'hx' : payload.hour,
      payload.minute,
      payload.gender,
      payload.is_leap_month ? '1' : '0',
      payload.sect,
      payload.yun_sect,
    ].join('|');
  }

  async function doPaipan(options) {
    const opts =
      options && typeof options === 'object' && !(options instanceof Event)
        ? options
        : {};
    const skipAutoSave = Boolean(opts.skipAutoSave);
    const reversePillars = Array.isArray(opts.reversePillars) ? opts.reversePillars : null;

    showError('');

    let payload;
    try {
      payload = getFormPayload();
    } catch (e) {
      clearCurrentChart();
      showError(e.message);
      updateCanvasVisibility();
      return false;
    }

    el.btnSubmit.disabled = true;
    el.btnSubmit.querySelector('.cta-text').textContent = '拂 水 推 演 中…';

    try {
      const resp = await fetch('/api/paipan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const json = await resp.json();

      if (!resp.ok || json.error) {
        clearCurrentChart();
        showError(translateServerError(json.error, payload));
        updateCanvasVisibility();
        return false;
      }

      state.chart = json.data;
      state.chartSignature = getPayloadSignature(payload);
      state.lastPayload = { ...payload };
      state.lastReversePillars = reversePillars ? [...reversePillars] : null;
      state.plainText = json.text || json.result || '';
      state.baziAiDigest = json.ai_digest || '';
      state.backendHourKnown = !(json.data && json.data.hour_known === false);
      renderBaziChart(state.chart);
      syncAiScopeLock();
      let m05 = [];
      if (!isHourUnknown()) {
        try {
          m05 = buildZiweiThreePlateBundle(state.lastPayload).m05 || [];
        } catch (e) {
          console.error('M-05 导出失败:', e);
        }
      }
      renderTimeline(
        json.risk_timeline || (json.data && json.data.risk_timeline),
        m05,
        json.annual_traditional_notes || (json.data && json.data.annual_traditional_notes),
        json.annual_dayun_bands || (json.data && json.data.annual_dayun_bands)
      );
      renderMythBusters(json.static_myth_busters || (json.data && json.data.static_myth_busters));

      // 同步计算紫微天地人三盘（SylarLong / iztro）；时辰不确定时不排
      if (isHourUnknown()) {
        state.zwAstrolabe = null;
        state.zwHoroscope = null;
        state.zwPlainText = '';
      } else {
        computeAndRenderZiwei(true);
      }

      updateCanvasVisibility();
      if (state.mode === 'ziwei') {
        requestAnimationFrame(() => drawZiweiLines());
      }

      // 仅在勾选「保存到通讯录」且非初始化/非通讯录回填时自动静默保存
      if (!skipAutoSave && el.saveToContacts && el.saveToContacts.checked) {
        await autoSaveContactFromChart(payload, state.chart, reversePillars);
      }

      return true;
    } catch (err) {
      clearCurrentChart();
      console.error('排盘请求异常:', err);
      showError('排盘请求失败，请检查网络或稍后重试。');
      updateCanvasVisibility();
      return false;
    } finally {
      el.btnSubmit.disabled = false;
      el.btnSubmit.querySelector('.cta-text').textContent = '拂 水 起 盘';
    }
  }

  // =========================================================================
  // 6. 八字排盘渲染（6tail / lunar-python）
  // =========================================================================
  function renderBaziChart(chart) {
    renderOverview(chart);
    renderFourPillars(chart);
    renderWuXing(chart.wuxing);
    renderRelations(chart.relations);
    renderFortune(chart['大运']);
    renderBirthNotices(chart);
    document.getElementById('plainTextPre').textContent = plainTextForDisplay();
  }

  // 后端已按 hour_known 处理纯文本才可用；否则时辰不确定时不外露（含假时柱）
  function hourTextUnsafe() {
    return isHourUnknown() && !(state.chart && state.chart.hour_known === false);
  }

  function plainTextForDisplay() {
    return hourTextUnsafe() ? '时辰不确定：纯文本命盘待后端支持后提供，避免外露按 12 点占位算出的假时柱。' : state.plainText;
  }

  // 出生日期撞节气、晚子时流派的提醒
  function renderBirthNotices(chart) {
    const box = document.getElementById('birthNotices');
    if (!box) return;
    box.textContent = '';
    const notes = [];
    const meta = chart.meta || {};
    const jq = chart.jie_qi || {};
    const solarDate = String(meta.solar_iso || '').slice(0, 10);
    if (solarDate && [jq.prev_time, jq.next_time].some((t) => String(t || '').slice(0, 10) === solarDate)) {
      notes.push('这天交节气，年柱、月柱和大运可能不同。');
    }
    if (meta.sect === 1) {
      notes.push('如果出生在夜里 11 点以后，日柱会算到第二天。');
    }
    notes.forEach((t) => {
      const d = document.createElement('div');
      d.className = 'birth-notice';
      d.textContent = t;
      box.appendChild(d);
    });
    box.hidden = notes.length === 0;
  }

  function renderOverview(chart) {
    const meta = chart.meta;
    const dm = chart['日主'];
    const jq = chart.jie_qi;

    const zaoEl = document.getElementById('metaZao');
    zaoEl.textContent = meta.zao;
    zaoEl.classList.toggle('is-female', meta.gender === '女');

    document.getElementById('metaName').textContent = meta.name;
    document.getElementById('metaZodiac').textContent = `生肖${meta.zodiac}`;
    document.getElementById('metaConstellation').textContent = meta.constellation;
    document.getElementById('metaWeek').textContent = meta.week;
    const unk = isHourUnknown();
    // 后端在时辰不确定时已带“（时辰未提供）”：先去掉，再统一补一次“时辰不确定”
    const unkText = (v, tailRe) => {
      const base = String(v || '')
        .replace(/[（(]\s*时辰未提供\s*[）)]/g, '')
        .replace(/\s*时辰不确定/g, '')
        .replace(tailRe, '')
        .replace(/\s+/g, ' ')
        .trim();
      return `${base} 时辰不确定`.trim();
    };
    document.getElementById('metaSolar').textContent = unk
      ? unkText(meta.solar_str, /\s+\d{1,2}:\d{2}.*$/)
      : meta.solar_str;
    document.getElementById('metaLunar').textContent = unk
      ? unkText(meta.lunar_full, /\s*\S*时$/)
      : meta.lunar_full;
    document.getElementById('metaJieQi').textContent =
      `${jq.prev_name}（${jq.prev_time}） →  ${jq.next_name}（${jq.next_time}）`;

    const med = document.getElementById('dayMasterMedallion');
    med.className = `day-master-medallion wx-${dm['五行']}`;
    document.getElementById('dmGlyph').textContent = dm['天干'];
    document.getElementById('dmDesc').textContent = `${dm['阴阳']}${dm['五行']} · ${dm['角色']}`;

    document.getElementById('sectBadge').textContent =
      meta.sect === 1 ? '晚子时按次日' : '晚子时按当日';

    const bar = document.getElementById('extraPalacesBar');
    bar.innerHTML = chart.extra_palaces
      .map((ep) => `
        <div class="palace-chip">
          <span class="palace-label">${escapeHtml(ep.label)}</span>
          ${
            unk && (ep.label === '命宫' || ep.label === '身宫')
              ? '<span class="palace-gz">需时辰</span><span class="palace-nayin"></span>'
              : `<span class="palace-gz">${colorizedGanZhi(ep.gan, ep.gan_wx, ep.zhi, ep.zhi_wx)}</span>
          <span class="palace-nayin">${escapeHtml(ep.nayin)}</span>`
          }
        </div>
      `)
      .join('');
  }

  function renderFourPillars(chart) {
    const unk = isHourUnknown();
    // 时辰不确定：时柱换成空占位，12 点算出的干支、藏干、十神、纳音一律不进 DOM
    const pillars = chart.pillars_list.map((p) =>
      unk && p.key === 'time'
        ? { key: 'time', is_day_master: false, cang_gan_list: [], gan: '', zhi: '', gan_wx: '', zhi_wx: '', gan_yy: '', zhi_yy: '', shi_shen_gan: '', di_shi: '', zi_zuo: '', xun_kong: '', nayin: '' }
        : p
    );
    const tbody = document.getElementById('pillarsBody');

    const row = (label, cellsHtml) => `
      <tr>
        <td class="row-label">${label}</td>
        ${cellsHtml}
      </tr>
    `;

    const shishenCells = pillars
      .map((p) => `
        <td class="${p.is_day_master ? 'day-col' : ''}">
          <span class="shishen-pill ${p.is_day_master ? 'is-daymaster' : ''}">
            ${escapeHtml(p.shi_shen_gan)}
          </span>
        </td>
      `)
      .join('');

    const ganCells = pillars
      .map((p) => `
        <td class="${p.is_day_master ? 'day-col' : ''}">
          <div class="char-cell wx-${escapeHtml(p.gan_wx)}">
            <div class="char-orb">${escapeHtml(p.gan)}</div>
            <span class="char-meta">${escapeHtml(p.gan_yy)}${escapeHtml(p.gan_wx)}</span>
          </div>
        </td>
      `)
      .join('');

    const zhiCells = pillars
      .map((p) => `
        <td class="${p.is_day_master ? 'day-col' : ''}">
          <div class="char-cell wx-${escapeHtml(p.zhi_wx)}">
            <div class="char-orb">${escapeHtml(p.zhi)}</div>
            <span class="char-meta">${escapeHtml(p.zhi_yy)}${escapeHtml(p.zhi_wx)}</span>
          </div>
        </td>
      `)
      .join('');

    const cangCells = pillars
      .map((p) => {
        const items = p.cang_gan_list
          .map((c) => `
            <div class="canggan-row wx-${escapeHtml(c.wx)}">
              <span class="cg-dot"></span>
              <span class="cg-gan">${escapeHtml(c.gan)}</span>
              <span class="cg-ss">${escapeHtml(c.shi_shen)}</span>
            </div>
          `)
          .join('');
        return `<td class="${p.is_day_master ? 'day-col' : ''}"><div class="canggan-stack">${items}</div></td>`;
      })
      .join('');

    const dishiCells = pillars
      .map((p) => `<td class="${p.is_day_master ? 'day-col' : ''}"><span class="aux-cell-text">${escapeHtml(p.di_shi)}</span></td>`)
      .join('');

    const zizuoCells = pillars
      .map((p) => `<td class="${p.is_day_master ? 'day-col' : ''}"><span class="aux-cell-text">${escapeHtml(p.zi_zuo)}</span></td>`)
      .join('');

    const kongCells = pillars
      .map((p) => `<td class="${p.is_day_master ? 'day-col' : ''}"><span class="aux-cell-text">${escapeHtml(p.xun_kong)}</span></td>`)
      .join('');

    const nayinCells = pillars
      .map((p) => `<td class="${p.is_day_master ? 'day-col' : ''}"><span class="nayin-cell-text">${escapeHtml(p.nayin)}</span></td>`)
      .join('');

    tbody.innerHTML =
      row('主星', shishenCells) +
      row('天干', ganCells) +
      row('地支', zhiCells) +
      row('藏干', cangCells) +
      row('星运', dishiCells) +
      row('自坐', zizuoCells) +
      row('空亡', kongCells) +
      row('纳音', nayinCells);

    if (unk) {
      const trs = tbody.querySelectorAll('tr');
      trs.forEach((tr, i) => {
        const last = tr.lastElementChild;
        if (!last) return;
        if (i === 0) {
          const td = document.createElement('td');
          td.className = 'hour-unknown-col';
          td.rowSpan = trs.length;
          td.textContent = '不确定';
          tr.replaceChild(td, last);
        } else {
          tr.removeChild(last);
        }
      });
    }
  }

  // 时辰不确定：按年月日三柱六个明字重算（不含藏干加权）
  function wuxingWithoutHour(chart) {
    const order = ['木', '火', '土', '金', '水'];
    const counts = { 木: 0, 火: 0, 土: 0, 金: 0, 水: 0 };
    chart.pillars_list.filter((p) => p.key !== 'time').forEach((p) => {
      if (counts[p.gan_wx] !== undefined) counts[p.gan_wx] += 1;
      if (counts[p.zhi_wx] !== undefined) counts[p.zhi_wx] += 1;
    });
    const total = Object.values(counts).reduce((a, b) => a + b, 0) || 1;
    const items = order.map((e) => ({
      element: e,
      count: counts[e],
      percent: Math.round((counts[e] / total) * 1000) / 10,
    }));
    const max = Math.max(...items.map((i) => i.count));
    const min = Math.min(...items.map((i) => i.count));
    return {
      items,
      missing: items.filter((i) => i.count === 0).map((i) => i.element),
      strongest: items.filter((i) => i.count === max).map((i) => i.element).join('、'),
      weakest: items.filter((i) => i.count === min).map((i) => i.element).join('、'),
    };
  }

  function renderWuXing(wuxingIn) {
    const unk = isHourUnknown();
    const wuxing = unk && state.chart ? wuxingWithoutHour(state.chart) : wuxingIn;
    const barsEl = document.getElementById('wuxingBars');
    barsEl.innerHTML = wuxing.items
      .map((item) => `
        <div class="wx-bar-row wx-${escapeHtml(item.element)}">
          <div class="wx-badge">${escapeHtml(item.element)}</div>
          <div class="wx-track">
            <div class="wx-fill ${item.percent <= 0 ? 'is-zero' : ''}" style="width: ${Math.min(100, item.percent)}%"></div>
          </div>
          <div class="wx-nums">
            <strong>${item.count}</strong>字 · ${item.percent}%
          </div>
        </div>
      `)
      .join('');

    const summaryEl = document.getElementById('wuxingSummary');
    const chips = [
      `<span class="summary-chip">气韵最旺：<strong>${escapeHtml(wuxing.strongest)}</strong></span>`,
      `<span class="summary-chip">相对偏柔：<strong>${escapeHtml(wuxing.weakest)}</strong></span>`,
    ];
    if (wuxing.missing && wuxing.missing.length > 0) {
      chips.push(`<span class="summary-chip">明字暂缺：<strong>${escapeHtml(wuxing.missing.join('、'))}</strong></span>`);
    } else {
      chips.push('<span class="summary-chip">明字五行：<strong>五气俱全</strong></span>');
    }
    summaryEl.innerHTML = chips.join('');
    const oldNote = document.getElementById('wxHourNote');
    if (oldNote) oldNote.remove();
    if (unk) {
      const note = document.createElement('p');
      note.id = 'wxHourNote';
      note.className = 'wx-note';
      note.textContent = '时辰不确定：只按年、月、日三柱的六个明字重算，不含藏干加权，占比与有时辰时不能直接比较。';
      summaryEl.insertAdjacentElement('afterend', note);
    }
  }

  function renderRelations(relIn) {
    // 时辰不确定：去掉涉及时柱的关系（位置前缀含“时”，如“年时 · 子午相冲”）
    const dropHour = (arr) =>
      isHourUnknown() ? (arr || []).filter((t) => !String(t).split('·')[0].includes('时')) : arr;
    const rel = {
      gan_he: dropHour(relIn.gan_he),
      zhi_he: dropHour(relIn.zhi_he),
      zhi_chong: dropHour(relIn.zhi_chong),
      zhi_xing_hai: dropHour(relIn.zhi_xing_hai),
    };
    const container = document.getElementById('relationsContent');
    const groups = [
      { title: '天干五合', items: rel.gan_he, cls: 'type-he' },
      { title: '地支合局', items: rel.zhi_he, cls: 'type-he' },
      { title: '地支相冲', items: rel.zhi_chong, cls: 'type-chong' },
      { title: '刑害映照', items: rel.zhi_xing_hai, cls: 'type-xing' },
    ].filter((g) => g.items && g.items.length > 0);

    if (groups.length === 0) {
      container.innerHTML = '<div class="rel-empty">四柱气韵澄澈平和，无明显合冲刑害。</div>';
      return;
    }

    container.innerHTML = groups
      .map((g) => `
        <div>
          <div class="rel-group-title">${g.title}</div>
          <div class="rel-chips">
            ${g.items.map((txt) => `<span class="rel-chip ${g.cls}">${escapeHtml(txt)}</span>`).join('')}
          </div>
        </div>
      `)
      .join('');
  }

  function renderFortune(dyData) {
    const metaPills = document.getElementById('yunMetaPills');
    metaPills.innerHTML = `
      <span class="yun-pill is-accent">${escapeHtml(dyData.direction)}</span>
      <span class="yun-pill">${isHourUnknown() ? '约 ' : ''}${escapeHtml(dyData.start_desc)}</span>
      <span class="yun-pill">${isHourUnknown() ? '约 ' : ''}交运 ${escapeHtml(dyData.start_solar_date)}</span>
    `;

    const steps = dyData.steps || [];
    const currentYear = new Date().getFullYear();

    let defaultIdx = steps.findIndex(
      (s) => currentYear >= s.start_year && currentYear <= s.end_year
    );
    if (defaultIdx === -1) {
      defaultIdx = steps.findIndex((s) => !s.is_childhood);
      if (defaultIdx === -1) defaultIdx = 0;
    }
    state.activeDaYunIndex = defaultIdx;

    const strip = document.getElementById('dayunStrip');
    strip.innerHTML = steps
      .map((step, idx) => {
        const isActive = idx === state.activeDaYunIndex;
        const bodyHtml = step.is_childhood
          ? `<div class="dy-childhood-badge">童 限</div><div class="dy-sub">起运之前</div>`
          : `
            <div class="dy-gz">
              <div class="dy-char-row">
                <span class="dy-glyph wx-text-${escapeHtml(step.gan_wx)}">${escapeHtml(step.gan)}</span>
                <span class="dy-ss-tag">${escapeHtml(step.gan_shi_shen)}</span>
              </div>
              <div class="dy-char-row">
                <span class="dy-glyph wx-text-${escapeHtml(step.zhi_wx)}">${escapeHtml(step.zhi)}</span>
                <span class="dy-ss-tag">${escapeHtml(step.zhi_shi_shen)}</span>
              </div>
            </div>
            <div class="dy-sub">${escapeHtml(step.chang_sheng)} · ${escapeHtml(step.nayin)}</div>
          `;

        return `
          <button
            type="button"
            class="dayun-card ${isActive ? 'is-active' : ''}"
            data-step-idx="${idx}"
            role="tab"
            aria-selected="${isActive ? 'true' : 'false'}"
          >
            <span class="dy-age">${step.start_age}–${step.end_age}岁</span>
            <span class="dy-years">${step.start_year}–${step.end_year}</span>
            ${bodyHtml}
          </button>
        `;
      })
      .join('');

    strip.querySelectorAll('.dayun-card').forEach((btn) => {
      btn.addEventListener('click', () => {
        selectDaYun(parseInt(btn.dataset.stepIdx, 10));
      });
    });

    selectDaYun(state.activeDaYunIndex);
  }

  function selectDaYun(stepIdx) {
    const steps = (state.chart && state.chart['大运'] && state.chart['大运'].steps) || [];
    const step = steps[stepIdx];
    if (!step) return;

    state.activeDaYunIndex = stepIdx;
    document.querySelectorAll('#dayunStrip .dayun-card').forEach((btn, idx) => {
      const active = idx === stepIdx;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });

    const titleEl = document.getElementById('liunianTitle');
    titleEl.textContent = step.is_childhood
      ? `童限流年（${step.start_year}–${step.end_year} · ${step.start_age}–${step.end_age}岁）`
      : `${step.gan_zhi}大运流年（${step.start_year}–${step.end_year} · ${step.start_age}–${step.end_age}岁）`;

    const liuNians = step.liu_nian || [];
    const currentYear = new Date().getFullYear();
    let defaultLnIdx = liuNians.findIndex((ln) => ln.year === currentYear);
    if (defaultLnIdx === -1) defaultLnIdx = 0;

    const grid = document.getElementById('liunianGrid');
    grid.innerHTML = liuNians
      .map((ln, idx) => {
        const isCurrent = ln.year === currentYear;
        const xiaoYunTag = ln.xiao_yun
          ? `<span class="ln-xiaoyun">小运 ${escapeHtml(ln.xiao_yun)}</span>`
          : '';
        return `
          <button
            type="button"
            class="liunian-card ${idx === defaultLnIdx ? 'is-active' : ''} ${isCurrent ? 'is-current-year' : ''}"
            data-ln-idx="${idx}"
          >
            <span class="ln-year">${ln.year}年</span>
            <span class="ln-age">${ln.age}岁</span>
            <span class="ln-gz">${colorizedGanZhi(ln.gan, ln.gan_wx, ln.zhi, ln.zhi_wx)}</span>
            <span class="ln-ss">${escapeHtml(ln.gan_shi_shen)} / ${escapeHtml(ln.zhi_shi_shen)}</span>
            ${xiaoYunTag}
          </button>
        `;
      })
      .join('');

    grid.querySelectorAll('.liunian-card').forEach((btn) => {
      btn.addEventListener('click', () => {
        selectLiuNian(stepIdx, parseInt(btn.dataset.lnIdx, 10));
      });
    });

    if (liuNians.length > 0) {
      selectLiuNian(stepIdx, defaultLnIdx);
    } else {
      document.getElementById('liuyuePanel').hidden = true;
    }
  }

  function renderLiuYueCards(lyGrid, liuYueList) {
    lyGrid.innerHTML = (liuYueList || [])
      .map((ly) => `
        <div class="liuyue-card">
          <span class="ly-month">${escapeHtml(ly.month_cn)}</span>
          <span class="ly-gz">${colorizedGanZhi(ly.gan, ly.gan_wx, ly.zhi, ly.zhi_wx)}</span>
          <span class="ly-ss">${escapeHtml(ly.gan_shi_shen)} · ${escapeHtml(ly.zhi_shi_shen)}</span>
        </div>
      `)
      .join('');
  }

  async function selectLiuNian(stepIdx, lnIdx) {
    const chartRef = state.chart;
    const steps = (chartRef && chartRef['大运'] && chartRef['大运'].steps) || [];
    const step = steps[stepIdx];
    const ln = step && step.liu_nian && step.liu_nian[lnIdx];
    const panel = document.getElementById('liuyuePanel');
    if (!ln) {
      panel.hidden = true;
      return;
    }

    state.activeLiuNianIndex = lnIdx;
    document.querySelectorAll('#liunianGrid .liunian-card').forEach((btn, idx) => {
      btn.classList.toggle('is-active', idx === lnIdx);
    });

    document.getElementById('liuyueTitle').textContent =
      `${ln.year} ${ln.gan_zhi}年 · 十二流月（${ln.age}岁 · ${ln.nayin}）`;

    const lyGrid = document.getElementById('liuyueGrid');
    panel.hidden = false;

    if (Array.isArray(ln.liu_yue) && ln.liu_yue.length > 0) {
      renderLiuYueCards(lyGrid, ln.liu_yue);
      return;
    }

    const reqId = (state.liuYueReqId || 0) + 1;
    state.liuYueReqId = reqId;
    lyGrid.innerHTML = '<div class="liuyue-card" style="grid-column: 1 / -1; opacity: 0.75;">正在推演十二流月…</div>';

    const dayGan = chartRef && chartRef['日主'] && chartRef['日主']['天干'];
    if (!dayGan) {
      lyGrid.innerHTML = '<div class="liuyue-card" style="grid-column: 1 / -1; color: #b84a5a;">缺少日主信息，无法推演流月</div>';
      return;
    }

    try {
      const resp = await fetch('/api/liuyue', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ year: ln.year, day_gan: dayGan, gan_zhi: ln.gan_zhi }),
      });
      const json = await resp.json();
      if (!resp.ok || !json.ok || !Array.isArray(json.liu_yue)) {
        throw new Error(json.error || `HTTP ${resp.status}`);
      }
      ln.liu_yue = json.liu_yue;
      if (
        state.liuYueReqId === reqId &&
        state.chart === chartRef &&
        state.activeDaYunIndex === stepIdx &&
        state.activeLiuNianIndex === lnIdx
      ) {
        renderLiuYueCards(lyGrid, ln.liu_yue);
      }
    } catch (err) {
      if (
        state.liuYueReqId === reqId &&
        state.chart === chartRef &&
        state.activeDaYunIndex === stepIdx &&
        state.activeLiuNianIndex === lnIdx
      ) {
        lyGrid.innerHTML = `<div class="liuyue-card" style="grid-column: 1 / -1; color: #b84a5a;">流月加载失败：${escapeHtml(err.message)}</div>`;
      }
    }
  }

  // =========================================================================
  // 7. 紫微斗数 · 天地人三盘渲染引擎（SylarLong / iztro v2.6.5）
  // =========================================================================
  const MUTAGEN_NAMES = ['禄', '权', '科', '忌'];
  const KEEP_MINOR_STARS = new Set(['左辅', '右弼', '文昌', '文曲', '禄存']);
  const MUTAGEN_CLS = { '禄': 'mut-lu', '权': 'mut-quan', '科': 'mut-ke', '忌': 'mut-ji' };
  const FLY_CLS = ['fly-lu', 'fly-quan', 'fly-ke', 'fly-ji'];
  const STAR_FLY_CLS = ['zw-star-fly-lu', 'zw-star-fly-quan', 'zw-star-fly-ke', 'zw-star-fly-ji'];
  const SELF_PILL_CLS = ['s-lu', 's-quan', 's-ke', 's-ji'];
  const MUT_ARROW_COLORS = ['#2f8a5f', '#7c5ba6', '#2d72b8', '#c94356'];
  // 各宫离心自化（外向）与向心自化（指向对宫）精确角度（0°=向右，90°=向下，-90°=向上）
  const OUT_ARROW_DEG = {
    0: 135, 1: 168, 2: -168, 3: -135,
    4: -104, 5: -76, 6: -45, 7: -12,
    8: 12, 9: 45, 10: 76, 11: 104,
  };
  const IN_ARROW_DEG = {
    0: -45, 1: -28, 2: 28, 3: 45,
    4: 68, 5: 112, 6: 135, 7: 152,
    8: -152, 9: -135, 10: -112, 11: -68,
  };

  function buildArrowSvg(mIdx, deg, tooltip) {
    const color = MUT_ARROW_COLORS[mIdx] || '#2f8a5f';
    return `
      <svg class="zw-self-arrow-svg" width="24" height="24" viewBox="-12 -12 24 24" xmlns="http://www.w3.org/2000/svg">
        <title>${escapeHtml(tooltip)}</title>
        <g transform="rotate(${deg})">
          <line x1="-10" y1="0" x2="6.5" y2="0" stroke="${color}" stroke-width="2.6" stroke-linecap="round"/>
          <polygon points="11.5,0 3.2,-4.6 5.2,0 3.2,4.6" fill="${color}"/>
        </g>
      </svg>
    `;
  }
  const REL_PALACE_SHORT = ['', '兄', '夫', '子', '财', '疾', '迁', '友', '官', '田', '福', '父'];
  const PALACE_NAME_SHORT = {
    '命宫': '命', '兄弟': '兄', '夫妻': '夫', '子女': '子', '财帛': '财', '疾厄': '疾',
    '迁移': '迁', '仆役': '友', '交友': '友', '官禄': '官', '田宅': '田', '福德': '福', '父母': '父',
  };
  const PLATE_META = {
    heaven: { label: '天盘 · 先天本命', short: '天盘', cls: 'plate-heaven' },
    earth: { label: '地盘 · 身宫立命重起局', short: '地盘', cls: 'plate-earth' },
    human: { label: '人盘 · 福德立命重起局', short: '人盘', cls: 'plate-human' },
  };

  // 计算全盘十二宫的离心自化（落本宫）与向心自化（飞入对宫）
  function computeSelfMutagens(astrolabe) {
    const centrifugal = Array.from({ length: 12 }, () => []);
    const centripetal = Array.from({ length: 12 }, () => []);
    const summaryList = [];

    for (let idx = 0; idx < 12; idx++) {
      const p = astrolabe.palace(idx);
      if (!p) continue;
      const mutStars = (window.iztro.util && window.iztro.util.getMutagensByHeavenlyStem)
        ? window.iztro.util.getMutagensByHeavenlyStem(p.heavenlyStem)
        : [];
      const places = p.mutagedPlaces() || [];
      const oppIdx = (idx + 6) % 12;

      places.forEach((tp, mIdx) => {
        if (!tp) return;
        const mutChar = MUTAGEN_NAMES[mIdx];
        const starName = mutStars[mIdx] || '';
        if (tp.index === idx) {
          const item = {
            mIdx,
            mut: mutChar,
            star: starName,
            fromName: p.name,
            fromGz: p.heavenlyStem + p.earthlyBranch,
          };
          centrifugal[idx].push(item);
          summaryList.push({ type: 'out', ...item });
        } else if (tp.index === oppIdx) {
          const item = {
            mIdx,
            mut: mutChar,
            star: starName,
            fromName: p.name,
            fromGz: p.heavenlyStem + p.earthlyBranch,
            toName: tp.name,
            toGz: tp.heavenlyStem + tp.earthlyBranch,
          };
          centripetal[idx].push(item);
          summaryList.push({ type: 'in', ...item });
        }
      });
    }

    return { centrifugal, centripetal, summaryList };
  }

  function computeAndRenderZiwei(resetSelected = false) {
    if (isHourUnknown()) return;
    if (!window.iztro || !window.iztro.astro) {
      showError('未能加载 SylarLong/iztro 紫微排盘引擎，请刷新页面重试。');
      return;
    }

    let payload;
    try {
      payload = getFormPayload();
    } catch (e) {
      showError(e.message);
      return;
    }

    const timeIndex = hourToTimeIndex(payload.hour);
    const dateStr = `${payload.year}-${payload.month}-${payload.day}`;
    // iztro 地盘与人盘需使用中州派算法；天盘可尊重用户设置
    const effectiveAlgo = state.zwPlate === 'heaven' ? payload.ziwei_algo : 'zhongzhou';

    try {
      const options = {
        type: payload.cal_type === 'lunar' ? 'lunar' : 'solar',
        dateStr,
        timeIndex,
        gender: payload.gender,
        isLeapMonth: payload.cal_type === 'lunar' ? payload.is_leap_month : false,
        fixLeap: true,
        language: 'zh-CN',
        config: { algorithm: effectiveAlgo },
        astroType: state.zwPlate,
      };

      const astrolabe = window.iztro.astro.withOptions(options);
      state.zwAstrolabe = astrolabe;
      state.zwSelfMutagens = computeSelfMutagens(astrolabe);

      // 提取出生公历年份，保证运限年份不早于出生年
      const birthYear = parseInt(String(astrolabe.solarDate || '').split('-')[0], 10) || payload.year;
      state.zwBirthSolarYear = birthYear;
      if (resetSelected || state.zwHoroYear < birthYear) {
        const curY = new Date().getFullYear();
        state.zwHoroYear = curY >= birthYear ? curY : birthYear;
        state.zwHoroMonth = new Date().getMonth() + 1;
      }

      el.zwHoroYear.value = state.zwHoroYear;
      el.zwHoroMonth.value = String(state.zwHoroMonth);

      // 默认选中当前盘的命宫
      const soulPalace = astrolabe.palace('命宫');
      if (resetSelected || state.zwSelectedPalaceIdx === null) {
        state.zwSelectedPalaceIdx = soulPalace ? soulPalace.index : 0;
      }

      // 计算运限（大限 / 小限 / 流年 / 流月）
      const horoDate = new Date(state.zwHoroYear, state.zwHoroMonth - 1, 15);
      state.zwHoroscope = astrolabe.horoscope(horoDate);

      document.getElementById('zwAlgoBadge').textContent =
        effectiveAlgo === 'zhongzhou'
          ? `SylarLong/iztro · 中州派 (${PLATE_META[state.zwPlate].short})`
          : `SylarLong/iztro · 全书默认 (${PLATE_META[state.zwPlate].short})`;

      renderZiweiBoard();
      renderZiweiDecadalStrip();
      state.zwPlainText = formatZiweiPlainText(astrolabe, state.zwHoroscope);
      document.getElementById('zwPlainTextPre').textContent = state.zwPlainText;
    } catch (err) {
      showError(`紫微排盘出错：${err.message}`);
    }
  }

  function refreshZiweiHoroscope() {
    if (!state.zwAstrolabe) return;
    let y = parseInt(el.zwHoroYear.value, 10);
    if (Number.isNaN(y)) y = new Date().getFullYear();
    if (y < state.zwBirthSolarYear) y = state.zwBirthSolarYear;
    state.zwHoroYear = y;
    state.zwHoroMonth = parseInt(el.zwHoroMonth.value, 10) || 1;
    el.zwHoroYear.value = state.zwHoroYear;

    try {
      state.zwHoroscope = state.zwAstrolabe.horoscope(
        new Date(state.zwHoroYear, state.zwHoroMonth - 1, 15)
      );
      renderZiweiBoard();
      renderZiweiDecadalStrip();
      state.zwPlainText = formatZiweiPlainText(state.zwAstrolabe, state.zwHoroscope);
      document.getElementById('zwPlainTextPre').textContent = state.zwPlainText;
    } catch (err) {
      showToast(`运限日期超出范围：${err.message}`);
    }
  }

  function renderMutagenTag(mutChar) {
    if (!mutChar) return '';
    const cls = MUTAGEN_CLS[mutChar] || 'mut-lu';
    return `<i class="mut-badge ${cls}" title="生年化${mutChar}">${mutChar}</i>`;
  }

  // 仅保留生年四化，不叠加大限四化与流年四化
  function renderStarBadges(star) {
    if (!star.mutagen) return '';
    return renderMutagenTag(star.mutagen);
  }

  function renderZiweiBoard() {
    const astrolabe = state.zwAstrolabe;
    const horo = state.zwHoroscope;
    if (!astrolabe) return;

    const selIdx = state.zwSelectedPalaceIdx ?? 0;
    const surrounded = astrolabe.surroundedPalaces(selIdx);
    const oppIdx = surrounded.opposite.index;
    const trineSet = new Set([surrounded.wealth.index, surrounded.career.index]);

    // 选中宫位的宫干飞星四化（禄权科忌分别飞入哪一宫 & 对应哪四颗星）
    const selectedPalace = astrolabe.palace(selIdx);
    const flyPlaces = selectedPalace ? selectedPalace.mutagedPlaces() : [];
    const flyStarNames = (selectedPalace && window.iztro.util && window.iztro.util.getMutagensByHeavenlyStem)
      ? window.iztro.util.getMutagensByHeavenlyStem(selectedPalace.heavenlyStem)
      : [];
    const flyStarClsMap = {};
    if (state.zwShowFly) {
      flyStarNames.forEach((stName, mIdx) => {
        if (stName) flyStarClsMap[stName] = `zw-star-fly ${STAR_FLY_CLS[mIdx]}`;
      });
    }
    const selShortName = selectedPalace
      ? (PALACE_NAME_SHORT[selectedPalace.name] || selectedPalace.name.charAt(0))
      : '';

    const flyMap = {}; // palaceIndex -> [{ label, cls }]
    if (state.zwShowFly) {
      flyPlaces.forEach((targetPalace, mIdx) => {
        if (!targetPalace) return;
        const pIdx = targetPalace.index;
        if (!flyMap[pIdx]) flyMap[pIdx] = [];
        flyMap[pIdx].push({
          label: `飞${MUTAGEN_NAMES[mIdx]}`,
          cls: FLY_CLS[mIdx],
        });
      });
    }

    const selfData = state.zwSelfMutagens || computeSelfMutagens(astrolabe);

    // 渲染 12 个宫位
    astrolabe.palaces.forEach((p) => {
      const cell = document.getElementById(`zwPalace${p.index}`);
      if (!cell) return;

      cell.className = 'zw-palace';
      if (p.index === selIdx) cell.classList.add('is-selected');
      else if (p.index === oppIdx) cell.classList.add('is-opposite');
      else if (trineSet.has(p.index)) cell.classList.add('is-trine');

      // 主星（无主星时留白；被焦点宫干飞化时以绿/紫/蓝/红高亮）
      const majorHtml = p.majorStars.length
        ? p.majorStars
            .map((s) => {
              const flyCls = flyStarClsMap[s.name] || '';
              return `
                <span class="zw-star-item">
                  <span class="zw-star-major ${flyCls}">${escapeHtml(s.name)}</span>
                  ${renderStarBadges(s)}
                </span>
              `;
            })
            .join('')
        : '';

      // 辅星仅保留参与四化的左辅/右弼/文昌/文曲及禄存（移除六煞星、天马魁钺与全部杂曜小星）
      const minorHtml = p.minorStars
        .filter((s) => KEEP_MINOR_STARS.has(s.name))
        .map((s) => {
          const flyCls = flyStarClsMap[s.name] || '';
          return `
            <span class="zw-star-item">
              <span class="zw-star-minor ${flyCls}">${escapeHtml(s.name)}</span>
              ${renderStarBadges(s)}
            </span>
          `;
        })
        .join('');

      // 飞星落宫提示
      const flies = flyMap[p.index] || [];
      const flyHtml = flies.length
        ? `<div class="zw-fly-tags">${flies.map((f) => `<span class="zw-fly-tag ${f.cls}">${f.label}</span>`).join('')}</div>`
        : '';

      // 桌面端直挂宫位边角的离心（外向）/ 向心（内向）彩色矢量箭头（Safari 100% 稳定渲染）
      const outSelf = selfData.centrifugal[p.index] || [];
      const inSelf = selfData.centripetal[p.index] || [];
      const outArrowsHtml = (state.zwShowSelfMut && outSelf.length)
        ? `<div class="zw-self-anchor zw-out-pos-${p.index}">
            ${outSelf.map((item) => buildArrowSvg(item.mIdx, OUT_ARROW_DEG[p.index], `${item.fromGz}(${item.fromName}) 离心自化${item.mut}·${item.star}`)).join('')}
          </div>`
        : '';
      const inArrowsHtml = (state.zwShowSelfMut && inSelf.length)
        ? `<div class="zw-self-anchor zw-in-pos-${p.index}">
            ${inSelf.map((item) => buildArrowSvg(item.mIdx, IN_ARROW_DEG[p.index], `${item.fromGz}(${item.fromName}) 向心自化${item.mut}·${item.star}→${item.toName}`)).join('')}
          </div>`
        : '';

      // 窄屏自化兜底微标
      const selfInlineHtml = (state.zwShowSelfMut && (outSelf.length || inSelf.length))
        ? `<div class="zw-self-inline-badges">
            ${outSelf.map((item) => `<span class="zw-self-pill ${SELF_PILL_CLS[item.mIdx]}" title="离心自化${item.mut}（${item.star}）">↗离${item.mut}</span>`).join('')}
            ${inSelf.map((item) => `<span class="zw-self-pill ${SELF_PILL_CLS[item.mIdx]}" title="向心自化${item.mut}（${item.star}→${item.toName}）">↙向${item.mut}</span>`).join('')}
          </div>`
        : '';

      // 运限宫名叠层（限X / 流X / 月X）
      let horoNamesHtml = '';
      if (state.zwShowHoro && horo) {
        const decName = horo.decadal && horo.decadal.palaceNames ? horo.decadal.palaceNames[p.index] : '';
        const yrName = horo.yearly && horo.yearly.palaceNames ? horo.yearly.palaceNames[p.index] : '';
        const monName = horo.monthly && horo.monthly.palaceNames ? horo.monthly.palaceNames[p.index] : '';
        const tags = [];
        if (decName) tags.push(`<span class="zw-hname h-dec">限${escapeHtml(decName.slice(0, 2))}</span>`);
        if (yrName) tags.push(`<span class="zw-hname h-year">流${escapeHtml(yrName.slice(0, 2))}</span>`);
        if (monName === '命宫') tags.push('<span class="zw-hname h-mon">月命</span>');
        horoNamesHtml = `<div class="zw-horo-names">${tags.join('')}</div>`;
      }

      // 飞星转宫相对宫职（如：田之友、子之兄）
      let relPalaceHtml = '';
      if (state.zwShowFly && p.index !== selIdx && selShortName) {
        const ccwOffset = (selIdx - p.index + 12) % 12;
        const roleChar = REL_PALACE_SHORT[ccwOffset];
        if (roleChar) {
          relPalaceHtml = `<span class="zw-rel-palace">${escapeHtml(selShortName)}之${roleChar}</span>`;
        }
      }

      const rangeStr = p.decadal && p.decadal.range ? `${p.decadal.range[0]}–${p.decadal.range[1]}` : '';
      const isSoul = p.name === '命宫';

      cell.innerHTML = `
        ${outArrowsHtml}
        ${inArrowsHtml}
        <div class="zw-stars-top">
          ${majorHtml ? `<div class="zw-major-list">${majorHtml}</div>` : ''}
          ${minorHtml ? `<div class="zw-minor-list">${minorHtml}</div>` : ''}
          ${flyHtml}
          ${selfInlineHtml}
        </div>
        <div class="zw-palace-footer">
          <div class="zw-footer-left">
            <span class="zw-decadal-range">${escapeHtml(rangeStr)}</span>
          </div>
          <div class="zw-footer-right">
            ${horoNamesHtml}
            <div class="zw-palace-title-row">
              ${relPalaceHtml}
              ${p.isBodyPalace ? '<span class="zw-seal seal-body">身</span>' : ''}
              ${p.isOriginalPalace ? '<span class="zw-seal seal-origin">来因</span>' : ''}
              <span class="zw-palace-name ${isSoul ? 'is-soul' : ''}">${escapeHtml(p.name)}</span>
            </div>
            <span class="zw-stem-branch">${escapeHtml(p.heavenlyStem)}${escapeHtml(p.earthlyBranch)}</span>
          </div>
        </div>
      `;
    });

    renderZiweiCenterHall(astrolabe, horo, selectedPalace, surrounded, flyPlaces, flyStarNames, selfData);
    requestAnimationFrame(() => drawZiweiLines());
  }

  // 中宫 0~100% 归一化周界锚点（对应十二宫朝向中宫的精确中点/角点，零坐标漂移）
  const CENTER_ANCHOR_PCT = {
    3: { x: 0, y: 0 },     // 巳（左上角）
    4: { x: 25, y: 0 },    // 午（上左中点）
    5: { x: 75, y: 0 },    // 未（上右中点）
    6: { x: 100, y: 0 },   // 申（右上角）
    7: { x: 100, y: 25 },  // 酉（右上中点）
    8: { x: 100, y: 75 },  // 戌（右下中点）
    9: { x: 100, y: 100 }, // 亥（右下角）
    10: { x: 75, y: 100 }, // 子（下右中点）
    11: { x: 25, y: 100 }, // 丑（下左中点）
    0: { x: 0, y: 100 },   // 寅（左下角）
    1: { x: 0, y: 75 },    // 卯（左下中点）
    2: { x: 0, y: 25 },    // 辰（左上中点）
  };

  function buildSanFangSvgHtml(surrounded) {
    if (!state.zwShowLines || !surrounded) return '';
    const t = CENTER_ANCHOR_PCT[surrounded.target.index];
    const o = CENTER_ANCHOR_PCT[surrounded.opposite.index];
    const w = CENTER_ANCHOR_PCT[surrounded.wealth.index];
    const c = CENTER_ANCHOR_PCT[surrounded.career.index];
    if (!t || !o || !w || !c) return '';

    return `
      <div class="zw-sanfang-layer" aria-hidden="true">
        <svg class="zw-sanfang-svg" viewBox="0 0 100 100" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">
          <polygon
            points="${t.x},${t.y} ${w.x},${w.y} ${c.x},${c.y}"
            fill="#5d9b8e"
            fill-opacity="0.065"
          />
          <line
            x1="${w.x}" y1="${w.y}" x2="${c.x}" y2="${c.y}"
            stroke="#7d6ea8" stroke-opacity="0.48" stroke-width="1.35"
            stroke-dasharray="4 4" vector-effect="non-scaling-stroke"
          />
          <line
            x1="${t.x}" y1="${t.y}" x2="${w.x}" y2="${w.y}"
            stroke="#3a7f7b" stroke-opacity="0.72" stroke-width="1.8"
            stroke-dasharray="6 3" vector-effect="non-scaling-stroke"
          />
          <line
            x1="${t.x}" y1="${t.y}" x2="${c.x}" y2="${c.y}"
            stroke="#3a7f7b" stroke-opacity="0.72" stroke-width="1.8"
            stroke-dasharray="6 3" vector-effect="non-scaling-stroke"
          />
          <line
            x1="${t.x}" y1="${t.y}" x2="${o.x}" y2="${o.y}"
            stroke="#c4566d" stroke-opacity="0.82" stroke-width="2"
            stroke-dasharray="7 4" vector-effect="non-scaling-stroke"
          />
        </svg>
        <span class="zw-sanfang-pin pin-trine" style="left:${w.x}%;top:${w.y}%;"></span>
        <span class="zw-sanfang-pin pin-trine" style="left:${c.x}%;top:${c.y}%;"></span>
        <span class="zw-sanfang-pin pin-opp" style="left:${o.x}%;top:${o.y}%;"></span>
        <span class="zw-sanfang-pin pin-target" style="left:${t.x}%;top:${t.y}%;"></span>
      </div>
    `;
  }

  function renderZiweiCenterHall(astrolabe, horo, selPalace, surrounded, flyPlaces, flyStarNames, selfData) {
    const hall = document.getElementById('zwCenterHall');
    const plateInfo = PLATE_META[state.zwPlate] || PLATE_META.heaven;
    const displayName = el.name.value.trim() || '无名氏';

    const flyDesc = flyPlaces
      .map((tp, idx) => {
        if (!tp) return '';
        const st = flyStarNames && flyStarNames[idx] ? `${escapeHtml(flyStarNames[idx])}` : '';
        return `<span>${renderMutagenTag(MUTAGEN_NAMES[idx], 'origin')}${st}→${escapeHtml(tp.name)}(${escapeHtml(tp.earthlyBranch)})</span>`;
      })
      .filter(Boolean)
      .join('');

    // 当前焦点宫自身的离心/向心提示
    const selOut = (selfData && selfData.centrifugal[selPalace.index]) || [];
    const selIn = (selfData && selfData.centripetal[selPalace.index]) || [];
    const selSelfNotes = [
      ...selOut.map((x) => `离心自化${x.mut}(${x.star})`),
      ...selIn.map((x) => `向心自化${x.mut}(${x.star}→${x.toName})`),
    ];

    // 生年四化速查（不显示大限四化与流年四化）
    const yearStem = String(astrolabe.chineseDate || '').trim().charAt(0);
    const natalMutStars = (yearStem && window.iztro.util && window.iztro.util.getMutagensByHeavenlyStem)
      ? window.iztro.util.getMutagensByHeavenlyStem(yearStem)
      : [];
    const natalMutHtml = natalMutStars.length
      ? `
        <div class="zw-horo-mut-bar">
          <div class="zw-horo-mut-row">
            <span class="zw-horo-mut-label">生年(${escapeHtml(yearStem)})</span>
            ${natalMutStars.map((st, idx) => `<span>${renderMutagenTag(MUTAGEN_NAMES[idx])}${escapeHtml(st)}</span>`).join(' ')}
          </div>
        </div>
      `
      : '';

    const sanFangHtml = buildSanFangSvgHtml(surrounded);

    hall.innerHTML = `
      ${sanFangHtml}
      <div class="zw-center-header">
        <div>
          <span class="zw-plate-pill ${plateInfo.cls}">${plateInfo.label}</span>
          <div class="zw-center-name">${escapeHtml(displayName)} · ${escapeHtml(astrolabe.gender)}</div>
        </div>
        <span class="zw-five-class">${escapeHtml(astrolabe.fiveElementsClass)}</span>
      </div>

      <div class="zw-center-meta-grid">
        <div class="zw-meta-row"><span class="zw-meta-k">阳历</span><span class="zw-meta-v">${escapeHtml(astrolabe.solarDate)} ${escapeHtml(astrolabe.time)}</span></div>
        <div class="zw-meta-row"><span class="zw-meta-k">农历</span><span class="zw-meta-v">${escapeHtml(astrolabe.lunarDate)}</span></div>
        <div class="zw-meta-row"><span class="zw-meta-k">四柱</span><span class="zw-meta-v">${escapeHtml(astrolabe.chineseDate)}</span></div>
        <div class="zw-meta-row"><span class="zw-meta-k">命身</span><span class="zw-meta-v">命主${escapeHtml(astrolabe.soul)} · 身主${escapeHtml(astrolabe.body)}</span></div>
        <div class="zw-meta-row"><span class="zw-meta-k">生肖</span><span class="zw-meta-v">${escapeHtml(astrolabe.zodiac)} · ${escapeHtml(astrolabe.sign)}</span></div>
        <div class="zw-meta-row"><span class="zw-meta-k">紫微虚岁(农历)</span><span class="zw-meta-v">${horo && horo.age ? `${horo.age.nominalAge}岁（小限在${escapeHtml(horo.age.earthlyBranch)}）` : '—'}</span></div>
      </div>

      <div class="zw-center-focus">
        <div class="zw-focus-title">
          <span>当前焦点：${escapeHtml(selPalace.heavenlyStem + selPalace.earthlyBranch)} ${escapeHtml(selPalace.name)}宫</span>
          <span style="font-weight:400;color:var(--pond-soft);font-size:0.72rem;">
            对宫 ${escapeHtml(surrounded.opposite.name)} · 三合 ${escapeHtml(surrounded.wealth.name)} / ${escapeHtml(surrounded.career.name)}
          </span>
        </div>
        <div class="zw-focus-line">
          <span style="color:var(--pond-soft);">宫干「${escapeHtml(selPalace.heavenlyStem)}」飞星：</span>
          ${flyDesc || '<span>—</span>'}
        </div>
        ${selSelfNotes.length ? `<div class="zw-focus-line"><span style="color:var(--pond-soft);">本宫自化：</span><strong style="color:var(--pond-deep);">${escapeHtml(selSelfNotes.join(' · '))}</strong></div>` : ''}
      </div>

      <div class="zw-self-legend">
        <span>自化图示：</span>
        <span class="zw-self-legend-item leg-lu">→禄</span>
        <span class="zw-self-legend-item leg-quan">→权</span>
        <span class="zw-self-legend-item leg-ke">→科</span>
        <span class="zw-self-legend-item leg-ji">→忌</span>
        <span style="color:var(--pond-soft);">（外向=离心 · 内向=向心）</span>
      </div>

      ${natalMutHtml}
    `;
  }

  // 三方四正连线已内嵌至中宫画心，此处保留空钩子兼容窗口事件
  function drawZiweiLines() {
    const svg = document.getElementById('zwLinesSvg');
    if (svg) {
      while (svg.firstChild) svg.removeChild(svg.firstChild);
    }
  }

  // 渲染下方紫微 12 大限与对应 10 年流年步进条
  function renderZiweiDecadalStrip() {
    const astrolabe = state.zwAstrolabe;
    const horo = state.zwHoroscope;
    if (!astrolabe) return;

    const summaryPills = document.getElementById('zwHoroSummaryPills');
    if (horo) {
      summaryPills.innerHTML = `
        <span class="yun-pill is-accent">当前大限：${escapeHtml(horo.decadal.heavenlyStem + horo.decadal.earthlyBranch)}</span>
        <span class="yun-pill">${state.zwHoroYear} ${escapeHtml(horo.yearly.heavenlyStem + horo.yearly.earthlyBranch)}年 · ${horo.age.nominalAge}岁（紫微农历岁）</span>
        <span class="yun-pill">流月：${escapeHtml(horo.monthly.heavenlyStem + horo.monthly.earthlyBranch)}</span>
      `;
    }

    // 按大限起运岁数排序
    const sortedPalaces = [...astrolabe.palaces].sort(
      (a, b) => (a.decadal.range[0] || 0) - (b.decadal.range[0] || 0)
    );
    const activeDecIdx = horo && horo.decadal ? horo.decadal.index : sortedPalaces[0].index;

    const decStrip = document.getElementById('zwDecadalStrip');
    decStrip.innerHTML = sortedPalaces
      .map((p) => {
        const isActive = p.index === activeDecIdx;
        const [aStart, aEnd] = p.decadal.range;
        return `
          <button type="button" class="zw-dec-btn ${isActive ? 'is-active' : ''}" data-palace-idx="${p.index}" data-start-age="${aStart}">
            <span class="zw-dec-age">${aStart}–${aEnd}岁</span>
            <span class="zw-dec-gz">${escapeHtml(p.heavenlyStem + p.earthlyBranch)}</span>
            <span class="zw-dec-palace">${escapeHtml(p.name)}</span>
          </button>
        `;
      })
      .join('');

    decStrip.querySelectorAll('.zw-dec-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const startAge = parseInt(btn.dataset.startAge, 10);
        const targetYear = state.zwBirthSolarYear + Math.max(0, startAge - 1);
        el.zwHoroYear.value = targetYear;
        refreshZiweiHoroscope();
      });
    });

    // 当前大限对应的 10 个公历年份
    const activeDecPalace = astrolabe.palaces[activeDecIdx] || sortedPalaces[0];
    const [dStart, dEnd] = activeDecPalace.decadal.range;
    const yearsStrip = document.getElementById('zwYearsStrip');
    const yearBtns = [];
    for (let age = dStart; age <= dEnd; age++) {
      const y = state.zwBirthSolarYear + age - 1;
      const active = y === state.zwHoroYear;
      yearBtns.push(`
        <button type="button" class="zw-yr-btn ${active ? 'is-active' : ''}" data-year="${y}">
          <span class="zw-yr-num">${y}</span>
          <span class="zw-yr-age">${age}岁</span>
        </button>
      `);
    }
    yearsStrip.innerHTML = yearBtns.join('');
    yearsStrip.querySelectorAll('.zw-yr-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        el.zwHoroYear.value = btn.dataset.year;
        refreshZiweiHoroscope();
      });
    });
  }

  function formatZiweiPlainText(astrolabe, horo) {
    const plateInfo = PLATE_META[state.zwPlate] || PLATE_META.heaven;
    const name = el.name.value.trim() || '无名氏';
    const lines = [];
    lines.push('='.repeat(68));
    lines.push(`  紫微斗数命盘（${plateInfo.label} · ${name} · ${astrolabe.gender}）  [SylarLong/iztro]`);
    lines.push('='.repeat(68));
    lines.push(`  阳历: ${astrolabe.solarDate} ${astrolabe.time} (${astrolabe.timeRange})  ${astrolabe.sign}`);
    lines.push(`  农历: ${astrolabe.lunarDate}  生肖: ${astrolabe.zodiac}`);
    lines.push(`  四柱: ${astrolabe.chineseDate}  五行局: ${astrolabe.fiveElementsClass}`);
    lines.push(`  命主: ${astrolabe.soul}   身主: ${astrolabe.body}`);
    if (horo) {
      lines.push(`  当前运限(${state.zwHoroYear}年${state.zwHoroMonth}月 · ${horo.age.nominalAge}岁): 大限[${horo.decadal.heavenlyStem}${horo.decadal.earthlyBranch}] | 流年[${horo.yearly.heavenlyStem}${horo.yearly.earthlyBranch}]`);
    }
    lines.push('-'.repeat(68));
    astrolabe.palaces.forEach((p) => {
      const tag = `${p.isBodyPalace ? '[身]' : ''}${p.isOriginalPalace ? '[来因]' : ''}`;
      const majors = p.majorStars.map((s) => `${s.name}${s.mutagen ? '(' + s.mutagen + ')' : ''}`).join(' ') || '—';
      const minors = p.minorStars
        .filter((s) => KEEP_MINOR_STARS.has(s.name))
        .map((s) => `${s.name}${s.mutagen ? '(' + s.mutagen + ')' : ''}`)
        .join(' ');
      const range = `${p.decadal.range[0]}~${p.decadal.range[1]}岁`;
      const selfData = state.zwSelfMutagens || computeSelfMutagens(astrolabe);
      const outs = (selfData.centrifugal[p.index] || []).map((x) => `离心${x.mut}(${x.star})`);
      const ins = (selfData.centripetal[p.index] || []).map((x) => `向心${x.mut}(${x.star}→${x.toName})`);
      const selfStr = [...outs, ...ins].join(' ');
      lines.push(`  ${p.heavenlyStem}${p.earthlyBranch} ${p.name}${tag} (${range}) | 主星: ${majors}${minors ? ' | 辅禄: ' + minors : ''}${selfStr ? ' | 自化: ' + selfStr : ''}`);
    });
    lines.push('='.repeat(68));
    return lines.join('\n');
  }

  // =========================================================================
  // 8. 四柱反推公历（快捷粘贴拆分、后端校验调用、候选卡片与双盘联动）
  // =========================================================================
  function splitSizhuTextClient(rawText) {
    let s = String(rawText || '').trim();
    if (!s) return [];
    s = s.replace(/^\s*[男女]\s*[:：]\s*/, '');
    s = s.replace(/(?:乾造|坤造|男命|女命|四柱|八字|年柱|月柱|日柱|时柱)\s*[:：]?/g, ' ').trim();
    if (!s) return [];
    let parts = s.split(/[\s,，、/|;；:：\-—·　]+/).filter(Boolean);
    if (parts.length > 1 && (parts[0] === '男' || parts[0] === '女')) {
      const rest = parts.slice(1);
      if (rest.length === 4 || (rest.length === 1 && rest[0].length === 8)) {
        parts = rest;
      }
    }
    parts = parts.map((p) => (p.length === 3 && /[年月日时柱]$/.test(p) ? p.slice(0, 2) : p));
    if (parts.length === 1 && parts[0].length === 8) {
      const full = parts[0];
      return [full.slice(0, 2), full.slice(2, 4), full.slice(4, 6), full.slice(6, 8)];
    }
    if (parts.length === 4) return parts;
    const totalLen = parts.reduce((acc, p) => acc + p.length, 0);
    if (parts.length > 0 && parts.every((p) => p.length % 2 === 0) && totalLen === 8) {
      const joined = parts.join('');
      return [joined.slice(0, 2), joined.slice(2, 4), joined.slice(4, 6), joined.slice(6, 8)];
    }
    if (parts.length <= 4 && parts.every((p) => p.length === 2)) {
      return parts;
    }
    return [];
  }

  function syncPillarsFromPaste() {
    if (!el.revSizhuText) return;
    const raw = el.revSizhuText.value.trim();
    const pillarInputs = [el.revYearGz, el.revMonthGz, el.revDayGz, el.revHourGz];
    if (!raw) {
      pillarInputs.forEach((inp) => { if (inp) inp.value = ''; });
      refreshRevPicker();
      return;
    }
    const parsed = splitSizhuTextClient(raw);
    if (parsed.length > 0) {
      pillarInputs.forEach((inp, idx) => {
        if (inp) inp.value = (parsed[idx] || '').slice(0, 2);
      });
    } else {
      pillarInputs.forEach((inp) => { if (inp) inp.value = ''; });
    }
    refreshRevPicker();
  }

  function syncPasteFromPillars() {
    if (!el.revSizhuText) return;
    const vals = [el.revYearGz, el.revMonthGz, el.revDayGz, el.revHourGz]
      .map((inp) => (inp ? inp.value.trim() : ''))
      .filter(Boolean);
    el.revSizhuText.value = vals.join(' ');
  }

  function renderReverseCandidates(res) {
    if (!el.reverseResultsPanel || !el.revCandidatesGrid) return;
    const pillars = res.pillars || [];
    const candidates = res.candidates || [];
    const sect = res.sect === 1 ? 1 : 2;
    const sectLabel = sect === 1 ? '晚子时按次日' : '晚子时按当日';

    if (el.revResultsSectBadge) {
      el.revResultsSectBadge.textContent = sectLabel;
    }

    if (el.revResultsSummary) {
      el.revResultsSummary.innerHTML =
        `<span class="rev-pillars-chip">${escapeHtml(pillars.join(' '))}</span>` +
        `<span>共匹配 <strong>${candidates.length}</strong> 个候选公历日期（已 100% 回算校验）</span>`;
    }

    if (candidates.length === 0) {
      el.revCandidatesGrid.innerHTML =
        `<div class="rev-empty-box">${escapeHtml(res.message || '指定年份范围内未找到匹配的公历日期，请核对四柱干支或调整子时流派。')}</div>`;
      el.reverseResultsPanel.hidden = false;
      return;
    }

    el.revCandidatesGrid.innerHTML = candidates
      .map((c, idx) => {
        const hh = String(c.hour).padStart(2, '0');
        const mm = String(c.minute).padStart(2, '0');
        const isZi = c.shichen === '早子时' || c.shichen === '晚子时';
        const badges = [];
        if (c.is_modern_preferred) {
          badges.push('<span class="rev-badge rev-badge-modern">常用年代</span>');
        }
        if (c.is_leap_month) {
          badges.push('<span class="rev-badge rev-badge-warn">农历闰月</span>');
        }
        if (isZi) {
          badges.push(`<span class="rev-badge rev-badge-zi">${escapeHtml(c.shichen)}</span>`);
        }
        if (c.is_jieqi_day) {
          badges.push('<span class="rev-badge rev-badge-jieqi">交节气日</span>');
        }

        const warnHtml = (c.warnings && c.warnings.length > 0)
          ? `<div class="rev-warnings-list">${c.warnings.map((w) => `<div class="rev-warning-item">⚠ ${escapeHtml(w)}</div>`).join('')}</div>`
          : '';

        return `
          <button type="button" class="rev-candidate-card ${c.is_modern_preferred ? 'is-modern' : ''}" data-cand-idx="${idx}">
            <div class="rev-card-top">
              <div>
                <span class="rev-solar-main">公历 ${escapeHtml(c.solar)} ${hh}:${mm}</span>
                <span class="rev-shichen-tag">（${escapeHtml(c.shichen)} ${escapeHtml(c.time_range)}）</span>
              </div>
              <div class="rev-badges">${badges.join('')}</div>
            </div>
            <div class="rev-lunar-line">农历 ${escapeHtml(c.lunar)}</div>
            ${warnHtml}
            <span class="rev-card-cta">点击载入并同步生成八字与紫微三盘 →</span>
          </button>
        `;
      })
      .join('');

    el.revCandidatesGrid.querySelectorAll('.rev-candidate-card').forEach((card) => {
      card.addEventListener('click', () => {
        const idx = parseInt(card.dataset.candIdx, 10);
        const cand = candidates[idx];
        if (cand) {
          applyReverseCandidate(cand, pillars, sect);
        }
      });
    });

    el.reverseResultsPanel.hidden = false;
  }

  async function applyReverseCandidate(cand, pillars, sect) {
    el.year.value = cand.year;
    el.month.value = cand.month;
    el.day.value = cand.day;
    el.hour.value = cand.hour;
    el.minute.value = cand.minute;
    setHourUnknown(false);

    const solarRadio = document.getElementById('calSolar');
    if (solarRadio) solarRadio.checked = true;
    el.leapCheckbox.checked = false;
    syncInputModeUI();

    const hh = String(cand.hour).padStart(2, '0');
    const mm = String(cand.minute).padStart(2, '0');
    const sectLabel = sect === 1 ? '晚子时按次日' : '晚子时按当日';

    if (el.reverseNoticeBanner && el.revNoticeText) {
      el.revNoticeText.innerHTML =
        `<span>已由四柱 <strong>${escapeHtml(pillars.join(' '))}</strong>（${escapeHtml(sectLabel)}）反推载入：</span>` +
        `<span>公历 <strong>${escapeHtml(cand.solar)} ${hh}:${mm}</strong>（${escapeHtml(cand.shichen)}） · 农历 ${escapeHtml(cand.lunar)}</span>`;
      el.reverseNoticeBanner.hidden = false;
    }

    const shouldAutoSave = Boolean(el.saveToContacts && el.saveToContacts.checked);
    const ok = await doPaipan({ reversePillars: pillars });
    if (ok && !shouldAutoSave) {
      showToast(`已载入 ${cand.solar} ${hh}:${mm}（${cand.shichen}）并同步重排八字与紫微三盘`);
    }
  }

  async function doReverseSizhu() {
    showError('');
    if (!el.btnReverseSizhu) return;

    const yGz = el.revYearGz ? el.revYearGz.value.trim() : '';
    const mGz = el.revMonthGz ? el.revMonthGz.value.trim() : '';
    const dGz = el.revDayGz ? el.revDayGz.value.trim() : '';
    const hGz = el.revHourGz ? el.revHourGz.value.trim() : '';
    const rawText = el.revSizhuText ? el.revSizhuText.value.trim() : '';
    const hintStr = el.revYearHint ? el.revYearHint.value.trim() : '';

    const payload = {
      gender: getSelectedRadio('gender') || '男',
      sect: parseInt(getSelectedRadio('sect') || '2', 10),
      start_year: 1900,
      end_year: 2040,
    };

    if (yGz && mGz && dGz && hGz) {
      payload.year_gz = yGz;
      payload.month_gz = mGz;
      payload.day_gz = dGz;
      payload.hour_gz = hGz;
    } else if (rawText) {
      payload.sizhu_text = rawText;
    } else if (yGz || mGz || dGz || hGz) {
      payload.year_gz = yGz;
      payload.month_gz = mGz;
      payload.day_gz = dGz;
      payload.hour_gz = hGz;
    } else {
      showError('请粘贴或填写完整四柱八字（如：丙寅 庚子 壬寅 庚戌）。');
      return;
    }

    if (hintStr) {
      const hintNum = parseInt(hintStr, 10);
      if (Number.isNaN(hintNum)) {
        showError('大致年份须为有效数字年份（如 1986）。');
        return;
      }
      payload.year_hint = hintNum;
    }

    el.btnReverseSizhu.disabled = true;
    el.btnReverseSizhu.querySelector('.cta-text').textContent = '反推校验中…';

    try {
      const resp = await fetch('/api/reverse-sizhu', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const json = await resp.json();

      if (!resp.ok || !json.ok) {
        if (el.reverseResultsPanel) el.reverseResultsPanel.hidden = true;
        showError(json.error || '四柱反推失败，请检查干支是否符合六十甲子、五虎遁与五鼠遁。');
        return;
      }

      // 同步回填规范化四柱到四个柱框
      if (Array.isArray(json.pillars) && json.pillars.length === 4) {
        if (el.revYearGz) el.revYearGz.value = json.pillars[0];
        if (el.revMonthGz) el.revMonthGz.value = json.pillars[1];
        if (el.revDayGz) el.revDayGz.value = json.pillars[2];
        if (el.revHourGz) el.revHourGz.value = json.pillars[3];
        if (el.revSizhuText) el.revSizhuText.value = json.pillars.join(' ');
        refreshRevPicker();
      }

      state.revLastResult = json;
      renderReverseCandidates(json);
    } catch (err) {
      if (el.reverseResultsPanel) el.reverseResultsPanel.hidden = true;
      showError(`反推请求出现异常：${err.message}`);
    } finally {
      el.btnReverseSizhu.disabled = false;
      el.btnReverseSizhu.querySelector('.cta-text').textContent = '反推公历日期';
    }
  }

  // =========================================================================
  // 8b. 快捷功能与事件绑定
  // =========================================================================
  function fillCurrentTimeAndRun() {
    const now = new Date();
    document.getElementById('calSolar').checked = true;
    hideReverseNotice();
    syncInputModeUI();
    el.year.value = now.getFullYear();
    el.month.value = now.getMonth() + 1;
    el.day.value = now.getDate();
    el.hour.value = now.getHours();
    el.minute.value = now.getMinutes();
    setHourUnknown(false);
    doPaipan();
    showToast('已载入此刻生辰并同步重排八字与紫微三盘');
  }

  async function copyPlainTextChart() {
    const text = state.mode === 'ziwei' ? state.zwPlainText : state.plainText;
    if (!state.chart || !text) {
      showToast('还没有命盘，请先填写出生时间并起盘');
      return;
    }
    if (hourTextUnsafe() || (isHourUnknown() && state.mode === 'ziwei')) {
      showToast('时辰不确定，暂不能复制命盘（避免带出按 12 点占位算出的假时柱）');
      return;
    }
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement('textarea');
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
    }
    showToast(state.mode === 'ziwei' ? '已复制紫微十二宫纯文本命盘' : '已复制八字纯文本命盘');
  }

  function bindEvents() {
    // 顶部八字 / 紫微模式切换
    document.querySelectorAll('.mode-tab').forEach((btn) => {
      btn.addEventListener('click', () => switchMode(btn.dataset.mode));
    });

    // 共享操作按钮
    el.btnSubmit.addEventListener('click', () => doPaipan());
    if (el.hourUnknown) {
      el.hourUnknown.addEventListener('change', () => setHourUnknown(el.hourUnknown.checked));
    }
    el.btnNow.addEventListener('click', fillCurrentTimeAndRun);
    el.btnCopyText.addEventListener('click', copyPlainTextChart);
    el.btnPrint.addEventListener('click', () => {
      if (!state.chart) {
        showToast('还没有命盘，请先填写出生时间并起盘');
        return;
      }
      window.print();
    });

    // 历法制式与农历闰月联动（公历 / 农历 / 四柱反推）
    document.querySelectorAll('input[name="cal_type"]').forEach((radio) => {
      radio.addEventListener('change', syncInputModeUI);
    });
    el.year.addEventListener('change', syncLeapMonthHint);
    el.year.addEventListener('blur', syncLeapMonthHint);

    // 手动修改公历/农历生辰时清除旧的反推来源提示
    [el.year, el.month, el.day, el.hour, el.minute].forEach((inp) => {
      inp.addEventListener('input', hideReverseNotice);
    });

    // 四柱反推事件绑定
    if (el.revSizhuText) {
      el.revSizhuText.addEventListener('input', syncPillarsFromPaste);
      el.revSizhuText.addEventListener('paste', () => {
        setTimeout(syncPillarsFromPaste, 0);
      });
    }
    [el.revYearGz, el.revMonthGz, el.revDayGz, el.revHourGz].forEach((inp) => {
      if (inp) inp.addEventListener('input', () => { syncPasteFromPillars(); refreshRevPicker(); });
    });
    if (el.btnReverseSizhu) {
      el.btnReverseSizhu.addEventListener('click', doReverseSizhu);
    }
    [el.revSizhuText, el.revYearGz, el.revMonthGz, el.revDayGz, el.revHourGz, el.revYearHint].forEach((inp) => {
      if (inp) {
        inp.addEventListener('keydown', (e) => {
          if (e.key === 'Enter') doReverseSizhu();
        });
      }
    });
    if (el.btnBackToReverse) {
      el.btnBackToReverse.addEventListener('click', () => {
        const revRadio = document.getElementById('calReverse');
        if (revRadio) revRadio.checked = true;
        syncInputModeUI();
      });
    }
    if (el.btnDismissRevNotice) {
      el.btnDismissRevNotice.addEventListener('click', hideReverseNotice);
    }

    // 流派细则抽屉
    el.btnToggleAdvanced.addEventListener('click', () => {
      const isHidden = el.advancedDrawer.hidden;
      el.advancedDrawer.hidden = !isHidden;
      el.btnToggleAdvanced.setAttribute('aria-expanded', isHidden ? 'true' : 'false');
    });

    document.querySelectorAll('input[name="sect"], input[name="yun_sect"], input[name="ziwei_algo"]').forEach((r) => {
      r.addEventListener('change', () => {
        updateAdvancedSummary();
        if (r.name === 'ziwei_algo' && state.zwAstrolabe) {
          computeAndRenderZiwei(false);
        }
        if (r.name === 'sect' && getSelectedRadio('cal_type') === 'reverse' && state.revLastResult) {
          doReverseSizhu();
        }
      });
    });

    [el.name, el.year, el.month, el.day, el.hour, el.minute].forEach((input) => {
      input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') doPaipan();
      });
    });

    // 紫微天地人三盘切换
    document.querySelectorAll('.plate-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const plate = btn.dataset.plate;
        if (!plate || plate === state.zwPlate) return;
        state.zwPlate = plate;
        document.querySelectorAll('.plate-btn').forEach((b) => {
          const active = b.dataset.plate === plate;
          b.classList.toggle('is-active', active);
          b.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        computeAndRenderZiwei(true);
        showToast(`已切换至${PLATE_META[plate].label}`);
      });
    });

    // 紫微点击十二宫切换焦点（三方四正 + 飞星）
    document.querySelectorAll('.zw-palace').forEach((cell) => {
      cell.addEventListener('click', () => {
        const idx = parseInt(cell.dataset.palaceIdx, 10);
        if (Number.isNaN(idx)) return;
        state.zwSelectedPalaceIdx = idx;
        renderZiweiBoard();
      });
    });

    // 紫微运限年份/月份控制
    el.zwPrevYear.addEventListener('click', () => {
      el.zwHoroYear.value = Math.max(state.zwBirthSolarYear, (parseInt(el.zwHoroYear.value, 10) || state.zwHoroYear) - 1);
      refreshZiweiHoroscope();
    });
    el.zwNextYear.addEventListener('click', () => {
      el.zwHoroYear.value = (parseInt(el.zwHoroYear.value, 10) || state.zwHoroYear) + 1;
      refreshZiweiHoroscope();
    });
    el.zwHoroYear.addEventListener('change', refreshZiweiHoroscope);
    el.zwHoroMonth.addEventListener('change', refreshZiweiHoroscope);
    el.zwTodayBtn.addEventListener('click', () => {
      const now = new Date();
      el.zwHoroYear.value = Math.max(state.zwBirthSolarYear, now.getFullYear());
      el.zwHoroMonth.value = String(now.getMonth() + 1);
      refreshZiweiHoroscope();
    });

    el.zwShowSelfMut.addEventListener('change', () => {
      state.zwShowSelfMut = el.zwShowSelfMut.checked;
      renderZiweiBoard();
    });
    el.zwShowFly.addEventListener('change', () => {
      state.zwShowFly = el.zwShowFly.checked;
      renderZiweiBoard();
    });
    el.zwShowLines.addEventListener('change', () => {
      state.zwShowLines = el.zwShowLines.checked;
      renderZiweiBoard();
    });
    el.zwShowHoro.addEventListener('change', () => {
      state.zwShowHoro = el.zwShowHoro.checked;
      renderZiweiBoard();
    });
  }

  // =========================================================================
  // 9. 莲池 AI 八字紫微合参解盘（Qwen 流式 SSE）
  // =========================================================================
  const AI_CFG_KEY = 'monet_bazi_ai_cfg_v1';
  const aiState = {
    baseUrl: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
    defaultModel: 'qwen-plus',
    model: 'qwen-plus',
    apiKey: '',
    presetId: null,
    presets: [],
    enableThinking: false,
    hasEnvKey: false,
    messages: [],
    streaming: false,
    abortCtrl: null,
  };

  const aiEl = {
    section: document.getElementById('aiSection'),
    btnJump: document.getElementById('btnJumpAi'),
    modelBadge: document.getElementById('aiModelBadge'),
    btnToggleConfig: document.getElementById('btnToggleAiConfig'),
    btnClearChat: document.getElementById('btnClearAiChat'),
    configDrawer: document.getElementById('aiConfigDrawer'),
    baseUrl: document.getElementById('aiBaseUrl'),
    model: document.getElementById('aiModel'),
    apiKey: document.getElementById('aiApiKey'),
    enableThinking: document.getElementById('aiEnableThinking'),
    testStatus: document.getElementById('aiTestStatus'),
    btnTest: document.getElementById('btnTestAi'),
    btnSaveConfig: document.getElementById('btnSaveAiConfig'),
    btnPresetTokenPlan: document.getElementById('btnPresetTokenPlan'),
    chatLog: document.getElementById('aiChatLog'),
    emptyState: document.getElementById('aiEmptyState'),
    userInput: document.getElementById('aiUserInput'),
    btnSend: document.getElementById('btnSendAi'),
    btnStop: document.getElementById('btnStopAi'),
    anchorPanel: document.getElementById('aiAnchorPanel'),
    anchorBadge: document.getElementById('anchorStatusBadge'),
    anchorEducation: document.getElementById('anchorEducation'),
    anchorCareerStage: document.getElementById('anchorCareerStage'),
    anchorFamilyTier: document.getElementById('anchorFamilyTier'),
    anchorMarriageStatus: document.getElementById('anchorMarriageStatus'),
    anchorNote: document.getElementById('anchorNote'),
    btnClearAnchors: document.getElementById('btnClearAnchors'),
  };

  function getLifeAnchors() {
    const anchors = {};
    const pairs = [
      ['education', aiEl.anchorEducation],
      ['career_stage', aiEl.anchorCareerStage],
      ['family_tier', aiEl.anchorFamilyTier],
      ['marriage_status', aiEl.anchorMarriageStatus],
      ['note', aiEl.anchorNote],
    ];
    pairs.forEach(([key, el]) => {
      if (!el) return;
      let val = String(el.value || '').trim();
      if (key === 'note' && val.length > 120) {
        val = val.slice(0, 120).trim();
      }
      if (val) anchors[key] = val;
    });
    return Object.keys(anchors).length ? anchors : null;
  }

  function updateAnchorBadge() {
    if (!aiEl.anchorBadge) return;
    const anchors = getLifeAnchors();
    const count = anchors ? Object.keys(anchors).length : 0;
    aiEl.anchorBadge.textContent = count > 0 ? `已填 ${count} 项` : '未填写';
    aiEl.anchorBadge.classList.toggle('is-filled', count > 0);
  }

  function clearLifeAnchors() {
    [
      aiEl.anchorEducation,
      aiEl.anchorCareerStage,
      aiEl.anchorFamilyTier,
      aiEl.anchorMarriageStatus,
      aiEl.anchorNote,
    ].forEach((el) => {
      if (el) el.value = '';
    });
    updateAnchorBadge();
    showToast('已清空现实起点锚点');
  }

  function updateAiModelBadge() {
    const preset = getActivePreset();
    const ready = Boolean(aiState.apiKey || aiState.hasEnvKey || (preset && preset.has_server_key));
    let suffix;
    if (preset) {
      suffix = preset.has_server_key ? 'Token 套餐已就绪' : '预设缺 Key';
    } else {
      suffix = aiState.apiKey ? '已就绪' : (aiState.hasEnvKey ? '环境变量已就绪' : '未配置 Key');
    }
    const label = preset ? preset.model : (aiState.model || aiState.defaultModel || 'qwen-plus');
    aiEl.modelBadge.textContent = `${label} · ${suffix}`;
    aiEl.modelBadge.style.borderColor = ready ? 'rgba(76, 131, 108, 0.45)' : 'rgba(199, 123, 137, 0.45)';
  }

  function getPresetById(presetId) {
    return (aiState.presets || []).find((p) => p.id === presetId) || null;
  }

  function getActivePreset() {
    return aiState.presetId ? getPresetById(aiState.presetId) : null;
  }

  function updatePresetButtonState() {
    const preset = getActivePreset();
    if (aiEl.btnPresetTokenPlan) {
      aiEl.btnPresetTokenPlan.classList.toggle('is-active', Boolean(preset));
    }
    if (aiEl.apiKey) {
      if (preset && preset.has_server_key) {
        aiEl.apiKey.placeholder = '已由服务端预设注入，无需填写';
      } else if (preset) {
        aiEl.apiKey.placeholder = '服务端缺少预设 Key，请检查 env 文件';
      } else {
        aiEl.apiKey.placeholder = 'sk-xxxxxxxxxxxxxxxx';
      }
    }
  }

  function applyPreset(presetId, silent = false) {
    const preset = getPresetById(presetId);
    if (!preset) {
      showToast('未找到该预设，请刷新页面重试');
      return false;
    }
    aiState.presetId = preset.id;
    aiState.baseUrl = preset.base_url;
    aiState.model = preset.model;
    aiState.apiKey = '';
    aiEl.baseUrl.value = preset.base_url;
    aiEl.model.value = preset.model;
    aiEl.apiKey.value = '';
    updatePresetButtonState();
    updateAiModelBadge();
    if (aiEl.testStatus) {
      aiEl.testStatus.className = 'ai-test-status';
      aiEl.testStatus.textContent = preset.has_server_key
        ? `已选用 ${preset.label}，Key 将由服务端注入`
        : `${preset.label}：服务端缺少 Key`;
    }
    if (!silent) showToast(`已选用 ${preset.label}`);
    return true;
  }

  function clearPreset() {
    if (!aiState.presetId) return;
    aiState.presetId = null;
    updatePresetButtonState();
    updateAiModelBadge();
  }

  async function initAiConfig() {
    // 1. 读取本地缓存配置
    let saved = {};
    let hasCustomModel = false;
    try {
      saved = JSON.parse(localStorage.getItem(AI_CFG_KEY) || '{}') || {};
      if (saved.baseUrl) aiState.baseUrl = saved.baseUrl;
      if (saved.model && String(saved.model).trim()) {
        aiState.model = String(saved.model).trim();
        // 平滑迁移旧版未显式自选的默认占位值 qwen4，保留用户显式自选模型
        hasCustomModel = !(aiState.model === 'qwen4' && !saved.modelCustomized);
      }
      if (saved.apiKey) aiState.apiKey = saved.apiKey;
      if (typeof saved.enableThinking === 'boolean') aiState.enableThinking = saved.enableThinking;
      if (saved.presetId) aiState.presetId = String(saved.presetId);
    } catch {}

    // 2. 检测后端环境变量与默认模型配置
    try {
      const resp = await fetch('/api/ai-config-status');
      const data = await resp.json();
      aiState.hasEnvKey = Boolean(data.has_env_key);
      if (Array.isArray(data.presets)) aiState.presets = data.presets;
      if (data.default_model) {
        aiState.defaultModel = String(data.default_model).trim() || 'qwen-plus';
      }
      if (!saved.baseUrl && data.default_base_url) aiState.baseUrl = data.default_base_url;
      if (!hasCustomModel) aiState.model = aiState.defaultModel;
    } catch {}

    if (aiState.presetId) {
      const ok = applyPreset(aiState.presetId, true);
      if (!ok) aiState.presetId = null;
    }

    aiEl.baseUrl.value = aiState.baseUrl;
    aiEl.model.placeholder = aiState.defaultModel;
    aiEl.model.value = aiState.model;
    aiEl.apiKey.value = aiState.apiKey;
    aiEl.enableThinking.checked = aiState.enableThinking;
    updatePresetButtonState();
    updateAiModelBadge();
  }

  function saveAiConfig() {
    aiState.baseUrl = aiEl.baseUrl.value.trim() || 'https://dashscope.aliyuncs.com/compatible-mode/v1';
    const inputModel = aiEl.model.value.trim();
    aiState.model = inputModel || aiState.defaultModel || 'qwen-plus';
    aiState.apiKey = aiEl.apiKey.value.trim();
    aiState.enableThinking = aiEl.enableThinking.checked;
    try {
      localStorage.setItem(AI_CFG_KEY, JSON.stringify({
        baseUrl: aiState.baseUrl,
        model: aiState.model,
        modelCustomized: Boolean(inputModel) || Boolean(aiState.presetId),
        apiKey: aiState.apiKey,
        presetId: aiState.presetId || null,
        enableThinking: aiState.enableThinking,
      }));
    } catch {}
    updatePresetButtonState();
    updateAiModelBadge();
    if (aiState.presetId) {
      showToast(`已保存阿里云 Token 套餐预设（模型：${aiState.model}，Key 由服务端注入）`);
    } else {
      showToast(`已保存 Qwen 接口配置（模型：${aiState.model}）`);
    }
  }

  async function testAiConnection() {
    saveAiConfig();
    aiEl.testStatus.className = 'ai-test-status';
    aiEl.testStatus.textContent = '正在测试连接…';
    aiEl.btnTest.disabled = true;
    try {
      const resp = await fetch('/api/ai-test', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          base_url: aiState.baseUrl,
          model: aiState.model,
          api_key: aiState.apiKey,
          preset_id: aiState.presetId || '',
        }),
      });
      const data = await resp.json();
      if (data.ok) {
        aiEl.testStatus.className = 'ai-test-status is-ok';
        aiEl.testStatus.textContent = `连接成功（${data.model}）`;
      } else {
        aiEl.testStatus.className = 'ai-test-status is-err';
        aiEl.testStatus.textContent = data.error || '连接失败';
      }
    } catch (e) {
      aiEl.testStatus.className = 'ai-test-status is-err';
      aiEl.testStatus.textContent = `请求失败：${e.message}`;
    } finally {
      aiEl.btnTest.disabled = false;
    }
  }

  // =========================================================================
  // 钦天四化紫微天地人三盘 V5.1 100% 确定性预计算引擎（分级实证定稿版 · 零伪信号）
  // =========================================================================
  const QT_SIHUA = {
    '甲': ['廉贞', '破军', '武曲', '太阳'],
    '乙': ['天机', '天梁', '紫微', '太阴'],
    '丙': ['天同', '天机', '文昌', '廉贞'],
    '丁': ['太阴', '天同', '天机', '巨门'],
    '戊': ['贪狼', '太阴', '右弼', '天机'],
    '己': ['武曲', '贪狼', '天梁', '文曲'],
    '庚': ['太阳', '武曲', '太阴', '天同'],
    '辛': ['巨门', '太阳', '文曲', '文昌'],
    '壬': ['天梁', '紫微', '左辅', '武曲'],
    '癸': ['破军', '巨门', '太阴', '贪狼'],
  };
  const QT_STEMS = ['甲', '乙', '丙', '丁', '戊', '己', '庚', '辛', '壬', '癸'];
  const QT_TYPES = ['A', 'B', 'C', 'D'];
  const QT_CN_TYPE = { A: '禄', B: '权', C: '科', D: '忌' };
  const QT_SIHUA_SEM = { A: '缘起', B: '缘变', C: '缘续', D: '缘灭' };
  const QT_BRANCHES = ['子', '丑', '寅', '卯', '辰', '巳', '午', '未', '申', '酉', '戌', '亥'];
  const QT_STEM_WX = { '甲': '木', '乙': '木', '丙': '火', '丁': '火', '戊': '土', '己': '土', '庚': '金', '辛': '金', '壬': '水', '癸': '水' };
  const QT_BRANCH_WX = { '子': '水', '丑': '土', '寅': '木', '卯': '木', '辰': '土', '巳': '火', '午': '火', '未': '土', '申': '金', '酉': '金', '戌': '土', '亥': '水' };
  const QT_WX_CTRL = { '木': '土', '土': '水', '水': '火', '火': '金', '金': '木' };
  const QT_WX_CTRL_BY = { '木': '金', '火': '水', '土': '木', '金': '火', '水': '土' };
  function qtYearGanZhi(yr) {
    return QT_STEMS[((yr - 4) % 10 + 10) % 10] + QT_BRANCHES[((yr - 4) % 12 + 12) % 12];
  }
  const QT_LIU_NEI = new Set(['命宫', '财帛', '官禄', '疾厄', '福德', '田宅']);
  const QT_MALE_STARS = new Set(['天机', '太阳', '天同', '天梁', '贪狼', '左辅', '文昌']);
  const QT_FEMALE_STARS = new Set(['紫微', '武曲', '太阴', '巨门', '破军', '右弼', '文曲']);
  const QT_18_STARS = new Set([
    '紫微', '天机', '太阳', '武曲', '天同', '廉贞', '天府', '太阴',
    '贪狼', '巨门', '天相', '天梁', '七杀', '破军', '左辅', '右弼', '文昌', '文曲',
  ]);
  const QT_ZANG_XIANG = {
    '紫微': '脾湿/遗传', '天机': '肝/四肢神经', '太阳': '眼/视觉神经/三焦火',
    '太阴': '血液/月事', '武曲': '胸/肺活量', '七杀': '肺本体',
    '天同': '体内水肿/膀胱', '天相': '皮肤表水', '廉贞': '疑难/腺体/肿瘤骨骼',
    '巨门': '脾胃/子宫/慢性潜伏', '天梁': '脑神经', '破军': '心脏/贫血血压',
    '文昌': '退化/微气阻', '文曲': '微血管血阻', '左辅': '生死关极数', '右弼': '神经/并发',
  };
  const QT_GAN_HE = {
    '甲': '甲己合(四象全动)', '己': '甲己合(四象全动)',
    '乙': '乙庚合(联动A禄)', '庚': '乙庚合(联动A禄)',
    '丙': '丙辛合(联动D忌)', '辛': '丙辛合(联动D忌)',
    '丁': '丁壬合(联动C科)', '壬': '丁壬合(联动C科)',
    '戊': '戊癸合(联动B权)', '癸': '戊癸合(联动B权)',
  };

  function qtStarGender(star, typeChar) {
    if (star === '廉贞') {
      if (typeChar === 'A') return '男';
      if (typeChar === 'D') return '女';
      return '中性';
    }
    if (QT_MALE_STARS.has(star)) return '男';
    if (QT_FEMALE_STARS.has(star)) return '女';
    return '中性';
  }

  function qtIsSameGroup(t1, t2) {
    return (t1 === 'A' && t2 === 'D') || (t1 === 'D' && t2 === 'A') ||
           (t1 === 'B' && t2 === 'C') || (t1 === 'C' && t2 === 'B');
  }

  function qtNormPalaceName(name) {
    if (name === '交友' || name === '奴仆') return '仆役';
    return name;
  }

  function qtPalaceTier(pName) {
    if (pName === '命宫' || pName === '疾厄') return '六内[条件+实践]';
    if (pName === '福德' || pName === '田宅') return '六内[实位/祖荫储蓄]';
    if (pName === '财帛' || pName === '官禄') return '六内[虚位/行为换条件]';
    return '六外[他立/人荫外缘]';
  }

  // V2 公共单盘解析器（支持天盘/地盘/人盘统一按钦天四化规则提取结构与三盘共振指标）
  function qtAnalyzeSinglePlate(astro, yearStem) {
    const birthStars = QT_SIHUA[yearStem] || [];
    const palaces = astro.palaces.map((p) => {
      const majors = p.majorStars.map((s) => s.name);
      const minors = p.minorStars.filter((s) => KEEP_MINOR_STARS.has(s.name)).map((s) => s.name);
      const stars18 = [...majors, ...minors.filter((n) => QT_18_STARS.has(n))];
      return {
        idx: p.index,
        name: qtNormPalaceName(p.name),
        stem: p.heavenlyStem,
        branch: p.earthlyBranch,
        brIdx: QT_BRANCHES.indexOf(p.earthlyBranch),
        decadal: p.decadal && p.decadal.range ? p.decadal.range : [0, 0],
        isBody: Boolean(p.isBodyPalace),
        majors,
        minors,
        stars18,
        birth: [],
        li: [],
        xiangOut: [],
        xiangIn: [],
      };
    });

    const byBrIdx = {};
    const byName = {};
    const starToPalace = {};
    palaces.forEach((p) => {
      byBrIdx[p.brIdx] = p;
      byName[p.name] = p;
      p.stars18.forEach((st) => { starToPalace[st] = p; });
    });

    const birthByType = {};
    QT_TYPES.forEach((t, i) => {
      const st = birthStars[i];
      const tp = st ? starToPalace[st] : null;
      if (tp) {
        const obj = { type: t, star: st, sex: qtStarGender(st, t), palace: tp };
        tp.birth.push({ type: t, star: st, sex: obj.sex });
        birthByType[t] = obj;
      }
    });

    palaces.forEach((p) => {
      const opp = byBrIdx[(p.brIdx + 6) % 12];
      const sh = QT_SIHUA[p.stem] || [];
      QT_TYPES.forEach((t, i) => {
        const st = sh[i];
        if (!st) return;
        const sex = qtStarGender(st, t);
        if (p.stars18.includes(st)) {
          p.li.push({ type: t, star: st, sex });
        } else if (opp && opp.stars18.includes(st)) {
          p.xiangOut.push({ type: t, star: st, sex, toName: opp.name, toIdx: opp.idx });
          opp.xiangIn.push({ type: t, star: st, sex, fromName: p.name, fromIdx: p.idx });
        }
      });
    });

    const flyA = (p) => {
      if (!p) return null;
      const aStar = (QT_SIHUA[p.stem] || [])[0];
      return aStar ? starToPalace[aStar] : null;
    };
    const flyB = (p) => {
      if (!p) return null;
      const bStar = (QT_SIHUA[p.stem] || [])[1];
      return bStar ? starToPalace[bStar] : null;
    };
    const flyC = (p) => {
      if (!p) return null;
      const cStar = (QT_SIHUA[p.stem] || [])[2];
      return cStar ? starToPalace[cStar] : null;
    };
    const flyD = (p) => {
      if (!p) return null;
      const dStar = (QT_SIHUA[p.stem] || [])[3];
      return dStar ? starToPalace[dStar] : null;
    };

    // 最长连环化忌链
    let bestChain = [];
    palaces.forEach((startP) => {
      const chain = [startP];
      const visited = new Set([startP.idx]);
      let cur = startP;
      while (true) {
        const nxt = flyD(cur);
        if (!nxt || visited.has(nxt.idx)) break;
        chain.push(nxt);
        visited.add(nxt.idx);
        cur = nxt;
      }
      if (chain.length > bestChain.length) bestChain = chain;
    });
    const endP = bestChain.length ? bestChain[bestChain.length - 1] : null;
    const endInNei = endP ? QT_LIU_NEI.has(endP.name) : false;

    // 婚姻关键标签（V2 CD/BD/命离/夫妻AD + V3 6大飞星&人盘秘诀！）
    const fgTypes = new Set([...(byName['夫妻'] ? byName['夫妻'].birth : []), ...(byName['官禄'] ? byName['官禄'].birth : [])].map((x) => x.type));
    const cfTypes = new Set([...(byName['财帛'] ? byName['财帛'].birth : []), ...(byName['福德'] ? byName['福德'].birth : [])].map((x) => x.type));
    const fqSameCD = Boolean(byName['夫妻'] && ['C', 'D'].every((t) => byName['夫妻'].birth.some((x) => x.type === t)));
    const cbSameCD = Boolean(byName['财帛'] && ['C', 'D'].every((t) => byName['财帛'].birth.some((x) => x.type === t)));
    const hasCD = (fgTypes.has('C') && fgTypes.has('D')) || (cfTypes.has('C') && cfTypes.has('D'));
    const hasBD = (fgTypes.has('B') && fgTypes.has('D')) || (cfTypes.has('B') && cfTypes.has('D'));
    const hasBC = (fgTypes.has('B') && fgTypes.has('C')) || (cfTypes.has('B') && cfTypes.has('C'));
    const mingLi = Boolean(byName['命宫'] && byName['命宫'].li.length > 0);
    const fqP = byName['夫妻'];
    const fdP = byName['福德'];
    const fqActiveTypes = fqP ? new Set([
      ...fqP.birth.map((x) => x.type),
      ...fqP.li.map((x) => x.type),
      ...fqP.xiangIn.map((x) => x.type),
    ]) : new Set();
    const fqADLock = fqActiveTypes.has('A') && fqActiveTypes.has('D');
    const fqA = flyA(fqP);
    const fqAD = fqA ? flyD(fqA) : null;
    const fqADInWai = Boolean(fqAD && !QT_LIU_NEI.has(fqAD.name));
    const fqADPath = (fqA && fqAD) ? `${fqA.name}→${fqAD.name}` : '';
    const fdAnyLi = Boolean(fdP && fdP.li.length > 0);
    const fqHasWjl = Boolean(fqP && fqP.majors.some((s) => s === '武曲' || s === '巨门' || s === '廉贞'));
    const fqD = flyD(fqP);
    const fqDChongMing = Boolean(fqD && fqD.name === '迁移');
    const fqLiD = Boolean(fqP && fqP.li.some((x) => x.type === 'D'));
    const fdD = flyD(fdP);
    const fdDInFqGl = Boolean(fdD && (fdD.name === '夫妻' || fdD.name === '官禄'));
    const mingBrIdx = byName['命宫'] ? byName['命宫'].brIdx : 0;
    const fqOffset = fqP ? (fqP.brIdx - mingBrIdx + 12) % 12 : 10;
    const glP = byName['官禄'];
    const glBirthBCList = glP ? glP.birth.filter((x) => x.type === 'B' || x.type === 'C') : [];
    const glBirthBC = glBirthBCList.length > 0;

    return {
      palaces, byBrIdx, byName, starToPalace, birthByType, flyA, flyB, flyC, flyD,
      bestChain, endP, endInNei,
      fgTypes, cfTypes, fqSameCD, cbSameCD, hasCD, hasBD, hasBC, mingLi, fqADLock, mingBrIdx, fqOffset,
      fqADInWai, fqADPath, fdAnyLi, fqHasWjl, fqD, fqDChongMing, fqLiD, fdDInFqGl,
      glBirthBC, glBirthBCList,
    };
  }

  // 生成完整且 100% 确定性的「紫微天地人三盘共振 · 钦天四化 V5.1 预计算」结构化上下文与信号对象
  function buildZiweiThreePlateBundle(payloadOverride = null, baziAnalysisOverride = null) {
    if (!window.iztro || !window.iztro.astro) return { digest: '', signals: null };
    let payload;
    try {
      payload = payloadOverride || getFormPayload();
    } catch {
      return { digest: '', signals: null };
    }

    const timeIndex = hourToTimeIndex(payload.hour);
    const dateStr = `${payload.year}-${payload.month}-${payload.day}`;
    const mkOpts = (astroType) => ({
      type: payload.cal_type === 'lunar' ? 'lunar' : 'solar',
      dateStr,
      timeIndex,
      gender: payload.gender,
      isLeapMonth: payload.cal_type === 'lunar' ? payload.is_leap_month : false,
      fixLeap: true,
      language: 'zh-CN',
      config: { algorithm: 'zhongzhou' },
      astroType,
    });

    let astroH, astroE = null, astroP = null;
    try {
      astroH = window.iztro.astro.withOptions(mkOpts('heaven'));
    } catch {
      return { digest: '', signals: null };
    }
    try { astroE = window.iztro.astro.withOptions(mkOpts('earth')); } catch {}
    try { astroP = window.iztro.astro.withOptions(mkOpts('human')); } catch {}

    const birthYear = parseInt(String(astroH.solarDate || '').split('-')[0], 10) || payload.year;
    const birthLunarYear = (
      astroH.rawDates && astroH.rawDates.lunarDate && Number.isFinite(astroH.rawDates.lunarDate.lunarYear)
    ) ? astroH.rawDates.lunarDate.lunarYear : birthYear;
    const gender = payload.gender || '男';
    const yearGz = String(astroH.chineseDate || '').trim().split(/\s+/)[0] || '';
    const yearStem = yearGz.charAt(0);
    const yearBranch = yearGz.charAt(1);

    const H = qtAnalyzeSinglePlate(astroH, yearStem);
    const E = astroE ? qtAnalyzeSinglePlate(astroE, yearStem) : null;
    const P = astroP ? qtAnalyzeSinglePlate(astroP, yearStem) : null;
    const allPlates = [H, E, P].filter(Boolean);

    const { palaces, byBrIdx, byName, starToPalace, birthByType, flyA, flyB, flyC, flyD, bestChain, endP, endInNei } = H;

    // 来因宫（生年天干落宫，严格避子丑）与元神位（生肖地支落宫）
    const laiyinP = palaces.find((p) => p.stem === yearStem && p.branch !== '子' && p.branch !== '丑') || null;
    const yuanshenP = palaces.find((p) => p.branch === yearBranch) || null;

    // V5 严苛打假后的纯真金婚姻风险评估（全部过控性别+年代+真CD & 95%CI不跨0 & p<0.05；女命先天两冲不计入硬分S）
    const cdCount = allPlates.filter((pl) => pl.hasCD).length;
    const isRenSoftCD = H.hasCD && yearStem === '壬' && !H.fqSameCD && !H.cbSameCD;

    let marRisk = 0;
    const marDetails = [];
    if (H.fqSameCD || H.cbSameCD) {
      marRisk += 3;
      marDetails.push(`🏆🔥天盘${H.fqSameCD ? '夫妻' : '财帛'}同宫CD(90%婚变)`);
    } else if (H.hasCD) {
      if (isRenSoftCD) {
        marDetails.push('天盘壬年软CD(左辅C+武曲D,54.5%非铁离)');
      } else {
        marRisk += 2.5;
        marDetails.push(`🏆🔥天盘非壬真CD(控性别年代后+34.5%,p=0.0002)`);
      }
    }
    if (cdCount >= 2) { marRisk += 1.5; marDetails.push(`✅≥2盘见CD(${cdCount}/3盘,+25.0%,p=0.024)`); }
    if (H.fqADInWai) { marRisk += 1; marDetails.push(`🏆天盘夫妻禄转忌入六外[${H.fqADPath}](+11.7%,p=0.0054)`); }
    if (H.fdAnyLi) { marRisk += 1; marDetails.push('✅天盘福德离心自化(+9.9%,p=0.030)'); }
    if (P && P.fdDInFqGl) { marRisk -= 1; marDetails.push('🛡️人盘福德飞D入夫官护婚(-12.1%,p=0.015)'); }
    const hasFqZuoYou = Boolean(byName['夫妻'] && byName['夫妻'].minors.some((s) => s === '左辅' || s === '右弼'));
    if (hasFqZuoYou) {
      marDetails.push('夫妻坐左辅/右弼(二婚伴侣/形态特殊)');
    }
    const marRiskRounded = Math.round(marRisk * 10) / 10;
    const hasHardCD = (H.fqSameCD || H.cbSameCD || (H.hasCD && !isRenSoftCD) || cdCount >= 2);
    const marTier = hasHardCD ? '🔥核弹高危(真CD +34.5%)'
      : marRiskRounded >= 2 ? '中高危(无CD但双真金破象)'
      : marRiskRounded >= 1 ? '轻中波折(女注意/男基线低偏稳)'
      : '基础平稳(无真金硬破象,不打包票永不离)';

    // 第二档：女命先天本夫冲归魂（仅限女命，待外部复核，不加进婚险硬分S，严禁用于男命）
    const femaleTwoChongNotes = [];
    if (gender === '女') {
      if (H.fqD && H.fqD.name === '疾厄') {
        const fqStar = H.byName['夫妻'] ? ((QT_SIHUA[H.byName['夫妻'].stem] || [])[3] || '') : '';
        femaleTwoChongNotes.push(`⚠️[待外部复核·女命参考] 女命·天盘·本夫冲归魂(夫忌${fqStar}→疾厄, 未婚41.9%/不利81.4%, p=0.034, 留出5/5；不计入婚险硬分S)`);
      }
    }

    const lines = [];
    lines.push(`【紫微天地人三盘 · 钦天四化 V5.1 分级实证真金预计算（第一档硬真金 + 第二档弱参考透明分层 · 零伪信号）】`);
    lines.push(
      `基本盘: ${gender}命 | 阳历:${astroH.solarDate} ${astroH.time} | 农历:${astroH.lunarDate} | 五行局:${astroH.fiveElementsClass} | 命宫:${byName['命宫'] ? byName['命宫'].stem + byName['命宫'].branch : ''} | 来因宫:${laiyinP ? laiyinP.name + '(' + laiyinP.stem + laiyinP.branch + ',' + qtPalaceTier(laiyinP.name) + ')' : '无'} | 元神位:${yuanshenP ? yuanshenP.name + '(' + yuanshenP.branch + ')' : '无'} | 天干化合:${QT_GAN_HE[yearStem] || ''}`
    );
    // 年龄口径标注：紫微 iztro 年龄为农历虚岁，仅用于定位大限/流年/小限宫位，数值保持原值不变
    lines.push('年龄口径: 本摘要所有「N岁」大限/流年/小限年龄均为 iztro 原值，口径为「紫微农历岁（农历口径，仅定位宫位）」，绝不等于命主叙述年岁；命主年岁一律用八字 liu_nian.age（立春换年虚岁）。');

    // 边界生日说明：农历出生年 ≠ 公历出生年（如 2005-02-03~08 生于立春/春节交界前后），
    // 此时农历虚岁比立春虚岁大 1 岁，故逐盘标注；两者相同则不加。
    if (birthLunarYear !== birthYear) {
      lines.push(`⚠️边界生日: 该生日的农历出生年（${birthLunarYear}）与公历出生年（${birthYear}）不一致（立春/春节交界前后），农历虚岁比立春虚岁大 1 岁；本报告叙述年岁统一用立春虚岁（liu_nian.age）。`);
    }

    const birthSummary = QT_TYPES.map((t) => {
      const b = birthByType[t];
      if (!b) return `${t}:无`;
      return `${t}(${QT_CN_TYPE[t]})=${b.star}[${b.sex}]→${b.palace.name}(${qtPalaceTier(b.palace.name)})`;
    }).join(' | ');
    lines.push(`生年(${yearStem})四化: ${birthSummary}`);

    lines.push(`\n【V5.1 真金总评（已清除BD/夫妻AD/命离等伪阳性信号）】`);
    lines.push(
      `- 财富真金: 天盘长连环忌终[${endP ? endP.name : '无'}](${endInNei ? '六内✅ +5.8%,p=0.017' : '六外'})`
    );
    const glBCDesc = H.glBirthBC
      ? `天盘官禄坐生年B/C(+1, 稳岗+12.8%/留出+21.8%, 见${H.glBirthBCList.map((x) => `${x.star}${x.type}`).join('/')})`
      : '无';
    lines.push(`- 事业真金: ${glBCDesc}`);
    lines.push(
      `- 婚姻真金(基线:${gender === '女' ? '女53.8%' : '男28.7%'}): V5.1分=${marRiskRounded} [${marTier}] | CD=${cdCount}盘 | ` +
      `详情:${marDetails.length ? marDetails.join('；') : '无真金破婚硬象'}`
    );
    if (femaleTwoChongNotes.length) {
      lines.push(`- 女命先天本夫两冲(待复核·不入硬分S): ${femaleTwoChongNotes.join('；')}`);
    }

    // 【V5 用神立极与夫妻正位校验】
    const selfSex = gender === '男' ? '男' : '女';
    const oppSex = gender === '男' ? '女' : '男';
    const laiyinOppP = laiyinP ? byBrIdx[(laiyinP.brIdx + 6) % 12] : null;
    const laiyinLinePs = [laiyinP, laiyinOppP].filter(Boolean);

    const collectBirthBySex = (pList, targetSex) => {
      const res = [];
      const seen = new Set();
      pList.forEach((p) => {
        if (!p || seen.has(p.idx)) return;
        seen.add(p.idx);
        p.birth.forEach((b) => {
          if (b.sex === targetSex) {
            res.push({ star: b.star, type: b.type, sex: b.sex, palace: p });
          }
        });
      });
      return res;
    };

    let yongshenLevel = '';
    let yongshenHits = [];
    const ysLv1 = collectBirthBySex(laiyinLinePs, selfSex);
    if (ysLv1.length) {
      yongshenLevel = '1级来因一线';
      yongshenHits = ysLv1;
    } else {
      const ysLv2 = collectBirthBySex([yuanshenP], selfSex);
      if (ysLv2.length) {
        yongshenLevel = '2级元神位';
        yongshenHits = ysLv2;
      } else {
        const ysLv3 = collectBirthBySex([byName['命宫']], selfSex);
        if (ysLv3.length) {
          yongshenLevel = '3级命宫';
          yongshenHits = ysLv3;
        } else {
          const otherNeiPs = ['财帛', '官禄', '疾厄', '福德', '田宅'].map((n) => byName[n]).filter(Boolean);
          const ysLv4 = collectBirthBySex(otherNeiPs, selfSex);
          if (ysLv4.length) {
            yongshenLevel = '4级其他六内宫';
            yongshenHits = ysLv4;
          } else {
            yongshenLevel = '兜底六外宫(前四级无同性生年星)';
            yongshenHits = collectBirthBySex(palaces, selfSex);
          }
        }
      }
    }
    const yongshenStr = yongshenHits.length
      ? yongshenHits.map((x) => `用神[${yongshenLevel}]=${x.star}${x.type}@${x.palace.name}`).join('、')
      : '全盘无同性生年星';

    const spouseYsHits = collectBirthBySex(laiyinLinePs, oppSex);
    const spouseYsStr = spouseYsHits.length
      ? spouseYsHits.map((x) => {
          const partnerType = x.type === 'A' ? 'D' : (x.type === 'D' ? 'A' : (x.type === 'B' ? 'C' : 'B'));
          const partnerB = birthByType[partnerType];
          const revHint = (x.type === 'A' || x.type === 'D') && partnerB
            ? `，提示AD同组反推${partnerB.star}${partnerType}@${partnerB.palace.name}`
            : (partnerB ? `，同组${partnerType}象落${partnerB.star}${partnerType}@${partnerB.palace.name}` : '');
          const posLbl = (laiyinP && x.palace.idx === laiyinP.idx) ? '来因宫' : '来因对宫';
          return `配偶用神=${x.star}${x.type}[${x.sex}星]@${x.palace.name}(${posLbl})${revHint}`;
        }).join('；')
      : '来因一线未见异性生年星';

    const xiongP = byName['兄弟'];
    const xiongFemaleBirth = xiongP ? xiongP.birth.filter((b) => b.sex === '女') : [];
    const motherNote = xiongFemaleBirth.length
      ? `[母位显象] 兄弟宫(父母之夫妻宫)坐生年女星[${xiongFemaleBirth.map((b) => `${b.star}${b.type}`).join('、')}]`
      : '兄弟宫(父母之夫妻宫)未坐生年女星';

    const fqPalace = byName['夫妻'];
    const fqZhengWeiList = fqPalace ? fqPalace.birth.filter((b) => b.sex === oppSex) : [];
    const marriageDecadals15_45 = palaces
      .filter((p) => p.decadal[1] >= 15 && p.decadal[0] <= 45)
      .sort((a, b) => a.decadal[0] - b.decadal[0]);

    const fqZhengWeiLines = [];
    let hasZhengWeiUntriggered = false;
    if (fqZhengWeiList.length) {
      fqZhengWeiList.forEach((zw) => {
        const t = zw.type;
        const triggeredDecs = [];
        marriageDecadals15_45.forEach((dm) => {
          const opp = byBrIdx[(dm.brIdx + 6) % 12];
          const acts = [];
          dm.li.filter((x) => x.type === t).forEach((x) => acts.push(`离${t}(${x.star})`));
          dm.xiangIn.filter((x) => x.type === t).forEach((x) => acts.push(`收向${t}(${x.star}←${x.fromName})`));
          dm.xiangOut.filter((x) => x.type === t).forEach((x) => acts.push(`向${t}(${x.star}→${x.toName})`));
          if (opp) {
            opp.li.filter((x) => x.type === t).forEach((x) => acts.push(`对宫[${opp.name}]离${t}(${x.star})`));
          }
          if (acts.length) {
            triggeredDecs.push(`${dm.decadal[0]}-${dm.decadal[1]}岁 ${dm.stem}${dm.branch}大限(${dm.name})${acts.join('+')}`);
          }
        });
        if (triggeredDecs.length) {
          fqZhengWeiLines.push(
            `夫妻宫得正位=${zw.star}${t}[${zw.sex}星] → 15-45岁适婚大限已引动向/离心${t}: ${triggeredDecs.join('；')}（对应结婚候选大限）`
          );
        } else {
          hasZhengWeiUntriggered = true;
          const otherDecs = [];
          palaces
            .filter((p) => !(p.decadal[1] >= 15 && p.decadal[0] <= 45))
            .sort((a, b) => a.decadal[0] - b.decadal[0])
            .forEach((dm) => {
              const opp = byBrIdx[(dm.brIdx + 6) % 12];
              const hasAct = dm.li.some((x) => x.type === t) || dm.xiangIn.some((x) => x.type === t) ||
                             dm.xiangOut.some((x) => x.type === t) || (opp && opp.li.some((x) => x.type === t));
              if (hasAct) otherDecs.push(`${dm.decadal[0]}-${dm.decadal[1]}岁${dm.stem}${dm.branch}`);
            });
          const otherInfo = otherDecs.length
            ? `（仅非适婚大限${otherDecs.join('/')}见向/离心${t}）`
            : `（全盘12大限命迁线均无向/离心${t}）`;
          fqZhengWeiLines.push(
            `⚠️夫妻得正位=${zw.star}${t}[${zw.sex}星]，但15-45岁适婚大限未引动向/离心${t}，严禁默认必婚${otherInfo}`
          );
        }
      });
    } else {
      fqZhengWeiLines.push('夫妻宫未坐生年异性星(非夫妻得正位格)');
    }

    lines.push('\n【V5.1 用神立极与夫妻正位校验】');
    lines.push(`- 命主用神(1来因一线→2元神位→3命宫→4其他六内): ${yongshenStr}`);
    lines.push(`- 配偶用神(来因一线异性生年星): ${spouseYsStr}`);
    lines.push(`- 母位显象(兄弟宫=父母之夫妻宫): ${motherNote}`);
    lines.push(`- 夫妻宫得正位校验(15-45岁大限本宫及命迁线向/离心X): ${fqZhengWeiLines.join(' | ')}`);

    // 3. 天盘十二宫完整盘面（含双向自化）
    lines.push('\n天盘十二宫全量盘面:');
    palaces.forEach((p) => {
      const tags = [];
      if (laiyinP && laiyinP.idx === p.idx) tags.push('来因');
      if (yuanshenP && yuanshenP.idx === p.idx) tags.push('元神');
      if (p.isBody) tags.push('身');
      const tagStr = tags.length ? `[${tags.join('/')}]` : '';
      const majStr = p.majors.join('、') || '空宫';
      const minStr = p.minors.length ? ` 辅禄[${p.minors.join('、')}]` : '';
      const bStr = p.birth.map((x) => `生年${x.type}(${x.star}${x.sex})`).join(',');
      const lStr = p.li.map((x) => `离${x.type}(${x.star})`).join(',');
      const xoStr = p.xiangOut.map((x) => `向${x.type}(${x.star}→${x.toName})`).join(',');
      const xiStr = p.xiangIn.map((x) => `收向${x.type}(←${x.fromName}${x.star})`).join(',');
      const shParts = [bStr, lStr, xoStr, xiStr].filter(Boolean).join(' ; ');
      lines.push(`- ${p.stem}${p.branch} ${p.name}${tagStr}(${p.decadal[0]}-${p.decadal[1]}岁): [${majStr}]${minStr}${shParts ? ' | ' + shParts : ''}`);
    });

    // 4. 自化结构预计算：同组(象二数一)、不同组(象二数二)、离心破生年四象限、同宫异向、向心平衡落宫
    const sameGroupNotes = [];
    const diffGroupNotes = [];
    const liBreakNotes = [];
    const oppDirNotes = [];
    const balanceNotes = [];

    const liAPalaces = palaces.filter((p) => p.li.some((x) => x.type === 'A')).map((p) => p.name);

    palaces.forEach((p) => {
      const opp = byBrIdx[(p.brIdx + 6) % 12];
      const allActive = [
        ...p.birth.map((x) => ({ src: '生年', type: x.type, star: x.star })),
        ...p.xiangIn.map((x) => ({ src: `收向(←${x.fromName})`, type: x.type, star: x.star })),
        ...p.li.map((x) => ({ src: '离心', type: x.type, star: x.star })),
      ];
      const typesHere = [...new Set(allActive.map((x) => x.type))];
      if (typesHere.length >= 2) {
        const hasAD = typesHere.includes('A') && typesHere.includes('D');
        const hasBC = typesHere.includes('B') && typesHere.includes('C');
        const desc = allActive.map((x) => `${x.src}${x.type}(${x.star})`).join('+');
        if (hasAD || hasBC) {
          sameGroupNotes.push(`${p.name}(${p.branch}↔${opp.branch}): ${desc} [同组象二数一，流年踩${p.branch}/${opp.branch}必发闭环]`);
        } else if (p.birth.length > 0 && (p.li.length > 0 || p.xiangIn.length > 0)) {
          diffGroupNotes.push(`${p.name}(${p.branch}): ${desc} [不同组象二数二：生年先发→向心次发→离心最后]`);
        }
      }

      p.li.forEach((lx) => {
        const nat = birthByType[lx.type];
        if (!nat) return;
        const natIn = QT_LIU_NEI.has(nat.palace.name) ? '内' : '外';
        const liIn = QT_LIU_NEI.has(p.name) ? '内' : '外';
        const quadLabel = natIn === '内' && liIn === '外' ? '外破我库(偏破耗)'
          : natIn === '外' && liIn === '内' ? '我拉外资源(偏纠结)'
          : natIn === '内' && liIn === '内' ? '自折腾变动(未必凶)'
          : '外缘聚散无常';
        liBreakNotes.push(`${p.name}(${liIn})离${lx.type}破${nat.palace.name}(${natIn})生年${lx.type}→[${natIn}×${liIn}:${quadLabel}]`);
      });

      const inTypes = new Set(p.xiangIn.map((x) => x.type));
      const outLiTypes = new Set(p.li.map((x) => x.type));
      if (inTypes.has('A') && outLiTypes.has('D')) {
        oppDirNotes.push(`${p.name}: 收向A+离D（禄进忌出，入不敷出/防破耗意外）`);
      }
      if (inTypes.has('D') && outLiTypes.has('A')) {
        const neiLink = liAPalaces.filter((n) => n !== p.name && QT_LIU_NEI.has(n));
        const loopNote = (QT_LIU_NEI.has(p.name) || neiLink.length > 0)
          ? `离A落/串联六内[${[...new Set([p.name, ...neiLink])].join('、')}]→成「禄忌回路」(周转赚钱未必凶)`
          : '离A落外局→终究一场空';
        oppDirNotes.push(`${p.name}: 收向D+离A（忌进禄出，${loopNote}）`);
      }

      p.xiangOut.forEach((xo) => {
        const recv = palaces[xo.toIdx];
        if (!recv || !recv.birth.length) return;
        recv.birth.forEach((rb) => {
          if (rb.type === xo.type) return;
          const flyStar = (QT_SIHUA[p.stem] || [])[QT_TYPES.indexOf(rb.type)];
          const balP = flyStar ? starToPalace[flyStar] : null;
          if (balP) {
            balanceNotes.push(`${p.name}(${p.stem})向${xo.type}入${recv.name}遇生年${rb.type} → ${p.name}飞${rb.type}(${flyStar})平衡落[${balP.name}(${balP.branch})]`);
          }
        });
      });
    });

    const seriesNotes = [];
    QT_TYPES.forEach((t) => {
      const liPs = palaces.filter((p) => p.li.some((x) => x.type === t)).map((p) => p.name);
      const xiPs = palaces.filter((p) => p.xiangOut.some((x) => x.type === t)).map((p) => `${p.name}→${byBrIdx[(p.brIdx + 6) % 12].name}`);
      if (liPs.length === 2) seriesNotes.push(`离${t}两宫串联[${liPs.join('↔')}](延续/降伤)`);
      else if (liPs.length >= 3) seriesNotes.push(`离${t}三宫+串联[${liPs.join('↔')}](奇偶律还原为一/防散或一面倒)`);
      if (xiPs.length >= 2) seriesNotes.push(`向${t}串联[${xiPs.join('，')}]`);
      if (liPs.length > 0 && xiPs.length > 0) seriesNotes.push(`${t}象见向离反背(一入一出/时空阻断)`);
    });

    const chainStr = bestChain.length >= 5
      ? `${bestChain.map((x) => x.name).join('→')}（共${bestChain.length}宫，终点[${endP.name}]落${endInNei ? '六内✅' : '六外⚠️'}）`
      : `最长忌链仅${bestChain.length}宫(${bestChain.map((x) => x.name).join('→')})，未达5宫长链`;

    // 6. 高信号专项自动打标
    const signals = [];

    const fuMuD = byName['父母'] ? flyD(byName['父母']) : null;
    if (fuMuD && QT_LIU_NEI.has(fuMuD.name)) {
      signals.push(`【财富✅】父母宫飞D入六内[${fuMuD.name}]（控性别+年代小富+率 12.1% vs 7.1%, p=0.040；主长辈/偏财上限提升，仍受现实起点制约）`);
    }
    if (birthByType['D']) {
      const dp = birthByType['D'].palace.name;
      signals.push(`【财库底盘】生年D(${birthByType['D'].star})落${dp}（${qtPalaceTier(dp)}）`);
    }

    const lawTargets = new Set(['父母', '官禄', '疾厄', '命宫']);
    const lawHits = [];
    ['命宫', '官禄', '父母'].forEach((srcName) => {
      const sp = byName[srcName];
      if (!sp) return;
      const dStar = (QT_SIHUA[sp.stem] || [])[3];
      if (dStar === '文昌' || dStar === '文曲' || dStar === '廉贞') {
        const tp = starToPalace[dStar];
        if (tp && lawTargets.has(tp.name)) {
          lawHits.push(`${srcName}(${sp.stem})飞${dStar}D入${tp.name}`);
        }
      }
    });
    if (lawHits.length) {
      signals.push(`【官非⚠️】${lawHits.join('；')}（693例官非/诉讼率 15.1% vs 9.0%, +68%）`);
    }

    const healthLiD = ['疾厄', '福德'].filter((n) => byName[n] && byName[n].li.some((x) => x.type === 'D'));
    if (healthLiD.length) {
      signals.push(`【健康⚠️】${healthLiD.join('/')}有离心D（灾病率 +39%；育龄女命先排查生育/流产）`);
    }
    const zangNotes = [];
    ['疾厄', '仆役'].forEach((n) => {
      const hp = byName[n];
      if (!hp) return;
      hp.birth.filter((x) => x.type === 'B' || x.type === 'C' || x.type === 'D').forEach((x) => {
        if (QT_ZANG_XIANG[x.star]) zangNotes.push(`${n}${x.star}${x.type}(${QT_ZANG_XIANG[x.star]})`);
      });
    });
    if (zangNotes.length) {
      signals.push(`【脏象部位参考】${zangNotes.join('、')}`);
    }

    // 头胎子女男女（仅天盘有效！男同女反）
    const childP = byName['子女'];
    if (childP && childP.birth.length > 0) {
      const sexes = [...new Set(childP.birth.map((x) => x.sex).filter((s) => s === '男' || s === '女'))];
      if (sexes.length === 1) {
        const starSex = sexes[0];
        const predSex = gender === '男' ? starSex : (starSex === '男' ? '女' : '男');
        const starsDesc = childP.birth.map((x) => `${x.star}${x.type}[${x.sex}]`).join('、');
        signals.push(`【头胎子女(天盘男同女反)】本命子女坐单一性别生年象[${starsDesc}] → ${gender}命头胎倾向生**${predSex}孩**（约60%倾向参考，地/人盘不适用此诀）`);
      } else {
        signals.push(`【头胎子女】本命子女宫男女星并见，头胎性别不铁断`);
      }
    } else {
      signals.push(`【头胎子女】天盘本命子女宫无生年象，头胎男女不强断`);
    }

    const yima4 = ['命宫', '迁移', '子女', '田宅'].filter((n) => byName[n] && (byName[n].li.length || byName[n].xiangOut.length));
    const fumuActive = byName['父母'] && (byName['父母'].birth.length || byName['父母'].li.length || byName['父母'].xiangOut.length || byName['父母'].xiangIn.length);
    if (yima4.length >= 2) {
      signals.push(`【驿马/移民】四正[${yima4.join('、')}]有自化互动（主出差/外地发展）${fumuActive ? '+父母宫有象(具出国/移民潜质)' : '，未牵动父母宫(偏国内奔波)'}`);
    }

    lines.push('\n天盘核心结构与实证高信号:');
    lines.push(`- 天盘长连环化忌: ${chainStr}`);
    if (sameGroupNotes.length) lines.push(`- 同组必发(象二数一): ${sameGroupNotes.join('；')}`);
    if (diffGroupNotes.length) lines.push(`- 不同组双象(象二数二): ${diffGroupNotes.join('；')}`);
    if (liBreakNotes.length) lines.push(`- 离心破生年四象限: ${liBreakNotes.join('；')}`);
    if (oppDirNotes.length) lines.push(`- 同宫异向: ${oppDirNotes.join('；')}`);
    if (seriesNotes.length) lines.push(`- 串联与反背: ${seriesNotes.join('；')}`);
    if (balanceNotes.length) lines.push(`- 向心遇生年平衡落宫(发射宫飞·仅作物象/故事参考，废除接受宫飞，不作流年硬打分): ${balanceNotes.join('；')}`);
    signals.forEach((s) => lines.push(`- ${s}`));

    // 7. 宫序断言与大运体用映射
    // 天盘 12 宫数组按顺时针地支排布(寅0..丑11)，十二宫职逆时针排布：
    // 命(0)→兄(+11)→夫(+10)→子(+9)→财(+8)→疾(+7)→迁(+6)→仆(+5)→官(+4)→田(+3)→福(+2)→父(+1)
    const benMingIdx = palaces.findIndex((p) => p.name === '命宫');
    const benFudeIdx = palaces.findIndex((p) => p.name === '福德');
    const offsetFude = (benFudeIdx - benMingIdx + 12) % 12;
    if (benMingIdx < 0 || benFudeIdx < 0 || offsetFude !== 2) {
      throw new Error(`天盘宫序校验失败：命宫(${benMingIdx})到福德(${benFudeIdx})偏移应为 2，实际为 ${offsetFude}`);
    }
    const xiongCheck = palaces[(benMingIdx + 11) % 12];
    if (!xiongCheck || xiongCheck.name !== '兄弟') {
      throw new Error(`天盘宫序校验失败：命宫(${benMingIdx})-1 应为兄弟宫，实际为 ${xiongCheck ? xiongCheck.name : 'null'}`);
    }
    const brToPalaceIdx = {};
    palaces.forEach((p, idx) => { brToPalaceIdx[p.branch] = idx; });
    const offsetPalace = (pName) => {
      const idx = palaces.findIndex((p) => p.name === pName);
      return idx >= 0 ? (idx - benMingIdx + 12) % 12 : 0;
    };

    const offsetXiong = offsetPalace('兄弟');
    const offsetFuqi = offsetPalace('夫妻');
    const offsetZinv = offsetPalace('子女');
    const offsetCai = offsetPalace('财帛');
    const offsetJi = offsetPalace('疾厄');
    const offsetGuan = offsetPalace('官禄');

    const daRoleByOffset = {};
    palaces.forEach((p) => {
      const off = (p.idx - benMingIdx + 12) % 12;
      daRoleByOffset[off] = `大${PALACE_NAME_SHORT[p.name] || p.name.charAt(0)}`;
    });
    const daCTXY = new Set(['大财', '大田', '大兄', '大友']);
    const daTA = new Set(['大兄', '大夫', '大子', '大迁', '大友', '大父']);
    const daWO = new Set(['大命', '大财', '大疾', '大官', '大田', '大福']);
    if (Object.keys(daRoleByOffset).length !== 12 || Object.values(daRoleByOffset).some((r) => !daTA.has(r) && !daWO.has(r))) {
      throw new Error('大运十二宫体用宫序校验失败');
    }
    const syIdxByType = {};
    QT_TYPES.forEach((t) => {
      if (birthByType[t] && birthByType[t].palace) {
        syIdxByType[t] = birthByType[t].palace.idx;
      }
    });
    const getDaRoleForBirthType = (t, decIdx) => {
      const syIdx = syIdxByType[t];
      if (syIdx === undefined || decIdx < 0) return '';
      return daRoleByOffset[(syIdx - decIdx + 12) % 12] || '';
    };

    // 7A. 【V5 生子/添丁锁年真金】（385例 / 490次生娃 / 8,034人年，严格控年龄 O/E）
    const birthDecadals19_42 = palaces
      .filter((p) => p.decadal[1] >= 19 && p.decadal[0] <= 42)
      .sort((a, b) => a.decadal[0] - b.decadal[0]);

    const findSameGroupLabel = (listA, listB) => {
      let hasAD = false;
      let hasBC = false;
      listA.forEach((a) => {
        listB.forEach((b) => {
          if (a === b) return;
          if ((a.type === 'A' && b.type === 'D') || (a.type === 'D' && b.type === 'A')) hasAD = true;
          if ((a.type === 'B' && b.type === 'C') || (a.type === 'C' && b.type === 'B')) hasBC = true;
        });
      });
      if (hasAD && hasBC) return 'AD/BC';
      if (hasAD) return 'AD';
      if (hasBC) return 'BC';
      return '';
    };

    const childLockLines = [];
    birthDecadals19_42.forEach((dm) => {
      const daZiIdx = (dm.idx + offsetZinv) % 12;
      const daZiP = palaces[daZiIdx];
      const bElems = daZiP.birth.map((x) => ({ src: '生年', type: x.type, star: x.star, label: `生年${x.type}(${x.star})` }));
      const xiElems = daZiP.xiangIn.map((x) => ({ src: '收向', type: x.type, star: x.star, label: `收向${x.type}(${x.star}←${x.fromName})` }));
      const liElems = daZiP.li.map((x) => ({ src: '离心', type: x.type, star: x.star, label: `离${x.type}(${x.star})` }));
      const allElems = [...bElems, ...xiElems, ...liElems];
      const cnt = allElems.length;
      const elemDesc = allElems.length ? allElems.map((x) => x.label).join('+') : '无象';

      if (cnt === 0) {
        childLockLines.push(
          `- ${dm.decadal[0]}-${dm.decadal[1]}岁 ${dm.stem}${dm.branch}大限(大子=${daZiP.stem}${daZiP.branch}${daZiP.name}): 0象 → 无象不发(0.98x/留出0.54x)`
        );
        return;
      }
      if (cnt === 1) {
        childLockLines.push(
          `- ${dm.decadal[0]}-${dm.decadal[1]}岁 ${dm.stem}${dm.branch}大限(大子=${daZiP.stem}${daZiP.branch}${daZiP.name}): 仅1象[${elemDesc}] → 单象偏低不发(0.67x-0.84x，大限子女须≥2象才发)`
        );
        return;
      }

      const hasB = bElems.length > 0;
      const hasXI = xiElems.length > 0;
      const hasLI = liElems.length > 0;
      const bxSameGrp = findSameGroupLabel(bElems, xiElems);
      const anySameGrp = findSameGroupLabel(allElems, allElems);

      let gradeTag = '';
      if (bxSameGrp) {
        gradeTag = `★生年+向心同组双象(${bxSameGrp}) [最强: O/E=2.68x-3.10x, p=0.0002-0.0004, 留出1.44x-2.18x]`;
      } else if (hasB && hasXI) {
        gradeTag = `★生年+向心混合(不限同组) [O/E=2.05x, p=0.0015, 留出1.46x]`;
      } else if (anySameGrp) {
        if (!hasB && hasLI && hasXI) {
          gradeTag = `★同组双象(${anySameGrp}) [O/E=1.94x, p=0.0032, 留出1.40x；注:无生年仅离+向，离+向留出偏弱0/20须交叉核验]`;
        } else {
          gradeTag = `★同组双象(${anySameGrp}) [O/E=1.94x, p=0.0032, 留出1.40x；大限级1.26x, p=0.0046, 留出1.47x]`;
        }
      } else if (hasB && hasLI) {
        gradeTag = `生年+离心混合 [O/E=1.67x, p=0.025, 留出1.43x]`;
      } else if (!hasB && hasLI && hasXI) {
        gradeTag = `离心+向心(无生年) [弱参考: 离+向留出掉空0/20]`;
      } else {
        const uniqT = new Set(allElems.map((x) => x.type));
        if (uniqT.size >= 2) {
          gradeTag = `纯不同组双象/全部≥2象合集 [温和参考: 纯不同组1.36x / 合集1.62x, p=0.0023, 留出1.27x]`;
        } else {
          gradeTag = `全部≥2象合集 [O/E=1.62x, p=0.0023, 留出1.27x]`;
        }
      }

      const trigYears = [];
      for (let vAge = Math.max(dm.decadal[0], 19); vAge <= Math.min(dm.decadal[1], 42); vAge++) {
        const yr = birthLunarYear + vAge - 1;
        const yGz = qtYearGanZhi(yr);
        const yZhi = yGz.charAt(1);
        const liuMingIdx = brToPalaceIdx[yZhi];
        const liuZinvIdx = (liuMingIdx + offsetZinv) % 12;
        const reasons = [];
        if (liuMingIdx === daZiIdx) reasons.push('流命踩大子');
        if (liuZinvIdx === daZiIdx) reasons.push('流子踩大子/流命踩大命');
        if (reasons.length) {
          trigYears.push(`${yr}${yGz}(${vAge}岁:${reasons.join('+')})`);
        }
      }
      childLockLines.push(
        `- ${dm.decadal[0]}-${dm.decadal[1]}岁 ${dm.stem}${dm.branch}大限(大子=${daZiP.stem}${daZiP.branch}${daZiP.name}, ${cnt}象[${elemDesc}]): ${gradeTag} → 锁定生娃流年: ${trigYears.length ? trigYears.join('、') : '19-42岁内无直接踏入年'}`
      );
    });

    lines.push('\n【V5.1 生子/添丁锁年真金（385例/490次生娃/8,034人年 · 严格控年龄O/E）】');
    lines.push('- 铁律: 大限子女宫必须≥2象(生年/收向心/离心合计)才发，单象(=1)偏低(0.67x-0.84x)，无象不发(0.98x/留出0.54x)；流年触发=流命踩大子 OR 流子踩大子(等价流命踩大命)');
    childLockLines.forEach((l) => lines.push(l));

    // 7B. 【V5.1 婚恋锁年真金 · 星分男女(天地人三盘互补) + 八字流年干支/本气透男财女官双盘共振 + 二四为肩体→用排雷】
    const plateDefs = [
      { key: '天', pl: H },
      { key: '地', pl: E },
      { key: '人', pl: P },
    ].filter((x) => Boolean(x.pl));

    // V5.1 跨系统婚期真金：读取八字 18-42 岁流年干支/本气透男财女官（优先使用后端 bazi_analysis，缺省时从四柱日干确定性推导）
    const activeBaziAnalysis = baziAnalysisOverride || (!payloadOverride && state.chart && state.chart.bazi_analysis) || null;
    const baziSpouseTouByYear = new Map();
    const baziSpouseTouList = [];
    if (activeBaziAnalysis && Array.isArray(activeBaziAnalysis.marriage_spouse_tou_years)) {
      activeBaziAnalysis.marriage_spouse_tou_years.forEach((item) => {
        if (!item || !item.year) return;
        const desc = item.hit_desc || item.gan_zhi || '透配偶星';
        baziSpouseTouByYear.set(Number(item.year), desc);
        baziSpouseTouList.push(item.label || `${item.year}${item.gan_zhi || ''}(${item.age || ''}岁:${desc})`);
      });
    } else {
      const dayGzFallback = String(astroH.chineseDate || '').trim().split(/\s+/)[2] || '';
      const dayStemFallback = dayGzFallback.charAt(0);
      const dayWxFallback = QT_STEM_WX[dayStemFallback] || '';
      const spWxFallback = dayWxFallback ? (gender === '男' ? QT_WX_CTRL[dayWxFallback] : QT_WX_CTRL_BY[dayWxFallback]) : '';
      if (spWxFallback) {
        const spRoleFallback = gender === '男' ? '妻星财' : '夫星官杀';
        for (let a = 18; a <= 42; a++) {
          const yrF = birthLunarYear + a - 1;
          const gzF = qtYearGanZhi(yrF);
          const gF = gzF.charAt(0);
          const zF = gzF.charAt(1);
          const gWxF = QT_STEM_WX[gF] || '';
          const zWxF = QT_BRANCH_WX[zF] || '';
          const pts = [];
          if (gWxF === spWxFallback) pts.push(`透${gF}${gWxF}(${spRoleFallback})`);
          if (zWxF === spWxFallback) pts.push(`支${zF}${zWxF}本气(${spRoleFallback})`);
          if (pts.length) {
            const desc = pts.join('+');
            baziSpouseTouByYear.set(yrF, desc);
            baziSpouseTouList.push(`${yrF}${gzF}(${a}岁:${desc})`);
          }
        }
      }
    }

    const starSexYears = [];
    const dualMarriageResonanceYears = [];
    const dualMarriageResonanceSignals = [];
    const erSiAbcBlockYears = [];
    const erSiDLoveYears = [];
    const erSiDLoveItems = [];
    const decXiangThenLiMarYears = [];

    for (let vAge = 19; vAge <= 42; vAge++) {
      const yr = birthLunarYear + vAge - 1;
      const yGz = qtYearGanZhi(yr);
      const yZhi = yGz.charAt(1);
      const yBrIdx = ((yr - 4) % 12 + 12) % 12;
      const liuMingIdx = brToPalaceIdx[yZhi];
      const decIdx = palaces.findIndex((p) => vAge >= p.decadal[0] && vAge <= p.decadal[1]);

      // 二四为肩体→用（天盘：大限子女飞入流兄 OR 大限兄弟飞入流子）
      const abcHits = [];
      const dHits = [];
      if (decIdx >= 0 && liuMingIdx !== undefined) {
        const daZinvP = palaces[(decIdx + offsetZinv) % 12];
        const daXiongP = palaces[(decIdx + offsetXiong) % 12];
        const liuXiongIdx = (liuMingIdx + offsetXiong) % 12;
        const liuZinvIdx = (liuMingIdx + offsetZinv) % 12;

        const zA = flyA(daZinvP), zB = flyB(daZinvP), zC = flyC(daZinvP), zD = flyD(daZinvP);
        if (zA && zA.idx === liuXiongIdx) abcHits.push('大子飞A入流兄');
        if (zB && zB.idx === liuXiongIdx) abcHits.push('大子飞B入流兄');
        if (zC && zC.idx === liuXiongIdx) abcHits.push('大子飞C入流兄');
        if (zD && zD.idx === liuXiongIdx) dHits.push('大子飞D入流兄');

        const xA = flyA(daXiongP), xB = flyB(daXiongP), xC = flyC(daXiongP), xD = flyD(daXiongP);
        if (xA && xA.idx === liuZinvIdx) abcHits.push('大兄飞A入流子');
        if (xB && xB.idx === liuZinvIdx) abcHits.push('大兄飞B入流子');
        if (xC && xC.idx === liuZinvIdx) abcHits.push('大兄飞C入流子');
        if (xD && xD.idx === liuZinvIdx) dHits.push('大兄飞D入流子');
      }
      if (abcHits.length) {
        erSiAbcBlockYears.push(`${yr}${yGz}(${vAge}岁:${abcHits.join('+')}[非婚桃花/抑领证])`);
      }
      if (dHits.length) {
        erSiDLoveYears.push(`${yr}${yGz}(${vAge}岁:${dHits.join('+')}[恋爱/同居提示])`);
        erSiDLoveItems.push({ year: yr, age: vAge, hits: dHits.slice() });
      }

      // 星分男女（男找生年女星A/B，女找生年男星A/B，流命或流迁踩本对线）
      const plateHits = [];
      plateDefs.forEach(({ key, pl }) => {
        const lmP = pl.byBrIdx[yBrIdx];
        const lqP = pl.byBrIdx[(yBrIdx + 6) % 12];
        const matched = [];
        if (lmP) {
          lmP.birth.filter((b) => b.sex === oppSex && (b.type === 'A' || b.type === 'B'))
            .forEach((b) => matched.push(`${b.star}${b.type}@流命`));
        }
        if (lqP) {
          lqP.birth.filter((b) => b.sex === oppSex && (b.type === 'A' || b.type === 'B'))
            .forEach((b) => matched.push(`${b.star}${b.type}@流迁`));
        }
        if (matched.length) {
          plateHits.push({ key, matched });
        }
      });

      if (plateHits.length) {
        const hitKeys = plateHits.map((x) => x.key);
        let plateBadge = '';
        if (hitKeys.length === 3) plateBadge = '★天地人三盘生年异性';
        else if (hitKeys.length === 2) plateBadge = `★${hitKeys.join('')}双盘生年异性`;
        else plateBadge = `${hitKeys[0]}盘生年异性`;
        const starsList = [...new Set(plateHits.flatMap((x) => x.matched.map((m) => m.split('@')[0])))].join('/');
        const detailPos = plateHits.map((x) => `${x.key}:${x.matched.join('+')}`).join('｜');
        const baziSpouseHit = baziSpouseTouByYear.get(yr) || '';
        const dualResTag = baziSpouseHit ? `[★双盘婚期共振:八字${baziSpouseHit}]` : '';
        const abcWarn = abcHits.length ? `[⚠️非婚桃花/抑领证:${abcHits.join('+')}]` : '';
        const dHint = dHits.length ? `[恋爱/同居:${dHits.join('+')}]` : '';
        starSexYears.push(`${yr}${yGz}(${vAge}岁:${plateBadge} ${starsList}[${detailPos}])${dualResTag}${abcWarn}${dHint}`);
        if (baziSpouseHit) {
          const resLabel = `${yr}${yGz}(${vAge}岁:★双盘婚期共振 · ${plateBadge} ${starsList}[${detailPos}] ∩ 八字${baziSpouseHit})${abcWarn}${dHint}`;
          dualMarriageResonanceYears.push(resLabel);
          dualMarriageResonanceSignals.push({
            year: yr,
            age: vAge,
            gan_zhi: yGz,
            plates: hitKeys,
            label: resLabel,
          });
        }
      }

      // 第二档待复核参考：大运先向心异性 → 后同组离心同性法象大运六外（主结婚，不主分手）
      if (decIdx >= 0 && liuMingIdx !== undefined) {
        const dm = palaces[decIdx];
        const liuMingP = palaces[liuMingIdx];
        const seqHits = [];
        liuMingP.li.forEach((lx) => {
          if (lx.sex !== selfSex) return;
          const daRole = getDaRoleForBirthType(lx.type, decIdx);
          if (!daTA.has(daRole)) return;
          const sameGrp = (lx.type === 'A' || lx.type === 'D') ? new Set(['A', 'D']) : new Set(['B', 'C']);
          const priorOppXi = [];
          for (let prevAge = dm.decadal[0]; prevAge < vAge; prevAge++) {
            const pYr = birthLunarYear + prevAge - 1;
            const pGz = qtYearGanZhi(pYr);
            const pMing = palaces[brToPalaceIdx[pGz.charAt(1)]];
            if (!pMing) continue;
            pMing.xiangIn.forEach((xi) => {
              if (xi.sex === oppSex && sameGrp.has(xi.type)) {
                priorOppXi.push(`${pYr}${pGz}向${xi.type}(${xi.star})`);
              }
            });
          }
          if (priorOppXi.length) {
            seqHits.push(`先[${priorOppXi[0]}]→后离${lx.type}(${lx.star})法象${daRole}`);
          }
        });
        if (seqHits.length) {
          decXiangThenLiMarYears.push(`${yr}${yGz}(${vAge}岁:${seqHits.join('；')})`);
        }
      }
    }

    // 第二档弱参考：同干异向媒介（限命迁/夫官/子田三线，严格用本宫干飞）
    const threeLinePalaces = new Set(['命宫', '迁移', '夫妻', '官禄', '子女', '田宅']);
    const sameStemOppDirNotes = [];
    palaces.forEach((p) => {
      if (!threeLinePalaces.has(p.name)) return;
      if (!p.li.length || !p.xiangOut.length) return;
      const opp = byBrIdx[(p.brIdx + 6) % 12];
      const liDesc = p.li.map((x) => `离${x.type}(${x.star}${x.sex})`).join('+');
      const xiDesc = p.xiangOut.map((x) => `向${x.type}(${x.star}${x.sex}→${x.toName})`).join('+');
      const hitYears = [];
      for (let vAge = 19; vAge <= 42; vAge++) {
        const yr = birthLunarYear + vAge - 1;
        const yGz = qtYearGanZhi(yr);
        const yZhi = yGz.charAt(1);
        if (yZhi === p.branch || (opp && yZhi === opp.branch)) {
          hitYears.push(`${yr}${yGz}(${vAge}岁)`);
        }
      }
      sameStemOppDirNotes.push(
        `${p.stem}${p.branch}${p.name}↔${opp ? opp.name : ''}[本宫干${p.stem}: ${liDesc} + ${xiDesc}]→19-42岁踩线:${hitYears.length ? hitYears.join('、') : '无'}`
      );
    });

    lines.push('\n【V5.1 婚恋锁年真金 · 星分男女(天地人三盘互补) + 八字透配偶星双盘共振 + 二四为肩体→用排雷】');
    lines.push(
      '- 诚实定位: 三盘婚恋信号叠八字Bayes后506例Top-1从13.4%→17.2%(留出61例Top-1净+1, Top-3从27.9%→34.4%)；V5.1叠八字流年干支/本气透男财女官(475例O/E=1.33x, p<10⁻⁷)并行高亮★双盘婚期共振(1.52x, z=+3.13, p=0.0018，不作一刀切硬过滤)，用于收窄前3-5个高概率候选年，不夸大为铁口锁定唯一一年'
    );
    const starSexGuide = gender === '男'
      ? '男命找生年女星A/B(天盘最硬: 发现1.79x z=+3.13/留出2.09x, 对照同性星0.84x; 天盘全样本1.38x p=0.0028/留出1.29x)'
      : '女命找生年男星A/B(天盘偏弱1.23x → 自动天地人三盘互补联动: 地盘1.29x z=+1.97/留出1.60x + 人盘留出1.92x)';
    lines.push(`- 星分男女三盘互补(19-42岁, 钦天标准表, ${starSexGuide}): ${starSexYears.length ? starSexYears.join('、') : '19-42岁无生年异性A/B踩线'}`);
    lines.push(`- ★双盘婚期共振(V5.1 · 紫微生年异性AB本对线 ∩ 八字流年干支/本气透男财女官, 475例1.52x z=+3.13 p=0.0018；并行加权/共振高亮，不作硬过滤): ${dualMarriageResonanceYears.length ? dualMarriageResonanceYears.join('、') : '19-42岁无AB双盘同期共振年（并行参考单盘候选年）'}`);
    lines.push(`- 八字流年干支/本气透${gender === '男' ? '男财' : '女官'}(18-42岁并行参考, 475例O/E=1.33x z=+5.67 p<10⁻⁷, 发现1.33x/留出1.34x): ${baziSpouseTouList.length ? baziSpouseTouList.join('、') : '无'}`);
    lines.push(`- 二四为肩体→用飞ABC排雷年(19-42岁, 大子飞ABC入流兄 OR 大兄飞ABC入流子, 4,420人年实证0.77x z=-2.74 p=0.006/留出0.68x, 结婚候选年减分标[非婚桃花/抑领证]): ${erSiAbcBlockYears.length ? erSiAbcBlockYears.join('、') : '无'}`);
    lines.push(`- 二四为肩体→用飞D恋爱/同居提示年(19-42岁, 大子飞D入流兄 OR 大兄飞D入流子, 1.45x z=+2.25/留出1.71x): ${erSiDLoveYears.length ? erSiDLoveYears.join('、') : '无'}`);
    lines.push(`- [弱参考·不入硬分] 同干异向媒介(限命迁/夫官/子田三线, 严格本宫干飞; [弱参考:发现1.39x z=+1.76/留出1.71x]): ${sameStemOppDirNotes.length ? sameStemOppDirNotes.join('；') : '三线无本宫干同干异向'}`);
    lines.push(`- [待复核参考·不入硬分] 大运先向心异性→后同组离心同性法象大运六外(19-42岁, 主结婚不主分手; [待复核参考:O/E=1.98x/留出4/23]): ${decXiangThenLiMarYears.length ? decXiangThenLiMarYears.join('、') : '无'}`);

    // 严格按「生年 → 向心 → 离心」先后时序提取单宫象组（配 A缘起/B缘变/C缘续/D缘灭）
    const qtOrderedPalaceSeq = (p) => {
      if (!p) return [];
      const seq = [];
      p.birth.forEach((x) => {
        seq.push({
          stage: '生年',
          type: x.type,
          text: `生年${x.type}(${x.star},${QT_SIHUA_SEM[x.type]})`,
          shortTag: x.type,
          singleTag: `生${x.type}`,
        });
      });
      p.xiangIn.forEach((x) => {
        seq.push({
          stage: '向心',
          type: x.type,
          text: `收向${x.type}(${x.star}←${x.fromName},${QT_SIHUA_SEM[x.type]})`,
          shortTag: `向${x.type}`,
          singleTag: `向${x.type}`,
        });
      });
      p.xiangOut.forEach((x) => {
        seq.push({
          stage: '向心',
          type: x.type,
          text: `向${x.type}(${x.star}→${x.toName},${QT_SIHUA_SEM[x.type]})`,
          shortTag: `向${x.type}`,
          singleTag: `向${x.type}`,
        });
      });
      p.li.forEach((x) => {
        seq.push({
          stage: '离心',
          type: x.type,
          text: `离${x.type}(${x.star},${QT_SIHUA_SEM[x.type]})`,
          shortTag: `离${x.type}`,
          singleTag: `离${x.type}`,
        });
      });
      return seq;
    };

    const qtFormatOrderedSeq = (seq) => {
      if (!seq || !seq.length) return '无象';
      if (seq.length === 1) {
        return `${seq[0].text}[单象:${seq[0].singleTag}]`;
      }
      const uniqTypes = [...new Set(seq.map((s) => s.type))];
      let kind = '多象时序';
      if (uniqTypes.length === 1) kind = '同象递进';
      else if (uniqTypes.length === 2) kind = qtIsSameGroup(uniqTypes[0], uniqTypes[1]) ? '象二数一' : '象二数二';
      const orderStr = seq.length === 2
        ? `先${seq[0].shortTag}后${seq[1].shortTag}`
        : `先${seq[0].shortTag}→${seq.slice(1).map((s) => s.shortTag).join('→')}`;
      return `${seq.map((s) => s.text).join('→')}[${kind}:${orderStr}]`;
    };

    const qtPalaceMatchTags = (p, typeSet) => {
      if (!p || !typeSet || !typeSet.size) return [];
      const tags = [];
      p.birth.forEach((x) => { if (typeSet.has(x.type)) tags.push(`生${x.type}`); });
      p.xiangIn.forEach((x) => { if (typeSet.has(x.type)) tags.push(`收向${x.type}`); });
      p.xiangOut.forEach((x) => { if (typeSet.has(x.type)) tags.push(`向${x.type}`); });
      p.li.forEach((x) => { if (typeSet.has(x.type)) tags.push(`离${x.type}`); });
      return [...new Set(tags)];
    };

    const palTypes = (p) => new Set([
      ...p.birth.map((x) => x.type),
      ...p.li.map((x) => x.type),
      ...p.xiangOut.map((x) => x.type),
      ...p.xiangIn.map((x) => x.type),
    ]);
    const lineTypes = (pIdx) => {
      const p1 = palaces[pIdx];
      const p2 = palaces[(pIdx + 6) % 12];
      return new Set([...palTypes(p1), ...palTypes(p2)]);
    };

    const topics = [
      { label: '婚姻(夫妻)', pName: '夫妻', minAge: 18, maxAge: 60 },
      { label: '财帛(财运)', pName: '财帛', minAge: 20, maxAge: 70 },
      { label: '官禄(事业)', pName: '官禄', minAge: 20, maxAge: 70 },
      { label: '田宅(置产)', pName: '田宅', minAge: 22, maxAge: 68 },
      { label: '子女(添丁)', pName: '子女', minAge: 20, maxAge: 50 },
      { label: '疾厄(健康)', pName: '疾厄', minAge: 15, maxAge: 75 },
    ];

    const adultDecadals = palaces
      .filter((p) => p.decadal[1] >= 15 && p.decadal[0] <= 75)
      .sort((a, b) => a.decadal[0] - b.decadal[0]);

    const formatMarriageExtra = (yBrIdx, offFqIdx) => {
      let extra = '';
      const cntBirthD = allPlates.filter((pl) => {
        const p1 = pl.byBrIdx[(yBrIdx + pl.fqOffset) % 12];
        const p2 = pl.byBrIdx[(yBrIdx + pl.fqOffset + 6) % 12];
        return (p1 && p1.birth.some((x) => x.type === 'D')) || (p2 && p2.birth.some((x) => x.type === 'D'));
      }).length;
      const epLiD = [E, P].filter(Boolean).filter((pl) => {
        const p1 = pl.byBrIdx[(yBrIdx + pl.fqOffset) % 12];
        const p2 = pl.byBrIdx[(yBrIdx + pl.fqOffset + 6) % 12];
        return (p1 && p1.li.some((x) => x.type === 'D')) || (p2 && p2.li.some((x) => x.type === 'D'));
      }).length;
      if (cntBirthD === 3) extra += '[★3盘流夫官生D 1.27x]';
      else if (cntBirthD >= 1) {
        const yMingIdx = brToPalaceIdx[QT_BRANCHES[yBrIdx]];
        const tf1 = palaces[(yMingIdx + offFqIdx) % 12];
        const tf2 = palaces[(yMingIdx + offFqIdx + 6) % 12];
        if ((tf1 && tf1.birth.some((x) => x.type === 'D')) || (tf2 && tf2.birth.some((x) => x.type === 'D'))) {
          extra += '[天流夫官生D]';
        }
      }
      if (epLiD > 0) extra += '[地/人盘流夫官离D防离]';
      return extra;
    };

    lines.push('\n大限与候选流年「象法象·位法位 + 全六线本命无象自动下读大限同类宫（生年→向心→离心）+ 三盘流年共振」（与八字V5.1触发链取交集）:');
    topics.forEach((tp) => {
      const baseP = byName[tp.pName];
      if (!baseP) return;
      const offX = offsetPalace(tp.pName);
      const shortP = tp.pName.charAt(0);
      const baseSeq = qtOrderedPalaceSeq(baseP);
      const xTypes = new Set(baseSeq.map((s) => s.type));

      if (xTypes.size === 0) {
        // 本命某宫无生年象也无自化象：自动遍历 15–65 岁各覆盖大限的「大限同类宫」，按「生年→向心→离心」时序展开并标出关键流年
        const decFallbackHits = [];
        adultDecadals.forEach((dm) => {
          if (dm.decadal[1] < 15 || dm.decadal[0] > 65) return;
          const decIdx = dm.idx;
          const daXIdx = (decIdx + offX) % 12;
          const daXOppIdx = (daXIdx + 6) % 12;
          const daXP = palaces[daXIdx];
          const daSeq = qtOrderedPalaceSeq(daXP);
          if (!daSeq.length) return;
          const daTypes = new Set(daSeq.map((s) => s.type));

          const keyYears = [];
          for (let vAge = dm.decadal[0]; vAge <= dm.decadal[1]; vAge++) {
            if (vAge < 15) continue;
            const yr = birthLunarYear + vAge - 1;
            const yGz = qtYearGanZhi(yr);
            const yBrIdx = ((yr - 4) % 12 + 12) % 12;
            const yZhi = QT_BRANCHES[yBrIdx];
            const liuMingIdx = brToPalaceIdx[yZhi];
            const liuQianIdx = (liuMingIdx + 6) % 12;
            const liuXIdx = (liuMingIdx + offX) % 12;
            const liuXOppIdx = (liuXIdx + 6) % 12;

            const reasons = [];
            if (liuXIdx === daXIdx) reasons.push(`★流${shortP}踩大${shortP}`);
            else if (liuXIdx === daXOppIdx) reasons.push(`★流${shortP}踩对宫`);
            if (liuMingIdx === daXIdx) reasons.push(`★流命踩大${shortP}`);
            else if (liuMingIdx === daXOppIdx) reasons.push(`★流命迁踩大${shortP}`);

            const xTags = qtPalaceMatchTags(palaces[liuXIdx], daTypes);
            const mTags = qtPalaceMatchTags(palaces[liuMingIdx], daTypes);
            const xOppTags = !xTags.length ? qtPalaceMatchTags(palaces[liuXOppIdx], daTypes) : [];
            const qTags = !mTags.length ? qtPalaceMatchTags(palaces[liuQianIdx], daTypes) : [];

            if (xTags.length) reasons.push(`流${shortP}${xTags.join('+')}`);
            if (mTags.length) reasons.push(`流命${mTags.join('+')}`);
            if (xOppTags.length) reasons.push(`流${shortP}对宫${xOppTags.join('+')}`);
            if (qTags.length) reasons.push(`流迁${qTags.join('+')}`);

            if (reasons.length) {
              const extra = tp.pName === '夫妻' ? formatMarriageExtra(yBrIdx, offX) : '';
              keyYears.push(`${yr}${yGz}(${vAge}岁:${reasons.join('/')})${extra}`);
            }
          }
          decFallbackHits.push(
            `${dm.decadal[0]}-${dm.decadal[1]}岁[${dm.stem}${dm.branch}大限, 大${shortP}${daXP.stem}${daXP.branch}(${daXP.name}): ${qtFormatOrderedSeq(daSeq)}]→关键流年:${keyYears.length ? keyYears.join('、') : '无直接踏入'}`
          );
        });

        let extraFqNote = '';
        if (tp.pName === '夫妻' && allPlates.length === 3) {
          const resYears = [];
          for (let vAge = 20; vAge <= 45; vAge++) {
            const yr = birthLunarYear + vAge - 1;
            const yGz = qtYearGanZhi(yr);
            const yBrIdx = ((yr - 4) % 12 + 12) % 12;
            const cntD = allPlates.filter((pl) => {
              const p1 = pl.byBrIdx[(yBrIdx + pl.fqOffset) % 12];
              const p2 = pl.byBrIdx[(yBrIdx + pl.fqOffset + 6) % 12];
              return (p1 && p1.birth.some((x) => x.type === 'D')) || (p2 && p2.birth.some((x) => x.type === 'D'));
            }).length;
            if (cntD === 3) resYears.push(`${yr}${yGz}(${vAge}岁)`);
          }
          extraFqNote = `；三盘流夫官同见生年D[1.27x]年份:${resYears.length ? resYears.join('、') : '无'}`;
        }
        lines.push(
          `- ${tp.label}(本命${tp.pName}无象→自动下读15-65岁大限${tp.pName}宫[生年→向心→离心]): `
          + `${decFallbackHits.length ? decFallbackHits.join(' | ') : '15-65岁各覆盖大限同类宫均无象'}${extraFqNote}`
        );
        return;
      }

      const decHits = [];
      adultDecadals.forEach((dm) => {
        if (dm.decadal[1] < tp.minAge || dm.decadal[0] > tp.maxAge) return;
        const dmLine = lineTypes(dm.idx);
        const dxLine = lineTypes((dm.idx + offX) % 12);
        const matchedD = [...xTypes].filter((t) => dmLine.has(t) || dxLine.has(t));
        if (!matchedD.length) return;

        const candYears = [];
        for (let vAge = dm.decadal[0]; vAge <= dm.decadal[1]; vAge++) {
          if (vAge < tp.minAge || vAge > tp.maxAge) continue;
          const yr = birthLunarYear + vAge - 1;
          const yGz = qtYearGanZhi(yr);
          const yBrIdx = ((yr - 4) % 12 + 12) % 12;
          const yZhi = QT_BRANCHES[yBrIdx];
          const liuMingIdx = brToPalaceIdx[yZhi];
          const ymLine = lineTypes(liuMingIdx);
          const yxLine = lineTypes((liuMingIdx + offX) % 12);
          const hitM = [...xTypes].filter((t) => ymLine.has(t));
          const hitX = [...xTypes].filter((t) => yxLine.has(t));
          if (hitM.length || hitX.length) {
            const extra = tp.pName === '夫妻' ? formatMarriageExtra(yBrIdx, offX) : '';
            candYears.push(`${yr}${yGz}(${vAge}岁)${extra}`);
          }
        }
        const reason = `${dmLine.has(matchedD[0]) ? '大命迁' : ''}${dxLine.has(matchedD[0]) ? (dmLine.has(matchedD[0]) ? '+' : '') + '大' + shortP + '线' : ''}见${matchedD.join('/')}`;
        decHits.push(`${dm.decadal[0]}-${dm.decadal[1]}岁[${dm.name}大限,${reason}]→候选:${candYears.join('、')}`);
      });
      lines.push(`- ${tp.label}(本象时序:${qtFormatOrderedSeq(baseSeq)}): ${decHits.length ? decHits.join(' | ') : '核心岁段无强同类大限'}`);
    });

    // 8. 许铨仁飞宫 · 流年第一闸「先看流年福德总阀门（V5 发忌宫溯源 + 人盘联动）」+ 668例实证锁年真金
    const fmtFajiPalace = (p) => (p ? `发忌宫=本${p.name}${p.name === '兄弟' ? '[母亲位]' : ''}` : '发忌宫=未知');

    const fudeValveYears = [];
    for (let vAge = 20; vAge <= 60; vAge++) {
      const y = birthLunarYear + vAge - 1;
      const yGz = qtYearGanZhi(y);
      const yZhi = yGz.charAt(1);
      const liuMingIdx = brToPalaceIdx[yZhi];
      const liuFudeIdx = (liuMingIdx + offsetFude) % 12;
      const liuFudeOppIdx = (liuFudeIdx + 6) % 12;
      const decIdx = palaces.findIndex((p) => vAge >= p.decadal[0] && vAge <= p.decadal[1]);
      if (decIdx < 0) continue;
      const daFudeIdx = (decIdx + offsetFude) % 12;
      const daFudeP = palaces[daFudeIdx];
      const daFudeFlyD = flyD(daFudeP);
      if (!daFudeFlyD) continue;
      if (daFudeFlyD.idx === liuFudeOppIdx) {
        fudeValveYears.push(`${y}${yGz}(${vAge}岁:★冲流福, ${fmtFajiPalace(daFudeP)})`);
      } else if (daFudeFlyD.idx === liuFudeIdx) {
        fudeValveYears.push(`${y}${yGz}(${vAge}岁:入流福, ${fmtFajiPalace(daFudeP)})`);
      }
    }

    // 人盘联动：人盘流福总阀门（含人盘发忌宫本命宫职，防漏判母亲/伴侣事件）
    const humanFudeValveYears = [];
    if (P) {
      const pMingIdx = P.palaces.findIndex((p) => p.name === '命宫');
      const pFudeIdx = P.palaces.findIndex((p) => p.name === '福德');
      const pOffsetFude = (pMingIdx >= 0 && pFudeIdx >= 0) ? (pFudeIdx - pMingIdx + 12) % 12 : 2;
      const pBrToIdx = {};
      P.palaces.forEach((p, idx) => { pBrToIdx[p.branch] = idx; });
      for (let vAge = 20; vAge <= 60; vAge++) {
        const y = birthLunarYear + vAge - 1;
        const yGz = qtYearGanZhi(y);
        const yZhi = yGz.charAt(1);
        const liuMingIdxP = pBrToIdx[yZhi];
        if (liuMingIdxP === undefined) continue;
        const liuFudeIdxP = (liuMingIdxP + pOffsetFude) % 12;
        const liuFudeOppIdxP = (liuFudeIdxP + 6) % 12;
        const decIdxP = P.palaces.findIndex((p) => vAge >= p.decadal[0] && vAge <= p.decadal[1]);
        if (decIdxP < 0) continue;
        const daFudeIdxP = (decIdxP + pOffsetFude) % 12;
        const daFudePP = P.palaces[daFudeIdxP];
        const daFudeFlyDP = P.flyD(daFudePP);
        if (!daFudeFlyDP) continue;
        if (daFudeFlyDP.idx === liuFudeOppIdxP) {
          humanFudeValveYears.push(`${y}${yGz}(${vAge}岁:★冲流福, ${fmtFajiPalace(daFudePP)})`);
        } else if (daFudeFlyDP.idx === liuFudeIdxP) {
          humanFudeValveYears.push(`${y}${yGz}(${vAge}岁:入流福, ${fmtFajiPalace(daFudePP)})`);
        }
      }
    }

    const benMingOppIdx = (benMingIdx + 6) % 12;
    const fudeHurtMingYears = [];
    for (let vAge = 15; vAge <= 65; vAge++) {
      const y = birthLunarYear + vAge - 1;
      const yGz = qtYearGanZhi(y);
      const yZhi = yGz.charAt(1);
      const liuMingIdx = brToPalaceIdx[yZhi];
      const liuFudeIdx = (liuMingIdx + offsetFude) % 12;
      const liuFudeFlyD = flyD(palaces[liuFudeIdx]);
      if (!liuFudeFlyD) continue;
      if (liuFudeFlyD.idx === benMingIdx) {
        fudeHurtMingYears.push(`${y}${yGz}(${vAge}岁:入本命)`);
      } else if (liuFudeFlyD.idx === benMingOppIdx) {
        fudeHurtMingYears.push(`${y}${yGz}(${vAge}岁:冲本命)`);
      }
    }

    const promoYears = [];
    for (let vAge = 20; vAge <= 55; vAge++) {
      const yr = birthLunarYear + vAge - 1;
      const yGz = qtYearGanZhi(yr);
      const decIdx = palaces.findIndex((p) => vAge >= p.decadal[0] && vAge <= p.decadal[1]);
      if (decIdx < 0) continue;
      const daGuanIdx = (decIdx + offsetGuan) % 12;
      const daGuanP = palaces[daGuanIdx];
      if (!daGuanP) continue;
      const yZhi = yGz.charAt(1);
      const liuMingIdx = brToPalaceIdx[yZhi];
      const yGuanIdx = (liuMingIdx + offsetGuan) % 12;
      const bTarget = flyB(daGuanP);
      const aTarget = flyA(daGuanP);
      const tags = [];
      const isSelf = daGuanIdx === yGuanIdx;
      if (bTarget && bTarget.idx === yGuanIdx) {
        tags.push(`★权2.48x${isSelf ? '[自化]' : ''}`);
      }
      if (aTarget && aTarget.idx === yGuanIdx) {
        tags.push(`禄1.82x${isSelf ? '[自化]' : ''}`);
      }
      if (tags.length) {
        promoYears.push(`${yr}${yGz}(${vAge}岁:${tags.join('+')})`);
      }
    }

    const benJiP = byName['疾厄'];
    const benJiD = flyD(benJiP);
    const benJiDStar = benJiP ? ((QT_SIHUA[benJiP.stem] || [])[3] || '') : '';
    const illYears = [];
    if (benJiD) {
      for (let vAge = 15; vAge <= 65; vAge++) {
        const yr = birthLunarYear + vAge - 1;
        const yGz = qtYearGanZhi(yr);
        const yZhi = yGz.charAt(1);
        const liuMingIdx = brToPalaceIdx[yZhi];
        const yJiIdx = (liuMingIdx + offsetJi) % 12;
        if (benJiD.idx === yJiIdx) {
          illYears.push(`${yr}${yGz}(${vAge}岁)`);
        }
      }
    }

    const benFuP = byName['夫妻'];
    const benFuD = flyD(benFuP);
    const benFuDStar = benFuP ? ((QT_SIHUA[benFuP.stem] || [])[3] || '') : '';
    const divYears = [];
    if (benFuD) {
      for (let vAge = 20; vAge <= 55; vAge++) {
        const yr = birthLunarYear + vAge - 1;
        const yGz = qtYearGanZhi(yr);
        const yZhi = yGz.charAt(1);
        const liuMingIdx = brToPalaceIdx[yZhi];
        const yFuIdx = (liuMingIdx + offsetFuqi) % 12;
        if (benFuD.idx === yFuIdx) {
          divYears.push(`${yr}${yGz}(${vAge}岁)`);
        }
      }
    }

    lines.push('\n【许铨仁飞宫 · V5.1 实证锁年真金（流年先看天/人盘流福总阀门发忌宫溯源 + 上级垂象→流年同类宫踏入）】');
    lines.push(
      `- 【流年第一闸 · 天盘流年福德总阀门】(20-60岁, 大限福德宫干飞D入/冲流年福德宫, 必附发忌宫本命宫职; ★冲流福:总坏事1.38x/留出1.59x,破财失业1.66x/留出3.37x; 入流福合算:总坏事1.35x/留出1.47x,破财失业1.69x/留出2.43x): ${fudeValveYears.length ? fudeValveYears.join('、') : '无'}`
    );
    lines.push(
      `- 【流年第一闸 · 人盘流福总阀门联动】(20-60岁, 人盘大限福德宫干飞D入/冲人盘流年福德宫, 附人盘发忌宫本命宫职，防漏判母亲[本兄弟]/伴侣重大事件): ${humanFudeValveYears.length ? humanFudeValveYears.join('、') : '无'}`
    );
    lines.push(
      '  * 发忌宫分流硬约束：有★冲流福/入流福必须先核对发忌宫宫职(如本兄弟[母亲位])与流年四化禄忌落宫，无财官破象时严禁一刀切判破产/低谷；若天/人盘均无此闸且无流福飞D伤本命，切勿仅凭流福自带生D/离D或单点化忌乱判凶！'
    );
    lines.push(
      `- 流福飞D伤本命灾病年(15-65岁, 流年福德宫干飞D入/冲本命命宫, 灾病/住院/手术/车祸2.37x, z=+3.31, p=0.0009, 留出1.80x; 叠本疾D入流疾与八字穿害/反吟重点预警): ${fudeHurtMingYears.length ? fudeHurtMingYears.join('、') : '无'}`
    );
    lines.push(
      `- 升职/提拔高发年(20-55岁, 大官飞B权2.48x / 大官飞A禄1.82x == 流官): ${promoYears.length ? promoYears.join('、') : '无'}`
    );
    lines.push(
      `- 灾病/手术高危年(15-65岁, 本疾[${benJiP ? benJiP.stem + benJiP.branch : ''}]飞${benJiDStar}D入${benJiD ? benJiD.name + '(' + benJiD.branch + ')' : '无'}==流疾, 2.54x, p=0.0095; 叠八字穿害/冲克日柱重点预警): ${illYears.length ? illYears.join('、') : '无'}`
    );
    lines.push(
      `- 离婚/婚变震荡年(20-55岁, 本夫[${benFuP ? benFuP.stem + benFuP.branch : ''}]飞${benFuDStar}D入${benFuD ? benFuD.name + '(' + benFuD.branch + ')' : '无'}==流夫, 1.47x, p=0.031; 与八字离异年共振参考): ${divYears.length ? divYears.join('、') : '无'}`
    );

    // 9. 北派向心/离心 · 法象大运(体) 579例4关真金（V5 纯先遇向心进财加固）
    const xiangCnt = {};
    QT_TYPES.forEach((t) => {
      xiangCnt[t] = palaces.filter((p) => p.xiangIn.some((x) => x.type === t)).length;
    });

    const npWealthInYears = [];
    const npGuanInvestYears = [];
    const npPromoOutYears = [];
    const npMarrySpendYears = [];
    const npSeriesHighPressYears = [];
    const npCareerLossWarnYears = [];

    for (let vAge = 19; vAge <= 60; vAge++) {
      const y = birthLunarYear + vAge - 1;
      const yGz = qtYearGanZhi(y);
      const yZhi = yGz.charAt(1);
      const liuMingIdx = brToPalaceIdx[yZhi];
      const liuCaiIdx = (liuMingIdx + offsetCai) % 12;

      if (vAge <= 40 && palaces[liuCaiIdx] && palaces[liuCaiIdx].li.some((x) => x.type === 'D')) {
        npMarrySpendYears.push(`${y}${yGz}(${vAge}岁:流财离D)`);
      }

      if (vAge < 20) continue;

      const decIdx = palaces.findIndex((p) => vAge >= p.decadal[0] && vAge <= p.decadal[1]);
      const liuMingP = palaces[liuMingIdx];
      const liuGuanIdx = (liuMingIdx + offsetGuan) % 12;
      const liuGuanP = palaces[liuGuanIdx];
      const liuJiIdx = (liuMingIdx + offsetJi) % 12;
      const liuJiP = palaces[liuJiIdx];
      const liuFuIdx = (liuMingIdx + offsetFuqi) % 12;
      const liuFuP = palaces[liuFuIdx];

      if (decIdx >= 0 && liuMingP) {
        const dm = palaces[decIdx];
        const wTags = [];
        liuMingP.xiangIn.forEach((x) => {
          const daRole = getDaRoleForBirthType(x.type, decIdx);
          if (daCTXY.has(daRole)) {
            const sameGrp = (x.type === 'A' || x.type === 'D') ? new Set(['A', 'D']) : new Set(['B', 'C']);
            const priorLi = [];
            for (let prevAge = dm.decadal[0]; prevAge < vAge; prevAge++) {
              const pYr = birthLunarYear + prevAge - 1;
              const pGz = qtYearGanZhi(pYr);
              const pMing = palaces[brToPalaceIdx[pGz.charAt(1)]];
              if (pMing) {
                const hitTs = pMing.li.filter((l) => sameGrp.has(l.type)).map((l) => l.type);
                if (hitTs.length) priorLi.push(`${pYr}${pGz}离${[...new Set(hitTs)].join('/')}`);
              }
            }
            const pureTag = priorLi.length === 0
              ? '★纯先遇向心1.83x'
              : `此前已遇同组离心:${priorLi[0]},红利折损`;
            const baseTag = x.type === 'D' ? `★向D→${daRole}[得财但累]` : `向${x.type}→${daRole}`;
            wTags.push(`${baseTag}[${pureTag}]`);
          }
        });
        if (wTags.length) {
          npWealthInYears.push(`${y}${yGz}(${vAge}岁:${wTags.join('+')})`);
        }

        if (liuGuanP) {
          const gTags = [];
          liuGuanP.xiangIn.forEach((x) => {
            const daRole = getDaRoleForBirthType(x.type, decIdx);
            if (daRole === '大友') {
              gTags.push(`流官向${x.type}→大友[得投资/合作]`);
            } else if (daRole === '大田') {
              gTags.push(`流官向${x.type}→大田[得资产/实业支持]`);
            }
          });
          if (gTags.length) {
            npGuanInvestYears.push(`${y}${yGz}(${vAge}岁:${gTags.join('+')})`);
          }
        }

        const pTags = [];
        liuMingP.li.forEach((x) => {
          const daRole = getDaRoleForBirthType(x.type, decIdx);
          if (daTA.has(daRole)) {
            pTags.push(`离${x.type}→${daRole}`);
          }
        });
        if (pTags.length) {
          npPromoOutYears.push(`${y}${yGz}(${vAge}岁:${pTags.join('+')})`);
        }
      }

      if (liuMingP) {
        const sTags = liuMingP.xiangIn
          .filter((x) => (xiangCnt[x.type] || 0) >= 2)
          .map((x) => `向${x.type}串`);
        if (sTags.length) {
          npSeriesHighPressYears.push(`${y}${yGz}(${vAge}岁:${sTags.join('+')})`);
        }
      }

      const warnTags = [];
      if (liuJiP && liuJiP.xiangIn.some((x) => x.type === 'D')) {
        warnTags.push('流疾向D');
      }
      if (liuFuP && liuFuP.li.length) {
        const liuFuLiTypes = liuFuP.li.map((x) => x.type);
        const hasD = liuFuLiTypes.includes('D');
        const otherTypes = liuFuLiTypes.filter((t) => t !== 'D');
        if (hasD) warnTags.push('流夫离D');
        if (otherTypes.length) warnTags.push(`流夫离${otherTypes.join('/')}`);
      }
      if (warnTags.length) {
        npCareerLossWarnYears.push(`${y}${yGz}(${vAge}岁:${warnTags.join('+')})`);
      }
    }

    lines.push('\n【北派向心/离心 · 法象大运(体) V5.1 4关真金（含大运纯先遇向心进财加固）】（大运为体·流年为用，流年自化法象回生年四化所在大运宫职）');
    lines.push(
      `- 进财/买房/创业高发年(20-60岁, 流命收向心ABCD→法象大运财田兄友, 1.54x z=+3.58/留出1.31x; V5.1加固: 大运内尚未先遇同组离心标★纯先遇向心1.83x z=+3.56进财纯度最高, 此前已遇同组离心则红利折损; 单收向心D标★得财但累1.74x/留出2.24x, 严禁误判破财): ${npWealthInYears.length ? npWealthInYears.join('、') : '无'}`
    );
    lines.push(
      `  * 事业得资/投资参考年(20-60岁, 流官收向心→法象大友/大田): ${npGuanInvestYears.length ? npGuanInvestYears.join('、') : '无'}`
    );
    lines.push(
      `- 外拓晋升/升职参考年(20-60岁, 流命离心ABCD→法象大运六外他宫, 1.60x, z=+2.21, 留出3.01x): ${npPromoOutYears.length ? npPromoOutYears.join('、') : '无'}`
    );
    lines.push(
      `- 成家花钱/结婚交叉年(19-40岁, 流财离心D, 1.44x, z=+2.74, 留出1.13x; 财帛出钱办婚礼/成家, 与八字Bayes首婚年交叉参考): ${npMarrySpendYears.length ? npMarrySpendYears.join('、') : '无'}`
    );
    lines.push(
      `- 向心串联聚焦高压年(20-60岁, 流命踏入向心串联宫: 成大事1.33x且同步健康/精力透支2.17x/留出2.41x): ${npSeriesHighPressYears.length ? npSeriesHighPressYears.join('、') : '无'}`
    );
    lines.push(
      `- 向心/离心职场受挫与耗损预警年(20-60岁, 流疾向D:离职受挫2.01x/留出2.42x; 流夫离D:抑升职0.35x; 流夫离心自化:耗损灾病2.03x/留出2.38x; 须结合第一闸「天/人盘流年福德总阀门」联合判断): ${npCareerLossWarnYears.length ? npCareerLossWarnYears.join('、') : '无'}`
    );

    const zwScore = Number.isFinite(marRiskRounded) ? marRiskRounded : null;
    const zwGlBcAdd = H.byName['官禄'] ? (H.glBirthBC ? 1 : 0) : null;
    const qianyiLucun = Boolean(byName['迁移'] && byName['迁移'].minors.includes('禄存'));
    const zwSignals = {
      zw_score: zwScore,
      has_fq_zuoyou: hasFqZuoYou,
      has_zhengwei_untriggered: hasZhengWeiUntriggered,
      zw_gl_bc_add: zwGlBcAdd,
      qianyi_lucun: qianyiLucun,
      marriage_resonance_years: dualMarriageResonanceSignals,
      hour_known: !isHourUnknown(),
    };

    return {
      digest: lines.join('\n'),
      signals: zwSignals,
      m05: erSiDLoveItems,
    };
  }

  function buildZiweiThreePlateDigest(payloadOverride = null, baziAnalysisOverride = null) {
    return buildZiweiThreePlateBundle(payloadOverride, baziAnalysisOverride).digest;
  }

  // 时辰不确定且后端尚未处理纯文本时，只发年月日三柱，不带假时柱
  function aiBaziText() {
    if (!hourTextUnsafe()) return [state.plainText, state.baziAiDigest].filter(Boolean).join('\n\n');
    const ps = (state.chart.pillars_list || []).filter((p) => p.key !== 'time');
    const names = { year: '年柱', month: '月柱', day: '日柱' };
    const gz = ps.map((p) => `${names[p.key] || p.name || ''}${p.gan}${p.zhi}`).join(' ');
    return `出生时辰不确定，只有年月日三柱：${gz}。日主${(state.chart['日主'] || {})['天干'] || ''}。`;
  }

  function buildBaziSignals(chart) {
    if (!chart || !chart.bazi_analysis || typeof chart.bazi_analysis !== 'object') {
      return null;
    }
    return Object.assign({}, chart.bazi_analysis, {
      gender: chart['性别'] || (chart.meta && chart.meta.gender) || '',
      hour_known: !isHourUnknown(),
    });
  }

  // 轻量安全 Markdown 转 HTML（支持标题、粗体、行内代码、引用、列表、分隔线）
  function renderSimpleMarkdown(mdText) {
    const escaped = escapeHtml(mdText || '');
    const lines = escaped.split('\n');
    const out = [];
    let inUl = false;
    let inOl = false;

    const closeLists = () => {
      if (inUl) { out.push('</ul>'); inUl = false; }
      if (inOl) { out.push('</ol>'); inOl = false; }
    };

    const inlineFmt = (s) => s
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
      .replace(/\*([^*]+)\*/g, '<em>$1</em>');

    for (let i = 0; i < lines.length; i++) {
      const raw = lines[i];
      const trimmed = raw.trim();

      if (!trimmed) {
        closeLists();
        continue;
      }
      if (/^---+$/.test(trimmed) || /^\*\*\*+$/.test(trimmed)) {
        closeLists();
        out.push('<hr>');
        continue;
      }
      const hMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
      if (hMatch) {
        closeLists();
        const level = hMatch[1].length;
        out.push(`<h${level}>${inlineFmt(hMatch[2])}</h${level}>`);
        continue;
      }
      if (trimmed.startsWith('&gt; ')) {
        closeLists();
        out.push(`<blockquote>${inlineFmt(trimmed.slice(5))}</blockquote>`);
        continue;
      }
      const ulMatch = trimmed.match(/^[-*•]\s+(.+)$/);
      if (ulMatch) {
        if (inOl) { out.push('</ol>'); inOl = false; }
        if (!inUl) { out.push('<ul>'); inUl = true; }
        out.push(`<li>${inlineFmt(ulMatch[1])}</li>`);
        continue;
      }
      const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);
      if (olMatch) {
        if (inUl) { out.push('</ul>'); inUl = false; }
        if (!inOl) { out.push('<ol>'); inOl = true; }
        out.push(`<li>${inlineFmt(olMatch[1])}</li>`);
        continue;
      }
      closeLists();
      out.push(`<p>${inlineFmt(trimmed)}</p>`);
    }
    closeLists();
    return out.join('');
  }

  const aiBookmarkBindings = new Set();

  function syncChatBookmarkButtonsOnRemoval(contactId, noteId = null) {
    aiBookmarkBindings.forEach((binding) => {
      const ref = binding.getRef();
      if (!ref) return;
      if (ref.contactId === contactId && (!noteId || ref.noteId === noteId)) {
        binding.reset();
      }
    });
  }

  function appendAiMessageNode(role, initialText = '') {
    if (aiEl.emptyState) aiEl.emptyState.hidden = true;
    const msgWrap = document.createElement('div');
    msgWrap.className = `ai-msg is-${role}`;

    const meta = document.createElement('div');
    meta.className = 'ai-msg-meta';
    const labelSpan = document.createElement('span');
    labelSpan.textContent = role === 'user' ? '命主提问' : `莲池解盘 · ${aiState.model}`;
    meta.appendChild(labelSpan);

    let copyBtn = null;
    let bookmarkBtn = null;
    if (role === 'assistant') {
      const actionsWrap = document.createElement('div');
      actionsWrap.className = 'ai-msg-actions';

      bookmarkBtn = document.createElement('button');
      bookmarkBtn.type = 'button';
      bookmarkBtn.className = 'ai-copy-msg-btn ai-bookmark-msg-btn';
      bookmarkBtn.textContent = '☆ 收藏';
      bookmarkBtn.setAttribute('aria-pressed', 'false');
      bookmarkBtn.hidden = true;
      actionsWrap.appendChild(bookmarkBtn);

      copyBtn = document.createElement('button');
      copyBtn.type = 'button';
      copyBtn.className = 'ai-copy-msg-btn';
      copyBtn.textContent = '复制解读';
      copyBtn.hidden = true;
      actionsWrap.appendChild(copyBtn);

      meta.appendChild(actionsWrap);
    }

    const bubble = document.createElement('div');
    bubble.className = 'ai-msg-bubble';
    if (role === 'user') {
      bubble.textContent = initialText;
    } else {
      bubble.innerHTML = '<div class="ai-md"><p style="color:var(--pond-soft);">正在合参推演中…</p></div>';
    }

    msgWrap.appendChild(meta);
    msgWrap.appendChild(bubble);
    aiEl.chatLog.appendChild(msgWrap);
    aiEl.chatLog.scrollTop = aiEl.chatLog.scrollHeight;

    return { msgWrap, bubble, copyBtn, bookmarkBtn };
  }

  async function sendAiQuestion(questionText) {
    const q = (questionText ?? aiEl.userInput.value).trim();
    if (!q || aiState.streaming) return;

    if (!state.chart) {
      let formErr = '';
      try {
        getFormPayload();
      } catch (e) {
        formErr = e.message;
      }
      if (formErr) {
        showToast('还没有命盘，请先填写出生时间并起盘后再 AI 解盘');
        return;
      }
    }

    if (!aiState.apiKey && !aiState.hasEnvKey && !getActivePreset()) {
      aiEl.configDrawer.hidden = false;
      aiEl.apiKey.focus();
      showToast('请先在「API 设置」中填入 Qwen API Key，或选用阿里云 Token 套餐预设');
      return;
    }

    let currentSig = '';
    try {
      currentSig = getPayloadSignature(getFormPayload());
    } catch (e) {
      showError(e.message);
      showToast(e.message);
      return;
    }

    if (!state.chart || state.chartSignature !== currentSig) {
      const ok = await doPaipan();
      if (!ok || !state.chart || state.chartSignature !== currentSig) {
        showToast('排盘未成功，已中止本次 AI 解盘');
        return;
      }
    }

    const usedModel = aiState.model;
    const chartSnapshot = buildContactPayloadFromSnapshot(
      state.lastPayload || getFormPayload(),
      state.chart,
      state.lastReversePillars
    );

    aiEl.userInput.value = '';
    aiState.messages.push({ role: 'user', content: q });
    appendAiMessageNode('user', q);

    const { bubble, copyBtn, bookmarkBtn } = appendAiMessageNode('assistant', '');
    aiState.streaming = true;
    aiEl.btnSend.disabled = true;
    aiEl.btnStop.hidden = false;

    const controller = new AbortController();
    aiState.abortCtrl = controller;

    const scope = isHourUnknown() ? 'bazi' : (getSelectedRadio('ai_scope') || 'both');
    const zwBundle = scope === 'bazi' ? { digest: '', signals: null } : buildZiweiThreePlateBundle();
    const ziweiDigest = zwBundle.digest;
    const ziweiSignals = scope === 'bazi' ? null : zwBundle.signals;
    const baziSignals = scope === 'ziwei' ? null : buildBaziSignals(state.chart);
    const lifeAnchors = getLifeAnchors();
    const baziChartCompact = (scope === 'ziwei' || !state.chart) ? null : {
      '性别': state.chart['性别'],
      '公历': state.chart['公历'],
      meta: isHourUnknown()
        ? Object.assign({}, state.chart.meta, { solar_str: '', lunar_str: '', lunar_full: '', solar_iso: String((state.chart.meta || {}).solar_iso || '').slice(0, 10) })
        : state.chart.meta,
      '日主': state.chart['日主'],
      pillars_list: isHourUnknown() ? state.chart.pillars_list.filter((p) => p.key !== 'time') : state.chart.pillars_list,
      '大运': {
        steps: ((state.chart['大运'] && state.chart['大运'].steps) || []).map((st) => ({
          index: st.index,
          is_childhood: st.is_childhood,
          label: st.label,
          gan_zhi: st.gan_zhi,
          gan: st.gan,
          zhi: st.zhi,
          gan_shi_shen: st.gan_shi_shen,
          zhi_shi_shen: st.zhi_shi_shen,
          start_age: st.start_age,
          end_age: st.end_age,
          start_year: st.start_year,
          end_year: st.end_year,
        })),
      },
      bazi_analysis: state.chart.bazi_analysis,
    };

    let fullContent = '';
    let fullReasoning = '';

    const updateBubble = () => {
      let html = '';
      if (fullReasoning) {
        html += `<details class="ai-thinking-box"><summary>模型思考脉络（${fullReasoning.length} 字）</summary><div class="ai-thinking-body">${escapeHtml(fullReasoning)}</div></details>`;
      }
      html += `<div class="ai-md">${fullContent ? renderSimpleMarkdown(fullContent) : '<p style="color:var(--pond-soft);">正在推演中…</p>'}</div>`;
      bubble.innerHTML = html;
      aiEl.chatLog.scrollTop = aiEl.chatLog.scrollHeight;
    };

    try {
      const resp = await fetch('/api/ai-read', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: controller.signal,
        body: JSON.stringify({
          base_url: aiState.baseUrl,
          model: aiState.model,
          api_key: aiState.apiKey,
          preset_id: aiState.presetId || '',
          enable_thinking: aiState.enableThinking,
          prompt_mode: 'compact',
          response_style: 'plain',
          scope,
          bazi_text: scope === 'ziwei' ? '' : aiBaziText(),
          ziwei_context: ziweiDigest,
          bazi_signals: baziSignals,
          bazi_chart: baziChartCompact,
          ziwei_signals: ziweiSignals,
          life_anchors: lifeAnchors,
          messages: aiState.messages,
        }),
      });

      if (!resp.ok) {
        const errJson = await resp.json().catch(() => ({}));
        throw new Error(errJson.error || `HTTP ${resp.status}`);
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split('\n\n');
        buffer = parts.pop() || '';

        for (const part of parts) {
          const line = part.trim();
          if (!line.startsWith('data:')) continue;
          const jsonStr = line.slice(5).trim();
          if (!jsonStr) continue;
          let evt;
          try {
            evt = JSON.parse(jsonStr);
          } catch {
            continue;
          }
          if (evt.error) {
            throw new Error(evt.error);
          }
          if (evt.reasoning) {
            fullReasoning += evt.reasoning;
            updateBubble();
          }
          if (evt.delta) {
            fullContent += evt.delta;
            updateBubble();
          }
        }
      }

      if (fullContent && fullContent.trim()) {
        aiState.messages.push({ role: 'assistant', content: fullContent });
        if (bookmarkBtn) {
          bookmarkBtn.hidden = false;
          let bookmarkRef = null;
          let bookmarkBusy = false;

          const setBookmarkedUI = (active) => {
            bookmarkBtn.classList.toggle('is-bookmarked', active);
            bookmarkBtn.textContent = active ? '★ 已收藏' : '☆ 收藏';
            bookmarkBtn.setAttribute('aria-pressed', active ? 'true' : 'false');
          };

          aiBookmarkBindings.add({
            getRef: () => bookmarkRef,
            reset: () => {
              bookmarkRef = null;
              setBookmarkedUI(false);
            },
          });

          bookmarkBtn.addEventListener('click', async () => {
            if (bookmarkBusy) return;
            bookmarkBusy = true;
            bookmarkBtn.disabled = true;
            try {
              if (!bookmarkRef) {
                const contactResp = await fetch('/api/contacts', {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify(chartSnapshot),
                });
                const contactData = await contactResp.json().catch(() => ({}));
                if (!contactResp.ok || !contactData.ok || !contactData.contact) {
                  throw new Error(contactData.error || '建档失败，无法收藏');
                }
                const contactId = contactData.contact.id;
                const contactName = contactData.contact.name || '无名氏';
                const autoCreated = !contactData.deduplicated;

                const noteResp = await fetch(`/api/contacts/${encodeURIComponent(contactId)}/notes`, {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({
                    question: q,
                    answer: fullContent,
                    model: usedModel,
                  }),
                });
                const noteData = await noteResp.json().catch(() => ({}));
                if (!noteResp.ok || !noteData.ok || !noteData.note) {
                  throw new Error(noteData.error || '收藏回答失败');
                }
                bookmarkRef = { contactId, noteId: noteData.note.id };
                setBookmarkedUI(true);
                await loadContacts();
                showToast(autoCreated ? '已保存命例并收藏回答' : `已收藏至「${contactName}」`);
              } else {
                const { contactId, noteId } = bookmarkRef;
                const delResp = await fetch(
                  `/api/contacts/${encodeURIComponent(contactId)}/notes/${encodeURIComponent(noteId)}`,
                  { method: 'DELETE' }
                );
                if (!delResp.ok && delResp.status !== 404) {
                  const delData = await delResp.json().catch(() => ({}));
                  throw new Error(delData.error || '取消收藏失败');
                }
                bookmarkRef = null;
                setBookmarkedUI(false);
                await loadContacts();
                showToast('已取消收藏');
              }
            } catch (err) {
              showToast(err.message || '操作失败，请重试');
            } finally {
              bookmarkBusy = false;
              bookmarkBtn.disabled = false;
            }
          });
        }
        if (copyBtn) {
          copyBtn.hidden = false;
          copyBtn.addEventListener('click', async () => {
            try {
              await navigator.clipboard.writeText(fullContent);
              showToast('已复制 AI 合参解读');
            } catch {
              showToast('复制失败，请手动选中复制');
            }
          });
        }
      }
    } catch (err) {
      if (err.name === 'AbortError') {
        if (fullContent) {
          aiState.messages.push({ role: 'assistant', content: fullContent });
        } else {
          bubble.innerHTML = '<div class="ai-md"><p style="color:var(--pond-soft);">已停止本次生成。</p></div>';
        }
      } else {
        bubble.classList.add('is-error');
        bubble.textContent = err.message || '解盘请求失败';
        aiState.messages.pop(); // 移除失败的本轮提问
      }
    } finally {
      aiState.streaming = false;
      aiState.abortCtrl = null;
      aiEl.btnSend.disabled = false;
      aiEl.btnStop.hidden = true;
    }
  }

  function bindAiEvents() {
    if (aiEl.btnJump) {
      aiEl.btnJump.addEventListener('click', () => {
        aiEl.section.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    }
    if (aiEl.btnToggleConfig && aiEl.configDrawer) {
      aiEl.btnToggleConfig.addEventListener('click', () => {
        aiEl.configDrawer.hidden = !aiEl.configDrawer.hidden;
      });
    }
    if (aiEl.btnSaveConfig) aiEl.btnSaveConfig.addEventListener('click', saveAiConfig);
    if (aiEl.btnTest) aiEl.btnTest.addEventListener('click', testAiConnection);

    if (aiEl.btnPresetTokenPlan) {
      aiEl.btnPresetTokenPlan.addEventListener('click', () => {
        if (!aiState.presets.length) {
          showToast('预设配置尚未加载，请刷新页面后重试');
          return;
        }
        applyPreset(aiEl.btnPresetTokenPlan.dataset.preset || 'aliyun-token-plan-qwen4-max');
      });
    }

    document.querySelectorAll('.ai-preset-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        clearPreset();
        aiEl.model.value = btn.dataset.model;
        updateAiModelBadge();
      });
    });

    [aiEl.baseUrl, aiEl.model, aiEl.apiKey].forEach((el) => {
      if (el) el.addEventListener('input', () => clearPreset());
    });

    document.querySelectorAll('.ai-prompt-chip').forEach((chip) => {
      chip.addEventListener('click', () => sendAiQuestion(chip.dataset.prompt));
    });

    aiEl.btnSend.addEventListener('click', () => sendAiQuestion());
    aiEl.btnStop.addEventListener('click', () => {
      if (aiState.abortCtrl) aiState.abortCtrl.abort();
    });
    aiEl.btnClearChat.addEventListener('click', () => {
      if (aiState.abortCtrl) aiState.abortCtrl.abort();
      aiState.messages = [];
      aiBookmarkBindings.clear();
      aiEl.chatLog.querySelectorAll('.ai-msg').forEach((n) => n.remove());
      if (aiEl.emptyState) aiEl.emptyState.hidden = false;
      showToast('已清空 AI 解盘对话');
    });

    aiEl.userInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendAiQuestion();
      }
    });

    [
      aiEl.anchorEducation,
      aiEl.anchorCareerStage,
      aiEl.anchorFamilyTier,
      aiEl.anchorMarriageStatus,
    ].forEach((sel) => {
      if (sel) sel.addEventListener('change', updateAnchorBadge);
    });
    if (aiEl.anchorNote) {
      aiEl.anchorNote.addEventListener('input', updateAnchorBadge);
    }
    if (aiEl.btnClearAnchors) {
      aiEl.btnClearAnchors.addEventListener('click', clearLifeAnchors);
    }
    updateAnchorBadge();
  }

  // =========================================================================
  // 10. 命例通讯录（本地持久化保存 / 搜索 / 编辑 / 删除 / 回填排盘 / AI 回答收藏与要点提取）
  // =========================================================================
  const contactsState = {
    list: [],
    query: '',
    editingId: null,
    confirmDeleteId: null,
    expandedNotesContactIds: new Set(),
    expandedAnswerNoteIds: new Set(),
    summarizingNoteIds: new Set(),
    noteErrors: new Map(),
    confirmDeleteNoteKey: null,
    isOpen: false,
  };

  function pad2(n) {
    return String(Number(n) || 0).padStart(2, '0');
  }

  function extractBaziSummary(chart) {
    if (!chart || !Array.isArray(chart.pillars_list)) return '';
    return chart.pillars_list
      .filter((p) => !(p.key === 'time' && isHourUnknown()))
      .map((p) => `${p.gan || ''}${p.zhi || ''}`)
      .filter(Boolean)
      .join(' ');
  }

  function buildContactPayloadFromSnapshot(payload, chart, reversePillars) {
    const baziSummary = extractBaziSummary(chart);
    return {
      name: (payload && payload.name) || '无名氏',
      gender: payload && payload.gender === '女' ? 'female' : 'male',
      mode: reversePillars ? 'sizhu' : payload && payload.cal_type === 'lunar' ? 'lunar' : 'solar',
      year: payload.year,
      month: payload.month,
      day: payload.day,
      hour: payload.hour,
      minute: payload.minute,
      is_leap: Boolean(payload.is_leap_month),
      hour_known: payload.hour_known !== false,
      sect: payload.sect,
      yun_sect: payload.yun_sect,
      sizhu_text: reversePillars ? reversePillars.join(' ') : '',
      bazi_summary: baziSummary,
    };
  }

  function formatContactBirthText(c) {
    const hh = pad2(c.hour);
    const mm = pad2(c.minute);
    if (c.hour_known === false) {
      const d = c.mode === 'lunar'
        ? `${c.year}年${c.is_leap ? '闰' : ''}${c.month}月${c.day}日`
        : `${c.year}-${pad2(c.month)}-${pad2(c.day)}`;
      return `${c.mode === 'sizhu' ? '公历 ' : ''}${d} 时辰不确定`;
    }
    if (c.mode === 'lunar') {
      const leapPrefix = c.is_leap ? '闰' : '';
      return `${c.year}年${leapPrefix}${c.month}月${c.day}日 ${hh}:${mm}`;
    }
    if (c.mode === 'sizhu') {
      return `公历 ${c.year}-${pad2(c.month)}-${pad2(c.day)} ${hh}:${mm}`;
    }
    return `${c.year}-${pad2(c.month)}-${pad2(c.day)} ${hh}:${mm}`;
  }

  function formatContactModeLabel(mode) {
    if (mode === 'lunar') return '农历';
    if (mode === 'sizhu') return '四柱反推';
    return '公历';
  }

  function formatContactTime(isoStr) {
    if (!isoStr) return '';
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return '';
    return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())} ${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
  }

  function updateContactsBadge(count) {
    const n = Number(count) || 0;
    if (el.contactsCountBadge) {
      el.contactsCountBadge.textContent = String(n);
      el.contactsCountBadge.hidden = n <= 0;
    }
    if (el.contactsTotalPill) {
      el.contactsTotalPill.textContent = `共 ${n} 位`;
    }
  }

  async function loadContacts() {
    try {
      const resp = await fetch('/api/contacts', { cache: 'no-store' });
      if (!resp.ok) return;
      const data = await resp.json();
      contactsState.list = Array.isArray(data.contacts) ? data.contacts : [];
      updateContactsBadge(typeof data.count === 'number' ? data.count : contactsState.list.length);
      if (contactsState.isOpen) {
        renderContactsList();
      }
    } catch {
      // 忽略首次加载偶发网络抖动，不影响排盘主流程
    }
  }

  async function autoSaveContactFromChart(payload, chart, reversePillars) {
    const body = buildContactPayloadFromSnapshot(payload, chart, reversePillars);

    try {
      const resp = await fetch('/api/contacts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        return;
      }
      if (typeof data.count === 'number') {
        updateContactsBadge(data.count);
      }
      await loadContacts();
      showToast(data.deduplicated ? '已更新通讯录' : '已保存到通讯录');
    } catch {
      // 自动保存失败不阻断排盘展示
    }
  }

  function filterContacts(list, query) {
    const q = String(query || '').trim().toLowerCase();
    if (!q) return list;
    return list.filter((c) => {
      const notesText = Array.isArray(c.notes)
        ? c.notes
            .map((n) => [n.title || '', n.question || '', ...(Array.isArray(n.key_points) ? n.key_points : [])].join(' '))
            .join(' ')
        : '';
      const haystack = [
        c.name || '',
        c.group || '',
        c.note || '',
        c.bazi_summary || '',
        c.sizhu_text || '',
        formatContactBirthText(c),
        formatContactModeLabel(c.mode),
        c.gender === 'female' ? '女 坤造' : '男 乾造',
        notesText,
      ]
        .join(' ')
        .toLowerCase();
      return haystack.includes(q);
    });
  }

  async function openContactInChart(contact) {
    if (!contact) return;

    el.name.value = contact.name === '无名氏' ? '' : (contact.name || '');

    const maleRadio = document.getElementById('genderMale');
    const femaleRadio = document.getElementById('genderFemale');
    if (contact.gender === 'female') {
      if (femaleRadio) femaleRadio.checked = true;
    } else if (maleRadio) {
      maleRadio.checked = true;
    }

    const sectVal = String(contact.sect === 1 ? 1 : 2);
    const sectRadio = document.querySelector(`input[name="sect"][value="${sectVal}"]`);
    if (sectRadio) sectRadio.checked = true;

    const yunVal = String(contact.yun_sect === 2 ? 2 : 1);
    const yunRadio = document.querySelector(`input[name="yun_sect"][value="${yunVal}"]`);
    if (yunRadio) yunRadio.checked = true;
    updateAdvancedSummary();

    el.year.value = contact.year;
    el.month.value = contact.month;
    el.day.value = contact.day;
    el.hour.value = contact.hour;
    el.minute.value = contact.minute;
    setHourUnknown(contact.hour_known === false);

    const solarRadio = document.getElementById('calSolar');
    const lunarRadio = document.getElementById('calLunar');
    if (contact.mode === 'lunar') {
      if (lunarRadio) lunarRadio.checked = true;
      syncInputModeUI();
      await syncLeapMonthHint();
      el.leapCheckbox.checked = Boolean(contact.is_leap);
    } else {
      if (solarRadio) solarRadio.checked = true;
      el.leapCheckbox.checked = false;
      syncInputModeUI();
    }

    if (contact.mode === 'sizhu' && contact.sizhu_text) {
      if (el.revSizhuText) el.revSizhuText.value = contact.sizhu_text;
      const parts = contact.sizhu_text.trim().split(/\s+/);
      if (parts.length === 4) {
        if (el.revYearGz) el.revYearGz.value = parts[0];
        if (el.revMonthGz) el.revMonthGz.value = parts[1];
        if (el.revDayGz) el.revDayGz.value = parts[2];
        if (el.revHourGz) el.revHourGz.value = parts[3];
        refreshRevPicker();
      }
      if (el.reverseNoticeBanner && el.revNoticeText) {
        el.revNoticeText.textContent = `已由通讯录载入四柱「${contact.sizhu_text}」对应公历 ${contact.year}-${pad2(contact.month)}-${pad2(contact.day)} ${pad2(contact.hour)}:${pad2(contact.minute)}`;
        el.reverseNoticeBanner.hidden = false;
      }
    } else {
      hideReverseNotice();
    }

    closeContactsDrawer();
    // 从通讯录打开排盘仅回填并渲染，绝不触发自动保存/重复新增
    const ok = await doPaipan({ skipAutoSave: true });
    if (ok) {
      showToast(`已打开「${contact.name || '无名氏'}」的命盘`);
    }
  }

  async function saveContactEdits(contactId, nameVal, groupVal, noteVal) {
    const trimmedName = String(nameVal || '').trim();
    if (!trimmedName) {
      showToast('称呼不能为空');
      return;
    }
    try {
      const resp = await fetch(`/api/contacts/${encodeURIComponent(contactId)}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: trimmedName,
          group: String(groupVal || '').trim(),
          note: String(noteVal || '').trim(),
        }),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        showToast(data.error || '更新失败');
        return;
      }
      contactsState.editingId = null;
      await loadContacts();
      renderContactsList();
      showToast('已更新联系人信息');
    } catch {
      showToast('保存编辑失败，请重试');
    }
  }

  async function deleteContactById(contactId) {
    try {
      const resp = await fetch(`/api/contacts/${encodeURIComponent(contactId)}`, {
        method: 'DELETE',
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        showToast(data.error || '删除失败');
        return;
      }
      contactsState.confirmDeleteId = null;
      contactsState.expandedNotesContactIds.delete(contactId);
      if (contactsState.editingId === contactId) {
        contactsState.editingId = null;
      }
      syncChatBookmarkButtonsOnRemoval(contactId);
      await loadContacts();
      renderContactsList();
      showToast('已从通讯录删除');
    } catch {
      showToast('删除失败，请重试');
    }
  }

  async function summarizeContactNote(contactId, noteId) {
    if (contactsState.summarizingNoteIds.has(noteId)) return;
    contactsState.summarizingNoteIds.add(noteId);
    contactsState.noteErrors.delete(noteId);
    renderContactsList();

    try {
      const resp = await fetch(
        `/api/contacts/${encodeURIComponent(contactId)}/notes/${encodeURIComponent(noteId)}/summarize`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            base_url: aiState.baseUrl,
            model: aiState.model,
            api_key: aiState.apiKey,
            preset_id: aiState.presetId || '',
          }),
        }
      );
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.ok) {
        contactsState.noteErrors.set(noteId, data.error || `提取要点失败（HTTP ${resp.status}）`);
        renderContactsList();
        return;
      }
      contactsState.noteErrors.delete(noteId);
      if (data.note) {
        const contact = contactsState.list.find((c) => c.id === contactId);
        if (contact && Array.isArray(contact.notes)) {
          const idx = contact.notes.findIndex((n) => n.id === noteId);
          if (idx >= 0) contact.notes[idx] = data.note;
        }
      }
      await loadContacts();
      showToast('已提取核心要点');
    } catch {
      contactsState.noteErrors.set(noteId, '提取要点请求异常，请检查网络或稍后重试。');
    } finally {
      contactsState.summarizingNoteIds.delete(noteId);
      renderContactsList();
    }
  }

  async function deleteContactNote(contactId, noteId) {
    try {
      const resp = await fetch(
        `/api/contacts/${encodeURIComponent(contactId)}/notes/${encodeURIComponent(noteId)}`,
        { method: 'DELETE' }
      );
      if (!resp.ok && resp.status !== 404) {
        const data = await resp.json().catch(() => ({}));
        showToast(data.error || '删除收藏失败');
        return;
      }
      contactsState.confirmDeleteNoteKey = null;
      contactsState.expandedAnswerNoteIds.delete(noteId);
      contactsState.noteErrors.delete(noteId);
      syncChatBookmarkButtonsOnRemoval(contactId, noteId);
      await loadContacts();
      renderContactsList();
      showToast('已删除该条收藏');
    } catch {
      showToast('删除收藏失败，请重试');
    }
  }

  function formatNoteCopyText(note) {
    const parts = [];
    if (note.title) parts.push(`【${note.title}】`);
    if (Array.isArray(note.key_points) && note.key_points.length > 0) {
      parts.push('核心要点：');
      note.key_points.forEach((kp) => parts.push(`- ${kp}`));
      parts.push('');
    }
    if (note.question) parts.push(`提问：${note.question}`);
    if (note.answer) parts.push(note.answer);
    return parts.join('\n').trim();
  }

  function renderContactsList() {
    if (!el.contactsList) return;
    el.contactsList.textContent = '';

    const totalCount = contactsState.list.length;
    updateContactsBadge(totalCount);

    const filtered = filterContacts(contactsState.list, contactsState.query);
    if (filtered.length === 0) {
      const emptyBox = document.createElement('div');
      emptyBox.className = 'contacts-empty';

      const icon = document.createElement('div');
      icon.className = 'contacts-empty-icon';
      icon.setAttribute('aria-hidden', 'true');
      icon.textContent = totalCount === 0 ? '🪷' : '🔍';

      const msg = document.createElement('p');
      msg.className = 'contacts-empty-text';
      msg.textContent =
        totalCount === 0
          ? '暂无保存的命例。在排盘时勾选「保存到通讯录」，即可自动收藏。'
          : '未找到匹配的命例，请尝试其他关键词。';

      emptyBox.appendChild(icon);
      emptyBox.appendChild(msg);
      el.contactsList.appendChild(emptyBox);
      return;
    }

    const frag = document.createDocumentFragment();
    filtered.forEach((contact) => {
      const card = document.createElement('article');
      card.className = 'contact-card';
      card.dataset.contactId = contact.id;

      // 头部：称呼 + 性别 + 分组 + 更新时间
      const head = document.createElement('div');
      head.className = 'contact-card-head';

      const identity = document.createElement('div');
      identity.className = 'contact-card-identity';

      const nameEl = document.createElement('h3');
      nameEl.className = 'contact-card-name';
      nameEl.textContent = contact.name || '无名氏';
      identity.appendChild(nameEl);

      const genderPill = document.createElement('span');
      genderPill.className = `contact-gender-pill${contact.gender === 'female' ? ' is-female' : ''}`;
      genderPill.textContent = contact.gender === 'female' ? '坤造' : '乾造';
      identity.appendChild(genderPill);

      if (contact.group) {
        const groupPill = document.createElement('span');
        groupPill.className = 'contact-group-pill';
        groupPill.textContent = contact.group;
        identity.appendChild(groupPill);
      }

      const updatedEl = document.createElement('span');
      updatedEl.className = 'contact-updated';
      updatedEl.textContent = formatContactTime(contact.updated_at);

      head.appendChild(identity);
      head.appendChild(updatedEl);
      card.appendChild(head);

      // 生辰与四柱简览
      const meta = document.createElement('div');
      meta.className = 'contact-card-meta';

      const birthLine = document.createElement('div');
      birthLine.className = 'contact-birth-line';

      const modeTag = document.createElement('span');
      modeTag.className = 'contact-mode-tag';
      modeTag.textContent = formatContactModeLabel(contact.mode);
      birthLine.appendChild(modeTag);

      const birthText = document.createElement('span');
      birthText.textContent = formatContactBirthText(contact);
      birthLine.appendChild(birthText);
      meta.appendChild(birthLine);

      const pillarsText = contact.bazi_summary || contact.sizhu_text;
      if (pillarsText) {
        const baziLine = document.createElement('div');
        baziLine.className = 'contact-bazi-line';
        baziLine.textContent = `四柱：${pillarsText}`;
        meta.appendChild(baziLine);
      }
      card.appendChild(meta);

      // 备注（纯 textContent 渲染，防 XSS）
      if (contact.note) {
        const noteEl = document.createElement('div');
        noteEl.className = 'contact-note';
        noteEl.textContent = contact.note;
        card.appendChild(noteEl);
      }

      // 行内编辑表单
      if (contactsState.editingId === contact.id) {
        const form = document.createElement('div');
        form.className = 'contact-edit-form';

        const row = document.createElement('div');
        row.className = 'contact-edit-row';

        const nameField = document.createElement('div');
        nameField.className = 'contact-edit-field';
        const nameLbl = document.createElement('label');
        nameLbl.textContent = '称呼';
        const nameInput = document.createElement('input');
        nameInput.type = 'text';
        nameInput.className = 'soft-input contact-edit-input';
        nameInput.maxLength = 40;
        nameInput.value = contact.name || '';
        nameInput.dataset.role = 'edit-name';
        nameField.appendChild(nameLbl);
        nameField.appendChild(nameInput);

        const groupField = document.createElement('div');
        groupField.className = 'contact-edit-field';
        const groupLbl = document.createElement('label');
        groupLbl.textContent = '分组（如：家人 / 朋友 / 其他）';
        const groupInput = document.createElement('input');
        groupInput.type = 'text';
        groupInput.className = 'soft-input contact-edit-input';
        groupInput.maxLength = 30;
        groupInput.placeholder = '选填';
        groupInput.value = contact.group || '';
        groupInput.dataset.role = 'edit-group';
        groupField.appendChild(groupLbl);
        groupField.appendChild(groupInput);

        row.appendChild(nameField);
        row.appendChild(groupField);
        form.appendChild(row);

        const noteField = document.createElement('div');
        noteField.className = 'contact-edit-field';
        const noteLbl = document.createElement('label');
        noteLbl.textContent = '备注（最多 500 字）';
        const noteArea = document.createElement('textarea');
        noteArea.className = 'contact-edit-textarea';
        noteArea.maxLength = 500;
        noteArea.placeholder = '记录关系、背景或复盘要点…';
        noteArea.value = contact.note || '';
        noteArea.dataset.role = 'edit-note';
        noteField.appendChild(noteLbl);
        noteField.appendChild(noteArea);
        form.appendChild(noteField);

        const editBtns = document.createElement('div');
        editBtns.className = 'contact-edit-btns';

        const btnCancelEdit = document.createElement('button');
        btnCancelEdit.type = 'button';
        btnCancelEdit.className = 'contact-btn';
        btnCancelEdit.textContent = '取消';
        btnCancelEdit.addEventListener('click', () => {
          contactsState.editingId = null;
          renderContactsList();
        });

        const btnSaveEdit = document.createElement('button');
        btnSaveEdit.type = 'button';
        btnSaveEdit.className = 'contact-btn contact-btn-open';
        btnSaveEdit.textContent = '保存修改';
        btnSaveEdit.addEventListener('click', () => {
          saveContactEdits(contact.id, nameInput.value, groupInput.value, noteArea.value);
        });

        editBtns.appendChild(btnCancelEdit);
        editBtns.appendChild(btnSaveEdit);
        form.appendChild(editBtns);
        card.appendChild(form);
      }

      // 操作按钮栏
      const actions = document.createElement('div');
      actions.className = 'contact-card-actions';

      const leftGroup = document.createElement('div');
      leftGroup.className = 'contact-action-left';

      const btnOpen = document.createElement('button');
      btnOpen.type = 'button';
      btnOpen.className = 'contact-btn contact-btn-open';
      btnOpen.textContent = '打开排盘';
      btnOpen.addEventListener('click', () => openContactInChart(contact));
      leftGroup.appendChild(btnOpen);

      const btnEdit = document.createElement('button');
      btnEdit.type = 'button';
      btnEdit.className = 'contact-btn';
      btnEdit.textContent = contactsState.editingId === contact.id ? '收起编辑' : '编辑';
      btnEdit.addEventListener('click', () => {
        contactsState.confirmDeleteId = null;
        contactsState.editingId = contactsState.editingId === contact.id ? null : contact.id;
        renderContactsList();
      });
      leftGroup.appendChild(btnEdit);

      const contactNotes = Array.isArray(contact.notes) ? contact.notes : [];
      const notesCount = typeof contact.notes_count === 'number' ? contact.notes_count : contactNotes.length;
      const isNotesExpanded = contactsState.expandedNotesContactIds.has(contact.id) && notesCount > 0;

      if (notesCount > 0) {
        const btnNotes = document.createElement('button');
        btnNotes.type = 'button';
        btnNotes.className = `contact-btn contact-btn-notes${isNotesExpanded ? ' is-active' : ''}`;
        btnNotes.dataset.role = 'toggle-notes';
        btnNotes.setAttribute('aria-expanded', isNotesExpanded ? 'true' : 'false');
        btnNotes.textContent = `收藏 ${notesCount}`;
        btnNotes.addEventListener('click', () => {
          if (contactsState.expandedNotesContactIds.has(contact.id)) {
            contactsState.expandedNotesContactIds.delete(contact.id);
          } else {
            contactsState.expandedNotesContactIds.add(contact.id);
          }
          renderContactsList();
        });
        leftGroup.appendChild(btnNotes);
      } else {
        const noNotesTag = document.createElement('span');
        noNotesTag.className = 'contact-notes-muted';
        noNotesTag.textContent = '暂无收藏';
        leftGroup.appendChild(noNotesTag);
      }

      const rightGroup = document.createElement('div');
      rightGroup.className = 'contact-action-right';

      if (contactsState.confirmDeleteId === contact.id) {
        const btnCancelDel = document.createElement('button');
        btnCancelDel.type = 'button';
        btnCancelDel.className = 'contact-btn';
        btnCancelDel.textContent = '取消';
        btnCancelDel.addEventListener('click', () => {
          contactsState.confirmDeleteId = null;
          renderContactsList();
        });

        const btnConfirmDel = document.createElement('button');
        btnConfirmDel.type = 'button';
        btnConfirmDel.className = 'contact-btn contact-btn-confirm-delete';
        btnConfirmDel.textContent = '确认删除';
        btnConfirmDel.addEventListener('click', () => deleteContactById(contact.id));

        rightGroup.appendChild(btnCancelDel);
        rightGroup.appendChild(btnConfirmDel);
      } else {
        const btnDel = document.createElement('button');
        btnDel.type = 'button';
        btnDel.className = 'contact-btn contact-btn-delete';
        btnDel.textContent = '删除';
        btnDel.addEventListener('click', () => {
          contactsState.confirmDeleteId = contact.id;
          renderContactsList();
        });
        rightGroup.appendChild(btnDel);
      }

      actions.appendChild(leftGroup);
      actions.appendChild(rightGroup);
      card.appendChild(actions);

      // 已收藏 AI 解盘卡片列表（纯 DOM + textContent 渲染，严防 XSS）
      if (isNotesExpanded) {
        const notesPanel = document.createElement('div');
        notesPanel.className = 'contact-notes-panel';
        notesPanel.dataset.role = 'contact-notes-panel';

        contactNotes.forEach((noteItem) => {
          const noteCard = document.createElement('div');
          noteCard.className = 'contact-note-card';
          noteCard.dataset.noteId = noteItem.id;

          const noteHead = document.createElement('div');
          noteHead.className = 'contact-note-head';

          const noteTitle = document.createElement('div');
          noteTitle.className = 'contact-note-title';
          noteTitle.textContent = noteItem.title || 'AI 解盘收藏';
          noteHead.appendChild(noteTitle);

          const noteTime = document.createElement('span');
          noteTime.className = 'contact-note-time';
          const tsStr = formatContactTime(noteItem.created_at);
          noteTime.textContent = noteItem.model ? `${tsStr} · ${noteItem.model}` : tsStr;
          noteHead.appendChild(noteTime);

          noteCard.appendChild(noteHead);

          // 要点区
          const kpBox = document.createElement('div');
          kpBox.className = 'contact-note-kp-box';
          const keyPoints = Array.isArray(noteItem.key_points) ? noteItem.key_points : [];
          if (keyPoints.length > 0) {
            const kpLabel = document.createElement('div');
            kpLabel.className = 'contact-note-kp-label';
            kpLabel.textContent = '核心要点';
            kpBox.appendChild(kpLabel);

            const kpList = document.createElement('ul');
            kpList.className = 'contact-note-kp-list';
            kpList.dataset.role = 'note-key-points';
            keyPoints.forEach((pt) => {
              const li = document.createElement('li');
              li.textContent = pt;
              kpList.appendChild(li);
            });
            kpBox.appendChild(kpList);
          } else {
            const kpEmpty = document.createElement('div');
            kpEmpty.className = 'contact-note-kp-empty';
            kpEmpty.textContent = '尚未提取要点，可点击下方按钮浓缩干货，或直接展开原文';
            kpBox.appendChild(kpEmpty);
          }
          noteCard.appendChild(kpBox);

          // 内联错误提示（如无 Key 或网络错误）
          const errMsg = contactsState.noteErrors.get(noteItem.id);
          if (errMsg) {
            const errBox = document.createElement('div');
            errBox.className = 'contact-note-error';
            errBox.dataset.role = 'note-error';
            errBox.textContent = errMsg;
            noteCard.appendChild(errBox);
          }

          // 完整原文折叠区（默认折叠！）
          const isRawExpanded = contactsState.expandedAnswerNoteIds.has(noteItem.id);
          if (isRawExpanded) {
            const rawBox = document.createElement('div');
            rawBox.className = 'contact-note-raw';
            rawBox.dataset.role = 'note-raw-answer';

            if (noteItem.question) {
              const rawQ = document.createElement('div');
              rawQ.className = 'contact-note-raw-q';
              rawQ.textContent = `提问：${noteItem.question}`;
              rawBox.appendChild(rawQ);
            }

            const rawA = document.createElement('div');
            rawA.className = 'contact-note-raw-a';
            rawA.textContent = noteItem.answer || '';
            rawBox.appendChild(rawA);

            noteCard.appendChild(rawBox);
          }

          // 收藏卡片操作栏
          const noteActions = document.createElement('div');
          noteActions.className = 'contact-note-actions';

          const noteActLeft = document.createElement('div');
          noteActLeft.className = 'contact-note-act-left';

          const isSummarizing = contactsState.summarizingNoteIds.has(noteItem.id);
          const btnSummarize = document.createElement('button');
          btnSummarize.type = 'button';
          btnSummarize.className = 'contact-note-btn contact-note-btn-accent';
          btnSummarize.dataset.role = 'summarize-note';
          btnSummarize.disabled = isSummarizing;
          btnSummarize.textContent = isSummarizing
            ? '提取中…'
            : keyPoints.length > 0
              ? '重新提取要点'
              : '提取要点';
          btnSummarize.addEventListener('click', () => summarizeContactNote(contact.id, noteItem.id));
          noteActLeft.appendChild(btnSummarize);

          const btnToggleRaw = document.createElement('button');
          btnToggleRaw.type = 'button';
          btnToggleRaw.className = 'contact-note-btn';
          btnToggleRaw.dataset.role = 'toggle-raw-answer';
          btnToggleRaw.textContent = isRawExpanded ? '收起原文' : '展开原文';
          btnToggleRaw.addEventListener('click', () => {
            if (contactsState.expandedAnswerNoteIds.has(noteItem.id)) {
              contactsState.expandedAnswerNoteIds.delete(noteItem.id);
            } else {
              contactsState.expandedAnswerNoteIds.add(noteItem.id);
            }
            renderContactsList();
          });
          noteActLeft.appendChild(btnToggleRaw);

          const btnCopyNote = document.createElement('button');
          btnCopyNote.type = 'button';
          btnCopyNote.className = 'contact-note-btn';
          btnCopyNote.dataset.role = 'copy-note';
          btnCopyNote.textContent = '复制';
          btnCopyNote.addEventListener('click', async () => {
            try {
              await navigator.clipboard.writeText(formatNoteCopyText(noteItem));
              showToast('已复制收藏笔记');
            } catch {
              showToast('复制失败，请手动选中复制');
            }
          });
          noteActLeft.appendChild(btnCopyNote);

          const noteActRight = document.createElement('div');
          noteActRight.className = 'contact-note-act-right';

          const delKey = `${contact.id}:${noteItem.id}`;
          if (contactsState.confirmDeleteNoteKey === delKey) {
            const btnCancelNoteDel = document.createElement('button');
            btnCancelNoteDel.type = 'button';
            btnCancelNoteDel.className = 'contact-note-btn';
            btnCancelNoteDel.textContent = '取消';
            btnCancelNoteDel.addEventListener('click', () => {
              contactsState.confirmDeleteNoteKey = null;
              renderContactsList();
            });

            const btnConfirmNoteDel = document.createElement('button');
            btnConfirmNoteDel.type = 'button';
            btnConfirmNoteDel.className = 'contact-note-btn contact-note-btn-confirm-del';
            btnConfirmNoteDel.dataset.role = 'confirm-delete-note';
            btnConfirmNoteDel.textContent = '确认删除';
            btnConfirmNoteDel.addEventListener('click', () => deleteContactNote(contact.id, noteItem.id));

            noteActRight.appendChild(btnCancelNoteDel);
            noteActRight.appendChild(btnConfirmNoteDel);
          } else {
            const btnDelNote = document.createElement('button');
            btnDelNote.type = 'button';
            btnDelNote.className = 'contact-note-btn contact-note-btn-del';
            btnDelNote.dataset.role = 'delete-note';
            btnDelNote.textContent = '删除';
            btnDelNote.addEventListener('click', () => {
              contactsState.confirmDeleteNoteKey = delKey;
              renderContactsList();
            });
            noteActRight.appendChild(btnDelNote);
          }

          noteActions.appendChild(noteActLeft);
          noteActions.appendChild(noteActRight);
          noteCard.appendChild(noteActions);

          notesPanel.appendChild(noteCard);
        });

        card.appendChild(notesPanel);
      }

      frag.appendChild(card);
    });

    el.contactsList.appendChild(frag);
  }

  async function openContactsDrawer() {
    if (!el.contactsModal) return;
    contactsState.isOpen = true;
    contactsState.editingId = null;
    contactsState.confirmDeleteId = null;
    contactsState.confirmDeleteNoteKey = null;
    contactsState.expandedAnswerNoteIds.clear();
    el.contactsModal.hidden = false;
    document.body.classList.add('contacts-open');
    renderContactsList();
    await loadContacts();
    renderContactsList();
    if (el.contactsSearchInput) {
      el.contactsSearchInput.focus();
    }
  }

  function closeContactsDrawer() {
    if (!el.contactsModal) return;
    contactsState.isOpen = false;
    contactsState.editingId = null;
    contactsState.confirmDeleteId = null;
    contactsState.confirmDeleteNoteKey = null;
    el.contactsModal.hidden = true;
    document.body.classList.remove('contacts-open');
  }

  function initContacts() {
    // 默认严格不勾选，避免新开软件误存临时排盘
    if (el.saveToContacts) {
      el.saveToContacts.checked = false;
    }
    if (el.saveToContactsReverse) {
      el.saveToContactsReverse.checked = false;
    }

    if (el.saveToContacts && el.saveToContactsReverse) {
      el.saveToContacts.addEventListener('change', () => {
        el.saveToContactsReverse.checked = el.saveToContacts.checked;
      });
      el.saveToContactsReverse.addEventListener('change', () => {
        el.saveToContacts.checked = el.saveToContactsReverse.checked;
      });
    }

    if (el.btnOpenContacts) {
      el.btnOpenContacts.addEventListener('click', openContactsDrawer);
    }
    if (el.btnCloseContacts) {
      el.btnCloseContacts.addEventListener('click', closeContactsDrawer);
    }
    if (el.contactsModal) {
      el.contactsModal.addEventListener('click', (e) => {
        if (e.target === el.contactsModal) {
          closeContactsDrawer();
        }
      });
    }
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && contactsState.isOpen) {
        closeContactsDrawer();
      }
    });

    if (el.contactsSearchInput) {
      el.contactsSearchInput.addEventListener('input', () => {
        contactsState.query = el.contactsSearchInput.value;
        if (el.btnClearContactsSearch) {
          el.btnClearContactsSearch.hidden = !contactsState.query;
        }
        renderContactsList();
      });
    }
    if (el.btnClearContactsSearch) {
      el.btnClearContactsSearch.addEventListener('click', () => {
        contactsState.query = '';
        if (el.contactsSearchInput) {
          el.contactsSearchInput.value = '';
          el.contactsSearchInput.focus();
        }
        el.btnClearContactsSearch.hidden = true;
        renderContactsList();
      });
    }

    loadContacts();
  }


  // =========================================================================
  // 9. 出生时间滚动选择列表（年/月/日/时/分，可滚轮、触控、点选，也可直接打字）
  // =========================================================================
  function initDatePickers() {
    const specs = [
      { key: 'year', input: el.year, min: 1900, max: 2099, center: 1990, unit: '年' },
      { key: 'month', input: el.month, min: 1, max: 12, unit: '月' },
      { key: 'day', input: el.day, min: 1, max: 31, unit: '日' },
      { key: 'hour', input: el.hour, min: 0, max: 23, unit: '时' },
      { key: 'minute', input: el.minute, min: 0, max: 59, unit: '分' },
    ].filter((s) => s.input);
    if (!specs.length) return;

    const coarse = window.matchMedia && window.matchMedia('(pointer: coarse)').matches;
    const pop = document.createElement('div');
    pop.className = 'dt-pop';
    pop.hidden = true;
    pop.innerHTML = '<div class="dt-list" role="listbox" tabindex="-1"></div>' +
      (coarse ? '<button type="button" class="dt-kbd">键盘输入</button>' : '');
    document.body.appendChild(pop);
    const list = pop.querySelector('.dt-list');
    const kbdBtn = pop.querySelector('.dt-kbd');
    let cur = null;

    function maxFor(spec) {
      if (spec.key !== 'day') return spec.max;
      if (getSelectedRadio('cal_type') === 'lunar') return 30;
      const y = parseInt(el.year.value, 10);
      const m = parseInt(el.month.value, 10);
      if (!(m >= 1 && m <= 12)) return 31;
      if (m === 2) {
        if (!Number.isInteger(y)) return 29;
        return ((y % 4 === 0 && y % 100 !== 0) || y % 400 === 0) ? 29 : 28;
      }
      return [4, 6, 9, 11].includes(m) ? 30 : 31;
    }

    function curValue() {
      const v = parseInt(cur.input.value, 10);
      return Number.isInteger(v) ? v : null;
    }

    function markSelected(scroll) {
      const v = curValue();
      let hit = null;
      list.querySelectorAll('.dt-item').forEach((node) => {
        const on = v !== null && Number(node.dataset.v) === v;
        node.classList.toggle('is-on', on);
        node.setAttribute('aria-selected', on ? 'true' : 'false');
        if (on) hit = node;
      });
      if (!scroll) return;
      let target = hit;
      if (!target && cur.spec.center) target = list.querySelector(`.dt-item[data-v="${cur.spec.center}"]`);
      if (target) list.scrollTop = target.offsetTop - (list.clientHeight - target.offsetHeight) / 2;
      else list.scrollTop = 0;
    }

    function place() {
      if (!cur) return;
      const box = (cur.input.closest('.num-field') || cur.input).getBoundingClientRect();
      const w = Math.max(box.width, 92);
      pop.style.width = `${w}px`;
      const h = pop.offsetHeight;
      const below = window.innerHeight - box.bottom;
      const top = below >= h + 12 || below >= box.top ? box.bottom + 6 : box.top - h - 6;
      const left = Math.min(Math.max(8, box.left), Math.max(8, window.innerWidth - w - 8));
      pop.style.top = `${Math.max(8, top)}px`;
      pop.style.left = `${left}px`;
    }

    function openFor(spec) {
      if (spec.input.disabled || spec.input.readOnly) return;
      if (cur && cur.spec !== spec) closePop();
      cur = { spec, input: spec.input };
      const max = maxFor(spec);
      const parts = [];
      for (let n = spec.min; n <= max; n += 1) {
        parts.push(`<div class="dt-item" role="option" data-v="${n}">${n}${spec.unit}</div>`);
      }
      list.innerHTML = parts.join('');
      pop.hidden = false;
      spec.input.setAttribute('aria-expanded', 'true');
      place();
      markSelected(true);
    }

    function closePop() {
      if (!cur) return;
      cur.input.setAttribute('aria-expanded', 'false');
      if (coarse) cur.input.inputMode = 'none';
      cur = null;
      pop.hidden = true;
    }

    function commit(spec, n) {
      spec.input.value = String(n);
      spec.input.dispatchEvent(new Event('input', { bubbles: true }));
      spec.input.dispatchEvent(new Event('change', { bubbles: true }));
    }

    list.addEventListener('click', (e) => {
      const node = e.target.closest('.dt-item');
      if (!node || !cur) return;
      const { spec } = cur;
      commit(spec, Number(node.dataset.v));
      closePop();
    });
    pop.addEventListener('mousedown', (e) => {
      if (!e.target.closest('.dt-kbd')) e.preventDefault();
    });
    if (kbdBtn) {
      kbdBtn.addEventListener('click', () => {
        if (!cur) return;
        const { input } = cur;
        input.inputMode = 'numeric';
        input.blur();
        input.focus();
      });
    }

    specs.forEach((spec) => {
      const inp = spec.input;
      if (coarse) inp.inputMode = 'none';
      inp.addEventListener('focus', () => openFor(spec));
      inp.addEventListener('click', () => { if (!cur || cur.spec !== spec) openFor(spec); });
      inp.addEventListener('input', () => {
        const cleaned = inp.value.replace(/\D/g, '');
        if (cleaned !== inp.value) inp.value = cleaned;
        if (cur && cur.spec === spec) markSelected(true);
      });
      inp.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
          if (cur) { closePop(); e.stopPropagation(); }
          return;
        }
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
          e.preventDefault();
          if (!cur || cur.spec !== spec) openFor(spec);
          const max = maxFor(spec);
          let v = curValue();
          if (v === null) v = spec.center || spec.min;
          else v += e.key === 'ArrowDown' ? 1 : -1;
          v = Math.min(max, Math.max(spec.min, v));
          commit(spec, v);
          markSelected(true);
        } else if (e.key === 'Enter' && cur) {
          closePop();
        }
      });
      inp.addEventListener('change', () => { if (cur && cur.spec === spec) markSelected(false); });
    });

    document.addEventListener('pointerdown', (e) => {
      if (!cur) return;
      if (pop.contains(e.target) || cur.input === e.target) return;
      closePop();
    }, true);
    document.addEventListener('focusin', (e) => {
      if (!cur) return;
      if (pop.contains(e.target) || specs.some((s) => s.input === e.target)) return;
      closePop();
    });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && cur) closePop(); });
    window.addEventListener('resize', closePop);
    window.addEventListener('scroll', (e) => {
      if (!cur || pop.contains(e.target)) return;
      place();
    }, true);
    [el.hour, el.minute].forEach((inp) => {
      if (inp) inp.addEventListener('blur', () => {});
    });
    if (el.hourUnknown) el.hourUnknown.addEventListener('change', () => { if (el.hourUnknown.checked) closePop(); });
  }

  // =========================================================================
  // 10. 四柱反推点选（八列：年干/年支/月干/月支/日干/日支/时干/时支）
  // =========================================================================
  const REV_GAN = '甲乙丙丁戊己庚辛壬癸';
  const REV_ZHI = '子丑寅卯辰巳午未申酉戌亥';
  const REV_COLS = [
    { name: '年干', set: REV_GAN }, { name: '年支', set: REV_ZHI },
    { name: '月干', set: REV_GAN }, { name: '月支', set: REV_ZHI },
    { name: '日干', set: REV_GAN }, { name: '日支', set: REV_ZHI },
    { name: '时干', set: REV_GAN }, { name: '时支', set: REV_ZHI },
  ];
  const revSel = ['', '', '', '', '', '', '', ''];

  // 口径与后端 sizhu_reverse._validate_pillars 一致：
  // 阴阳配对；五虎遁(年干+月支→月干)；五鼠遁(日干+时支→时干，sect=2 子时另放行晚子时)
  function revExpectedMonthGan(yg, mz) {
    const start = ((REV_GAN.indexOf(yg) % 5) * 2 + 2) % 10;
    return REV_GAN[(start + ((REV_ZHI.indexOf(mz) - 2 + 12) % 12)) % 10];
  }

  function revExpectedHourGans(dg, hz, sect) {
    const zi = (REV_GAN.indexOf(dg) % 5) * 2;
    const out = [REV_GAN[(zi + REV_ZHI.indexOf(hz)) % 10]];
    if (hz === '子' && sect !== 1) out.push(REV_GAN[(zi + 2) % 10]);
    return out;
  }

  // 第 col 列能否选 ch：只由决定它的列限制（年支←年干，月干←年干+月支，日支←日干，时干←日干+时支）
  function revAllowed(sel, col, ch, sect) {
    const parity = (c) => (REV_GAN.indexOf(c) >= 0 ? REV_GAN.indexOf(c) : REV_ZHI.indexOf(c)) % 2;
    if (col === 1) return !sel[0] || parity(sel[0]) === parity(ch);
    if (col === 5) return !sel[4] || parity(sel[4]) === parity(ch);
    if (col === 2) {
      if (sel[0] && sel[3]) return revExpectedMonthGan(sel[0], sel[3]) === ch;
      return !sel[3] || parity(sel[3]) === parity(ch);
    }
    if (col === 6) {
      if (sel[4] && sel[7]) return revExpectedHourGans(sel[4], sel[7], sect).includes(ch);
      return !sel[7] || parity(sel[7]) === parity(ch);
    }
    return true;
  }

  // 改选决定列后，清掉与之冲突的被决定列（年支、月干、日支、时干）
  function revRepair(sel, sect, keepCol) {
    [1, 2, 5, 6].forEach((col) => {
      if (col !== keepCol && sel[col] && !revAllowed(sel, col, sel[col], sect)) sel[col] = '';
    });
  }

  function revClick(sel, col, ch, sect) {
    if (sel[col] === ch) {
      sel[col] = '';
      return true;
    }
    if (!revAllowed(sel, col, ch, sect)) return false;
    sel[col] = ch;
    revRepair(sel, sect, col);
    return true;
  }

  window.JZRevPicker = { allowed: revAllowed, click: revClick, repair: revRepair };

  function revSectNow() {
    return parseInt(getSelectedRadio('sect') || '2', 10) === 1 ? 1 : 2;
  }

  function revPillarInputs() {
    return [el.revYearGz, el.revMonthGz, el.revDayGz, el.revHourGz];
  }

  function renderRevPicker() {
    const grid = document.getElementById('revPickerGrid');
    if (!grid) return;
    const sect = revSectNow();
    grid.querySelectorAll('.rev-pick-cell').forEach((btn) => {
      const col = Number(btn.dataset.col);
      const ch = btn.dataset.ch;
      const on = revSel[col] === ch;
      const ok = on || revAllowed(revSel, col, ch, sect);
      btn.classList.toggle('is-on', on);
      btn.classList.toggle('is-off', !ok);
      btn.disabled = !ok;
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    const line = document.getElementById('revPickerLine');
    if (line) {
      const parts = [0, 2, 4, 6].map((i) => `${revSel[i] || '？'}${revSel[i + 1] || '？'}`);
      line.textContent = `所选八字：${parts.join(' ')}`;
      line.classList.toggle('is-full', revSel.every(Boolean));
    }
  }

  // 选择 → 文字框（只写完整的柱）
  function pushRevSelToInputs() {
    const pins = revPillarInputs();
    pins.forEach((inp, i) => {
      if (inp) inp.value = revSel[i * 2] && revSel[i * 2 + 1] ? revSel[i * 2] + revSel[i * 2 + 1] : '';
    });
    syncPasteFromPillars();
  }

  // 文字框 → 选择（粘贴、通讯录载入、反推回填后调用）
  function refreshRevPicker() {
    const pins = revPillarInputs();
    pins.forEach((inp, i) => {
      const v = inp ? inp.value.trim() : '';
      const g = v[0] && REV_GAN.includes(v[0]) ? v[0] : '';
      const z = v[1] && REV_ZHI.includes(v[1]) ? v[1] : '';
      revSel[i * 2] = g;
      revSel[i * 2 + 1] = z;
    });
    renderRevPicker();
  }

  function initRevPicker() {
    const grid = document.getElementById('revPickerGrid');
    if (!grid) return;
    grid.innerHTML = REV_COLS.map((c, col) => {
      const cells = c.set.split('').map((ch) => `<button type="button" class="rev-pick-cell" data-col="${col}" data-ch="${ch}" aria-pressed="false">${ch}</button>`).join('');
      return `<div class="rev-pick-col ${col % 2 === 0 ? 'is-gan' : 'is-zhi'}" data-col="${col}"><div class="rev-pick-head">${c.name}</div>${cells}</div>`;
    }).join('');
    grid.addEventListener('click', (e) => {
      const btn = e.target.closest('.rev-pick-cell');
      if (!btn || btn.disabled) return;
      if (revClick(revSel, Number(btn.dataset.col), btn.dataset.ch, revSectNow())) {
        renderRevPicker();
        pushRevSelToInputs();
      }
    });
    const clr = document.getElementById('revPickerClear');
    if (clr) {
      clr.addEventListener('click', () => {
        revSel.fill('');
        renderRevPicker();
        pushRevSelToInputs();
        if (el.revSizhuText) el.revSizhuText.value = '';
      });
    }
    document.querySelectorAll('input[name="sect"]').forEach((r) => {
      r.addEventListener('change', () => {
        revRepair(revSel, revSectNow(), -1);
        renderRevPicker();
        pushRevSelToInputs();
      });
    });
    refreshRevPicker();
  }

  document.addEventListener('DOMContentLoaded', () => {
    initMonetPondCanvas();
    bindEvents();
    initDatePickers();
    initRevPicker();
    bindAiEvents();
    bindTimeline();
    initContacts();
    updateAdvancedSummary();
    syncInputModeUI();
    initAiConfig();
    const wrap = document.getElementById('zwBoardWrap');
    if (wrap && typeof ResizeObserver !== 'undefined') {
      new ResizeObserver(() => {
        if (state.mode === 'ziwei') drawZiweiLines();
      }).observe(wrap);
    }
    updateCanvasVisibility();
  });
})();
