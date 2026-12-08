(() => {
  const timeNode = document.querySelector('[data-current-time]');
  if (timeNode) {
    const weekdays = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六'];
    const renderCurrentTime = () => {
      const now = new Date();
      const date = now.toLocaleDateString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit' }).replace(/\//g, '-');
      const time = now.toLocaleTimeString('zh-CN', { hour12: false });
      timeNode.textContent = `${date} ${weekdays[now.getDay()]} ${time}`;
      timeNode.setAttribute('datetime', now.toISOString());
    };
    renderCurrentTime();
    window.setInterval(renderCurrentTime, 1000);
  }

  const source = document.getElementById('org-overview-data');
  if (!source) return;

  let rows;
  try {
    rows = JSON.parse(source.textContent);
  } catch (_) {
    return;
  }
  let dashboardData = { global: {}, organizations: rows, trends: [], ai: {} };
  const dashboardDataSource = document.getElementById('dashboard-data');
  if (dashboardDataSource) {
    try {
      dashboardData = JSON.parse(dashboardDataSource.textContent);
    } catch (_) {
      dashboardData = { global: {}, organizations: rows, trends: [], ai: {} };
    }
  }

  const palette = ['#165DFF', '#3B7CFF', '#63A0FF', '#2F54EB', '#5B8FF9', '#6E8DFF', '#8CA8FF', '#F59E0B'];
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const svgNS = 'http://www.w3.org/2000/svg';

  const revealOnce = (target, callback, threshold = 0.12) => {
    if (!target || reducedMotion || !('IntersectionObserver' in window)) {
      callback();
      return;
    }
    const observer = new IntersectionObserver((entries) => {
      if (!entries.some((entry) => entry.isIntersecting)) return;
      observer.disconnect();
      callback();
    }, { threshold, rootMargin: '0px 0px -5% 0px' });
    observer.observe(target);
  };

  const revealTargets = Array.from(document.querySelectorAll('.cockpit-banner, .dashboard-showcase-tools, .cockpit-main-grid .cockpit-card, .ai-operations-card, .cockpit-stale-card'));
  if (!reducedMotion && revealTargets.length) {
    document.documentElement.classList.add('dashboard-motion-ready');
    revealTargets.forEach((card, index) => {
      card.style.setProperty('--reveal-delay', `${Math.min(index, 10) * 55}ms`);
      card.addEventListener('animationend', () => card.classList.add('motion-settled'), { once: true });
    });
    // Reveal the whole dashboard entrance sequence immediately. Waiting for an
    // intersection event left cards transparent on some Windows scale factors
    // until the user scrolled, even though their layout space was already visible.
    requestAnimationFrame(() => revealTargets.forEach((card) => card.classList.add('is-revealed')));
    // A safety net ensures content can never remain invisible if an animation
    // event is skipped by the browser or interrupted by a visibility change.
    window.setTimeout(() => revealTargets.forEach((card) => card.classList.add('motion-settled')), 1500);
  }

  const particleLayer = document.querySelector('[data-dashboard-particles]');
  if (particleLayer) {
    const particleCount = reducedMotion ? 6 : 18;
    for (let index = 0; index < particleCount; index += 1) {
      const particle = document.createElement('i');
      particle.style.setProperty('--particle-x', `${7 + (index * 47) % 88}%`);
      particle.style.setProperty('--particle-y', `${12 + (index * 31) % 74}%`);
      particle.style.setProperty('--particle-delay', `${-(index % 8) * 0.7}s`);
      particle.style.setProperty('--particle-duration', `${5.5 + (index % 5) * 0.8}s`);
      particleLayer.append(particle);
    }
  }

  const mascot = document.querySelector('.cockpit-brand-lockup>img');
  const banner = document.querySelector('.cockpit-banner');
  if (banner && mascot && !reducedMotion) {
    banner.addEventListener('pointermove', (event) => {
      const bounds = banner.getBoundingClientRect();
      const rotateY = ((event.clientX - bounds.left) / bounds.width - 0.5) * 8;
      const rotateX = -((event.clientY - bounds.top) / bounds.height - 0.5) * 6;
      mascot.style.setProperty('--mascot-rx', `${rotateX.toFixed(2)}deg`);
      mascot.style.setProperty('--mascot-ry', `${rotateY.toFixed(2)}deg`);
    });
    banner.addEventListener('pointerleave', () => {
      mascot.style.setProperty('--mascot-rx', '0deg');
      mascot.style.setProperty('--mascot-ry', '0deg');
    });
  }

  const mapZoom = document.querySelector('[data-map-zoom]');
  const mapCanvas = mapZoom?.querySelector('[data-map-canvas]');
  if (mapZoom && mapCanvas) {
    const zoomIn = mapZoom.querySelector('[data-map-zoom-in]');
    const zoomOut = mapZoom.querySelector('[data-map-zoom-out]');
    const zoomReset = mapZoom.querySelector('[data-map-zoom-reset]');
    const zoomLevel = mapZoom.querySelector('[data-map-zoom-level]');
    const minScale = 1;
    const maxScale = 2.5;
    const zoomStep = 0.2;
    let scale = minScale;
    let originX = 50;
    let originY = 50;

    const clamp = (value, minimum, maximum) => Math.min(maximum, Math.max(minimum, value));
    const renderMapZoom = () => {
      mapCanvas.style.setProperty('--map-scale', scale.toFixed(2));
      mapCanvas.style.setProperty('--map-origin-x', `${originX.toFixed(1)}%`);
      mapCanvas.style.setProperty('--map-origin-y', `${originY.toFixed(1)}%`);
      mapZoom.classList.toggle('is-zoomed', scale > minScale);
      if (zoomLevel) zoomLevel.textContent = `${Math.round(scale * 100)}%`;
      if (zoomOut) zoomOut.disabled = scale <= minScale;
      if (zoomIn) zoomIn.disabled = scale >= maxScale;
      if (zoomReset) zoomReset.disabled = scale <= minScale;
    };
    const setScale = (nextScale, nextOriginX = originX, nextOriginY = originY) => {
      scale = clamp(Number(nextScale.toFixed(2)), minScale, maxScale);
      originX = clamp(nextOriginX, 4, 96);
      originY = clamp(nextOriginY, 4, 96);
      renderMapZoom();
    };
    const resetMapZoom = () => {
      originX = 50;
      originY = 50;
      setScale(minScale, originX, originY);
    };

    mapZoom.addEventListener('wheel', (event) => {
      const direction = event.deltaY < 0 ? 1 : -1;
      const nextScale = clamp(scale + direction * zoomStep, minScale, maxScale);
      if (nextScale === scale) return;
      event.preventDefault();
      const bounds = mapZoom.getBoundingClientRect();
      const pointerX = (event.clientX - bounds.left) / bounds.width * 100;
      const pointerY = (event.clientY - bounds.top) / bounds.height * 100;
      setScale(nextScale, pointerX, pointerY);
    }, { passive: false });

    zoomIn?.addEventListener('click', () => setScale(scale + zoomStep, 50, 50));
    zoomOut?.addEventListener('click', () => setScale(scale - zoomStep));
    zoomReset?.addEventListener('click', resetMapZoom);
    mapZoom.addEventListener('dblclick', (event) => {
      if (event.target.closest('.map-zoom-controls')) return;
      resetMapZoom();
    });
    mapZoom.addEventListener('keydown', (event) => {
      if (event.target.closest('.map-zoom-controls')) return;
      if (event.key === '+' || event.key === '=') {
        event.preventDefault();
        setScale(scale + zoomStep, 50, 50);
      } else if (event.key === '-') {
        event.preventDefault();
        setScale(scale - zoomStep);
      } else if (event.key === '0' || event.key === 'Escape') {
        event.preventDefault();
        resetMapZoom();
      }
    });
    renderMapZoom();
  }

  const rowsByName = new Map(rows.map((row) => [row.name, row]));
  const regionClassNames = {
    'r-liyang': '溧阳市', 'r-jintan': '金坛区', 'r-wujin': '武进区',
    'r-xinbei': '新北区', 'r-tianning': '天宁区', 'r-zhonglou': '钟楼区',
    'r-jingkai': '经开区',
  };
  const markerPositions = {
    '溧阳市': [240, 660], '金坛区': [356, 342], '武进区': [707, 468],
    '新北区': [687, 130], '天宁区': [841, 246], '钟楼区': [651, 278],
    '经开区': [874, 355],
  };
  let selectedOrganization = '';
  document.querySelectorAll('[data-map-org]').forEach((node) => {
    const row = rowsByName.get(node.dataset.mapOrg);
    node.textContent = `${Math.round(Number(row?.total) || 0)}个`;
  });

  const legend = document.querySelector('[data-org-legend]');
  if (legend) {
    const total = rows.reduce((sum, row) => sum + (Number(row.total) || 0), 0);
    rows.forEach((row, index) => {
      const item = document.createElement('div');
      item.dataset.orgIndex = String(index);
      item.dataset.dashboardOrgFilter = row.name;
      item.tabIndex = 0;
      item.setAttribute('role', 'button');
      item.setAttribute('aria-label', `筛选${row.name}数据`);
      const dot = document.createElement('i');
      const name = document.createElement('span');
      const value = document.createElement('b');
      dot.style.backgroundColor = palette[index % palette.length];
      name.textContent = row.name;
      value.textContent = `${total ? Math.round((Number(row.total) || 0) / total * 100) : 0}%`;
      item.append(dot, name, value);
      item.addEventListener('click', () => applyDashboardFilter(selectedOrganization === row.name ? '' : row.name));
      item.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        event.preventDefault();
        applyDashboardFilter(selectedOrganization === row.name ? '' : row.name);
      });
      legend.append(item);
    });
  }

  function formatValue(value, mode) {
    return mode === 'amount' ? `${(value / 10000).toFixed(1)} 万` : `${Math.round(value)} 个`;
  }

  function setLinkedState(index, active) {
    document.querySelectorAll(`[data-org-index="${index}"]`).forEach((card) => card.classList.toggle('is-chart-active', active));
    document.querySelectorAll(`[data-segment-index="${index}"]`).forEach((segment) => segment.classList.toggle('is-chart-active', active));
    document.querySelectorAll(`[data-bar-index="${index}"]`).forEach((bar) => bar.classList.toggle('is-chart-active', active));
  }

  function animateTextValue(node, target, format = 'integer') {
    if (!node) return;
    if (reducedMotion) {
      node.textContent = format === 'money' ? Number(target).toFixed(1) : String(Math.round(target));
      return;
    }
    const startValue = Number(String(node.textContent).replace(/[^0-9.-]/g, '')) || 0;
    const started = performance.now();
    const tick = (now) => {
      const progress = Math.min((now - started) / 520, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      const value = startValue + (target - startValue) * eased;
      node.textContent = format === 'money' ? value.toFixed(1) : String(Math.round(value));
      if (progress < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }

  function applyDashboardFilter(name = '') {
    selectedOrganization = name;
    const current = name ? rowsByName.get(name) : dashboardData.global;
    if (!current) return;
    const state = document.querySelector('[data-map-filter-state]');
    const reset = document.querySelector('[data-map-filter-reset]');
    if (state) state.textContent = name ? `${name}经营视图` : '全市热力视图';
    if (reset) reset.hidden = !name;
    document.querySelector('.cockpit-page')?.classList.toggle('has-org-filter', Boolean(name));
    document.querySelectorAll('[data-dashboard-org-filter]').forEach((node) => node.classList.toggle('is-filter-selected', node.dataset.dashboardOrgFilter === name));
    document.querySelectorAll('.map-region').forEach((node) => node.classList.toggle('is-map-selected', node.dataset.organization === name));
    document.querySelector('[data-strategy-unit]')?.classList.toggle('is-map-selected', name === '战客中心');

    const totalCard = document.querySelector('[data-kpi="total"]');
    const amountCard = document.querySelector('[data-kpi="amount"]');
    const newCard = document.querySelector('[data-kpi="new"]');
    const statusCard = document.querySelector('[data-kpi="status"]');
    animateTextValue(totalCard?.querySelector('strong'), Number(current.total) || 0);
    animateTextValue(amountCard?.querySelector('strong'), (Number(current.amount) || 0) / 10000, 'money');
    animateTextValue(newCard?.querySelector('strong'), Number(current.new_total) || 0);
    if (newCard?.querySelector('small')) newCard.querySelector('small').textContent = `${((Number(current.new_amount) || 0) / 10000).toFixed(1)} 万元`;
    if (statusCard?.querySelector('strong')) statusCard.querySelector('strong').textContent = `${Math.round(Number(current.active) || 0)} / ${Math.round(Number(current.signed) || 0)}`;

    ['.cockpit-missing-card', '.cockpit-activity-card'].forEach((selector) => {
      const card = document.querySelector(selector);
      if (!card) return;
      const filterRows = Array.from(card.querySelectorAll('[data-dashboard-org]'));
      filterRows.forEach((row) => { row.hidden = Boolean(name && row.dataset.dashboardOrg !== name); });
      let empty = card.querySelector('.dashboard-filter-empty');
      const visibleCount = filterRows.filter((row) => !row.hidden).length;
      if (!empty) {
        empty = document.createElement('div');
        empty.className = 'cockpit-empty dashboard-filter-empty';
        card.append(empty);
      }
      empty.textContent = `${name}暂无对应数据`;
      empty.hidden = !name || visibleCount > 0;
    });
    document.querySelectorAll('.completion-row').forEach((row) => {
      const rowName = row.querySelector('b')?.textContent.trim();
      row.hidden = Boolean(name && rowName !== name);
    });

    document.querySelectorAll('[data-segment-index]').forEach((node) => {
      const row = rows[Number(node.dataset.segmentIndex)];
      node.classList.toggle('is-chart-selected', Boolean(name && row?.name === name));
      node.classList.toggle('is-chart-muted', Boolean(name && row?.name !== name));
    });
    const donutCenter = document.querySelector('.donut-center');
    if (donutCenter) donutCenter.innerHTML = `<strong>${Math.round(Number(current.total) || 0)}</strong><span>${name || '个商机'}</span>`;
    document.querySelectorAll('[data-dashboard-trend]').forEach((mount) => {
      mount.innerHTML = '';
      drawTrend(mount, name);
    });
    const aiAnswer = document.querySelector('[data-ai-answer]');
    if (name && aiAnswer) {
      aiAnswer.textContent = `${name}共有${current.total || 0}条有效商机，预计金额${((current.amount || 0) / 10000).toFixed(1)}万元，其中${current.active || 0}条跟进中、${current.signed || 0}条已签约；本周新增${current.new_total || 0}条，${current.stale || 0}条连续两周未更新。`;
    } else if (aiAnswer) {
      aiAnswer.textContent = dashboardData.ai?.summary || '';
    }
  }

  document.querySelector('[data-map-filter-reset]')?.addEventListener('click', () => applyDashboardFilter(''));

  const mapTooltip = document.querySelector('[data-map-tooltip]');
  const mapMarkerLayer = document.querySelector('[data-map-markers]');
  const maxAmount = Math.max(...rows.map((row) => Number(row.amount) || 0), 1);
  document.querySelectorAll('.map-region').forEach((region) => {
    const className = Object.keys(regionClassNames).find((key) => region.classList.contains(key));
    const name = regionClassNames[className];
    const row = rowsByName.get(name) || {};
    const index = rows.findIndex((candidate) => candidate.name === name);
    const intensity = Math.max(0.18, Math.sqrt((Number(row.amount) || 0) / maxAmount));
    region.dataset.organization = name;
    region.dataset.orgIndex = String(index);
    region.style.setProperty('--heat-fill', `hsl(${216 - intensity * 5} 78% ${86 - intensity * 33}%)`);
    region.setAttribute('tabindex', '0');
    region.setAttribute('role', 'button');
    region.setAttribute('aria-label', `${name}：${row.total || 0}条商机，预计金额${((row.amount || 0) / 10000).toFixed(1)}万元`);
    const showTooltip = (event) => {
      if (!mapTooltip) return;
      mapTooltip.innerHTML = `<strong>${name}</strong><span>商机 ${row.total || 0} 条 · 金额 ${((row.amount || 0) / 10000).toFixed(1)} 万</span><span>已签约 ${row.signed || 0} 条 · 两周未更新 ${row.stale || 0} 条</span><small>点击筛选首页数据</small>`;
      const bounds = mapZoom.getBoundingClientRect();
      const x = event.clientX ? event.clientX - bounds.left : bounds.width / 2;
      const y = event.clientY ? event.clientY - bounds.top : bounds.height / 2;
      mapTooltip.style.left = `${Math.min(Math.max(x + 14, 12), bounds.width - 205)}px`;
      mapTooltip.style.top = `${Math.min(Math.max(y - 28, 12), bounds.height - 108)}px`;
      mapTooltip.classList.add('is-visible');
      setLinkedState(index, true);
    };
    const hideTooltip = () => {
      mapTooltip?.classList.remove('is-visible');
      setLinkedState(index, false);
    };
    region.addEventListener('pointerenter', showTooltip);
    region.addEventListener('pointermove', showTooltip);
    region.addEventListener('pointerleave', hideTooltip);
    region.addEventListener('focus', showTooltip);
    region.addEventListener('blur', hideTooltip);
    region.addEventListener('click', () => applyDashboardFilter(selectedOrganization === name ? '' : name));
    region.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      event.preventDefault();
      applyDashboardFilter(selectedOrganization === name ? '' : name);
    });

    const position = markerPositions[name];
    if (mapMarkerLayer && position && (Number(row.new_total) || Number(row.signed))) {
      if (Number(row.new_total)) {
        const pulse = document.createElementNS(svgNS, 'circle');
        pulse.setAttribute('cx', position[0]); pulse.setAttribute('cy', position[1]); pulse.setAttribute('r', '13');
        pulse.classList.add('map-live-pulse');
        mapMarkerLayer.append(pulse);
      }
      if (Number(row.signed)) {
        const star = document.createElementNS(svgNS, 'text');
        star.setAttribute('x', position[0] + 18); star.setAttribute('y', position[1] - 12);
        star.classList.add('map-signed-star'); star.textContent = '★';
        mapMarkerLayer.append(star);
      }
    }
  });

  const strategyUnit = document.querySelector('[data-strategy-unit]');
  if (strategyUnit) {
    const strategyRow = rowsByName.get('战客中心') || {};
    strategyUnit.dataset.dashboardOrgFilter = '战客中心';
    strategyUnit.addEventListener('click', () => applyDashboardFilter(selectedOrganization === '战客中心' ? '' : '战客中心'));
    strategyUnit.title = `战客中心：${strategyRow.total || 0}条商机，预计金额${((strategyRow.amount || 0) / 10000).toFixed(1)}万元`;
  }

  function drawDonut(mount) {
    const mode = mount.dataset.dashboardDonut;
    const values = rows.map((row) => Number(mode === 'amount' ? row.amount : row.total) || 0);
    const total = values.reduce((sum, value) => sum + value, 0);
    const svg = document.createElementNS(svgNS, 'svg');
    svg.setAttribute('viewBox', '0 0 160 160');
    svg.setAttribute('aria-hidden', 'true');
    svg.classList.add('donut-svg');

    const track = document.createElementNS(svgNS, 'circle');
    track.setAttribute('cx', '80');
    track.setAttribute('cy', '80');
    track.setAttribute('r', '58');
    track.setAttribute('pathLength', '100');
    track.classList.add('donut-track');
    svg.append(track);

    let offset = 0;
    const segments = [];
    values.forEach((value, index) => {
      if (!value || !total) return;
      const percent = value / total * 100;
      const circle = document.createElementNS(svgNS, 'circle');
      circle.setAttribute('cx', '80');
      circle.setAttribute('cy', '80');
      circle.setAttribute('r', '58');
      circle.setAttribute('pathLength', '100');
      circle.setAttribute('stroke', palette[index % palette.length]);
      circle.setAttribute('stroke-dashoffset', String(-offset));
      circle.setAttribute('data-segment-index', String(index));
      circle.setAttribute('tabindex', '0');
      circle.setAttribute('aria-label', `${rows[index].name}：${formatValue(value, mode)}，占比${Math.round(percent)}%`);
      circle.classList.add('donut-segment');
      circle.style.strokeDasharray = reducedMotion ? `${percent} ${100 - percent}` : '0 100';
      const activate = () => setLinkedState(index, true);
      const deactivate = () => setLinkedState(index, false);
      circle.addEventListener('mouseenter', activate);
      circle.addEventListener('mouseleave', deactivate);
      circle.addEventListener('focus', activate);
      circle.addEventListener('blur', deactivate);
      circle.addEventListener('click', () => applyDashboardFilter(selectedOrganization === rows[index].name ? '' : rows[index].name));
      circle.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        event.preventDefault();
        applyDashboardFilter(selectedOrganization === rows[index].name ? '' : rows[index].name);
      });
      svg.append(circle);
      segments.push({ circle, percent });
      offset += percent;
    });

    const center = document.createElement('div');
    center.className = 'donut-center';
    center.innerHTML = `<strong>${mode === 'amount' ? (total / 10000).toFixed(1) : Math.round(total)}</strong><span>${mode === 'amount' ? '万元' : '个商机'}</span>`;
    mount.append(svg, center);
    revealOnce(mount, () => {
      segments.forEach(({ circle, percent }, index) => {
        window.setTimeout(() => {
          circle.style.strokeDasharray = `${percent} ${100 - percent}`;
        }, reducedMotion ? 0 : index * 70);
      });
    }, 0.25);
  }

  document.querySelectorAll('[data-dashboard-donut]').forEach(drawDonut);

  function drawBars(mount) {
    const amounts = rows.map((row) => Number(row.amount) || 0);
    const maxAmount = Math.max(...amounts, 1);
    const fills = [];
    rows.forEach((row, index) => {
      const amount = amounts[index];
      const percent = Math.max(amount > 0 ? 3 : 0, amount / maxAmount * 100);
      const item = document.createElement('div');
      item.className = `amount-bar-row${row.name === '战客中心' ? ' is-key-account' : ''}`;
      item.dataset.barIndex = String(index);
      item.tabIndex = 0;
      item.setAttribute('aria-label', `${row.name}：${Math.round(Number(row.total) || 0)}个商机，预计金额${(amount / 10000).toFixed(1)}万元`);

      const label = document.createElement('div');
      label.className = 'amount-bar-label';
      const name = document.createElement('b');
      const dot = document.createElement('i');
      dot.style.backgroundColor = row.name === '战客中心' ? '#F59E0B' : palette[index % palette.length];
      name.append(dot, document.createTextNode(row.name));
      const count = document.createElement('span');
      count.textContent = `${Math.round(Number(row.total) || 0)} 个商机`;
      label.append(name, count);

      const track = document.createElement('div');
      track.className = 'amount-bar-track';
      const fill = document.createElement('i');
      fill.style.backgroundColor = row.name === '战客中心' ? '#F59E0B' : '#165DFF';
      fill.style.width = reducedMotion ? `${percent}%` : '0%';
      track.append(fill);

      const value = document.createElement('strong');
      value.textContent = `${(amount / 10000).toFixed(1)} 万`;
      item.append(label, track, value);
      const activate = () => setLinkedState(index, true);
      const deactivate = () => setLinkedState(index, false);
      item.addEventListener('mouseenter', activate);
      item.addEventListener('mouseleave', deactivate);
      item.addEventListener('focus', activate);
      item.addEventListener('blur', deactivate);
      mount.append(item);
      fills.push({ fill, percent });
    });
    revealOnce(mount, () => {
      fills.forEach(({ fill, percent }, index) => {
        window.setTimeout(() => { fill.style.width = `${percent}%`; }, reducedMotion ? 0 : index * 55);
      });
    }, 0.2);
  }

  document.querySelectorAll('[data-dashboard-bars]').forEach(drawBars);

  function drawTrend(mount, organizationName = '') {
    const trendSource = document.getElementById('trend-data');
    if (!trendSource) return;
    let trendRows;
    try {
      trendRows = JSON.parse(trendSource.textContent);
    } catch (_) {
      return;
    }
    if (!Array.isArray(trendRows) || !trendRows.length) return;

    const width = 390;
    const height = 190;
    const margin = { top: 19, right: 18, bottom: 26, left: 24 };
    const chartWidth = width - margin.left - margin.right;
    const chartHeight = height - margin.top - margin.bottom;
    const counts = trendRows.map((row) => Number(organizationName ? row.organizations?.[organizationName]?.total : row.total) || 0);
    const amounts = trendRows.map((row) => (Number(organizationName ? row.organizations?.[organizationName]?.amount : row.amount) || 0) / 10000);
    const maxCount = Math.max(...counts, 1);
    const maxAmount = Math.max(...amounts, 1);
    const step = chartWidth / trendRows.length;
    const barWidth = Math.min(24, step * 0.48);
    const svg = document.createElementNS(svgNS, 'svg');
    svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
    svg.classList.add('trend-svg');

    for (let index = 0; index <= 4; index += 1) {
      const y = margin.top + chartHeight / 4 * index;
      const line = document.createElementNS(svgNS, 'line');
      line.setAttribute('x1', margin.left);
      line.setAttribute('x2', width - margin.right);
      line.setAttribute('y1', y);
      line.setAttribute('y2', y);
      line.classList.add('trend-grid');
      svg.append(line);
    }

    const points = [];
    const bars = [];
    const valueLabels = [];
    trendRows.forEach((row, index) => {
      const x = margin.left + step * index + step / 2;
      const count = counts[index];
      const barHeight = count / maxCount * (chartHeight - 8);
      const rect = document.createElementNS(svgNS, 'rect');
      rect.setAttribute('x', x - barWidth / 2);
      rect.setAttribute('y', reducedMotion ? margin.top + chartHeight - barHeight : margin.top + chartHeight);
      rect.setAttribute('width', barWidth);
      rect.setAttribute('height', reducedMotion ? barHeight : 0);
      rect.setAttribute('rx', '2');
      rect.classList.add('trend-bar');
      const barTitle = document.createElementNS(svgNS, 'title');
      barTitle.textContent = `${trendRows[index].label}：新增${count}条，预计金额${amounts[index].toFixed(1)}万元`;
      rect.append(barTitle);
      svg.append(rect);
      bars.push({ rect, barHeight });

      const value = document.createElementNS(svgNS, 'text');
      value.setAttribute('x', x);
      value.setAttribute('y', Math.max(12, margin.top + chartHeight - barHeight - 5));
      value.classList.add('trend-value');
      if (!reducedMotion) value.style.opacity = '0';
      value.textContent = String(count);
      svg.append(value);
      valueLabels.push(value);

      const label = document.createElementNS(svgNS, 'text');
      label.setAttribute('x', x);
      label.setAttribute('y', height - 7);
      label.setAttribute('text-anchor', 'middle');
      label.classList.add('trend-axis');
      label.textContent = row.label;
      svg.append(label);
      points.push([x, margin.top + chartHeight - amounts[index] / maxAmount * (chartHeight - 8)]);
    });

    const path = document.createElementNS(svgNS, 'path');
    path.setAttribute('d', points.map((point, index) => `${index ? 'L' : 'M'}${point[0]} ${point[1]}`).join(' '));
    path.setAttribute('pathLength', '1');
    path.classList.add('trend-line');
    if (!reducedMotion) {
      path.style.strokeDasharray = '1';
      path.style.strokeDashoffset = '1';
    }
    svg.append(path);
    const pointNodes = [];
    points.forEach(([x, y]) => {
      const point = document.createElementNS(svgNS, 'circle');
      point.setAttribute('cx', x);
      point.setAttribute('cy', y);
      point.setAttribute('r', '3');
      point.classList.add('trend-point');
      const pointTitle = document.createElementNS(svgNS, 'title');
      pointTitle.textContent = `${trendRows[pointNodes.length].label}：预计金额${amounts[pointNodes.length].toFixed(1)}万元`;
      point.append(pointTitle);
      if (!reducedMotion) point.style.opacity = '0';
      svg.append(point);
      pointNodes.push(point);
    });
    mount.append(svg);
    revealOnce(mount, () => {
      requestAnimationFrame(() => {
        bars.forEach(({ rect, barHeight }, index) => {
          rect.style.transitionDelay = `${index * 55}ms`;
          rect.setAttribute('height', barHeight);
          rect.setAttribute('y', margin.top + chartHeight - barHeight);
        });
        path.style.strokeDashoffset = '0';
        pointNodes.forEach((point, index) => {
          point.style.transitionDelay = `${250 + index * 55}ms`;
          point.style.opacity = '1';
        });
        valueLabels.forEach((value, index) => {
          value.style.transitionDelay = `${120 + index * 55}ms`;
          value.style.opacity = '1';
        });
      });
    }, 0.18);
  }

  document.querySelectorAll('[data-dashboard-trend]').forEach((mount) => drawTrend(mount));

  let permissionToastTimer;
  const showPermissionToast = () => {
    let toast = document.querySelector('.dashboard-permission-toast');
    if (!toast) {
      toast = document.createElement('div');
      toast.className = 'dashboard-permission-toast';
      toast.setAttribute('role', 'alert');
      toast.setAttribute('aria-live', 'assertive');
      toast.innerHTML = '<span aria-hidden="true">🔒</span><div><strong>无法查看商机明细</strong><p>非本区县/网格商机，不支持查看明细。</p></div><button type="button" aria-label="关闭提示">×</button>';
      toast.querySelector('button').addEventListener('click', () => toast.classList.remove('is-visible'));
      document.body.append(toast);
    }
    window.clearTimeout(permissionToastTimer);
    toast.classList.remove('is-visible');
    requestAnimationFrame(() => toast.classList.add('is-visible'));
    permissionToastTimer = window.setTimeout(() => toast.classList.remove('is-visible'), 3800);
  };

  document.addEventListener('click', (event) => {
    const restricted = event.target.closest('[data-restricted-opportunity]');
    if (!restricted) return;
    event.preventDefault();
    showPermissionToast();
  });

  let operationToastTimer;
  const showOperationToast = (title, detail = '', tone = 'info') => {
    let toast = document.querySelector('.dashboard-operation-toast');
    if (!toast) {
      toast = document.createElement('div');
      toast.className = 'dashboard-operation-toast';
      toast.setAttribute('role', 'status');
      toast.setAttribute('aria-live', 'polite');
      toast.innerHTML = '<i></i><div><strong></strong><p></p></div>';
      document.body.append(toast);
    }
    toast.dataset.tone = tone;
    toast.querySelector('strong').textContent = title;
    toast.querySelector('p').textContent = detail;
    window.clearTimeout(operationToastTimer);
    toast.classList.remove('is-visible');
    requestAnimationFrame(() => toast.classList.add('is-visible'));
    operationToastTimer = window.setTimeout(() => toast.classList.remove('is-visible'), 3200);
  };

  document.querySelectorAll('[data-ledger-url]').forEach((card) => {
    const openLedger = () => {
      const row = selectedOrganization ? rowsByName.get(selectedOrganization) : null;
      const url = new URL(card.dataset.ledgerUrl, window.location.origin);
      if (row?.code) url.searchParams.set('org', row.code);
      window.location.href = url.toString();
    };
    card.addEventListener('click', openLedger);
    card.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      event.preventDefault();
      openLedger();
    });
  });

  const aiAnswer = document.querySelector('[data-ai-answer]');
  let aiTypingFrame;
  const typeAiAnswer = (text) => {
    if (!aiAnswer) return;
    cancelAnimationFrame(aiTypingFrame);
    if (reducedMotion) {
      aiAnswer.textContent = text;
      return;
    }
    aiAnswer.textContent = '';
    const characters = Array.from(text);
    const started = performance.now();
    const duration = Math.min(1500, Math.max(520, characters.length * 16));
    const render = (now) => {
      const count = Math.max(1, Math.ceil(characters.length * Math.min((now - started) / duration, 1)));
      aiAnswer.textContent = characters.slice(0, count).join('');
      if (count < characters.length) aiTypingFrame = requestAnimationFrame(render);
    };
    aiTypingFrame = requestAnimationFrame(render);
  };
  document.querySelectorAll('[data-ai-question]').forEach((button) => {
    button.addEventListener('click', () => {
      document.querySelectorAll('[data-ai-question]').forEach((item) => item.classList.toggle('is-active', item === button));
      const answer = dashboardData.ai?.[button.dataset.aiQuestion] || '当前没有可供分析的数据。';
      typeAiAnswer(answer);
    });
  });

  const fullscreenButton = document.querySelector('[data-dashboard-fullscreen]');
  let presentationFallback = false;
  const syncFullscreenButton = () => {
    const active = Boolean(document.fullscreenElement) || presentationFallback;
    document.body.classList.toggle('dashboard-presentation-mode', active);
    if (fullscreenButton) fullscreenButton.innerHTML = active ? '<span aria-hidden="true">↙</span> 退出大屏' : '<span aria-hidden="true">⛶</span> 进入大屏';
  };
  fullscreenButton?.addEventListener('click', async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch (_) {
      presentationFallback = !presentationFallback;
    }
    syncFullscreenButton();
  });
  document.addEventListener('fullscreenchange', syncFullscreenButton);

  document.querySelector('[data-dashboard-print]')?.addEventListener('click', () => {
    showOperationToast('正在生成经营简报', '请在打印窗口中选择“另存为PDF”');
    window.setTimeout(() => window.print(), 260);
  });
  document.querySelector('[data-dashboard-refresh]')?.addEventListener('click', (event) => {
    event.currentTarget.classList.add('is-refreshing');
    showOperationToast('数据已更新', '正在重新绘制指标、地图和趋势图', 'success');
    window.setTimeout(() => window.location.reload(), 650);
  });

  let demoTimers = [];
  const stopDemo = () => {
    demoTimers.forEach(window.clearTimeout);
    demoTimers = [];
    document.querySelectorAll('.is-demo-focus').forEach((node) => node.classList.remove('is-demo-focus'));
    document.querySelector('[data-dashboard-demo]')?.classList.remove('is-running');
  };
  document.querySelector('[data-dashboard-demo]')?.addEventListener('click', (event) => {
    if (event.currentTarget.classList.contains('is-running')) {
      stopDemo();
      showOperationToast('演示已暂停', '可再次点击“开始演示”重新播放');
      return;
    }
    stopDemo();
    event.currentTarget.classList.add('is-running');
    const sequence = ['经营总览', '区县地图', '风险预警', '商机详情', 'AI分析'];
    sequence.forEach((label, index) => {
      const timer = window.setTimeout(() => {
        document.querySelectorAll('.is-demo-focus').forEach((node) => node.classList.remove('is-demo-focus'));
        const target = document.querySelector(`[data-demo-step="${label}"]`);
        target?.classList.add('is-demo-focus');
        target?.scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'center' });
        showOperationToast(`演示 ${index + 1}/${sequence.length} · ${label}`, index === sequence.length - 1 ? 'AI经营洞察已基于实时数据生成' : '正在展示平台核心能力');
        if (label === '区县地图') {
          const focusRow = [...rows].sort((left, right) => Number(right.amount) - Number(left.amount))[0];
          if (focusRow) applyDashboardFilter(focusRow.name);
        }
        if (label === 'AI分析') typeAiAnswer(dashboardData.ai?.brief || dashboardData.ai?.summary || '');
        if (index === sequence.length - 1) demoTimers.push(window.setTimeout(stopDemo, 2600));
      }, index * 2200);
      demoTimers.push(timer);
    });
  });

  if (!sessionStorage.getItem('dashboard-live-notices')) {
    const latestItems = Array.from(document.querySelectorAll('.cockpit-activity-card [data-dashboard-org]')).slice(0, 3);
    latestItems.forEach((item, index) => {
      demoTimers.push(window.setTimeout(() => {
        const title = item.querySelector('span')?.textContent.trim() || '商机动态已更新';
        const organization = item.dataset.dashboardOrg || '全市';
        showOperationToast('最新商机动态', `${organization} · ${title}`, 'success');
      }, 1300 + index * 3600));
    });
    sessionStorage.setItem('dashboard-live-notices', '1');
  }

  if (reducedMotion) return;
  const animateKpis = () => {
    document.querySelectorAll('.cockpit-kpis article[data-count-to]').forEach((card) => {
      const node = card.querySelector('strong');
      const target = Number(card.dataset.countTo) || 0;
      const duration = 900;
      const start = performance.now();
      node.textContent = card.dataset.countFormat === 'money' ? '0.0' : '0';
      const tick = (now) => {
        const progress = Math.max(0, Math.min((now - start) / duration, 1));
        const eased = 1 - Math.pow(1 - progress, 3);
        const value = target * eased;
        node.textContent = card.dataset.countFormat === 'money' ? value.toFixed(1) : String(Math.round(value));
        if (progress < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    });
    document.querySelectorAll('.cockpit-kpis article[data-count-left]').forEach((card) => {
      const node = card.querySelector('strong');
      const left = Number(card.dataset.countLeft) || 0;
      const right = Number(card.dataset.countRight) || 0;
      const duration = 900;
      const start = performance.now();
      node.textContent = '0 / 0';
      const tick = (now) => {
        const progress = Math.max(0, Math.min((now - start) / duration, 1));
        const eased = 1 - Math.pow(1 - progress, 3);
        node.textContent = `${Math.round(left * eased)} / ${Math.round(right * eased)}`;
        if (progress < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    });
  };
  revealOnce(document.querySelector('.cockpit-metrics'), animateKpis, 0.2);
  document.querySelectorAll('.dashboard-page .stat strong').forEach((node) => {
    if (node.textContent.includes('/')) return;
    const target = Number(node.dataset.value) || 0;
    if (!node.dataset.value) return;
    const duration = 850;
    const start = performance.now();
    const tick = (now) => {
      const progress = Math.max(0, Math.min((now - start) / duration, 1));
      const eased = 1 - Math.pow(1 - progress, 3);
      const value = target * eased;
      node.textContent = node.dataset.format === 'money' ? value.toFixed(1) : String(Math.round(value));
      if (progress < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
})();
