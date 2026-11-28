(() => {
  const tracks = ['quality', 'tool'];
  const charts = {bars: '总分', line: '折线图', stats: '分类图'};
  const series = ['#7ac1ff', '#5fd6c6', '#f3bc7d', '#c5afff', '#f499b0', '#c3d988'];
  const labels = {quality: '模型质量', tool: 'tool-eval-bench'};
  const statusNames = {finished: '已完成', awaiting_judge: '待裁判', failed: '运行失败', running: '运行中', interrupted: '已中断'};
  const selected = new Set();
  let archiveRows = [], max = series.length, loaded = false, archiveRequest = 0;
  let compareRequest = 0, activeTrack = 'quality', runSignature, compareData;
  let historyMode = 'runs', repeats;

  const name = row => row.label || row.model_id || row.run_id;
  const available = value => Number.isFinite(value);
  const fmt = (value, track) => available(value) ? track === 'quality' ? value.toFixed(2) : String(value) : '—';
  const scoreText = (value, track) => `${fmt(value, track)}${available(value) && track === 'tool' ? '%' : ''}`;
  const status = track => statusNames[track.status] || track.status || '状态未知';
  const viewUrl = (keys, track, chart) => '#compare?' + new URLSearchParams([
    ...keys.map(key => ['run', key]), ...(track ? [['view', track]] : []), ...(chart ? [['chart', chart]] : [])
  ]);
  const reportLink = row => row.quality?.report
    ? `<a class="archive-link" href="${esc(row.quality.report)}" target="_blank" rel="noopener">质量报告 <span aria-hidden="true">↗</span></a>` : '';
  const toolLink = row => row.tool
    ? `<a class="archive-link" href="${esc(viewUrl([row.key], 'tool'))}">工具详情 <span aria-hidden="true">→</span></a>` : '';
  function dateText(value) {
    if (!value) return '';
    const date = new Date(value);
    return Number.isNaN(+date) ? value : new Intl.DateTimeFormat('zh-CN', {
      dateStyle: 'medium', timeStyle: 'short'
    }).format(date);
  }
  function coverage(track, kind) {
    if (!track) return '无记录';
    if (kind === 'quality' && available(track.scored) && available(track.total)) {
      const notes = [track.pending ? `${track.pending} 未评分` : '', track.errors ? `${track.errors} 出错` : ''].filter(Boolean);
      return `${track.scored}/${track.total} 题已评分${notes.length ? ' · ' + notes.join(' · ') : ''}`;
    }
    if (kind === 'tool' && available(track.total)) return `${track.total} 个场景`;
    return '暂无覆盖数据';
  }
  function scopeLabel(track, kind) {
    if (!track) return '未找到对应评测';
    return [track.suite, coverage(track, kind), !available(track.score) || track.status !== 'finished' ? status(track) : ''].filter(Boolean).join(' · ');
  }
  function archiveMetric(row, track) {
    const result = row[track];
    return `<div class="archive-metric" role="group" aria-label="${labels[track]}"><span class="mobile-metric" aria-hidden="true">${labels[track]}</span>
      <strong>${scoreText(result?.score, track)}</strong><small>${esc(scopeLabel(result, track))}</small></div>`;
  }
  function syncSelection() {
    for (const input of $('historyList').querySelectorAll('input[type=checkbox]')) {
      input.checked = selected.has(input.value);
      input.disabled = !input.checked && selected.size >= max;
      input.closest('.archive-run').classList.toggle('is-selected', input.checked);
    }
    $('selectionCount').textContent = `已选 ${selected.size} 条`;
    $('selectionHint').textContent = selected.size >= max ? `已达 ${max} 条上限` : `每次可对比 2–${max} 条记录`;
    $('clearSelection').disabled = !selected.size;
    $('generateComparison').disabled = selected.size < 2;
  }
  function renderArchive() {
    const term = $('searchRuns').value.trim().toLowerCase();
    const visible = archiveRows.filter(row => [row.label, row.model_id, row.run_id].some(v => String(v ?? '').toLowerCase().includes(term)));
    $('historyList').innerHTML = visible.length ? `
      <div class="archive-list" aria-label="评测记录">
        <div class="archive-head archive-grid" aria-hidden="true"><span></span><span>评测记录 · ${visible.length}</span><span>质量分 / 100</span><span>工具得分（%）</span><span>报告</span></div>
        ${visible.map(row => `<article class="archive-run archive-grid">
          <input type="checkbox" value="${esc(row.key)}" aria-label="选择 ${esc(name(row))} · ${esc(row.run_id)}">
          <div class="run-name"><b>${esc(name(row))}</b><small class="run-id">${esc(row.run_id)}</small>
            <small>${esc(dateText(row.started_at))}</small></div>
          ${archiveMetric(row, 'quality')}${archiveMetric(row, 'tool')}
          <div class="archive-reports">${reportLink(row)}${toolLink(row)}</div>
        </article>`).join('')}
      </div>` : `<div class="archive-empty" role="status">${archiveRows.length ? '没有匹配的评测记录。试试模型名或运行 ID。' : '暂无评测记录。运行质量评测或 tool-eval-bench 后，结果会出现在这里。'}</div>`;
    syncSelection();
  }
  function repeatRun(run, track, reason = '') {
    const link = run.report && track === 'quality' ? run.report : viewUrl([run.key], track);
    return `<li><div><a class="archive-link" href="${esc(link)}">${esc(run.run_id)}</a>
      <small>${esc([run.label, dateText(run.started_at), run.suite].filter(Boolean).join(' · '))}</small></div>
      <span>${esc([scoreText(run.score, track), reason].filter(Boolean).join(' · '))}</span></li>`;
  }
  function repeatTrack(group, track) {
    const number = value => value.toFixed(2) + (track === 'tool' ? '%' : '');
    const cohorts = group[track];
    return `<div class="repeat-track"><h3>${labels[track]}</h3>${cohorts.length ? cohorts.map((cohort, index) => {
      const label = cohorts.length > 1 ? ` · 口径 ${index + 1}` : '';
      const stats = cohort.n === 1 ? `单轮 ${number(cohort.min)} · n=1`
        : `均值 ${number(cohort.mean)} · ${number(cohort.min)}–${number(cohort.max)} · n=${cohort.n}`;
      return `<details><summary><span>${esc(cohort.suite || '未知套件')}${label}</span><strong>${stats}</strong></summary>
        <ol class="repeat-runs">${cohort.runs.map(run => repeatRun(run, track)).join('')}</ol></details>`;
    }).join('') : '<p class="compare-note">暂无可汇总记录</p>'}</div>`;
  }
  function renderRepeats() {
    const node = $('repeatList');
    if (!repeats) {
      node.innerHTML = '<p class="archive-empty">当前页面服务未提供复测汇总，请重启新版 Web 服务后刷新。</p>';
      return;
    }
    const term = $('searchRuns').value.trim().toLowerCase();
    const matched = (...values) => values.some(value => String(value ?? '').toLowerCase().includes(term));
    const groups = repeats.groups.filter(group => matched(...Object.values(group.spec),
      ...tracks.flatMap(track => group[track].flatMap(cohort => cohort.runs.map(run => run.run_id))),
      ...group.excluded.map(run => run.run_id)));
    const unknown = repeats.unassigned.filter(run => matched(run.label, run.run_id, run.model_id));
    const specValues = {weights: '权重', draft: 'Draft', backend: '后端', template: '模板', sampling: '采样', environment: '环境', model_aliases: '已确认 API 别名'};
    node.innerHTML = `<p class="compare-note">仅汇总经确认的同规格、同口径完结评测。质量和工具分开统计；范围为最低–最高，n 为纳入的运行数。</p>
      ${groups.map(group => `<section class="repeat-group"><h2>${esc(group.spec.label)}</h2>
        <p class="repeat-meta">${esc(group.spec.id)} · ${esc(group.spec.model_id)}</p>
        <details class="repeat-spec"><summary>规格详情</summary><dl>${Object.entries(specValues).filter(([key]) => group.spec[key]).map(([key, label]) => `<dt>${label}</dt><dd>${esc(group.spec[key])}</dd>`).join('')}</dl></details>
        <div class="repeat-tracks">${tracks.map(track => repeatTrack(group, track)).join('')}</div>
        ${group.excluded.length ? `<details class="repeat-excluded"><summary>未纳入统计 · ${group.excluded.length} 条</summary><ul class="repeat-runs">${group.excluded.map(run => repeatRun(run, run.track, run.reason === 'unknown_protocol' ? '口径缺失' : status(run))).join('')}</ul></details>` : ''}
      </section>`).join('') || '<p class="archive-empty">没有匹配的已确认规格。使用 <code>scripts/mark_repeat.py</code> 确认旧记录，或在新运行时传入 <code>--repeat-spec</code>。</p>'}
      ${unknown.length ? `<details class="repeat-excluded"><summary>待确认规格 · ${unknown.length} 条评测</summary><ul class="repeat-runs">${unknown.map(run => repeatRun(run, run.track, `${labels[run.track]} · ${status(run)}`)).join('')}</ul></details>` : ''}`;
  }
  function setHistoryMode(mode) {
    historyMode = mode;
    const isRepeat = mode === 'repeats';
    $('historyRuns').setAttribute('aria-pressed', !isRepeat);
    $('historyRepeats').setAttribute('aria-pressed', isRepeat);
    $('historyList').hidden = isRepeat;
    $('repeatList').hidden = !isRepeat;
    $('history').querySelector('.archive-selection').hidden = isRepeat;
    if (loaded && isRepeat) renderRepeats();
  }
  async function loadArchive() {
    const request = ++archiveRequest;
    $('refreshHistory').disabled = true;
    const lists = [$('historyList'), $('repeatList')];
    for (const list of lists) {
      list.setAttribute('aria-busy', 'true');
      if (!loaded) list.innerHTML = '<div class="archive-empty" role="status">正在加载历史记录…</div>';
    }
    try {
      const data = await api('/api/archive');
      if (request !== archiveRequest) return;
      archiveRows = data.runs;
      repeats = data.repeats;
      max = data.max_compare;
      loaded = true;
      const keys = new Set(archiveRows.map(row => row.key));
      for (const key of selected) if (!keys.has(key)) selected.delete(key);
      renderArchive();
      if (historyMode === 'repeats') renderRepeats();
    } catch (error) {
      if (request === archiveRequest) {
        loaded = false;
        for (const list of lists) list.innerHTML = `<div class="archive-empty" role="alert">无法读取历史记录：${esc(error.message)}。请点击「刷新历史」重试。</div>`;
      }
    } finally {
      if (request === archiveRequest) {
        $('refreshHistory').disabled = false;
        for (const list of lists) list.setAttribute('aria-busy', 'false');
      }
    }
  }

  function arrangeComparison(rows, track) {
    const groups = new Map();
    for (const row of rows) {
      const spec = row[track]?.repeat_spec;
      // Only an explicit spec assignment (including approved near matches) joins rows.
      const key = spec ? JSON.stringify(Object.keys(spec).sort().map(key => [key, spec[key]])) : row.key;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(row);
    }
    return [...groups.values()].flatMap((group, color) => {
      const ordered = [...group].sort((a, b) => (Date.parse(a.started_at) || 0) - (Date.parse(b.started_at) || 0));
      return ordered.map((row, index) => ({...row, visual: {
        color: series[color], size: group.length, round: index + 1
      }}));
    });
  }
  const visualStyle = row => `--series:${row.visual.color}`;
  const repeatClass = row => row.visual.size > 1 ? ' is-repeat' : '';
  const repeatText = row => row.visual.size > 1 ? `同组复测 ${row.visual.round}/${row.visual.size}` : '';
  const repeatCue = row => row.visual.size > 1 ? `<span class="repeat-cue">${repeatText(row)}</span>` : '';
  const groupNote = rows => rows.some(row => row.visual.size > 1) ? ' 同组复测共用颜色。' : '';
  function marker(row) {
    return `<span class="series-marker" style="${visualStyle(row)}" aria-hidden="true"></span>`;
  }
  function comparable(result, baseline) {
    return available(result?.score) && available(baseline?.score) && result.status === 'finished'
      && baseline.status === 'finished' && result.scope && result.scope === baseline.scope;
  }
  function difference(result, baseline, isBaseline, track) {
    if (isBaseline && available(result?.score)) return '<span class="delta">基准</span>';
    if (!comparable(result, baseline)) return available(result?.score) ? '<span class="delta">不可比</span>' : '';
    const diff = Number((result.score - baseline.score).toFixed(2));
    const sign = diff > 0 ? '+' : diff < 0 ? '−' : '';
    return `<span class="delta ${diff > 0 ? 'higher' : diff < 0 ? 'lower' : ''}">${sign}${fmt(Math.abs(diff), track)} ${track === 'quality' ? '分' : '百分点'}</span>`;
  }
  function trackMeta(result, track) {
    if (track !== 'tool' || !result) return '';
    return [result.version && `v${result.version}`, available(result.trials) && `${result.trials} 轮`, result.rating,
      available(result.warning_count) && `${result.warning_count} 条安全警告`,
      available(result.elapsed_seconds) && `${Math.round(result.elapsed_seconds)} 秒`].filter(Boolean).join(' · ');
  }
  function categoryNote(item, track) {
    if (!item) return '无数据';
    if (track === 'quality') return available(item.scored) && available(item.total) ? `${item.scored}/${item.total} 题` : '';
    if (![item.passed, item.partial, item.failed].every(available)) return '';
    return `${item.passed} 过 / ${item.partial} 部分 / ${item.failed} 失败`;
  }
  function categoryData(rows, track) {
    const categoryMap = new Map();
    const indexed = rows.map(row => new Map((row[track]?.categories ?? []).map(cat => {
      if (!categoryMap.has(cat.id)) categoryMap.set(cat.id, cat.label);
      return [cat.id, cat];
    })));
    return {categoryMap, indexed};
  }
  function categoryMatrix(rows, track) {
    const {categoryMap, indexed} = categoryData(rows, track);
    if (!categoryMap.size) return '';
    return `<section class="compare-matrix" aria-labelledby="matrixTitle">
      <h2 id="matrixTitle" tabindex="-1">分类明细</h2>
      <p class="compare-note">同一行查看各记录的表现。数字旁标明评分覆盖${track === 'tool' ? '（通过 / 部分通过 / 失败）' : '；未评完的分类分仅反映已评分题目'}。</p>
      ${rows.length > 1 ? '<p class="compare-note matrix-hint">左右滑动表格，查看更多记录。</p>' : ''}
      <div class="matrix-scroll" tabindex="0" role="region" aria-label="分类得分表，可横向滚动">
        <table class="matrix-table"><thead><tr><th scope="col">能力维度</th>
          ${rows.map(row => `<th scope="col" class="${repeatClass(row)}" style="${visualStyle(row)}">${marker(row)} ${esc(name(row))}<small class="run-id">${esc(row.run_id)}</small>${repeatCue(row)}</th>`).join('')}
        </tr></thead><tbody>
        ${[...categoryMap].map(([id, label]) => `<tr><th scope="row">${esc(label)}</th>
          ${indexed.map((categories, i) => {
            const row = rows[i];
            const item = categories.get(id);
            const value = item?.score;
            const level = available(value) ? (value >= 95 ? 3 : value >= 80 ? 2 : 1) : 0;
            return `<td class="${repeatClass(row)}" style="${visualStyle(row)}"><div class="heat heat-${level}"><strong>${scoreText(value, track)}</strong><small>${categoryNote(item, track)}</small></div></td>`;
          }).join('')}</tr>`).join('')}
        </tbody></table>
      </div>
    </section>`;
  }
  function chartKey(rows, caption = () => '', interactive = false) {
    const repeated = label => rows.filter(({row}) => name(row) === label).length > 1;
    return `<ul class="chart-key" aria-label="记录图例">${rows.map(({row, index}) => {
      const label = name(row);
      const secondary = [repeatText(row), repeated(label) ? row.run_id : '', caption(row)].filter(Boolean).join(' · ');
      const content = `<span class="chart-index" aria-hidden="true">${index + 1}</span>
        <span><b>${esc(label)}</b>${secondary ? `<small>${esc(secondary)}</small>` : ''}</span>`;
      return `<li class="${repeatClass(row)}" style="${visualStyle(row)}">${interactive
        ? `<button type="button" data-profile-focus="${index}" aria-pressed="false">${content}</button>` : content}</li>`;
    }).join('')}</ul>`;
  }
  const chartRows = rows => rows.map((row, index) => ({row, index}));
  function timeline(rows, track) {
    const ordered = chartRows(rows).map(entry => ({...entry, time: Date.parse(entry.row.started_at)}))
      .filter(entry => available(entry.time)).sort((a, b) => a.time - b.time || a.index - b.index);
    const scores = ordered.map(({row}) => row[track]?.score).filter(available);
    if (scores.length === 0) return '<p class="archive-empty">没有同时包含运行时间和最终得分的记录，无法绘制折线图。</p>';
    const shortDate = new Intl.DateTimeFormat('zh-CN', {month: 'numeric', day: 'numeric'});
    const low = Math.min(...scores), high = Math.max(...scores);
    const step = Math.max(2, Math.ceil((high - low + 4) / 20) * 5);
    const end = Math.min(100, Math.ceil((high + 1) / step) * step);
    const start = Math.max(0, Math.min(Math.floor((low - 1) / step) * step, end - 3 * step));
    const ticks = [];
    for (let value = start; value < end; value += step) ticks.push(value);
    ticks.push(end);
    const x = i => ordered.length === 1 ? 50 : 6 + 88 * i / (ordered.length - 1);
    const y = value => 100 * (end - value) / (end - start);
    const segments = ordered.slice(1).map(({row}, offset) => {
      const previous = ordered[offset].row[track];
      const current = row[track];
      return comparable(current, previous) ? `<line x1="${x(offset)}" y1="${y(previous.score)}" x2="${x(offset + 1)}" y2="${y(current.score)}" vector-effect="non-scaling-stroke"/>` : '';
    }).join('');
    return `<section class="score-panel chart-panel" aria-labelledby="lineTitle">
      <div class="score-heading"><h2 id="lineTitle">总分折线图</h2><p class="compare-note">记录按开始时间排序、等距排列。纵轴 ${start}–${end}${track === 'tool' ? '%' : ' 分'}；仅同范围、同评分口径的相邻记录连线。</p></div>
      <div class="timeline-frame${ordered.length > 4 ? ' dense' : ''}"><div class="timeline-axis" aria-hidden="true">${ticks.map(value => `<span style="--y:${y(value)}%">${value}</span>`).join('')}</div>
        <div class="timeline-plot">${ticks.map(value => `<i class="timeline-guide" style="--y:${y(value)}%" aria-hidden="true"></i>`).join('')}
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${segments}</svg>
        ${ordered.map(({row, index, time}, i) => {
          const score = row[track]?.score;
          const position = `--x:${x(i)}%;${visualStyle(row)}`;
          const description = `${name(row)} · ${dateText(row.started_at)} · ${available(score) ? scoreText(score, track) : '无最终得分'}`;
          return `${available(score) ? `<button type="button" class="timeline-point" data-point="${esc(description)}" title="${esc(description)}" aria-label="${esc(description)}" style="${position};--y:${y(score)}%"><span aria-hidden="true">${scoreText(score, track)}</span></button>` : ''}<span class="timeline-index" style="${position}" title="${esc(description)}" aria-hidden="true"><span class="chart-index">${index + 1}</span><span>${esc(shortDate.format(time))}</span></span>`;
        }).join('')}</div>
      </div>
      <p class="timeline-readout" aria-live="polite">点选得分节点，查看记录名称与时间。${ordered.length < rows.length ? `另有 ${rows.length - ordered.length} 条记录缺少时间，未绘制。` : ''}</p>
      ${chartKey(ordered, row => available(row[track]?.score) ? scoreText(row[track].score, track) : '无最终得分')}
    </section>`;
  }
  function categoryChart(rows, track) {
    const {categoryMap, indexed} = categoryData(rows, track);
    const metrics = [...categoryMap];
    const scores = indexed.map(categories => metrics.map(([id]) => categories.get(id)?.score));
    const plotted = scores.flat().filter(available);
    if (!plotted.length) return '<p class="archive-empty">暂无分类得分。</p>';
    // Fit the observed minimum without reserving empty headroom below it.
    const span = Math.max(4, 100 - Math.min(...plotted));
    const step = [1, 2, 5, 10, 20, 25].find(tick => tick * 7 >= span);
    const start = Math.max(0, 100 - step * Math.ceil(span / step));
    const ticks = [];
    for (let tick = 100; tick >= start; tick -= step) ticks.push(tick);
    const x = index => (index + .5) * 100 / metrics.length;
    const y = value => 100 * (100 - value) / (100 - start);
    const first = metrics.findIndex((_, index) => scores.some(row => available(row[index])));
    const percentage = value => available(value) ? `${fmt(value, track)}%` : '—';
    const traces = scores.map((values, run) => {
      const trace = values.map((value, index) => available(value)
        ? `${available(values[index - 1]) ? 'L' : 'M'} ${x(index)} ${y(value)}` : '').join(' ');
      const points = values.map((value, index) => available(value)
        ? `<i class="profile-point" style="left:${x(index)}%;top:${y(value)}%"></i>` : '').join('');
      const {color, round} = rows[run].visual;
      return {trace, points, color, dash: round > 1 ? (round % 2 === 0 ? '5 3' : '2 3') : ''};
    });
    return `<section class="score-panel chart-panel profile-panel ${track === 'tool' ? 'profile-long' : ''}" aria-labelledby="categoryChartTitle" style="--metrics:${metrics.length}">
      <div class="score-heading"><h2 id="categoryChartTitle">分类得分折线图</h2><p class="compare-note">每条线代表一条评测记录。纵轴按实际得分缩放（${start}–100%），缺分处断开。点选指标列看分数，点选图例突出曲线。${groupNote(rows)}</p></div>
      ${chartKey(chartRows(rows), undefined, true)}
      ${metrics.length > 6 ? '<p class="profile-scroll-hint">指标较多时可左右滑动图表。</p>' : ''}
      <div class="profile-frame">
        <div class="profile-y" aria-hidden="true">${ticks.map(tick => `<span style="top:${y(tick)}%">${tick}%</span>`).join('')}</div>
        <div class="profile-scroll" tabindex="0" role="region" aria-label="分类折线图，指标可横向滚动">
          <div class="profile-canvas">
            <div class="profile-plot" aria-hidden="true">
              ${ticks.map(tick => `<i class="timeline-guide" style="--y:${y(tick)}%"></i>`).join('')}
              <div class="profile-layer">
                <svg viewBox="0 0 100 100" preserveAspectRatio="none">${traces.map(({trace, color, dash}, index) => `<path data-profile-series="${index}" d="${trace}" stroke="${color}" ${dash ? `stroke-dasharray="${dash}"` : ''} vector-effect="non-scaling-stroke"/>`).join('')}</svg>
                ${traces.map(({points, color}, index) => `<div class="profile-dots" data-profile-series="${index}" style="--series:${color}">${points}</div>`).join('')}
              </div>
            </div>
            <div class="profile-metrics">${metrics.map(([, label], index) =>
              `<div class="profile-metric"><button type="button" data-metric="${index}" aria-pressed="${index === first}" aria-label="${esc(label)}" title="${esc(label)}"></button><span aria-hidden="true">${esc(label)}</span></div>`).join('')}</div>
          </div>
        </div>
      </div>
      <div class="profile-readout" aria-live="polite" aria-atomic="true">
        ${metrics.map(([, label], index) => `<div class="profile-reading" data-metric-reading="${index}" ${index !== first ? 'hidden' : ''}>
          <b>${esc(label)}</b><ul aria-label="各记录得分">${scores.map((values, run) =>
            `<li style="${visualStyle(rows[run])}" aria-label="${esc(name(rows[run]))}：${available(values[index]) ? percentage(values[index]) : '缺分'}"><span class="chart-index" aria-hidden="true">${run + 1}</span><strong aria-hidden="true">${percentage(values[index])}</strong></li>`).join('')}</ul>
        </div>`).join('')}
      </div>
    </section>`;
  }
  function scoreContext(result, track) {
    if (!result) return '无对应评测';
    if (!available(result.score) || result.status !== 'finished') {
      return [result.status === 'finished' ? '无最终得分' : status(result), available(result.scored) ? coverage(result, track) : ''].filter(Boolean).join(' · ');
    }
    return [result.suite !== 'standard' ? result.suite : '', coverage(result, track)].filter(Boolean).join(' · ');
  }
  function runDetails(rows, track) {
    return `<details class="run-disclosure" ${rows.length === 1 ? 'open' : ''}>
      <summary>${track === 'quality' ? '运行信息与报告' : '运行信息、版本与警告'}</summary>
      <ul>${rows.map(row => `<li>${rows.length > 1 ? `<b>${esc(name(row))}</b>${repeatCue(row)}` : ''}
        <small class="run-id">${esc(row.run_id)}</small>
        <small>${[dateText(row.started_at), scopeLabel(row[track], track), trackMeta(row[track], track)].filter(Boolean).map(esc).join(' · ')}</small>
        ${track === 'quality' ? reportLink(row) : ''}</li>`).join('')}</ul>
    </details>`;
  }
  function scoreChart(rows, track) {
    const baseline = rows.find(row => row.key === $('baseline').value)?.[track];
    const showDelta = rows.length > 1;
    const mismatch = showDelta && rows.some(row => row.key !== $('baseline').value && available(row[track]?.score) && available(baseline?.score) && !comparable(row[track], baseline));
    const title = track === 'quality' ? '质量综合分' : '工具调用得分';
    const explanation = track === 'quality'
      ? '标准 70 题全部评分后才有综合分。'
      : '上游综合得分，不是场景通过率。';
    const guide = showDelta && baseline && rows.some(row => row.key !== $('baseline').value && comparable(row[track], baseline));
    return `<section class="score-panel" aria-labelledby="scoreTitle">
      <div class="score-heading"><h2 id="scoreTitle">${title}</h2><p class="compare-note">${explanation}${groupNote(rows)}</p></div>
      <div class="score-grid score-legend" aria-hidden="true"><span></span>
        <div class="scale"><span>0</span><span>25</span><span>50</span><span>75</span><span>100${track === 'tool' ? '%' : ''}</span></div>
        <span>得分${showDelta ? ' / 较基准' : ''}</span></div>
      ${rows.map(row => {
        const result = row[track];
        const scored = available(result?.score);
        const isBaseline = row.key === $('baseline').value;
        const showGuide = guide && (isBaseline || comparable(result, baseline));
        return `<div class="score-grid score-run${repeatClass(row)}${showDelta && isBaseline ? ' is-baseline' : ''}" style="${visualStyle(row)}">
          <div class="score-identity"><b>${marker(row)} ${esc(name(row))}</b><small>${esc(scoreContext(result, track))}</small>${repeatCue(row)}</div>
          <div class="score-reading"><strong class="score-value" aria-label="得分 ${scored ? scoreText(result.score, track) : '缺失'}">${scoreText(result?.score, track)}</strong>
          ${showDelta ? difference(result, baseline, isBaseline, track) : ''}</div>
          <div class="score-plot${scored ? '' : ' has-no-score'}" aria-hidden="true">${scored ? `<span class="score-bar" style="width:${result.score}%"></span>` : ''}${showGuide ? `<span class="baseline-guide" style="left:${baseline.score}%"></span>` : ''}</div></div>`;
      }).join('')}
      ${showDelta && (guide || mismatch) ? `<p class="score-footnote">${guide ? '虚线为所选基准。' : ''}${mismatch ? '范围或评分口径不一致时不比较差值。' : ''}</p>` : ''}
    </section>`;
  }
  function renderComparison(data, track, chart) {
    const rows = arrangeComparison(data.runs, track);
    const missing = data.missing.length ? `<p class="archive-empty" role="status">有 ${data.missing.length} 条记录已移除或无法读取。返回历史报告可重新选择。</p>` : '';
    if (!rows.length) return missing || '<p class="archive-empty">没有可展示的结果。</p>';
    if (!rows.some(row => row[track])) return `${missing}<p class="archive-empty">所选记录没有${track === 'quality' ? '质量评测' : ' tool-eval-bench'}结果。请切换评测类型，或返回历史报告重新选择。</p>`;
    const visual = chart === 'line' ? timeline(rows, track) : chart === 'stats' ? categoryChart(rows, track) : scoreChart(rows, track);
    return missing + visual + categoryMatrix(rows, track) + runDetails(rows, track);
  }
  function jumpToDetails() {
    const heading = $('matrixTitle');
    if (!heading) return;
    heading.focus({preventScroll: true});
    heading.scrollIntoView({block: 'start'});
  }
  function setComparison(data, keys, track, chart) {
    const focusedChart = document.activeElement?.dataset.chart;
    activeTrack = track;
    const isDetail = keys.length === 1;
    $('compareTitle').textContent = isDetail ? (track === 'tool' ? '工具评测详情' : '质量评测详情') : '评测对比';
    $('compareIntro').textContent = isDetail ? (data.runs[0] ? name(data.runs[0]) : '未找到这条记录。') : '';
    $('compareIntro').hidden = !isDetail;
    $('compareControls').hidden = !data.runs.length;
    for (const kind of tracks) {
      const link = $(`${kind}View`);
      link.href = viewUrl(keys, kind, chart);
      if (kind === track) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
      link.textContent = `${labels[kind]} · ${data.runs.filter(row => row[kind]).length}`;
    }
    const previous = $('baseline').value;
    const candidates = data.runs.filter(row => available(row[track]?.score));
    $('baseline').replaceChildren(...candidates.map(row => new Option(
      candidates.filter(other => name(other) === name(row)).length > 1
        ? `${name(row)} · ${row.run_id}` : name(row), row.key)));
    $('baselineLabel').hidden = chart !== 'bars' || data.runs.length < 2 || !candidates.length;
    if (candidates.some(row => row.key === previous)) $('baseline').value = previous;
    else if (candidates.length) $('baseline').value = candidates[0].key;
    $('compareContent').innerHTML = renderComparison(data, track, chart);
    $('chartNav').innerHTML = Object.entries(charts).map(([kind, label]) =>
      `<a href="${esc(viewUrl(keys, track, kind))}" data-chart="${kind}" ${chart === kind ? 'aria-current="page"' : ''}>${label}</a>`).join('')
      + ($('matrixTitle') ? '<button type="button" id="jumpToDetails" aria-controls="matrixTitle">明细表 <span aria-hidden="true">↓</span></button>' : '');
    if ($('jumpToDetails')) $('jumpToDetails').onclick = jumpToDetails;
    if (focusedChart) $('chartNav').querySelector(`[data-chart="${focusedChart}"]`)?.focus({preventScroll: true});
  }
  async function route() {
    const [section, query] = location.hash.slice(1).split('?', 2);
    const next = ['history', 'settings', 'about', 'compare'].includes(section) ? section : 'overview';
    const request = ++compareRequest;
    const previousSection = document.querySelector('.section.active')?.id;
    tab(next);
    if (next !== 'compare') {
      if (next === 'history') {
        if (previousSection !== next) $('historyTitle').focus();
        loadArchive();
      }
      return;
    }
    const params = new URLSearchParams(query);
    const keys = params.getAll('run');
    const signature = JSON.stringify(keys);
    const preferred = params.get('view');
    const preferredChart = params.get('chart');
    const chart = Object.hasOwn(charts, preferredChart) ? preferredChart : 'bars';
    if (compareData && signature === runSignature && previousSection === 'compare') {
      setComparison(compareData, keys, tracks.includes(preferred) ? preferred : activeTrack, chart);
      if (preferredChart === 'table') jumpToDetails();
      return;
    }
    runSignature = null;
    compareData = null;
    $('compareTitle').textContent = keys.length === 1 ? '评测详情' : '评测对比';
    $('compareIntro').textContent = '';
    $('compareControls').hidden = true;
    $('compareContent').setAttribute('aria-busy', 'true');
    $('compareContent').innerHTML = '<div class="archive-empty" role="status">正在读取评测结果…</div>';
    if (previousSection !== next) $('compareTitle').focus();
    try {
      const data = await api('/api/compare?' + new URLSearchParams(keys.map(key => ['run', key])));
      if (request !== compareRequest) return;
      compareData = data;
      runSignature = signature;
      if (keys.length > 1) {
        selected.clear();
        data.runs.forEach(row => selected.add(row.key));
      }
      const fallback = data.runs.some(row => row.quality) ? 'quality' : 'tool';
      setComparison(data, keys, tracks.includes(preferred) ? preferred : fallback, chart);
      if (preferredChart === 'table') jumpToDetails();
    } catch (error) {
      if (request === compareRequest) $('compareContent').innerHTML = `<div class="archive-empty" role="alert">${esc(error.message)} 请返回历史报告重新选择。</div>`;
    } finally {
      if (request === compareRequest) $('compareContent').setAttribute('aria-busy', 'false');
    }
  }

  $('refreshHistory').onclick = loadArchive;
  $('historyRuns').onclick = () => { setHistoryMode('runs'); if (loaded) renderArchive(); };
  $('historyRepeats').onclick = () => setHistoryMode('repeats');
  $('searchRuns').oninput = () => { if (loaded) (historyMode === 'repeats' ? renderRepeats : renderArchive)(); };
  $('historyList').addEventListener('change', event => {
    const input = event.target;
    if (input.type !== 'checkbox') return;
    if (!input.checked) selected.delete(input.value);
    else if (selected.size < max) selected.add(input.value);
    syncSelection();
  });
  $('clearSelection').onclick = () => { selected.clear(); syncSelection(); $('searchRuns').focus(); };
  $('generateComparison').onclick = () => { if (selected.size >= 2) location.hash = viewUrl([...selected]); };
  $('baseline').onchange = () => {
    const panel = $('scoreTitle')?.closest('.score-panel');
    if (panel && compareData) panel.outerHTML = scoreChart(arrangeComparison(compareData.runs, activeTrack), activeTrack);
  };
  $('compareContent').addEventListener('click', event => {
    const point = event.target.closest('[data-point]');
    if (point) $('compareContent').querySelector('.timeline-readout').textContent = point.dataset.point;
    const legend = event.target.closest('[data-profile-focus]');
    if (legend) {
      const profile = legend.closest('.profile-panel');
      const active = legend.getAttribute('aria-pressed') === 'true' ? null : legend.dataset.profileFocus;
      for (const button of profile.querySelectorAll('[data-profile-focus]')) {
        button.setAttribute('aria-pressed', String(button.dataset.profileFocus === active));
      }
      for (const series of profile.querySelectorAll('[data-profile-series]')) {
        series.classList.toggle('is-muted', active !== null && series.dataset.profileSeries !== active);
      }
    }
    const metric = event.target.closest('[data-metric]');
    if (!metric || metric.getAttribute('aria-pressed') === 'true') return;
    const profile = metric.closest('.profile-panel');
    profile.querySelector('[data-metric][aria-pressed="true"]').setAttribute('aria-pressed', 'false');
    metric.setAttribute('aria-pressed', 'true');
    for (const reading of profile.querySelectorAll('[data-metric-reading]')) {
      reading.hidden = reading.dataset.metricReading !== metric.dataset.metric;
    }
  });
  document.querySelectorAll('.nav').forEach(button => {
    button.onclick = () => { location.hash = button.dataset.tab; };
  });
  window.addEventListener('hashchange', route);
  route();
})();
