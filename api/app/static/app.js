(() => {
  'use strict';

  const STATE = {
    section: 'dashboard',
    currentUserId: localStorage.getItem('psa_user_id') || '',
    users: [],
    customers: [],
    projects: [],
    selectedProjectId: null,
    projectTab: 'members',
    directoryTab: 'users',
    reportTab: 'risks',
    reportDate: '',
    tasksFilter: { project_id: '', status: '', assignee_id: '', overdue: false, q: '', offset: 0, limit: 25 },
    worklogsFilter: { project_id: '', user_id: '', date_from: '', date_to: '', offset: 0, limit: 25 },
    auditFilter: { table_name: '', operation: '', app_user_id: '', offset: 0, limit: 25 },
    projectsFilter: { status: '', q: '' },
  };

  const SECTION_TITLES = {
    dashboard: 'Обзор студии',
    projects: 'Проекты',
    tasks: 'Задачи',
    worklogs: 'Учёт часов',
    directory: 'Команда и клиенты',
    reports: 'Отчёты',
    audit: 'Журнал аудита',
  };

  const PROJECT_STATUS_LABEL = {
    planned: ['Запланирован', 'badge-neutral'],
    active: ['Активный', 'badge-info'],
    completed: ['Завершён', 'badge-success'],
    cancelled: ['Отменён', 'badge-danger'],
  };

  const TASK_STATUS_LABEL = {
    todo: ['К выполнению', 'badge-neutral'],
    in_progress: ['В работе', 'badge-info'],
    review: ['На проверке', 'badge-purple'],
    done: ['Готово', 'badge-success'],
  };

  const SPRINT_STATUS_LABEL = {
    planned: ['Запланирован', 'badge-neutral'],
    active: ['Активный', 'badge-info'],
    closed: ['Закрыт', 'badge-success'],
  };

  const MILESTONE_STATUS_LABEL = {
    planned: ['Запланирован', 'badge-neutral'],
    invoiced: ['Выставлен счёт', 'badge-warning'],
    paid: ['Оплачен', 'badge-success'],
  };

  const ROLE_LABEL = {
    manager: 'Руководитель',
    developer: 'Разработчик',
    tester: 'Тестировщик',
    analyst: 'Аналитик',
  };

  // ---------- Utilities ----------

  function esc(val) {
    if (val === null || val === undefined) return '';
    return String(val)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function fmtNum(v, digits = 1) {
    if (v === null || v === undefined || v === '') return '—';
    const n = Number(v);
    if (Number.isNaN(n)) return esc(v);
    return n.toLocaleString('ru-RU', { maximumFractionDigits: digits });
  }

  function fmtMoney(v) {
    if (v === null || v === undefined || v === '') return '—';
    const n = Number(v);
    if (Number.isNaN(n)) return esc(v);
    return n.toLocaleString('ru-RU', { maximumFractionDigits: 2 }) + ' ₽';
  }

  function fmtDate(v) {
    if (!v) return '—';
    return esc(String(v).slice(0, 10));
  }

  function fmtDateTime(v) {
    if (!v) return '—';
    return esc(String(v).replace('T', ' ').slice(0, 19));
  }

  function todayISO() {
    const d = new Date();
    const pad = (n) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  }

  function renderBadge(map, value) {
    const entry = map[value];
    if (!entry) return `<span class="badge badge-neutral">${esc(value || '—')}</span>`;
    return `<span class="badge ${entry[1]}">${esc(entry[0])}</span>`;
  }

  function verdictBadge(verdict) {
    if (!verdict) return '—';
    const v = String(verdict).toLowerCase();
    let cls = 'badge-neutral';
    if (v.includes('прибыл') || v.includes('в срок') || v.includes('норма') || v.includes('низк')) cls = 'badge-success';
    else if (v.includes('грани') || v.includes('средн') || v.includes('риск') || v.includes('перерасх')) cls = 'badge-warning';
    if (v.includes('убыт') || v.includes('крит') || v.includes('высок') || v.includes('сорв') || v.includes('превыш')) cls = 'badge-danger';
    return `<span class="badge ${cls}">${esc(verdict)}</span>`;
  }

  function userNameById(id) {
    if (!id) return '—';
    const u = STATE.users.find((x) => x.user_id === Number(id));
    return u ? u.full_name : `#${id}`;
  }

  function customerNameById(id) {
    if (!id) return 'Внутренний (R&D)';
    const c = STATE.customers.find((x) => x.customer_id === Number(id));
    return c ? c.name : `#${id}`;
  }

  function projectLabelById(id) {
    const p = STATE.projects.find((x) => x.project_id === Number(id));
    return p ? `${p.code} — ${p.name}` : `#${id}`;
  }

  // ---------- Toast & Modal ----------

  function showToast(type, message, code = null, hint = null) {
    const container = document.getElementById('toast-container');
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.innerHTML = `
      <div>${code ? `<span class="toast-code">${esc(code)}</span>` : ''}${esc(message)}</div>
      ${hint ? `<div class="toast-hint">Подсказка: ${esc(hint)}</div>` : ''}
    `;
    container.appendChild(el);
    setTimeout(() => el.remove(), type === 'error' ? 7500 : 4000);
  }

  function openModal(title, html, { wide = false } = {}) {
    const dialog = document.getElementById('modal-dialog');
    dialog.classList.toggle('wide', wide);
    document.getElementById('modal-title').textContent = title;
    document.getElementById('modal-body').innerHTML = html;
    document.getElementById('modal-backdrop').classList.remove('hidden');
  }

  function closeModal() {
    document.getElementById('modal-backdrop').classList.add('hidden');
    document.getElementById('modal-body').innerHTML = '';
  }

  // ---------- API client ----------

  async function api(path, options = {}) {
    const headers = new Headers(options.headers || {});
    if (STATE.currentUserId) {
      headers.set('X-User-Id', String(STATE.currentUserId));
    }
    if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }

    const res = await fetch(path, {
      ...options,
      headers,
      body:
        options.body && !(options.body instanceof FormData) && typeof options.body !== 'string'
          ? JSON.stringify(options.body)
          : options.body,
    });

    if (res.status === 204) return null;

    let data = null;
    const ct = res.headers.get('content-type') || '';
    if (ct.includes('application/json')) {
      data = await res.json();
    } else {
      data = await res.text();
    }

    if (!res.ok) {
      let code = `HTTP ${res.status}`;
      let detail = 'Ошибка запроса';
      let hint = null;

      if (data && typeof data === 'object') {
        if (data.code) code = data.code;
        if (typeof data.detail === 'string') {
          detail = data.detail;
        } else if (Array.isArray(data.detail)) {
          detail = data.detail
            .map((e) => `${(e.loc || []).filter((x) => x !== 'body').join('.')}: ${e.msg}`)
            .join('; ');
        }
        if (data.hint) hint = data.hint;
      } else if (typeof data === 'string' && data.trim()) {
        detail = data.trim();
      }

      const err = new Error(detail);
      err.code = code;
      err.hint = hint;
      err.status = res.status;
      throw err;
    }
    return data;
  }

  async function fetchAll(baseUrl, maxPages = 5) {
    const items = [];
    let offset = 0;
    const limit = 100;
    for (let i = 0; i < maxPages; i++) {
      const sep = baseUrl.includes('?') ? '&' : '?';
      const page = await api(`${baseUrl}${sep}limit=${limit}&offset=${offset}`);
      if (!page || !Array.isArray(page.items)) break;
      items.push(...page.items);
      offset += limit;
      if (items.length >= (page.total || 0) || page.items.length < limit) break;
    }
    return items;
  }

  function handleError(err) {
    showToast('error', err.message || 'Неизвестная ошибка', err.code || null, err.hint || null);
  }

  // ---------- Reference loading ----------

  async function loadReferences() {
    const [users, customers, projects] = await Promise.all([
      fetchAll('/api/users'),
      fetchAll('/api/customers'),
      fetchAll('/api/projects'),
    ]);
    STATE.users = users;
    STATE.customers = customers;
    STATE.projects = projects;

    const sel = document.getElementById('global-user-select');
    if (!STATE.currentUserId && users.length > 0) {
      STATE.currentUserId = String(users[0].user_id);
      localStorage.setItem('psa_user_id', STATE.currentUserId);
    }
    sel.innerHTML =
      `<option value="">Без пользователя</option>` +
      users
        .map(
          (u) =>
            `<option value="${u.user_id}" ${String(u.user_id) === String(STATE.currentUserId) ? 'selected' : ''}>${esc(u.full_name)} (#${u.user_id})</option>`
        )
        .join('');
  }

  async function checkHealth() {
    const pill = document.getElementById('health-pill');
    try {
      const h = await api('/health');
      pill.className = 'health-pill ok';
      pill.textContent = '● База подключена';
      pill.title = `${h.db_user} / ${h.database}`;
    } catch (e) {
      pill.className = 'health-pill err';
      pill.textContent = '● Нет связи с API / БД';
    }
  }

  // ---------- Navigation ----------

  const menuToggle = document.querySelector('.menu-toggle');
  function setMenuOpen(open) {
    menuToggle.setAttribute('aria-expanded', String(open));
    document.querySelector('.sidebar').classList.toggle('open', open);
  }

  function switchSection(section) {
    setMenuOpen(false);
    STATE.section = section;
    document.querySelectorAll('#main-nav .nav-item').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.section === section);
    });
    document.getElementById('page-title').textContent = SECTION_TITLES[section] || section;
    renderCurrentSection();
  }

  async function renderCurrentSection() {
    const container = document.getElementById('app-content');
    container.innerHTML = '<div class="loading-box">Загрузка данных…</div>';
    try {
      switch (STATE.section) {
        case 'dashboard':
          await renderDashboard(container);
          break;
        case 'projects':
          await renderProjects(container);
          break;
        case 'tasks':
          await renderTasks(container);
          break;
        case 'worklogs':
          await renderWorklogs(container);
          break;
        case 'directory':
          await renderDirectory(container);
          break;
        case 'reports':
          await renderReports(container);
          break;
        case 'audit':
          await renderAudit(container);
          break;
      }
    } catch (err) {
      handleError(err);
      container.innerHTML = `<div class="card"><div class="card-body">Не удалось загрузить раздел: <strong>${esc(err.message)}</strong></div></div>`;
    }
  }

  // =====================================================================
  // 1. DASHBOARD
  // =====================================================================

  async function renderDashboard(container) {
    const [statsPage, pnlRows] = await Promise.all([
      api('/api/reports/project-stats?limit=100'),
      api('/api/reports/contract-pnl-view'),
    ]);

    const stats = statsPage.items || [];
    const activeProjects = stats.filter((s) => s.status === 'active').length;
    const totalTasks = stats.reduce((a, s) => a + Number(s.tasks_total || 0), 0);
    const doneTasks = stats.reduce((a, s) => a + Number(s.tasks_done || 0), 0);
    const overdueTasks = stats.reduce((a, s) => a + Number(s.tasks_overdue || 0), 0);
    const profitable = pnlRows.filter((r) => r.verdict === 'прибыльный').length;
    const unprofitable = pnlRows.filter((r) => r.verdict === 'убыточный').length;
    container.innerHTML = `
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">Активные проекты</div>
          <div class="kpi-value">${activeProjects} <small>из ${stats.length}</small></div>
          <div class="kpi-note">Сотрудников: ${STATE.users.length} · Клиентов: ${STATE.customers.length}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Выполненные задачи</div>
          <div class="kpi-value">${doneTasks} <small>из ${totalTasks}</small></div>
          <div class="kpi-note">${overdueTasks > 0 ? `<span style="color:var(--danger);font-weight:600">Просрочено: ${overdueTasks}</span>` : 'Просроченных задач нет'}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Прибыльные договоры</div>
          <div class="kpi-value">${profitable} <small>из ${pnlRows.length}</small></div>
          <div class="kpi-note">Убыточных: ${unprofitable}</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Сводка по проектам</h2>
            <div class="card-sub">${statsPage.refreshed_at ? 'Обновлено ' + fmtDateTime(statsPage.refreshed_at) : 'Сводка ещё не обновлялась'}</div>
          </div>
          <button id="btn-refresh-stats" class="btn btn-secondary btn-sm">Пересчитать сводку</button>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Код</th>
                <th>Проект</th>
                <th>Статус</th>
                <th class="num">Задачи</th>
                <th class="num">Просроч.</th>
                <th class="num">Часы (готово / план)</th>
                <th class="num">Бюджет часов</th>
                <th class="num">Цикл (дн.)</th>
              </tr>
            </thead>
            <tbody>
              ${
                stats.length
                  ? stats
                      .map((s) => {
                        const pct = s.tasks_total ? Math.round((s.tasks_done / s.tasks_total) * 100) : 0;
                        const budPct = s.budget_planned_pct !== null ? Number(s.budget_planned_pct) : null;
                        const fillCls = budPct > 100 ? 'danger' : budPct > 85 ? 'warn' : 'ok';
                        return `
                          <tr class="clickable" data-open-project="${s.project_id}">
                            <td><strong>${esc(s.code)}</strong></td>
                            <td>${esc(s.name)}</td>
                            <td>${renderBadge(PROJECT_STATUS_LABEL, s.status)}</td>
                            <td class="num">${s.tasks_done} / ${s.tasks_total} (${pct}%)</td>
                            <td class="num">${s.tasks_overdue > 0 ? `<span class="badge badge-danger">${s.tasks_overdue}</span>` : '0'}</td>
                            <td class="num">${fmtNum(s.hours_done)} / ${fmtNum(s.hours_planned)} ч</td>
                            <td class="num">
                              ${
                                s.budget_hours
                                  ? `<div>${fmtNum(s.budget_hours)} ч (${fmtNum(budPct)}%)</div>
                                     <div class="progress-track"><div class="progress-fill ${fillCls}" style="width:${Math.min(100, budPct || 0)}%"></div></div>`
                                  : '<span style="color:var(--text-muted)">R&D</span>'
                              }
                            </td>
                            <td class="num">${fmtNum(s.avg_cycle_days)}</td>
                          </tr>
                        `;
                      })
                      .join('')
                  : '<tr><td colspan="8" class="empty-box">Нет данных</td></tr>'
              }
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Финансы по договорам</h2>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Проект</th>
                <th>Заказчик</th>
                <th>Договор</th>
                <th class="num">Сумма</th>
                <th class="num">Оплачено</th>
                <th class="num">Факт часов</th>
                <th class="num">Себестоимость</th>
                <th class="num">Прибыль</th>
                <th class="num">Маржа</th>
                <th>Вердикт</th>
              </tr>
            </thead>
            <tbody>
              ${
                pnlRows.length
                  ? pnlRows
                      .map(
                        (r) => `
                          <tr class="clickable" data-open-project="${r.project_id}">
                            <td><strong>${esc(r.code)}</strong> · ${esc(r.project_name)}</td>
                            <td>${esc(r.customer)}</td>
                            <td>${esc(r.contract_number)}</td>
                            <td class="num">${fmtMoney(r.contract_amount)}</td>
                            <td class="num">${fmtMoney(r.paid_amount)}</td>
                            <td class="num">${fmtNum(r.fact_hours)} ч</td>
                            <td class="num">${fmtMoney(r.fact_cost)}</td>
                            <td class="num">${fmtMoney(r.gross_profit)}</td>
                            <td class="num">${r.margin_pct !== null ? fmtNum(r.margin_pct) + '%' : '—'}</td>
                            <td>${verdictBadge(r.verdict)}</td>
                          </tr>
                        `
                      )
                      .join('')
                  : '<tr><td colspan="10" class="empty-box">Нет договоров</td></tr>'
              }
            </tbody>
          </table>
        </div>
      </div>
    `;

    document.getElementById('btn-refresh-stats').addEventListener('click', async () => {
      try {
        await api('/api/reports/project-stats/refresh', { method: 'POST' });
        showToast('success', 'Сводка mv_project_stats обновлена');
        renderCurrentSection();
      } catch (err) {
        handleError(err);
      }
    });

    container.querySelectorAll('[data-open-project]').forEach((row) => {
      row.addEventListener('click', () => {
        STATE.selectedProjectId = Number(row.dataset.openProject);
        switchSection('projects');
      });
    });
  }

  // =====================================================================
  // 2. PROJECTS
  // =====================================================================

  async function renderProjects(container) {
    const qs = new URLSearchParams({ limit: '100' });
    if (STATE.projectsFilter.status) qs.set('status', STATE.projectsFilter.status);
    if (STATE.projectsFilter.q) qs.set('q', STATE.projectsFilter.q);
    const page = await api(`/api/projects?${qs.toString()}`);
    const list = page.items || [];

    if (!STATE.selectedProjectId && list.length > 0) {
      STATE.selectedProjectId = list[0].project_id;
    } else if (STATE.selectedProjectId && list.length > 0 && !list.some((p) => p.project_id === STATE.selectedProjectId)) {
      STATE.selectedProjectId = list[0].project_id;
    }

    const selected = list.find((p) => p.project_id === STATE.selectedProjectId) || null;

    container.innerHTML = `
      <div class="toolbar">
        <div class="filters">
          <input id="proj-search" class="input" placeholder="Поиск по названию или коду…" value="${esc(STATE.projectsFilter.q)}" />
          <select id="proj-status" class="input">
            <option value="">Все статусы</option>
            ${Object.entries(PROJECT_STATUS_LABEL)
              .map(([k, [lbl]]) => `<option value="${k}" ${STATE.projectsFilter.status === k ? 'selected' : ''}>${lbl}</option>`)
              .join('')}
          </select>
        </div>
        <button id="btn-new-project" class="btn btn-primary">+ Новый проект</button>
      </div>

      <div class="split-2">
        <div class="card">
          <div class="card-header">
            <h2 class="card-title">Список проектов (${page.total})</h2>
          </div>
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>Код</th><th>Название</th><th>Статус</th></tr>
              </thead>
              <tbody>
                ${
                  list.length
                    ? list
                        .map(
                          (p) => `
                            <tr class="clickable ${selected && p.project_id === selected.project_id ? 'selected' : ''}" data-select-project="${p.project_id}">
                              <td><strong>${esc(p.code)}</strong></td>
                              <td>
                                <div>${esc(p.name)}</div>
                                <div style="font-size:11px;color:var(--text-muted)">${esc(customerNameById(p.customer_id))}</div>
                              </td>
                              <td>${renderBadge(PROJECT_STATUS_LABEL, p.status)}</td>
                            </tr>
                          `
                        )
                        .join('')
                    : '<tr><td colspan="3" class="empty-box">Проекты не найдены</td></tr>'
                }
              </tbody>
            </table>
          </div>
        </div>

        <div id="project-detail-pane">
          ${selected ? '<div class="loading-box">Загрузка проекта…</div>' : '<div class="card"><div class="empty-box">Выберите проект слева</div></div>'}
        </div>
      </div>
    `;

    document.getElementById('proj-search').addEventListener('change', (e) => {
      STATE.projectsFilter.q = e.target.value.trim();
      renderCurrentSection();
    });
    document.getElementById('proj-status').addEventListener('change', (e) => {
      STATE.projectsFilter.status = e.target.value;
      renderCurrentSection();
    });
    document.getElementById('btn-new-project').addEventListener('click', openCreateProjectModal);

    container.querySelectorAll('[data-select-project]').forEach((tr) => {
      tr.addEventListener('click', () => {
        STATE.selectedProjectId = Number(tr.dataset.selectProject);
        renderProjects(container);
      });
    });

    if (selected) {
      await renderProjectDetail(document.getElementById('project-detail-pane'), selected);
    }
  }

  async function renderProjectDetail(pane, project) {
    pane.innerHTML = `
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">${esc(project.code)} — ${esc(project.name)}</h2>
            <div class="card-sub">
              Заказчик: <strong>${esc(customerNameById(project.customer_id))}</strong> ·
              Руководитель: <strong>${esc(userNameById(project.owner_id))}</strong> ·
              Сроки: ${fmtDate(project.start_date)} — ${fmtDate(project.end_date)}
            </div>
          </div>
          <div class="inline-list">
            <select id="proj-detail-status" class="input input-sm">
              ${Object.entries(PROJECT_STATUS_LABEL)
                .map(([k, [lbl]]) => `<option value="${k}" ${project.status === k ? 'selected' : ''}>${lbl}</option>`)
                .join('')}
            </select>
            <button id="btn-save-proj-status" class="btn btn-secondary btn-sm">Сменить статус</button>
          </div>
        </div>
        <div class="card-body">
          ${project.description ? `<p style="margin-top:0;color:var(--text-muted)">${esc(project.description)}</p>` : ''}
          <div class="tabs">
            <button class="tab-btn ${STATE.projectTab === 'members' ? 'active' : ''}" data-ptab="members">Команда</button>
            <button class="tab-btn ${STATE.projectTab === 'sprints' ? 'active' : ''}" data-ptab="sprints">Спринты</button>
            <button class="tab-btn ${STATE.projectTab === 'milestones' ? 'active' : ''}" data-ptab="milestones">Этапы оплаты</button>
            <button class="tab-btn ${STATE.projectTab === 'tasks' ? 'active' : ''}" data-ptab="tasks">Задачи</button>
          </div>
          <div id="project-tab-body"><div class="loading-box">Загрузка…</div></div>
        </div>
      </div>
    `;

    document.getElementById('btn-save-proj-status').addEventListener('click', async () => {
      const status = document.getElementById('proj-detail-status').value;
      try {
        await api(`/api/projects/${project.project_id}`, { method: 'PATCH', body: { status } });
        showToast('success', 'Статус проекта обновлён');
        await loadReferences();
        renderCurrentSection();
      } catch (err) {
        handleError(err);
      }
    });

    pane.querySelectorAll('[data-ptab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        STATE.projectTab = btn.dataset.ptab;
        renderProjectDetail(pane, project);
      });
    });

    const tabBody = document.getElementById('project-tab-body');
    try {
      if (STATE.projectTab === 'members') await renderProjectMembersTab(tabBody, project);
      else if (STATE.projectTab === 'sprints') await renderProjectSprintsTab(tabBody, project);
      else if (STATE.projectTab === 'milestones') await renderProjectMilestonesTab(tabBody, project);
      else await renderProjectTasksTab(tabBody, project);
    } catch (err) {
      handleError(err);
      tabBody.innerHTML = `<div class="empty-box">Ошибка: ${esc(err.message)}</div>`;
    }
  }

  async function renderProjectMembersTab(el, project) {
    const members = await api(`/api/projects/${project.project_id}/members`);
    el.innerHTML = `
      <div class="toolbar">
        <span class="form-hint">Суммарная аллокация сотрудника по всем активным проектам не может превышать 100% (проверяется БД, код PM010).</span>
        <button id="btn-add-member" class="btn btn-primary btn-sm">+ Добавить участника</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Сотрудник</th><th>Роль</th><th class="num">Аллокация</th><th>В проекте с</th><th></th></tr>
          </thead>
          <tbody>
            ${
              members.length
                ? members
                    .map(
                      (m) => `
                        <tr>
                          <td><strong>${esc(m.full_name)}</strong></td>
                          <td>${esc(ROLE_LABEL[m.role] || m.role)}</td>
                          <td class="num">${m.allocation_pct}%</td>
                          <td>${fmtDate(m.joined_at)}</td>
                          <td class="num">
                            <button class="btn btn-secondary btn-sm" data-edit-member="${m.user_id}" data-role="${m.role}" data-alloc="${m.allocation_pct}">Изменить</button>
                            <button class="btn btn-danger btn-sm" data-del-member="${m.user_id}">Удалить</button>
                          </td>
                        </tr>
                      `
                    )
                    .join('')
                : '<tr><td colspan="5" class="empty-box">В проекте нет участников</td></tr>'
            }
          </tbody>
        </table>
      </div>
    `;

    document.getElementById('btn-add-member').addEventListener('click', () => {
      const existingIds = new Set(members.map((m) => m.user_id));
      const candidates = STATE.users.filter((u) => !existingIds.has(u.user_id));
      openModal(
        `Добавить участника в ${project.code}`,
        `
          <form id="form-add-member">
            <div class="form-grid">
              <div class="form-group full">
                <label>Сотрудник</label>
                <select name="user_id" class="input" required>
                  ${
                    candidates.length
                      ? candidates.map((u) => `<option value="${u.user_id}">${esc(u.full_name)} (${esc(u.email)})</option>`).join('')
                      : '<option value="">Все сотрудники уже в проекте</option>'
                  }
                </select>
              </div>
              <div class="form-group">
                <label>Роль</label>
                <select name="role" class="input">
                  ${Object.entries(ROLE_LABEL).map(([k, v]) => `<option value="${k}">${v}</option>`).join('')}
                </select>
              </div>
              <div class="form-group">
                <label>Аллокация (% от 5 до 100)</label>
                <input name="allocation_pct" type="number" min="5" max="100" value="50" class="input" required />
              </div>
            </div>
            <div class="form-actions">
              <button type="button" class="btn btn-secondary" onclick="document.getElementById('modal-close').click()">Отмена</button>
              <button type="submit" class="btn btn-primary" ${candidates.length ? '' : 'disabled'}>Добавить</button>
            </div>
          </form>
        `
      );
      document.getElementById('form-add-member').addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await api(`/api/projects/${project.project_id}/members`, {
            method: 'POST',
            body: {
              user_id: Number(fd.get('user_id')),
              role: fd.get('role'),
              allocation_pct: Number(fd.get('allocation_pct')),
            },
          });
          closeModal();
          showToast('success', 'Участник добавлен в проект');
          renderProjectMembersTab(el, project);
        } catch (err) {
          handleError(err);
        }
      });
    });

    el.querySelectorAll('[data-edit-member]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const uid = Number(btn.dataset.editMember);
        openModal(
          `Изменить участника (${userNameById(uid)})`,
          `
            <form id="form-edit-member">
              <div class="form-grid">
                <div class="form-group">
                  <label>Роль</label>
                  <select name="role" class="input">
                    ${Object.entries(ROLE_LABEL)
                      .map(([k, v]) => `<option value="${k}" ${btn.dataset.role === k ? 'selected' : ''}>${v}</option>`)
                      .join('')}
                  </select>
                </div>
                <div class="form-group">
                  <label>Аллокация (% от 5 до 100)</label>
                  <input name="allocation_pct" type="number" min="5" max="100" value="${esc(btn.dataset.alloc)}" class="input" required />
                </div>
              </div>
              <div class="form-actions">
                <button type="button" class="btn btn-secondary" onclick="document.getElementById('modal-close').click()">Отмена</button>
                <button type="submit" class="btn btn-primary">Сохранить</button>
              </div>
            </form>
          `
        );
        document.getElementById('form-edit-member').addEventListener('submit', async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            await api(`/api/projects/${project.project_id}/members/${uid}`, {
              method: 'PATCH',
              body: { role: fd.get('role'), allocation_pct: Number(fd.get('allocation_pct')) },
            });
            closeModal();
            showToast('success', 'Параметры участника обновлены');
            renderProjectMembersTab(el, project);
          } catch (err) {
            handleError(err);
          }
        });
      });
    });

    el.querySelectorAll('[data-del-member]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const uid = Number(btn.dataset.delMember);
        if (!confirm(`Удалить ${userNameById(uid)} из проекта ${project.code}?`)) return;
        try {
          await api(`/api/projects/${project.project_id}/members/${uid}`, { method: 'DELETE' });
          showToast('success', 'Участник удалён из проекта');
          renderProjectMembersTab(el, project);
        } catch (err) {
          handleError(err);
        }
      });
    });
  }

  async function renderProjectSprintsTab(el, project) {
    const page = await api(`/api/projects/${project.project_id}/sprints?limit=100`);
    const sprints = page.items || [];
    el.innerHTML = `
      <div class="toolbar">
        <span class="form-hint">При закрытии активного спринта незавершённые задачи переносятся в следующий спринт, а сводка пересчитывается.</span>
        <button id="btn-add-sprint" class="btn btn-primary btn-sm">+ Новый спринт</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>№</th>
              <th>Цель</th>
              <th>Даты</th>
              <th>Статус</th>
              <th>Загрузка</th>
              <th class="num">Задачи</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            ${
              sprints.length
                ? sprints
                    .map((s) => {
                      const pct = Number(s.load_pct || 0);
                      const cls = pct > 100 ? 'danger' : pct > 85 ? 'warn' : 'ok';
                      return `
                        <tr>
                          <td><strong>#${s.number}</strong></td>
                          <td>${esc(s.goal || '—')}</td>
                          <td>${fmtDate(s.start_date)} — ${fmtDate(s.end_date)}</td>
                          <td>${renderBadge(SPRINT_STATUS_LABEL, s.status)}</td>
                          <td>
                            <div style="font-size:12px">${fmtNum(s.planned_hours)} / ${fmtNum(s.capacity_hours)} ч (${fmtNum(pct)}%)</div>
                            <div class="progress-track"><div class="progress-fill ${cls}" style="width:${Math.min(100, pct)}%"></div></div>
                          </td>
                          <td class="num">${s.tasks_done} / ${s.tasks}</td>
                          <td class="num">
                            <button class="btn btn-secondary btn-sm" data-burndown="${s.sprint_id}" data-snum="${s.number}">Burndown</button>
                            ${
                              s.status === 'active'
                                ? `<button class="btn btn-success btn-sm" data-close-sprint="${s.sprint_id}" data-snum="${s.number}">Закрыть</button>`
                                : ''
                            }
                          </td>
                        </tr>
                      `;
                    })
                    .join('')
                : '<tr><td colspan="7" class="empty-box">Спринтов пока нет</td></tr>'
            }
          </tbody>
        </table>
      </div>
    `;

    document.getElementById('btn-add-sprint').addEventListener('click', () => {
      const nextNum = sprints.length ? Math.max(...sprints.map((s) => s.number)) + 1 : 1;
      openModal(
        `Новый спринт в проекте ${project.code}`,
        `
          <form id="form-new-sprint">
            <div class="form-grid">
              <div class="form-group">
                <label>Номер спринта</label>
                <input name="number" type="number" min="1" value="${nextNum}" class="input" required />
              </div>
              <div class="form-group">
                <label>Ёмкость (часов)</label>
                <input name="capacity_hours" type="number" step="0.5" min="1" value="80" class="input" required />
              </div>
              <div class="form-group">
                <label>Дата начала</label>
                <input name="start_date" type="date" value="${todayISO()}" class="input" required />
              </div>
              <div class="form-group">
                <label>Дата окончания</label>
                <input name="end_date" type="date" class="input" required />
              </div>
              <div class="form-group">
                <label>Начальный статус</label>
                <select name="status" class="input">
                  <option value="planned">Запланирован (planned)</option>
                  <option value="active">Активный (active)</option>
                </select>
              </div>
              <div class="form-group">
                <label>Цель спринта</label>
                <input name="goal" class="input" maxlength="200" placeholder="Например: Релиз ЛК" />
              </div>
            </div>
            <div class="form-actions">
              <button type="button" class="btn btn-secondary" onclick="document.getElementById('modal-close').click()">Отмена</button>
              <button type="submit" class="btn btn-primary">Создать</button>
            </div>
          </form>
        `
      );
      document.getElementById('form-new-sprint').addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await api(`/api/projects/${project.project_id}/sprints`, {
            method: 'POST',
            body: {
              number: Number(fd.get('number')),
              capacity_hours: Number(fd.get('capacity_hours')),
              start_date: fd.get('start_date'),
              end_date: fd.get('end_date'),
              status: fd.get('status'),
              goal: fd.get('goal') ? String(fd.get('goal')).trim() : null,
            },
          });
          closeModal();
          showToast('success', 'Спринт создан');
          renderProjectSprintsTab(el, project);
        } catch (err) {
          handleError(err);
        }
      });
    });

    el.querySelectorAll('[data-close-sprint]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const sid = Number(btn.dataset.closeSprint);
        if (!confirm(`Закрыть спринт #${btn.dataset.snum}? Незавершённые задачи будут перенесены.`)) return;
        try {
          const res = await api(`/api/sprints/${sid}/close`, { method: 'POST' });
          showToast('success', `Спринт закрыт. Перенесено задач: ${res.moved_tasks}`);
          renderProjectSprintsTab(el, project);
        } catch (err) {
          handleError(err);
        }
      });
    });

    el.querySelectorAll('[data-burndown]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const sid = Number(btn.dataset.burndown);
        try {
          const points = await api(`/api/sprints/${sid}/burndown`);
          openModal(`Диаграмма сгорания — Спринт #${btn.dataset.snum}`, renderBurndownChart(points), { wide: true });
        } catch (err) {
          handleError(err);
        }
      });
    });
  }

  function renderBurndownChart(points) {
    if (!points || !points.length) {
      return '<div class="empty-box">Нет точек для построения диаграммы</div>';
    }
    const W = 720;
    const H = 260;
    const padL = 48;
    const padR = 20;
    const padT = 18;
    const padB = 34;
    const maxVal = Math.max(
      1,
      ...points.map((p) => Math.max(Number(p.remaining_hours || 0), Number(p.ideal_hours || 0)))
    );
    const xAt = (i) =>
      points.length === 1 ? padL : padL + (i / (points.length - 1)) * (W - padL - padR);
    const yAt = (v) => padT + (1 - Number(v) / maxVal) * (H - padT - padB);

    const idealPath = points.map((p, i) => `${i === 0 ? 'M' : 'L'}${xAt(i).toFixed(1)},${yAt(p.ideal_hours).toFixed(1)}`).join(' ');
    const factPath = points.map((p, i) => `${i === 0 ? 'M' : 'L'}${xAt(i).toFixed(1)},${yAt(p.remaining_hours).toFixed(1)}`).join(' ');

    return `
      <div class="burndown-wrap">
        <div class="inline-list" style="margin-bottom:10px;font-size:12px">
          <span style="color:#2563eb;font-weight:600">━━ Фактический остаток (ч)</span>
          <span style="color:#94a3b8;font-weight:600">╌╌ Идеальная линия (ч)</span>
        </div>
        <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;background:#f8fafc;border:1px solid var(--border);border-radius:8px">
          <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${H - padB}" stroke="#cbd5e1" />
          <line x1="${padL}" y1="${H - padB}" x2="${W - padR}" y2="${H - padB}" stroke="#cbd5e1" />
          <text x="${padL - 8}" y="${padT + 5}" text-anchor="end" font-size="11" fill="#64748b">${fmtNum(maxVal)}</text>
          <text x="${padL - 8}" y="${H - padB + 4}" text-anchor="end" font-size="11" fill="#64748b">0</text>
          <text x="${padL}" y="${H - 10}" text-anchor="start" font-size="11" fill="#64748b">${fmtDate(points[0].day)}</text>
          <text x="${W - padR}" y="${H - 10}" text-anchor="end" font-size="11" fill="#64748b">${fmtDate(points[points.length - 1].day)}</text>
          <path d="${idealPath}" fill="none" stroke="#94a3b8" stroke-width="2" stroke-dasharray="5,4" />
          <path d="${factPath}" fill="none" stroke="#2563eb" stroke-width="2.5" />
        </svg>
        <div class="table-wrap" style="margin-top:12px;max-height:220px;overflow:auto">
          <table>
            <thead><tr><th>День</th><th class="num">Осталось (факт), ч</th><th class="num">Идеальный остаток, ч</th></tr></thead>
            <tbody>
              ${points
                .map(
                  (p) => `<tr><td>${fmtDate(p.day)}</td><td class="num">${fmtNum(p.remaining_hours)}</td><td class="num">${fmtNum(p.ideal_hours)}</td></tr>`
                )
                .join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  async function renderProjectMilestonesTab(el, project) {
    const items = await api(`/api/projects/${project.project_id}/milestones`);
    el.innerHTML = `
      <div class="toolbar">
        <span class="form-hint">Жизненный цикл этапа: Запланирован → Выставлен счёт → Оплачен. Сумма этапов ограничена суммой договора (PM008).</span>
        <button id="btn-add-milestone" class="btn btn-primary btn-sm">+ Новый этап оплаты</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Этап</th><th class="num">Сумма</th><th>Срок</th><th>Статус</th><th>Выставлен / Оплачен</th><th></th></tr>
          </thead>
          <tbody>
            ${
              items.length
                ? items
                    .map((m) => {
                      const nextLabel =
                        m.status === 'planned' ? 'Выставить счёт' : m.status === 'invoiced' ? 'Отметить оплату' : null;
                      return `
                        <tr>
                          <td><strong>${esc(m.title)}</strong></td>
                          <td class="num">${fmtMoney(m.amount)}</td>
                          <td>${fmtDate(m.due_date)}</td>
                          <td>${renderBadge(MILESTONE_STATUS_LABEL, m.status)}</td>
                          <td style="font-size:12px;color:var(--text-muted)">
                            ${m.invoiced_at ? `Счёт: ${fmtDateTime(m.invoiced_at)}` : '—'}
                            ${m.paid_at ? `<br/>Оплата: ${fmtDateTime(m.paid_at)}` : ''}
                          </td>
                          <td class="num">
                            ${
                              nextLabel
                                ? `<button class="btn btn-success btn-sm" data-advance-ms="${m.milestone_id}">${nextLabel}</button>`
                                : '<span style="color:var(--success);font-size:12px">✓ Закрыт</span>'
                            }
                          </td>
                        </tr>
                      `;
                    })
                    .join('')
                : '<tr><td colspan="6" class="empty-box">Этапов оплаты нет (или у проекта нет договора)</td></tr>'
            }
          </tbody>
        </table>
      </div>
    `;

    document.getElementById('btn-add-milestone').addEventListener('click', () => {
      openModal(
        `Новый этап оплаты (${project.code})`,
        `
          <form id="form-new-ms">
            <div class="form-grid">
              <div class="form-group full">
                <label>Название этапа</label>
                <input name="title" class="input" required maxlength="200" placeholder="Например: Предоплата 30%" />
              </div>
              <div class="form-group">
                <label>Сумма (₽)</label>
                <input name="amount" type="number" step="0.01" min="1" class="input" required />
              </div>
              <div class="form-group">
                <label>Плановая дата</label>
                <input name="due_date" type="date" value="${todayISO()}" class="input" required />
              </div>
            </div>
            <div class="form-actions">
              <button type="button" class="btn btn-secondary" onclick="document.getElementById('modal-close').click()">Отмена</button>
              <button type="submit" class="btn btn-primary">Создать</button>
            </div>
          </form>
        `
      );
      document.getElementById('form-new-ms').addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await api(`/api/projects/${project.project_id}/milestones`, {
            method: 'POST',
            body: {
              title: String(fd.get('title')).trim(),
              amount: Number(fd.get('amount')),
              due_date: fd.get('due_date'),
            },
          });
          closeModal();
          showToast('success', 'Этап оплаты создан');
          renderProjectMilestonesTab(el, project);
        } catch (err) {
          handleError(err);
        }
      });
    });

    el.querySelectorAll('[data-advance-ms]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const id = Number(btn.dataset.advanceMs);
        try {
          await api(`/api/milestones/${id}/advance`, { method: 'POST', body: {} });
          showToast('success', 'Статус этапа оплаты обновлён');
          renderProjectMilestonesTab(el, project);
        } catch (err) {
          handleError(err);
        }
      });
    });
  }

  async function renderProjectTasksTab(el, project) {
    const page = await api(`/api/tasks?project_id=${project.project_id}&limit=50`);
    const tasks = page.items || [];
    el.innerHTML = `
      <div class="toolbar">
        <span class="form-hint">Показано ${tasks.length} из ${page.total} задач проекта. Кликните по задаче, чтобы открыть карточку.</span>
        <button id="btn-ptask-new" class="btn btn-primary btn-sm">+ Новая задача</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Ключ</th><th>Название</th><th>Статус</th><th>Исполнитель</th><th class="num">Оценка</th><th>Срок</th></tr>
          </thead>
          <tbody>
            ${
              tasks.length
                ? tasks
                    .map(
                      (t) => `
                        <tr class="clickable" data-open-task="${t.task_id}">
                          <td><strong>${esc(t.task_key)}</strong></td>
                          <td>${esc(t.title)}</td>
                          <td>${renderBadge(TASK_STATUS_LABEL, t.status)}</td>
                          <td>${esc(t.assignee_name || 'Не назначен')}</td>
                          <td class="num">${t.estimate_hours !== null ? fmtNum(t.estimate_hours) + ' ч' : '—'}</td>
                          <td>${fmtDate(t.due_date)} ${t.overdue ? '<span class="badge badge-danger">просроч.</span>' : ''}</td>
                        </tr>
                      `
                    )
                    .join('')
                : '<tr><td colspan="6" class="empty-box">В проекте пока нет задач</td></tr>'
            }
          </tbody>
        </table>
      </div>
    `;
    document.getElementById('btn-ptask-new').addEventListener('click', () => openCreateTaskModal(project.project_id));
    el.querySelectorAll('[data-open-task]').forEach((tr) => {
      tr.addEventListener('click', () => openTaskModal(Number(tr.dataset.openTask)));
    });
  }

  function openCreateProjectModal() {
    openModal(
      'Создать новый проект (сценарий create_project)',
      `
        <form id="form-create-project">
          <div class="form-grid">
            <div class="form-group">
              <label>Название проекта *</label>
              <input name="name" class="input" required maxlength="150" placeholder="Например: Личный кабинет" />
            </div>
            <div class="form-group">
              <label>Код (2–5 ЗАГЛАВНЫХ латинских букв) *</label>
              <input name="code" class="input" required minlength="2" maxlength="5" placeholder="LKAB" style="text-transform:uppercase" />
            </div>
            <div class="form-group">
              <label>Руководитель проекта *</label>
              <select name="owner_id" class="input" required>
                ${STATE.users.map((u) => `<option value="${u.user_id}">${esc(u.full_name)}</option>`).join('')}
              </select>
            </div>
            <div class="form-group">
              <label>Заказчик (пусто = внутренний R&D)</label>
              <select name="customer_id" class="input" id="new-proj-customer">
                <option value="">Без заказчика (R&D)</option>
                ${STATE.customers.map((c) => `<option value="${c.customer_id}">${esc(c.name)}</option>`).join('')}
              </select>
            </div>
            <div class="form-group">
              <label>Дата начала *</label>
              <input name="start_date" type="date" value="${todayISO()}" class="input" required />
            </div>
            <div class="form-group">
              <label>Дата окончания</label>
              <input name="end_date" type="date" class="input" />
            </div>
            <div class="form-group full">
              <label>Описание</label>
              <textarea name="description" class="input" rows="2"></textarea>
            </div>
          </div>

          <div class="section-divider">
            <label style="cursor:pointer;display:flex;align-items:center;gap:8px">
              <input type="checkbox" id="chk-with-contract" />
              Добавить договор сразу в одной транзакции (требует заказчика)
            </label>
          </div>
          <div id="contract-fields" class="form-grid" style="display:none">
            <div class="form-group">
              <label>Номер договора *</label>
              <input name="contract_number" class="input" placeholder="Д-2026/101" />
            </div>
            <div class="form-group">
              <label>Дата подписания *</label>
              <input name="contract_signed_on" type="date" value="${todayISO()}" class="input" />
            </div>
            <div class="form-group">
              <label>Сумма договора (₽) *</label>
              <input name="contract_amount" type="number" step="0.01" min="0" value="500000" class="input" />
            </div>
            <div class="form-group">
              <label>Бюджет часов *</label>
              <input name="contract_budget_hours" type="number" step="0.5" min="1" value="200" class="input" />
            </div>
          </div>

          <div class="form-actions">
            <button type="button" class="btn btn-secondary" onclick="document.getElementById('modal-close').click()">Отмена</button>
            <button type="submit" class="btn btn-primary">Создать проект</button>
          </div>
        </form>
      `
    );

    const chk = document.getElementById('chk-with-contract');
    const cFields = document.getElementById('contract-fields');
    chk.addEventListener('change', () => {
      cFields.style.display = chk.checked ? 'grid' : 'none';
    });

    document.getElementById('form-create-project').addEventListener('submit', async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const body = {
        name: String(fd.get('name')).trim(),
        code: String(fd.get('code')).trim().toUpperCase(),
        owner_id: Number(fd.get('owner_id')),
        start_date: fd.get('start_date'),
        end_date: fd.get('end_date') || null,
        customer_id: fd.get('customer_id') ? Number(fd.get('customer_id')) : null,
        description: fd.get('description') ? String(fd.get('description')).trim() : null,
        members: [],
        contract: chk.checked
          ? {
              number: String(fd.get('contract_number') || '').trim(),
              signed_on: fd.get('contract_signed_on'),
              amount: Number(fd.get('contract_amount')),
              budget_hours: Number(fd.get('contract_budget_hours')),
            }
          : null,
      };
      try {
        const created = await api('/api/projects/full', { method: 'POST', body });
        closeModal();
        showToast('success', `Проект ${created.project.code} создан`);
        await loadReferences();
        STATE.selectedProjectId = created.project.project_id;
        renderCurrentSection();
      } catch (err) {
        handleError(err);
      }
    });
  }

  // =====================================================================
  // 3. TASKS
  // =====================================================================

  async function renderTasks(container) {
    const f = STATE.tasksFilter;
    const qs = new URLSearchParams({ limit: String(f.limit), offset: String(f.offset) });
    if (f.project_id) qs.set('project_id', f.project_id);
    if (f.status) qs.set('status', f.status);
    if (f.assignee_id) qs.set('assignee_id', f.assignee_id);
    if (f.overdue) qs.set('overdue', 'true');
    if (f.q) qs.set('q', f.q);

    const page = await api(`/api/tasks?${qs.toString()}`);
    const items = page.items || [];

    container.innerHTML = `
      <div class="toolbar">
        <div class="filters">
          <select id="tf-project" class="input">
            <option value="">Все проекты</option>
            ${STATE.projects
              .map((p) => `<option value="${p.project_id}" ${String(f.project_id) === String(p.project_id) ? 'selected' : ''}>${esc(p.code)} — ${esc(p.name)}</option>`)
              .join('')}
          </select>
          <select id="tf-status" class="input">
            <option value="">Все статусы</option>
            ${Object.entries(TASK_STATUS_LABEL)
              .map(([k, [lbl]]) => `<option value="${k}" ${f.status === k ? 'selected' : ''}>${lbl}</option>`)
              .join('')}
          </select>
          <select id="tf-assignee" class="input">
            <option value="">Любой исполнитель</option>
            ${STATE.users
              .map((u) => `<option value="${u.user_id}" ${String(f.assignee_id) === String(u.user_id) ? 'selected' : ''}>${esc(u.full_name)}</option>`)
              .join('')}
          </select>
          <input id="tf-q" class="input" placeholder="Поиск по названию…" value="${esc(f.q)}" />
          <label style="display:flex;align-items:center;gap:5px;font-size:13px;cursor:pointer">
            <input id="tf-overdue" type="checkbox" ${f.overdue ? 'checked' : ''} /> Просроченные
          </label>
        </div>
        <div class="inline-list">
          <button id="btn-import-csv" class="btn btn-secondary">⬆ Импорт CSV</button>
          <button id="btn-new-task" class="btn btn-primary">+ Новая задача</button>
        </div>
      </div>

      <div class="card">
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Ключ</th>
                <th>Название</th>
                <th>Статус</th>
                <th class="num">Приор.</th>
                <th>Исполнитель</th>
                <th>Спринт</th>
                <th class="num">Оценка</th>
                <th>Срок</th>
              </tr>
            </thead>
            <tbody>
              ${
                items.length
                  ? items
                      .map(
                        (t) => `
                          <tr class="clickable" data-open-task="${t.task_id}">
                            <td><strong>${esc(t.task_key)}</strong></td>
                            <td>
                              <div>${esc(t.title)}</div>
                              ${
                                t.marks && t.marks.length
                                  ? `<div class="inline-list" style="margin-top:3px">${t.marks.map((m) => `<span class="badge badge-neutral">${esc(m)}</span>`).join('')}</div>`
                                  : ''
                              }
                            </td>
                            <td>${renderBadge(TASK_STATUS_LABEL, t.status)}</td>
                            <td class="num">P${t.priority}</td>
                            <td>${esc(t.assignee_name || '—')}</td>
                            <td>${t.sprint_number ? `#${t.sprint_number}` : '—'}</td>
                            <td class="num">${t.estimate_hours !== null ? fmtNum(t.estimate_hours) + ' ч' : '—'}</td>
                            <td>
                              ${fmtDate(t.due_date)}
                              ${t.overdue ? ' <span class="badge badge-danger">просроч.</span>' : ''}
                            </td>
                          </tr>
                        `
                      )
                      .join('')
                  : '<tr><td colspan="8" class="empty-box">Задачи не найдены</td></tr>'
              }
            </tbody>
          </table>
        </div>
        ${renderPagination(page, 'tasks-pg')}
      </div>
    `;

    const applyFilter = () => {
      f.project_id = document.getElementById('tf-project').value;
      f.status = document.getElementById('tf-status').value;
      f.assignee_id = document.getElementById('tf-assignee').value;
      f.overdue = document.getElementById('tf-overdue').checked;
      f.q = document.getElementById('tf-q').value.trim();
      f.offset = 0;
      renderCurrentSection();
    };

    ['tf-project', 'tf-status', 'tf-assignee', 'tf-overdue', 'tf-q'].forEach((id) => {
      document.getElementById(id).addEventListener('change', applyFilter);
    });
    document.getElementById('btn-new-task').addEventListener('click', () => openCreateTaskModal(f.project_id || null));
    document.getElementById('btn-import-csv').addEventListener('click', openImportCsvModal);

    bindPagination('tasks-pg', page, (newOffset) => {
      f.offset = newOffset;
      renderCurrentSection();
    });

    container.querySelectorAll('[data-open-task]').forEach((tr) => {
      tr.addEventListener('click', () => openTaskModal(Number(tr.dataset.openTask)));
    });
  }

  async function openCreateTaskModal(defaultProjectId = null) {
    const pid = defaultProjectId || (STATE.projects[0] ? STATE.projects[0].project_id : '');
    openModal(
      'Новая задача',
      `
        <form id="form-new-task">
          <div class="form-grid">
            <div class="form-group">
              <label>Проект *</label>
              <select name="project_id" id="nt-project" class="input" required>
                ${STATE.projects
                  .map((p) => `<option value="${p.project_id}" ${String(p.project_id) === String(pid) ? 'selected' : ''}>${esc(p.code)} — ${esc(p.name)}</option>`)
                  .join('')}
              </select>
            </div>
            <div class="form-group">
              <label>Приоритет (1 = высший, 5 = низший)</label>
              <input name="priority" type="number" min="1" max="5" value="3" class="input" required />
            </div>
            <div class="form-group full">
              <label>Название задачи *</label>
              <input name="title" class="input" required maxlength="200" placeholder="Кратко: что нужно сделать" />
            </div>
            <div class="form-group full">
              <label>Описание</label>
              <textarea name="description" class="input" rows="2"></textarea>
            </div>
            <div class="form-group">
              <label>Исполнитель (участник проекта)</label>
              <select name="assignee_id" id="nt-assignee" class="input"><option value="">Без исполнителя</option></select>
            </div>
            <div class="form-group">
              <label>Спринт проекта</label>
              <select name="sprint_id" id="nt-sprint" class="input"><option value="">В бэклог (без спринта)</option></select>
            </div>
            <div class="form-group">
              <label>Оценка (часов)</label>
              <input name="estimate_hours" type="number" step="0.5" min="0" class="input" />
            </div>
            <div class="form-group">
              <label>Срок выполнения</label>
              <input name="due_date" type="date" class="input" />
            </div>
          </div>
          <div class="form-actions">
            <button type="button" class="btn btn-secondary" onclick="document.getElementById('modal-close').click()">Отмена</button>
            <button type="submit" class="btn btn-primary">Создать задачу</button>
          </div>
        </form>
      `
    );

    async function loadProjectOptions(projectId) {
      if (!projectId) return;
      const [members, sprintsPage] = await Promise.all([
        api(`/api/projects/${projectId}/members`),
        api(`/api/projects/${projectId}/sprints?limit=100`),
      ]);
      document.getElementById('nt-assignee').innerHTML =
        `<option value="">Без исполнителя</option>` +
        members.map((m) => `<option value="${m.user_id}">${esc(m.full_name)} (${esc(ROLE_LABEL[m.role] || m.role)})</option>`).join('');
      document.getElementById('nt-sprint').innerHTML =
        `<option value="">В бэклог (без спринта)</option>` +
        (sprintsPage.items || [])
          .map((s) => `<option value="${s.sprint_id}">Спринт #${s.number} (${s.status})</option>`)
          .join('');
    }

    const projSel = document.getElementById('nt-project');
    projSel.addEventListener('change', () => loadProjectOptions(projSel.value));
    await loadProjectOptions(projSel.value);

    document.getElementById('form-new-task').addEventListener('submit', async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const body = {
        project_id: Number(fd.get('project_id')),
        title: String(fd.get('title')).trim(),
        description: fd.get('description') ? String(fd.get('description')).trim() : null,
        priority: Number(fd.get('priority')),
        estimate_hours: fd.get('estimate_hours') !== '' ? Number(fd.get('estimate_hours')) : null,
        due_date: fd.get('due_date') || null,
        assignee_id: fd.get('assignee_id') ? Number(fd.get('assignee_id')) : null,
        sprint_id: fd.get('sprint_id') ? Number(fd.get('sprint_id')) : null,
      };
      try {
        const created = await api('/api/tasks', { method: 'POST', body });
        closeModal();
        showToast('success', `Задача ${created.task_key} создана`);
        renderCurrentSection();
      } catch (err) {
        handleError(err);
      }
    });
  }

  async function openTaskModal(taskId) {
    openModal('Карточка задачи', '<div class="loading-box">Загрузка задачи…</div>', { wide: true });
    try {
      const task = await api(`/api/tasks/${taskId}`);
      const [members, sprintsPage, commentsPage, worklogsPage] = await Promise.all([
        api(`/api/projects/${task.project_id}/members`),
        api(`/api/projects/${task.project_id}/sprints?limit=100`),
        api(`/api/tasks/${taskId}/comments?limit=50`),
        api(`/api/worklogs?task_id=${taskId}&limit=50`),
      ]);
      const sprints = sprintsPage.items || [];
      const comments = commentsPage.items || [];
      const worklogs = worklogsPage.items || [];
      const totalLogged = worklogs.reduce((a, w) => a + Number(w.hours || 0), 0);

      openModal(
        `${task.task_key} — ${task.title}`,
        `
          <div class="inline-list" style="margin-bottom:14px">
            ${renderBadge(TASK_STATUS_LABEL, task.status)}
            <span class="badge badge-neutral">Приоритет P${task.priority}</span>
            <span class="badge badge-neutral">Оценка: ${task.estimate_hours !== null ? fmtNum(task.estimate_hours) + ' ч' : 'нет'}</span>
            <span class="badge badge-info">Списано: ${fmtNum(totalLogged)} ч</span>
            ${task.overdue ? '<span class="badge badge-danger">Просрочена</span>' : ''}
          </div>

          <div class="section-divider" style="margin-top:0;border-top:none;padding-top:0">Сменить статус (одна транзакция + история)</div>
          <form id="form-task-transition">
            <div class="form-grid">
              <div class="form-group">
                <label>Новый статус</label>
                <select name="status" class="input">
                  ${Object.entries(TASK_STATUS_LABEL)
                    .map(([k, [lbl]]) => `<option value="${k}" ${task.status === k ? 'selected' : ''}>${lbl} (${k})</option>`)
                    .join('')}
                </select>
              </div>
              <div class="form-group">
                <label>Комментарий к переходу (необязательно)</label>
                <input name="comment" class="input" placeholder="Причина или итог этапа…" />
              </div>
            </div>
            <div style="margin-top:8px">
              <button type="submit" class="btn btn-primary btn-sm">Применить статус</button>
              <span class="form-hint" style="margin-left:8px">Правила переходов проверяет триггер БД (PM001 / PM002)</span>
            </div>
          </form>

          <div class="section-divider">Параметры задачи</div>
          <form id="form-task-edit">
            <div class="form-grid">
              <div class="form-group">
                <label>Исполнитель</label>
                <select name="assignee_id" class="input">
                  <option value="">Без исполнителя</option>
                  ${members
                    .map((m) => `<option value="${m.user_id}" ${task.assignee_id === m.user_id ? 'selected' : ''}>${esc(m.full_name)}</option>`)
                    .join('')}
                </select>
              </div>
              <div class="form-group">
                <label>Спринт</label>
                <select name="sprint_id" class="input">
                  <option value="">Без спринта</option>
                  ${sprints
                    .map((s) => `<option value="${s.sprint_id}" ${task.sprint_id === s.sprint_id ? 'selected' : ''}>Спринт #${s.number} (${s.status})</option>`)
                    .join('')}
                </select>
              </div>
              <div class="form-group">
                <label>Оценка (часов)</label>
                <input name="estimate_hours" type="number" step="0.5" min="0" value="${task.estimate_hours !== null ? esc(task.estimate_hours) : ''}" class="input" />
              </div>
              <div class="form-group">
                <label>Срок выполнения</label>
                <input name="due_date" type="date" value="${task.due_date ? esc(task.due_date) : ''}" class="input" />
              </div>
            </div>
            <div style="margin-top:8px;display:flex;justify-content:space-between;align-items:center">
              <button type="submit" class="btn btn-secondary btn-sm">Сохранить параметры</button>
              <button type="button" id="btn-delete-task" class="btn btn-danger btn-sm">Удалить задачу</button>
            </div>
          </form>

          <div class="section-divider">Списать часы на эту задачу</div>
          <form id="form-task-worklog">
            <div class="form-grid">
              <div class="form-group">
                <label>Сотрудник</label>
                <select name="user_id" class="input" required>
                  ${members
                    .map(
                      (m) =>
                        `<option value="${m.user_id}" ${String(m.user_id) === String(STATE.currentUserId || task.assignee_id) ? 'selected' : ''}>${esc(m.full_name)}</option>`
                    )
                    .join('')}
                </select>
              </div>
              <div class="form-group">
                <label>Дата</label>
                <input name="work_date" type="date" value="${todayISO()}" class="input" required />
              </div>
              <div class="form-group">
                <label>Часы (0.1 – 24)</label>
                <input name="hours" type="number" step="0.5" min="0.1" max="24" value="2" class="input" required />
              </div>
              <div class="form-group">
                <label>Комментарий</label>
                <input name="note" class="input" maxlength="200" placeholder="Что было сделано" />
              </div>
            </div>
            <div style="margin-top:8px">
              <button type="submit" class="btn btn-success btn-sm">+ Списать часы</button>
              <span class="form-hint" style="margin-left:8px">Доступно в статусах in_progress / review (PM006 / PM007)</span>
            </div>
          </form>

          <div class="section-divider">Комментарии (${comments.length})</div>
          <div>
            ${
              comments.length
                ? comments
                    .map(
                      (c) => `
                        <div class="comment-item">
                          <div class="comment-meta">
                            <span><strong>${esc(c.author_name || userNameById(c.author_id))}</strong> · ${fmtDateTime(c.created_at)}</span>
                            <button class="btn-icon" data-del-comment="${c.comment_id}" title="Удалить">✕</button>
                          </div>
                          <div>${esc(c.body)}</div>
                        </div>
                      `
                    )
                    .join('')
                : '<div class="form-hint" style="margin-bottom:8px">Комментариев пока нет</div>'
            }
          </div>
          <form id="form-add-comment" style="display:flex;gap:8px;margin-top:8px">
            <input name="body" class="input" style="flex:1" placeholder="Написать комментарий…" required />
            <button type="submit" class="btn btn-secondary btn-sm">Отправить</button>
          </form>
        `,
        { wide: true }
      );

      document.getElementById('form-task-transition').addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const comment = String(fd.get('comment') || '').trim();
        const body = { status: fd.get('status') };
        if (comment) {
          body.comment = comment;
          body.author_id = Number(STATE.currentUserId || (STATE.users[0] && STATE.users[0].user_id));
        }
        try {
          await api(`/api/tasks/${taskId}/transition`, { method: 'POST', body });
          showToast('success', 'Статус задачи обновлён');
          openTaskModal(taskId);
          renderCurrentSection();
        } catch (err) {
          handleError(err);
        }
      });

      document.getElementById('form-task-edit').addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const body = {
          assignee_id: fd.get('assignee_id') ? Number(fd.get('assignee_id')) : null,
          sprint_id: fd.get('sprint_id') ? Number(fd.get('sprint_id')) : null,
          estimate_hours: fd.get('estimate_hours') !== '' ? Number(fd.get('estimate_hours')) : null,
          due_date: fd.get('due_date') || null,
        };
        try {
          await api(`/api/tasks/${taskId}`, { method: 'PATCH', body });
          showToast('success', 'Параметры задачи сохранены');
          openTaskModal(taskId);
          renderCurrentSection();
        } catch (err) {
          handleError(err);
        }
      });

      document.getElementById('btn-delete-task').addEventListener('click', async () => {
        if (!confirm(`Удалить задачу ${task.task_key}?`)) return;
        try {
          await api(`/api/tasks/${taskId}`, { method: 'DELETE' });
          closeModal();
          showToast('success', `Задача ${task.task_key} удалена`);
          renderCurrentSection();
        } catch (err) {
          handleError(err);
        }
      });

      document.getElementById('form-task-worklog').addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await api('/api/worklogs', {
            method: 'POST',
            body: {
              task_id: taskId,
              user_id: Number(fd.get('user_id')),
              work_date: fd.get('work_date'),
              hours: Number(fd.get('hours')),
              note: fd.get('note') ? String(fd.get('note')).trim() : null,
            },
          });
          showToast('success', 'Часы успешно списаны');
          openTaskModal(taskId);
        } catch (err) {
          handleError(err);
        }
      });

      document.getElementById('form-add-comment').addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const authorId = Number(STATE.currentUserId || (STATE.users[0] && STATE.users[0].user_id));
        try {
          await api(`/api/tasks/${taskId}/comments`, {
            method: 'POST',
            body: { author_id: authorId, body: String(fd.get('body')) },
          });
          showToast('success', 'Комментарий добавлен');
          openTaskModal(taskId);
        } catch (err) {
          handleError(err);
        }
      });

      document.querySelectorAll('[data-del-comment]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          try {
            await api(`/api/comments/${btn.dataset.delComment}`, { method: 'DELETE' });
            showToast('success', 'Комментарий удалён');
            openTaskModal(taskId);
          } catch (err) {
            handleError(err);
          }
        });
      });
    } catch (err) {
      closeModal();
      handleError(err);
    }
  }

  function openImportCsvModal() {
    openModal(
      'Пакетный импорт задач из CSV',
      `
        <div class="info-box">
          Ожидаемые колонки CSV (UTF-8):<br/>
          <code>project_code,title,description,priority,estimate_hours,due_date,assignee_email</code>
        </div>
        <form id="form-csv-import">
          <div class="form-group">
            <label>Выберите CSV-файл</label>
            <input name="file" type="file" accept=".csv,text/csv" class="input" required />
          </div>
          <div class="form-actions">
            <button type="button" class="btn btn-secondary" onclick="document.getElementById('modal-close').click()">Отмена</button>
            <button type="submit" class="btn btn-primary">Загрузить и проверить</button>
          </div>
        </form>
        <div id="csv-result"></div>
      `,
      { wide: true }
    );

    document.getElementById('form-csv-import').addEventListener('submit', async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const resBox = document.getElementById('csv-result');
      resBox.innerHTML = '<div class="loading-box">Импорт…</div>';
      try {
        const batch = await api('/api/imports/tasks', { method: 'POST', body: fd });
        showToast('success', `Импорт #${batch.batch_id}: загружено ${batch.loaded}, отклонено ${batch.rejected}`);
        resBox.innerHTML = `
          <div class="section-divider">Результат пакета #${batch.batch_id}: загружено ${batch.loaded}, отклонено ${batch.rejected}</div>
          <div class="table-wrap" style="max-height:260px;overflow:auto">
            <table>
              <thead><tr><th>Стр.</th><th>Проект</th><th>Название</th><th>Статус</th></tr></thead>
              <tbody>
                ${(batch.rows || [])
                  .map(
                    (r) => `
                      <tr>
                        <td>${r.line_no}</td>
                        <td>${esc(r.project_code)}</td>
                        <td>${esc(r.title)}</td>
                        <td>${r.error ? `<span class="badge badge-danger">${esc(r.error)}</span>` : `<span class="badge badge-success">OK (task #${r.task_id})</span>`}</td>
                      </tr>
                    `
                  )
                  .join('')}
              </tbody>
            </table>
          </div>
        `;
        renderCurrentSection();
      } catch (err) {
        resBox.innerHTML = '';
        handleError(err);
      }
    });
  }

  // =====================================================================
  // 4. WORKLOGS
  // =====================================================================

  async function renderWorklogs(container) {
    const f = STATE.worklogsFilter;
    const qs = new URLSearchParams({
      limit: String(f.limit),
      offset: String(f.offset),
      sort_by: 'work_date',
      sort_dir: 'desc',
    });
    if (f.project_id) qs.set('project_id', f.project_id);
    if (f.user_id) qs.set('user_id', f.user_id);
    if (f.date_from) qs.set('date_from', f.date_from);
    if (f.date_to) qs.set('date_to', f.date_to);

    const page = await api(`/api/worklogs?${qs.toString()}`);
    const items = page.items || [];

    container.innerHTML = `
      <div class="info-box">
        Трудозатраты — финансовый факт: удаление запрещено правами БД, но часы можно скорректировать для задач в статусах <strong>in_progress</strong> / <strong>review</strong> (суточный лимит — 24 ч, код PM006).
      </div>

      <div class="toolbar">
        <div class="filters">
          <select id="wf-project" class="input">
            <option value="">Все проекты</option>
            ${STATE.projects
              .map((p) => `<option value="${p.project_id}" ${String(f.project_id) === String(p.project_id) ? 'selected' : ''}>${esc(p.code)} — ${esc(p.name)}</option>`)
              .join('')}
          </select>
          <select id="wf-user" class="input">
            <option value="">Все сотрудники</option>
            ${STATE.users
              .map((u) => `<option value="${u.user_id}" ${String(f.user_id) === String(u.user_id) ? 'selected' : ''}>${esc(u.full_name)}</option>`)
              .join('')}
          </select>
          <input id="wf-from" type="date" class="input" value="${esc(f.date_from)}" title="Дата от" />
          <input id="wf-to" type="date" class="input" value="${esc(f.date_to)}" title="Дата до" />
        </div>
        <button id="btn-new-worklog" class="btn btn-primary">+ Списать часы</button>
      </div>

      <div class="card">
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Дата</th><th>Сотрудник</th><th>Задача</th><th class="num">Часы</th><th>Комментарий</th><th></th></tr>
            </thead>
            <tbody>
              ${
                items.length
                  ? items
                      .map(
                        (w) => `
                          <tr>
                            <td>${fmtDate(w.work_date)}</td>
                            <td><strong>${esc(userNameById(w.user_id))}</strong></td>
                            <td><a href="#" data-jump-task="${w.task_id}" style="color:var(--primary)">Задача #${w.task_id}</a></td>
                            <td class="num"><strong>${fmtNum(w.hours)} ч</strong></td>
                            <td>${esc(w.note || '—')}</td>
                            <td class="num">
                              <button class="btn btn-secondary btn-sm" data-edit-wl="${w.worklog_id}" data-hours="${w.hours}" data-note="${esc(w.note || '')}">Скорректировать</button>
                            </td>
                          </tr>
                        `
                      )
                      .join('')
                  : '<tr><td colspan="6" class="empty-box">Списаний часов не найдено</td></tr>'
              }
            </tbody>
          </table>
        </div>
        ${renderPagination(page, 'wl-pg')}
      </div>
    `;

    const applyFilter = () => {
      f.project_id = document.getElementById('wf-project').value;
      f.user_id = document.getElementById('wf-user').value;
      f.date_from = document.getElementById('wf-from').value;
      f.date_to = document.getElementById('wf-to').value;
      f.offset = 0;
      renderCurrentSection();
    };
    ['wf-project', 'wf-user', 'wf-from', 'wf-to'].forEach((id) => {
      document.getElementById(id).addEventListener('change', applyFilter);
    });

    bindPagination('wl-pg', page, (newOffset) => {
      f.offset = newOffset;
      renderCurrentSection();
    });

    document.getElementById('btn-new-worklog').addEventListener('click', openCreateWorklogModal);

    container.querySelectorAll('[data-jump-task]').forEach((a) => {
      a.addEventListener('click', (e) => {
        e.preventDefault();
        openTaskModal(Number(a.dataset.jumpTask));
      });
    });

    container.querySelectorAll('[data-edit-wl]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const id = Number(btn.dataset.editWl);
        openModal(
          `Скорректировать списание #${id}`,
          `
            <form id="form-edit-wl">
              <div class="form-grid">
                <div class="form-group">
                  <label>Часы (0.1 – 24)</label>
                  <input name="hours" type="number" step="0.5" min="0.1" max="24" value="${esc(btn.dataset.hours)}" class="input" required />
                </div>
                <div class="form-group">
                  <label>Комментарий</label>
                  <input name="note" value="${esc(btn.dataset.note)}" class="input" maxlength="200" />
                </div>
              </div>
              <div class="form-actions">
                <button type="button" class="btn btn-secondary" onclick="document.getElementById('modal-close').click()">Отмена</button>
                <button type="submit" class="btn btn-primary">Сохранить</button>
              </div>
            </form>
          `
        );
        document.getElementById('form-edit-wl').addEventListener('submit', async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            await api(`/api/worklogs/${id}`, {
              method: 'PATCH',
              body: { hours: Number(fd.get('hours')), note: String(fd.get('note') || '').trim() || null },
            });
            closeModal();
            showToast('success', 'Списание скорректировано');
            renderCurrentSection();
          } catch (err) {
            handleError(err);
          }
        });
      });
    });
  }

  async function openCreateWorklogModal() {
    const pid = STATE.projects[0] ? STATE.projects[0].project_id : '';
    openModal(
      'Списать часы',
      `
        <form id="form-new-wl">
          <div class="form-grid">
            <div class="form-group">
              <label>Проект</label>
              <select id="nwl-project" class="input">
                ${STATE.projects.map((p) => `<option value="${p.project_id}">${esc(p.code)} — ${esc(p.name)}</option>`).join('')}
              </select>
            </div>
            <div class="form-group">
              <label>Задача *</label>
              <select name="task_id" id="nwl-task" class="input" required></select>
            </div>
            <div class="form-group">
              <label>Сотрудник *</label>
              <select name="user_id" id="nwl-user" class="input" required></select>
            </div>
            <div class="form-group">
              <label>Дата работ *</label>
              <input name="work_date" type="date" value="${todayISO()}" class="input" required />
            </div>
            <div class="form-group">
              <label>Часы (0.1 – 24) *</label>
              <input name="hours" type="number" step="0.5" min="0.1" max="24" value="4" class="input" required />
            </div>
            <div class="form-group">
              <label>Комментарий</label>
              <input name="note" class="input" maxlength="200" placeholder="Описание выполненной работы" />
            </div>
          </div>
          <div class="form-actions">
            <button type="button" class="btn btn-secondary" onclick="document.getElementById('modal-close').click()">Отмена</button>
            <button type="submit" class="btn btn-primary">Списать</button>
          </div>
        </form>
      `
    );

    async function loadForProject(projectId) {
      if (!projectId) return;
      const [tasksPage, members] = await Promise.all([
        api(`/api/tasks?project_id=${projectId}&limit=100`),
        api(`/api/projects/${projectId}/members`),
      ]);
      const tasks = tasksPage.items || [];
      document.getElementById('nwl-task').innerHTML = tasks.length
        ? tasks.map((t) => `<option value="${t.task_id}">${esc(t.task_key)} (${t.status}) — ${esc(t.title)}</option>`).join('')
        : '<option value="">Нет задач в проекте</option>';
      document.getElementById('nwl-user').innerHTML = members.length
        ? members
            .map(
              (m) =>
                `<option value="${m.user_id}" ${String(m.user_id) === String(STATE.currentUserId) ? 'selected' : ''}>${esc(m.full_name)}</option>`
            )
            .join('')
        : STATE.users.map((u) => `<option value="${u.user_id}">${esc(u.full_name)}</option>`).join('');
    }

    const pSel = document.getElementById('nwl-project');
    pSel.addEventListener('change', () => loadForProject(pSel.value));
    await loadForProject(pid);

    document.getElementById('form-new-wl').addEventListener('submit', async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        await api('/api/worklogs', {
          method: 'POST',
          body: {
            task_id: Number(fd.get('task_id')),
            user_id: Number(fd.get('user_id')),
            work_date: fd.get('work_date'),
            hours: Number(fd.get('hours')),
            note: fd.get('note') ? String(fd.get('note')).trim() : null,
          },
        });
        closeModal();
        showToast('success', 'Часы успешно списаны');
        renderCurrentSection();
      } catch (err) {
        handleError(err);
      }
    });
  }

  // =====================================================================
  // 5. DIRECTORY (USERS + RATES & CUSTOMERS)
  // =====================================================================

  async function renderDirectory(container) {
    container.innerHTML = `
      <div class="tabs">
        <button class="tab-btn ${STATE.directoryTab === 'users' ? 'active' : ''}" data-dtab="users">Сотрудники (${STATE.users.length})</button>
        <button class="tab-btn ${STATE.directoryTab === 'customers' ? 'active' : ''}" data-dtab="customers">Заказчики (${STATE.customers.length})</button>
      </div>
      <div id="directory-body"></div>
    `;

    container.querySelectorAll('[data-dtab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        STATE.directoryTab = btn.dataset.dtab;
        renderDirectory(container);
      });
    });

    const body = document.getElementById('directory-body');
    if (STATE.directoryTab === 'users') {
      body.innerHTML = `
        <div class="toolbar">
          <span class="form-hint">Нажмите «Ставки», чтобы посмотреть историю почасовой себестоимости сотрудника или добавить новый период.</span>
          <button id="btn-new-user" class="btn btn-primary">+ Новый сотрудник</button>
        </div>
        <div class="card">
          <div class="table-wrap">
            <table>
              <thead><tr><th>ID</th><th>ФИО</th><th>Email</th><th>Создан</th><th></th></tr></thead>
              <tbody>
                ${STATE.users
                  .map(
                    (u) => `
                      <tr>
                        <td>#${u.user_id}</td>
                        <td><strong>${esc(u.full_name)}</strong></td>
                        <td>${esc(u.email)}</td>
                        <td>${fmtDate(u.created_at)}</td>
                        <td class="num"><button class="btn btn-secondary btn-sm" data-user-rates="${u.user_id}">Ставки</button></td>
                      </tr>
                    `
                  )
                  .join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;

      document.getElementById('btn-new-user').addEventListener('click', () => {
        openModal(
          'Новый сотрудник',
          `
            <form id="form-new-user">
              <div class="form-grid">
                <div class="form-group full">
                  <label>ФИО *</label>
                  <input name="full_name" class="input" required maxlength="100" placeholder="Иванов Иван" />
                </div>
                <div class="form-group full">
                  <label>Email *</label>
                  <input name="email" type="email" class="input" required maxlength="100" placeholder="ivanov@studio.local" />
                </div>
              </div>
              <div class="form-actions">
                <button type="button" class="btn btn-secondary" onclick="document.getElementById('modal-close').click()">Отмена</button>
                <button type="submit" class="btn btn-primary">Создать</button>
              </div>
            </form>
          `
        );
        document.getElementById('form-new-user').addEventListener('submit', async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            await api('/api/users', {
              method: 'POST',
              body: { full_name: String(fd.get('full_name')).trim(), email: String(fd.get('email')).trim() },
            });
            closeModal();
            showToast('success', 'Сотрудник добавлен');
            await loadReferences();
            renderDirectory(container);
          } catch (err) {
            handleError(err);
          }
        });
      });

      body.querySelectorAll('[data-user-rates]').forEach((btn) => {
        btn.addEventListener('click', () => openUserRatesModal(Number(btn.dataset.userRates)));
      });
    } else {
      body.innerHTML = `
        <div class="toolbar">
          <span class="form-hint">Организации-заказчики коммерческих проектов студии.</span>
          <button id="btn-new-customer" class="btn btn-primary">+ Новый заказчик</button>
        </div>
        <div class="card">
          <div class="table-wrap">
            <table>
              <thead><tr><th>ID</th><th>Наименование</th><th>Контактное лицо</th><th>Email</th></tr></thead>
              <tbody>
                ${STATE.customers
                  .map(
                    (c) => `
                      <tr>
                        <td>#${c.customer_id}</td>
                        <td><strong>${esc(c.name)}</strong></td>
                        <td>${esc(c.contact_name || '—')}</td>
                        <td>${esc(c.email)}</td>
                      </tr>
                    `
                  )
                  .join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;

      document.getElementById('btn-new-customer').addEventListener('click', () => {
        openModal(
          'Новый заказчик',
          `
            <form id="form-new-customer">
              <div class="form-grid">
                <div class="form-group full">
                  <label>Наименование компании *</label>
                  <input name="name" class="input" required maxlength="150" placeholder="ООО Вектор" />
                </div>
                <div class="form-group">
                  <label>Контактное лицо</label>
                  <input name="contact_name" class="input" maxlength="100" />
                </div>
                <div class="form-group">
                  <label>Email *</label>
                  <input name="email" type="email" class="input" required maxlength="100" />
                </div>
              </div>
              <div class="form-actions">
                <button type="button" class="btn btn-secondary" onclick="document.getElementById('modal-close').click()">Отмена</button>
                <button type="submit" class="btn btn-primary">Создать</button>
              </div>
            </form>
          `
        );
        document.getElementById('form-new-customer').addEventListener('submit', async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            await api('/api/customers', {
              method: 'POST',
              body: {
                name: String(fd.get('name')).trim(),
                contact_name: fd.get('contact_name') ? String(fd.get('contact_name')).trim() : null,
                email: String(fd.get('email')).trim(),
              },
            });
            closeModal();
            showToast('success', 'Заказчик добавлен');
            await loadReferences();
            renderDirectory(container);
          } catch (err) {
            handleError(err);
          }
        });
      });
    }
  }

  async function openUserRatesModal(userId) {
    try {
      const rates = await api(`/api/users/${userId}/rates`);
      const hasOpenRate = rates.some((r) => !r.valid_to);
      openModal(
        `Часовые ставки — ${userNameById(userId)}`,
        `
          <div class="table-wrap" style="margin-bottom:14px">
            <table>
              <thead><tr><th class="num">Ставка (₽/ч)</th><th>Действует с</th><th>Действует по</th></tr></thead>
              <tbody>
                ${
                  rates.length
                    ? rates
                        .map(
                          (r) =>
                            `<tr><td class="num"><strong>${fmtMoney(r.hourly_cost)}</strong></td><td>${fmtDate(r.valid_from)}</td><td>${r.valid_to ? fmtDate(r.valid_to) : 'бессрочно'}</td></tr>`
                        )
                        .join('')
                    : '<tr><td colspan="3" class="empty-box">Ставки не заданы</td></tr>'
                }
              </tbody>
            </table>
          </div>
          <div class="section-divider">Добавить период ставки</div>
          <form id="form-new-rate">
            <div class="form-grid">
              <div class="form-group">
                <label>Ставка (₽/ч) *</label>
                <input name="hourly_cost" type="number" step="0.01" min="1" class="input" required />
              </div>
              <div class="form-group">
                <label>Действует с *</label>
                <input name="valid_from" type="date" value="${todayISO()}" class="input" required />
              </div>
              <div class="form-group full">
                <label>Действует по (пусто = бессрочно)</label>
                <input name="valid_to" type="date" class="input" />
              </div>
              ${
                hasOpenRate
                  ? `
              <div class="form-group full">
                <label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-weight:500">
                  <input name="close_previous" type="checkbox" checked />
                  <span>Закрыть текущую бессрочную ставку днём ранее</span>
                </label>
              </div>`
                  : ''
              }
            </div>
            <div class="form-hint" style="margin-top:6px">Периоды одного сотрудника не могут пересекаться (ограничение EXCLUDE 23P01).</div>
            <div class="form-actions">
              <button type="button" class="btn btn-secondary" onclick="document.getElementById('modal-close').click()">Закрыть</button>
              <button type="submit" class="btn btn-primary">Добавить ставку</button>
            </div>
          </form>
        `
      );
      document.getElementById('form-new-rate').addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await api(`/api/users/${userId}/rates`, {
            method: 'POST',
            body: {
              hourly_cost: Number(fd.get('hourly_cost')),
              valid_from: fd.get('valid_from'),
              valid_to: fd.get('valid_to') || null,
              close_previous: fd.get('close_previous') === 'on',
            },
          });
          showToast('success', 'Ставка добавлена');
          openUserRatesModal(userId);
        } catch (err) {
          handleError(err);
        }
      });
    } catch (err) {
      handleError(err);
    }
  }

  // =====================================================================
  // 6. REPORTS
  // =====================================================================

  async function renderReports(container) {
    const todayParam = STATE.reportDate ? `?today=${encodeURIComponent(STATE.reportDate)}` : '';
    const tabMap = {
      risks: { label: '1. Риски сроков', url: `/api/reports/risks${todayParam}` },
      planfact: { label: '2. План/факт договоров', url: `/api/reports/contracts-plan-fact${todayParam}` },
      pnl: { label: '3. P&L договоров', url: `/api/reports/contracts-pnl${todayParam}` },
      utilization: { label: '4. Утилизация команды', url: `/api/reports/utilization${todayParam}` },
    };

    const current = tabMap[STATE.reportTab] || tabMap.risks;
    const rows = await api(current.url);

    container.innerHTML = `
      <div class="toolbar">
        <div class="tabs" style="margin-bottom:0;border-bottom:none">
          ${Object.entries(tabMap)
            .map(([k, cfg]) => `<button class="tab-btn ${STATE.reportTab === k ? 'active' : ''}" data-rtab="${k}">${cfg.label}</button>`)
            .join('')}
        </div>
        <div class="filters">
          <label class="form-hint">Дата расчёта:</label>
          <input id="rep-date" type="date" class="input input-sm" value="${esc(STATE.reportDate)}" />
          ${STATE.reportDate ? '<button id="rep-date-clear" class="btn btn-secondary btn-sm">Сегодня (БД)</button>' : ''}
        </div>
      </div>

      <div class="card">
        <div class="table-wrap">${renderReportTable(STATE.reportTab, rows)}</div>
      </div>
    `;

    container.querySelectorAll('[data-rtab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        STATE.reportTab = btn.dataset.rtab;
        renderCurrentSection();
      });
    });
    document.getElementById('rep-date').addEventListener('change', (e) => {
      STATE.reportDate = e.target.value;
      renderCurrentSection();
    });
    const clearBtn = document.getElementById('rep-date-clear');
    if (clearBtn) {
      clearBtn.addEventListener('click', () => {
        STATE.reportDate = '';
        renderCurrentSection();
      });
    }
  }

  function renderReportTable(tab, rows) {
    if (!rows || !rows.length) return '<div class="empty-box">Отчёт не вернул строк</div>';

    if (tab === 'risks') {
      return `
        <table>
          <thead>
            <tr>
              <th>Проект</th><th>Руководитель</th><th>Дедлайн</th><th class="num">Дней</th>
              <th class="num">Прогресс</th><th class="num">Осталось ч</th><th class="num">Просроч.</th>
              <th>Узкое место</th><th>Риск</th>
            </tr>
          </thead>
          <tbody>
            ${rows
              .map(
                (r) => `
                  <tr>
                    <td><strong>${esc(r.project)}</strong></td>
                    <td>${esc(r.owner)}</td>
                    <td>${fmtDate(r.deadline)}</td>
                    <td class="num">${r.days_left ?? '—'}</td>
                    <td class="num">${r.done}/${r.tasks} (${fmtNum(r.progress_pct)}%)</td>
                    <td class="num">${fmtNum(r.hours_left)} ч</td>
                    <td class="num">${r.overdue}</td>
                    <td>${esc(r.bottleneck || '—')}</td>
                    <td>${verdictBadge(r.risk)}</td>
                  </tr>
                `
              )
              .join('')}
          </tbody>
        </table>
      `;
    }

    if (tab === 'planfact') {
      return `
        <table>
          <thead>
            <tr>
              <th>Код</th><th>Заказчик</th><th>Договор</th>
              <th class="num">Бюджет ч</th><th class="num">Факт ч</th><th class="num">Прогноз ч</th>
              <th class="num">% бюджета</th><th class="num">₽/ч</th><th>Прогноз конца</th><th>Вердикт</th>
            </tr>
          </thead>
          <tbody>
            ${rows
              .map(
                (r) => `
                  <tr>
                    <td><strong>${esc(r.code)}</strong></td>
                    <td>${esc(r.customer)}</td>
                    <td>${esc(r.number)}</td>
                    <td class="num">${fmtNum(r.budget_hours)}</td>
                    <td class="num">${fmtNum(r.fact_hours)}</td>
                    <td class="num">${fmtNum(r.forecast_hours)}</td>
                    <td class="num">${fmtNum(r.budget_pct)}%</td>
                    <td class="num">${fmtMoney(r.rub_per_hour)}</td>
                    <td>${fmtDate(r.forecast_end)}</td>
                    <td>${verdictBadge(r.verdict)}</td>
                  </tr>
                `
              )
              .join('')}
          </tbody>
        </table>
      `;
    }

    if (tab === 'pnl') {
      return `
        <table>
          <thead>
            <tr>
              <th>Код</th><th>Заказчик</th><th>Договор</th>
              <th class="num">Сумма</th><th class="num">Оплачено</th><th class="num">Факт ч</th>
              <th class="num">Себестоимость</th><th class="num">Прибыль</th><th class="num">Маржа</th><th>Вердикт</th>
            </tr>
          </thead>
          <tbody>
            ${rows
              .map(
                (r) => `
                  <tr>
                    <td><strong>${esc(r.code)}</strong></td>
                    <td>${esc(r.customer)}</td>
                    <td>${esc(r.contract_number)}</td>
                    <td class="num">${fmtMoney(r.contract_amount)}</td>
                    <td class="num">${fmtMoney(r.paid_amount)}</td>
                    <td class="num">${fmtNum(r.fact_hours)}</td>
                    <td class="num">${fmtMoney(r.fact_cost)}</td>
                    <td class="num">${fmtMoney(r.gross_profit)}</td>
                    <td class="num">${r.margin_pct !== null ? fmtNum(r.margin_pct) + '%' : '—'}</td>
                    <td>${verdictBadge(r.verdict)}</td>
                  </tr>
                `
              )
              .join('')}
          </tbody>
        </table>
      `;
    }

    return `
      <table>
        <thead>
          <tr>
            <th>Сотрудник</th><th>Основная роль</th><th class="num">Аллокация</th><th class="num">Свободно</th>
            <th class="num">Клиент. ч</th><th class="num">Внутр. ч</th><th class="num">Всего ч</th>
            <th class="num">Billable %</th><th class="num">Себестоимость</th>
          </tr>
        </thead>
        <tbody>
          ${rows
            .map(
              (r) => `
                <tr>
                  <td><strong>${esc(r.full_name)}</strong></td>
                  <td>${esc(ROLE_LABEL[r.main_role] || r.main_role)}</td>
                  <td class="num">${r.active_allocation_pct}%</td>
                  <td class="num">${r.free_capacity_pct}%</td>
                  <td class="num">${fmtNum(r.billable_hours)}</td>
                  <td class="num">${fmtNum(r.internal_hours)}</td>
                  <td class="num"><strong>${fmtNum(r.total_hours)}</strong></td>
                  <td class="num">${r.billable_pct !== null ? fmtNum(r.billable_pct) + '%' : '—'}</td>
                  <td class="num">${fmtMoney(r.total_cost)}</td>
                </tr>
              `
            )
            .join('')}
        </tbody>
      </table>
    `;
  }

  // =====================================================================
  // 7. AUDIT LOG
  // =====================================================================

  async function renderAudit(container) {
    const f = STATE.auditFilter;
    const qs = new URLSearchParams({ limit: String(f.limit), offset: String(f.offset) });
    if (f.table_name) qs.set('table_name', f.table_name);
    if (f.operation) qs.set('operation', f.operation);
    if (f.app_user_id) qs.set('app_user_id', f.app_user_id);

    const page = await api(`/api/audit-log?${qs.toString()}`);
    const items = page.items || [];
    const tables = ['projects', 'tasks', 'project_members', 'sprints', 'contracts', 'contract_milestones', 'worklogs', 'employee_rates'];

    container.innerHTML = `
      <div class="toolbar">
        <div class="filters">
          <select id="af-table" class="input">
            <option value="">Все таблицы</option>
            ${tables.map((t) => `<option value="${t}" ${f.table_name === t ? 'selected' : ''}>${t}</option>`).join('')}
          </select>
          <select id="af-op" class="input">
            <option value="">Все операции</option>
            <option value="INSERT" ${f.operation === 'INSERT' ? 'selected' : ''}>INSERT</option>
            <option value="UPDATE" ${f.operation === 'UPDATE' ? 'selected' : ''}>UPDATE</option>
            <option value="DELETE" ${f.operation === 'DELETE' ? 'selected' : ''}>DELETE</option>
          </select>
          <select id="af-user" class="input">
            <option value="">Любой автор</option>
            ${STATE.users
              .map((u) => `<option value="${u.user_id}" ${String(f.app_user_id) === String(u.user_id) ? 'selected' : ''}>${esc(u.full_name)}</option>`)
              .join('')}
          </select>
        </div>
        <span class="form-hint">Кликните по строке, чтобы посмотреть данные ДО и ПОСЛЕ</span>
      </div>

      <div class="card">
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>ID</th><th>Время</th><th>Таблица</th><th>Операция</th><th>Ключ</th><th>Автор (X-User-Id)</th><th>Роль БД</th></tr>
            </thead>
            <tbody>
              ${
                items.length
                  ? items
                      .map((a, idx) => {
                        const opCls = a.operation === 'INSERT' ? 'badge-success' : a.operation === 'DELETE' ? 'badge-danger' : 'badge-info';
                        return `
                          <tr class="clickable" data-audit-idx="${idx}">
                            <td>#${a.audit_id}</td>
                            <td>${fmtDateTime(a.changed_at)}</td>
                            <td><code>${esc(a.table_name)}</code></td>
                            <td><span class="badge ${opCls}">${esc(a.operation)}</span></td>
                            <td><code>${esc(a.row_key)}</code></td>
                            <td>${a.app_user_id ? esc(userNameById(a.app_user_id)) : '—'}</td>
                            <td><code>${esc(a.db_user)}</code></td>
                          </tr>
                        `;
                      })
                      .join('')
                  : '<tr><td colspan="7" class="empty-box">Записей аудита нет</td></tr>'
              }
            </tbody>
          </table>
        </div>
        ${renderPagination(page, 'audit-pg')}
      </div>
    `;

    const applyFilter = () => {
      f.table_name = document.getElementById('af-table').value;
      f.operation = document.getElementById('af-op').value;
      f.app_user_id = document.getElementById('af-user').value;
      f.offset = 0;
      renderCurrentSection();
    };
    ['af-table', 'af-op', 'af-user'].forEach((id) => document.getElementById(id).addEventListener('change', applyFilter));
    bindPagination('audit-pg', page, (newOffset) => {
      f.offset = newOffset;
      renderCurrentSection();
    });

    container.querySelectorAll('[data-audit-idx]').forEach((tr) => {
      tr.addEventListener('click', () => {
        const a = items[Number(tr.dataset.auditIdx)];
        openModal(
          `Запись аудита #${a.audit_id} (${a.table_name} · ${a.operation})`,
          `
            <div class="form-hint" style="margin-bottom:10px">
              Время: ${fmtDateTime(a.changed_at)} · Ключ: <code>${esc(a.row_key)}</code> · Автор: ${a.app_user_id ? esc(userNameById(a.app_user_id)) : 'не указан'}
            </div>
            <div class="form-grid">
              <div>
                <div style="font-weight:600;margin-bottom:6px">Старые данные (old_data)</div>
                <pre class="json-box">${esc(a.old_data ? JSON.stringify(a.old_data, null, 2) : 'null')}</pre>
              </div>
              <div>
                <div style="font-weight:600;margin-bottom:6px">Новые данные (new_data)</div>
                <pre class="json-box">${esc(a.new_data ? JSON.stringify(a.new_data, null, 2) : 'null')}</pre>
              </div>
            </div>
          `,
          { wide: true }
        );
      });
    });
  }

  // ---------- Pagination helper ----------

  function renderPagination(page, idPrefix) {
    const start = page.total === 0 ? 0 : page.offset + 1;
    const end = Math.min(page.total, page.offset + page.limit);
    const hasPrev = page.offset > 0;
    const hasNext = page.offset + page.limit < page.total;
    return `
      <div class="pagination">
        <span>Показано ${start}–${end} из ${page.total}</span>
        <div class="pagination-btns">
          <button id="${idPrefix}-prev" class="btn btn-secondary btn-sm" ${hasPrev ? '' : 'disabled'}>← Назад</button>
          <button id="${idPrefix}-next" class="btn btn-secondary btn-sm" ${hasNext ? '' : 'disabled'}>Вперёд →</button>
        </div>
      </div>
    `;
  }

  function bindPagination(idPrefix, page, onChange) {
    const prev = document.getElementById(`${idPrefix}-prev`);
    const next = document.getElementById(`${idPrefix}-next`);
    if (prev) prev.addEventListener('click', () => onChange(Math.max(0, page.offset - page.limit)));
    if (next) next.addEventListener('click', () => onChange(page.offset + page.limit));
  }

  // ---------- Bootstrap ----------

  async function init() {
    menuToggle.addEventListener('click', () => setMenuOpen(menuToggle.getAttribute('aria-expanded') !== 'true'));
    document.querySelectorAll('#main-nav .nav-item').forEach((btn) => {
      btn.addEventListener('click', () => switchSection(btn.dataset.section));
    });

    document.getElementById('modal-close').addEventListener('click', closeModal);
    document.getElementById('modal-backdrop').addEventListener('click', (e) => {
      if (e.target.id === 'modal-backdrop') closeModal();
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') closeModal();
    });

    document.getElementById('global-user-select').addEventListener('change', (e) => {
      STATE.currentUserId = e.target.value;
      localStorage.setItem('psa_user_id', STATE.currentUserId);
      showToast('success', STATE.currentUserId ? `Выбран пользователь: ${userNameById(STATE.currentUserId)}` : 'Заголовок X-User-Id отключён');
    });

    document.getElementById('btn-reload-current').addEventListener('click', async () => {
      await loadReferences();
      renderCurrentSection();
    });

    await checkHealth();
    try {
      await loadReferences();
    } catch (err) {
      handleError(err);
    }
    switchSection('dashboard');
  }

  init().catch((err) => {
    document.getElementById('app-content').textContent = 'Не удалось запустить приложение. Обновите страницу.';
    handleError(err);
  });
})();
