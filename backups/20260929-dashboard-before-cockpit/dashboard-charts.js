(() => {
  const source = document.getElementById('org-overview-data');
  if (!source) return;

  let rows;
  try {
    rows = JSON.parse(source.textContent);
  } catch (_) {
    return;
  }

  const palette = ['#165DFF', '#3B7CFF', '#63A0FF', '#2F54EB', '#5B8FF9', '#6E8DFF', '#8CA8FF', '#F59E0B'];
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const svgNS = 'http://www.w3.org/2000/svg';

  function formatValue(value, mode) {
    return mode === 'amount' ? `${(value / 10000).toFixed(1)} 万` : `${Math.round(value)} 个`;
  }

  function setLinkedState(index, active) {
    document.querySelectorAll(`[data-org-index="${index}"]`).forEach((card) => card.classList.toggle('is-chart-active', active));
    document.querySelectorAll(`[data-segment-index="${index}"]`).forEach((segment) => segment.classList.toggle('is-chart-active', active));
    document.querySelectorAll(`[data-bar-index="${index}"]`).forEach((bar) => bar.classList.toggle('is-chart-active', active));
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
      svg.append(circle);
      if (!reducedMotion) requestAnimationFrame(() => { circle.style.strokeDasharray = `${percent} ${100 - percent}`; });
      offset += percent;
    });

    const center = document.createElement('div');
    center.className = 'donut-center';
    center.innerHTML = `<strong>${mode === 'amount' ? (total / 10000).toFixed(1) : Math.round(total)}</strong><span>${mode === 'amount' ? '万元' : '个商机'}</span>`;
    mount.append(svg, center);
  }

  document.querySelectorAll('[data-dashboard-donut]').forEach(drawDonut);

  function drawBars(mount) {
    const amounts = rows.map((row) => Number(row.amount) || 0);
    const maxAmount = Math.max(...amounts, 1);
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
      if (!reducedMotion) requestAnimationFrame(() => { fill.style.width = `${percent}%`; });
    });
  }

  document.querySelectorAll('[data-dashboard-bars]').forEach(drawBars);

  if (reducedMotion) return;
  document.querySelectorAll('.dashboard-page .stat strong').forEach((node) => {
    if (node.textContent.includes('/')) return;
    const target = Number(node.dataset.value) || 0;
    if (!node.dataset.value) return;
    const duration = 850;
    const start = performance.now();
    const tick = (now) => {
      const progress = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      const value = target * eased;
      node.textContent = node.dataset.format === 'money' ? value.toFixed(1) : String(Math.round(value));
      if (progress < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
})();
