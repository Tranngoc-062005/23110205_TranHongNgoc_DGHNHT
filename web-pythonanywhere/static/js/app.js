/* Website quản lý thư viện – giao diện theo SRS v2 (JavaScript thuần). */
(() => {
'use strict';
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const app = $('#app');
const S = { user: null, demo: false, categories: [], today: '' };
let flash = '', wanted = '';            // thông báo / trang muốn vào sau khi đăng nhập
const LOAN = { pending: 'Chờ duyệt', borrowing: 'Đang mượn', overdue: 'Quá hạn', returned: 'Đã trả', cancelled: 'Đã hủy' };
const ACCOUNT = { active: 'Hoạt động', temp: 'Tạm khóa', locked: 'Bị khóa' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const num = n => String(n).replace(/\B(?=(\d{3})+$)/g, '.');
const badge = (cls, t) => `<span class="badge ${cls}">${esc(t)}</span>`;
const svg = p => `<svg viewBox="0 0 24 24" aria-hidden="true">${p}</svg>`;
const EYE = '<path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z"/><circle cx="12" cy="12" r="2.8"/>';
const ICON = {
  lock: svg('<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3M12 15v1.5"/>'),
  eye: svg(EYE), eyeOff: svg(EYE + '<path d="M4 20 20 4"/>'),
  cal: svg('<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>'),
};

// ---------- gọi API ----------
class ApiError extends Error { constructor(d, status) { super(d.error || 'Có lỗi xảy ra. Vui lòng thử lại.'); this.errors = d.errors || []; this.code = d.code || ''; this.status = status; } }
async function api(path, json, method) {
  const o = { method: method || (json ? 'POST' : 'GET'), credentials: 'same-origin' };
  if (json) { o.headers = { 'Content-Type': 'application/json' }; o.body = JSON.stringify(json); }
  let r;
  try { r = await fetch('/api' + path, o); } catch { throw new ApiError({ error: 'Không kết nối được máy chủ. Vui lòng thử lại.' }, 0); }
  const d = await r.json().catch(() => ({}));
  if (r.ok) return d;
  const e = new ApiError(d, r.status);
  if (['AUTH-11', 'AUTH-12', 'BORR-01'].includes(e.code) || (r.status === 401 && e.code === 'AUTH-10')) {
    S.user = null; flash = errText(e); closeModal(); go('#/login');
  }
  throw e;
}
const errText = e => (e.code ? `[${e.code}] ` : '') + e.message;
const qs = o => '?' + new URLSearchParams(Object.entries(o).filter(([, v]) => v !== '' && v != null));

// ---------- tiện ích giao diện ----------
let toastTimer;
function toast(m, bad) { const t = $('#toast'); t.textContent = m; t.className = 'show' + (bad ? ' bad' : ''); clearTimeout(toastTimer); toastTimer = setTimeout(() => t.className = '', 4500); }
function go(h) { if (location.hash === h) route(); else location.hash = h; }
const alertBox = (m, cls = 'error') => `<div class="alert ${cls}" role="alert">${esc(m)}</div>`;
function field(name, label, o = {}) {
  const req = o.req ? ' <span class="req">*</span>' : '', a = `id="f-${name}" name="${name}" ${o.attr || ''}`;
  let input;
  if (o.options) input = `<select ${a}>${o.options.map(([v, t]) => `<option value="${esc(v)}" ${v === (o.value ?? '') ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select>`;
  else if (o.area) input = `<textarea ${a} rows="3">${esc(o.value)}</textarea>`;
  else if (o.date) input = `<div class="with-icon"><input ${a} value="${esc(o.value)}" placeholder="dd/mm/yyyy" inputmode="numeric" autocomplete="off"><button type="button" data-cal="f-${name}" aria-label="Chọn ngày">${ICON.cal}</button><input type="date" class="native-date" tabindex="-1" aria-hidden="true"></div>`;
  else if (o.pass) input = `<div class="with-icon"><input type="password" ${a}><button type="button" data-eye="f-${name}" aria-label="Hiện mật khẩu">${ICON.eye}</button></div>`;
  else input = `<input ${a} type="${o.type || 'text'}" value="${esc(o.value)}">`;
  return `<div class="field ${o.cls || ''}" data-field="${name}"><div class="label-row"><label for="f-${name}">${label}${req}</label>${o.extra || ''}</div>${input}<div class="field-err" role="alert"></div></div>`;
}
document.addEventListener('click', e => {
  const eye = e.target.closest('[data-eye]'), cal = e.target.closest('[data-cal]');
  if (eye) { const i = document.getElementById(eye.dataset.eye), show = i.type === 'password'; i.type = show ? 'text' : 'password'; eye.innerHTML = show ? ICON.eyeOff : ICON.eye; eye.setAttribute('aria-label', show ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'); }
  if (cal) {
    const i = document.getElementById(cal.dataset.cal), n = cal.nextElementSibling, m = i.value.match(/^(\d\d)\/(\d\d)\/(\d{4})$/);
    if (m) n.value = `${m[3]}-${m[2]}-${m[1]}`;
    n.onchange = () => { if (n.value) i.value = n.value.split('-').reverse().join('/'); };
    try { n.showPicker(); } catch { n.focus(); }
  }
});
const values = f => Object.fromEntries(new FormData(f));
function clearErrors(f) { $$('.field-err', f).forEach(x => x.textContent = ''); $$('.invalid', f).forEach(x => x.classList.remove('invalid')); const m = $('.form-msg', f); if (m) m.innerHTML = ''; }
function showErrors(f, e) {
  const rest = [];
  (e.errors.length ? e.errors : [{ code: e.code, message: e.message }]).forEach(x => {
    const box = x.field && $(`[data-field="${x.field}"]`, f), t = (x.code ? `[${x.code}] ` : '') + x.message;
    if (box) { const s = $('.field-err', box); s.textContent = s.textContent ? s.textContent + ' ' + t : t; box.classList.add('invalid'); } else rest.push(t);
  });
  if (rest.length) $('.form-msg', f).innerHTML = alertBox(rest.join(' '));
  const first = $('.invalid input,.invalid select,.invalid textarea', f); if (first) first.focus();
}
function onSubmit(f, fn) {
  f.noValidate = true;
  f.addEventListener('submit', async e => {
    e.preventDefault(); const b = e.submitter || $('button:not([type=button])', f);
    clearErrors(f); if (b) b.disabled = true;
    try { await fn(values(f), b); } catch (x) { if (document.contains(f)) showErrors(f, x); else if (!(x instanceof ApiError)) throw x; }
    finally { if (b) b.disabled = false; }
  });
}
function openModal(html, wide) {
  $('#modal').innerHTML = `<div class="overlay"><div class="dialog ${wide ? 'wide' : ''}" role="dialog" aria-modal="true">${html}</div></div>`;
  const o = $('.overlay'); o.onmousedown = e => { if (e.target === o) closeModal(); };
  $$('[data-close]', o).forEach(b => b.onclick = closeModal);
  const i = $('input:not([readonly]):not(.native-date),textarea,button', o); if (i) i.focus();
  return $('.dialog');
}
function closeModal() { $('#modal').innerHTML = ''; }
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(); });
function confirmBox(title, text, yes, fn) {
  const d = openModal(`<h2>${esc(title)}</h2><p>${esc(text)}</p><form><div class="form-msg"></div><div class="btns"><button type="button" class="btn ghost" data-close>Không</button><button class="btn">${esc(yes)}</button></div></form>`);
  onSubmit($('form', d), async () => { const r = await fn(); closeModal(); if (r && r.message) toast(r.message); });
}
function pager(d, onPage) {
  const n = Math.ceil(d.total / d.per), el = document.createElement('div'); el.className = 'pager';
  if (n > 1) {
    el.innerHTML = `<button class="btn ghost sm" ${d.page <= 1 ? 'disabled' : ''}>‹ Trước</button><span>Trang ${d.page} / ${n}</span><button class="btn ghost sm" ${d.page >= n ? 'disabled' : ''}>Sau ›</button>`;
    const [a, b] = $$('button', el); a.onclick = () => onPage(d.page - 1); b.onclick = () => onPage(d.page + 1);
  }
  return el;
}
const statusOptions = [['', 'Tất cả trạng thái'], ...Object.entries(LOAN)];
const loanBadge = l => badge(l.status, LOAN[l.status]) + (l.status === 'overdue' ? `<div class="late">Quá hạn ${l.overdue_days} ngày</div>` : l.days_left != null ? `<div class="small muted">Còn ${l.days_left} ngày</div>` : l.overdue_days ? `<div class="small muted">Trả trễ ${l.overdue_days} ngày</div>` : '');
const table = (heads, rows) => `<div class="table-wrap"><table><thead><tr>${heads.map(h => `<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
const td = (label, html, cls = '') => `<td data-label="${label}" class="${cls}">${html === '' ? '' : `<div>${html}</div>`}</td>`;
const empty = m => `<div class="empty">${esc(m)}</div>`;

// Chỉ vẽ kết quả của lượt mở trang mới nhất.
let ticket = 0;
const live = () => { const t = ticket; return () => t === ticket; };

function shell(active, html) {
  const u = S.user, L = (h, t, k) => `<a href="${h}" class="${active === k ? 'active' : ''}">${t}</a>`;
  const menu = !u ? L('#/books', 'Danh mục sách', 'books') + L('#/login', 'Đăng nhập', 'login') + L('#/register', 'Đăng ký', 'register')
    : u.role === 'ADMIN' ? L('#/admin', 'Tổng quan', 'admin') + L('#/admin/loans', 'Quản lý mượn/trả', 'loans') + L('#/admin/books', 'Quản lý đầu sách', 'mbooks') + L('#/admin/readers', 'Quản lý bạn đọc', 'readers') + L('#/admin/top', 'Sách mượn nhiều nhất', 'top')
      : L('#/books', 'Danh mục sách', 'books') + L('#/my', 'Phiếu mượn của tôi', 'my');
  app.innerHTML = `<header class="top"><a class="brand" href="${u ? '#/' : '#/books'}"><img src="/static/img/logo.png" alt="" width="46" height="46"><span>THƯ VIỆN<small>Trường Đại học Việt Nhật</small></span></a>
    ${u ? `<div class="who"><span><b>${esc(u.full_name)}</b><small>${u.role === 'ADMIN' ? 'Admin – Thủ thư' : 'Sinh viên · ' + esc(u.code)}</small></span><button id="chpw">Đổi mật khẩu</button><button id="logout">Đăng xuất</button></div>` : ''}</header>
    <nav class="menu" aria-label="Menu chính">${menu}</nav><main id="main">${html}</main><footer>Thư viện Trường Đại học Việt Nhật</footer>`;
  const b = $('#logout'); if (b) b.onclick = async () => { try { await api('/logout', {}); } catch { /* phiên đã hết */ } S.user = null; toast('Đã đăng xuất.'); go('#/books'); };
  const c = $('#chpw'); if (c) c.onclick = passwordBox;
  return $('#main');
}

// ---------- MH-01, MH-02: tài khoản ----------
function passwordBox() {
  const d = openModal(`<h2>Đổi mật khẩu</h2><form><div class="form-msg"></div>
    ${field('current', 'Mật khẩu hiện tại', { req: 1, pass: 1, attr: 'autocomplete="current-password"' })}
    ${field('password', 'Mật khẩu mới', { req: 1, pass: 1, attr: 'autocomplete="new-password"' })}<p class="hint">8–32 ký tự, gồm cả chữ và số, khác mật khẩu hiện tại.</p>
    ${field('confirm', 'Nhập lại mật khẩu mới', { req: 1, pass: 1, attr: 'autocomplete="new-password"' })}
    <div class="btns"><button type="button" class="btn ghost" data-close>Hủy</button><button class="btn">Lưu mật khẩu</button></div></form>`);
  onSubmit($('form', d), async v => {
    try { const r = await api('/password', v); closeModal(); toast(r.message); }
    catch (e) { if (e.code === 'AUTH-08') { S.user = null; flash = errText(e); go('#/login'); } throw e; }
  });
}
function authPage(title, body) {
  app.innerHTML = `<div class="auth"><div class="auth-box"><img class="auth-logo" src="/static/img/logo.png" alt="Logo Trường Đại học Việt Nhật" width="100" height="100"><h1>${title}</h1><p class="auth-sub">Thư viện Trường Đại học Việt Nhật</p>${body}</div></div>`;
}
function enter(d) { S.user = d.user; const w = wanted; wanted = ''; go(w && S.user.role === 'READER' ? w : S.user.role === 'ADMIN' ? '#/admin' : '#/books'); }
function viewLogin() {
  if (S.user) return go('#/');
  authPage('Đăng nhập', `<form><div class="form-msg"></div>
    ${field('email', 'Email', { req: 1, attr: 'autocomplete="username"' })}
    ${field('password', 'Mật khẩu', { req: 1, pass: 1, attr: 'autocomplete="current-password"', extra: '<button type="button" class="link" id="forgot">Quên mật khẩu?</button>' })}
    <button class="btn big">${ICON.lock}Đăng nhập</button></form>
    ${S.demo ? '<div class="divider"><span>Tài khoản Demo</span></div><div class="demo"><button data-role="ADMIN">Admin – Thủ thư</button><button data-role="READER">Sinh viên</button></div>' : ''}
    <p class="auth-foot">Chưa có tài khoản? <a href="#/register">Đăng ký</a><br><a href="#/books">Xem danh mục sách, không cần đăng nhập</a></p>`);
  const f = $('form');
  if (flash) { $('.form-msg', f).innerHTML = alertBox(flash, flash.startsWith('[') ? 'error' : 'success'); flash = ''; }
  onSubmit(f, async v => { try { enter(await api('/login', v)); } catch (e) { $('#f-password').value = ''; throw e; } });
  $('#forgot').onclick = () => $('.form-msg', f).innerHTML = alertBox('Vui lòng liên hệ thủ thư tại quầy thư viện để được hỗ trợ.', 'info');
  $$('[data-role]').forEach(b => b.onclick = async () => { b.disabled = true; clearErrors(f); try { enter(await api('/demo', { role: b.dataset.role })); } catch (e) { showErrors(f, e); b.disabled = false; } });
}
function viewRegister() {
  if (S.user) return go('#/');
  authPage('Đăng ký tài khoản', `<form><div class="form-msg"></div>
    ${field('full_name', 'Họ và tên', { req: 1, attr: 'autocomplete="name"' })}${field('email', 'Email', { req: 1, attr: 'autocomplete="username"' })}
    ${field('phone', 'Số điện thoại', { req: 1, attr: 'autocomplete="tel" inputmode="numeric"' })}
    ${field('password', 'Mật khẩu', { req: 1, pass: 1, attr: 'autocomplete="new-password"' })}<p class="hint">8–32 ký tự, gồm cả chữ và số.</p>
    ${field('confirm', 'Nhập lại mật khẩu', { req: 1, pass: 1, attr: 'autocomplete="new-password"' })}
    <button class="btn big">Đăng ký</button></form><p class="auth-foot">Đã có tài khoản? <a href="#/login">Đăng nhập</a></p>`);
  onSubmit($('form'), async v => {
    try { flash = (await api('/register', v)).message; go('#/login'); } catch (e) { $('#f-password').value = $('#f-confirm').value = ''; throw e; }
  });
}

// ---------- MH-04, MH-05: danh mục và chi tiết ----------
const bookBadge = b => b.status === 'stopped' ? badge('cancelled', 'Ngừng phục vụ') : b.status === 'out' ? badge('overdue', 'Đã được mượn hết') : badge('returned', 'Còn sách');
const catOptions = first => [['', first], ...S.categories.map(c => [c, c])];
const cat = { q: '', category: '', page: 1 };
function viewBooks() {
  const main = shell('books', `<section class="hero"><h1>Danh mục sách</h1><p>Tìm sách theo tên hoặc tác giả và đăng ký mượn trực tuyến.</p>
    <form class="search"><input name="q" maxlength="100" placeholder="Nhập tên sách hoặc tác giả" aria-label="Từ khóa tìm kiếm" value="${esc(cat.q)}"><select name="category" aria-label="Thể loại">${catOptions('Tất cả thể loại').map(([v, t]) => `<option value="${esc(v)}" ${v === cat.category ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select><button class="btn light">Tìm kiếm</button></form></section><div id="list"></div>`);
  $('form', main).onsubmit = e => { e.preventDefault(); Object.assign(cat, values(e.target), { page: 1 }); load(); };
  const ok = live(), box = $('#list', main);
  async function load() {
    try {
      const d = await api('/books' + qs(cat)); if (!ok()) return;
      box.innerHTML = `<p class="muted">${num(d.total)} đầu sách</p>` + (d.items.length ? `<div class="books">${d.items.map(b => `<a class="card book" href="#/book/${b.code}"><h3>${esc(b.title)}</h3><p>${esc(b.author)}${b.year ? ' · ' + b.year : ''}</p><p class="muted">${esc(b.category)}</p>${bookBadge(b)}</a>`).join('')}</div>` : empty('[BOOK-08] Không tìm thấy sách phù hợp.'));
      box.append(pager(d, p => { cat.page = p; load(); scrollTo(0, 0); }));
    } catch (e) { if (ok()) box.innerHTML = alertBox(errText(e)); }
  }
  load();
}
async function viewBook(code) {
  const ok = live(), main = shell(S.user?.role === 'ADMIN' ? 'mbooks' : 'books', '<p class="muted">Đang tải…</p>');
  try {
    const b = await api('/books/' + encodeURIComponent(code)); if (!ok()) return;
    const role = S.user?.role;
    main.innerHTML = `<a class="back" href="${role === 'ADMIN' ? '#/admin/books' : '#/books'}">‹ Quay lại danh sách</a><div class="card detail"><h1>${esc(b.title)}</h1>
      <dl>${[['Mã sách', b.code], ['Tác giả', b.author], ['Thể loại', b.category], ['Nhà xuất bản', b.publisher || '—'], ['Năm xuất bản', b.year || '—'], ['Vị trí kệ', b.shelf || '—']].map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}
      <div><dt>Tình trạng</dt><dd>${b.status === 'available' ? badge('returned', `Còn sách (${b.available}/${b.copies} bản)`) : bookBadge(b)}${b.expected ? `<div class="small">Dự kiến có lại từ ngày ${b.expected}</div>` : ''}</dd></div></dl>
      ${b.status === 'available' && role === 'READER' ? `<a class="btn" href="#/borrow/${b.code}">Đăng ký mượn</a>` : !role && b.status !== 'stopped' ? '<button class="btn" id="toLogin">Đăng nhập để mượn</button>' : ''}</div>`;
    const t = $('#toLogin'); if (t) t.onclick = () => { wanted = '#/borrow/' + b.code; flash = '[BORR-01] Vui lòng đăng nhập để đăng ký mượn sách.'; go('#/login'); };
  } catch (e) { if (ok()) main.innerHTML = alertBox(errText(e)) + '<a class="btn" href="#/books">Về danh mục sách</a>'; }
}

// ---------- MH-07: đăng ký mượn ----------
const addDays = (s, n) => { const [d, m, y] = s.split('/').map(Number), x = new Date(Date.UTC(y, m - 1, d + n)); return [x.getUTCDate(), x.getUTCMonth() + 1].map(v => String(v).padStart(2, '0')).join('/') + '/' + x.getUTCFullYear(); };
async function viewBorrow(code) {
  if (!S.user) { wanted = '#/borrow/' + code; flash = '[BORR-01] Vui lòng đăng nhập để đăng ký mượn sách.'; return go('#/login'); }
  const ok = live(), main = shell('books', '<p class="muted">Đang tải…</p>'), u = S.user;
  if (u.role !== 'READER') return denied(main);
  try {
    const [b, me] = await Promise.all([api('/books/' + encodeURIComponent(code)), api('/me')]); if (!ok()) return;
    main.innerHTML = `<a class="back" href="#/book/${b.code}">‹ Quay lại chi tiết sách</a><div class="card form-card"><h1>Đăng ký mượn sách</h1><form><div class="form-msg"></div><div class="grid2">
      ${field('title', 'Sách mượn', { value: `${b.code} – ${b.title}`, attr: 'readonly', req: 1, cls: 'full' })}
      ${field('reader', 'Mã bạn đọc', { value: u.code, attr: 'readonly' })}${field('reader_name', 'Họ và tên', { value: u.full_name, req: 1 })}
      ${field('phone', 'Số điện thoại', { value: u.phone, req: 1, attr: 'inputmode="numeric"' })}${field('email', 'Email', { value: u.email, req: 1 })}
      ${field('borrow_date', 'Ngày mượn', { value: me.today, req: 1, date: 1 })}${field('due_date', 'Hạn trả', { value: addDays(me.today, 14), req: 1, date: 1 })}
      ${field('note', 'Ghi chú', { area: 1, cls: 'full' })}</div><p class="hint">Ngày mượn trong vòng 7 ngày tới. Hạn trả tối đa 30 ngày kể từ ngày mượn.</p>
      <div class="btns"><a class="btn ghost" href="#/book/${b.code}">Quay lại</a><button class="btn">Gửi đăng ký</button></div></form></div>`;
    onSubmit($('form', main), async v => { const r = await api('/loans', { ...v, book: b.code }); my.status = ''; my.page = 1; toast(r.message); go('#/my'); });
  } catch (e) { if (ok()) main.innerHTML = alertBox(errText(e)); }
}

// ---------- MH-08: phiếu mượn của tôi ----------
const my = { status: '', page: 1 };
function viewMy() {
  const main = shell('my', `<div class="head"><h1>Phiếu mượn của tôi</h1><select id="st" aria-label="Lọc theo trạng thái">${statusOptions.map(([v, t]) => `<option value="${v}" ${v === my.status ? 'selected' : ''}>${t}</option>`).join('')}</select></div><div id="list"></div>`);
  if (S.user?.role !== 'READER') return denied(main);
  const ok = live(), box = $('#list', main);
  $('#st').onchange = e => { my.status = e.target.value; my.page = 1; load(); };
  async function load() {
    try {
      const d = await api('/loans/mine' + qs(my)); if (!ok()) return;
      if (!d.items.length && d.page > 1) { my.page = 1; return load(); }
      box.innerHTML = (d.overdue ? alertBox(`Bạn đang có ${d.overdue} phiếu quá hạn. Vui lòng trả sách sớm cho thư viện.`) : '') + (d.items.length ? table(['Mã phiếu', 'Tên sách', 'Ngày mượn', 'Hạn trả', 'Ngày trả thực tế', 'Trạng thái', ''],
        d.items.map(l => `<tr class="${l.status === 'overdue' ? 'row-late' : ''}">${td('Mã phiếu', l.code)}${td('Tên sách', `<a href="#/book/${l.book_code}">${esc(l.title)}</a>${l.reject_reason ? `<div class="small muted">Lý do hủy: ${esc(l.reject_reason)}</div>` : ''}`)}${td('Ngày mượn', l.borrow_date)}${td('Hạn trả', l.due_date)}${td('Ngày trả thực tế', l.return_date || '—')}${td('Trạng thái', loanBadge(l))}${td('', l.status === 'pending' ? `<button class="btn ghost sm" data-cancel="${l.code}">Hủy đăng ký</button>` : '', 'act')}</tr>`)) : empty('Chưa có phiếu mượn nào.'));
      box.append(pager(d, p => { my.page = p; load(); }));
      $$('[data-cancel]', box).forEach(b => b.onclick = () => confirmBox('Hủy đăng ký mượn', `Bạn có chắc muốn hủy phiếu ${b.dataset.cancel}? Phiếu đã hủy không khôi phục được.`, 'Hủy đăng ký', async () => { const r = await api(`/loans/${b.dataset.cancel}/cancel`, {}); load(); return r; }));
    } catch (e) { if (ok()) box.innerHTML = alertBox(errText(e)); }
  }
  load();
}

// ---------- MH-12: tổng quan ----------
async function viewStats() {
  const ok = live(), main = shell('admin', '<div class="head"><h1>Tổng quan thống kê</h1><button class="btn ghost" id="re">Làm mới</button></div><div id="list"></div>');
  $('#re').onclick = () => load(true);
  async function load(again) {
    try {
      const s = await api('/admin/stats'); if (!ok()) return;
      $('#list').innerHTML = `<div class="stats">${[['titles', 'Tổng số đầu sách'], ['borrowed', 'Số sách đang cho mượn'], ['overdue', 'Số phiếu quá hạn', 'overdue'], ['pending', 'Số phiếu chờ duyệt', 'pending'], ['readers', 'Tổng số bạn đọc']].map(([k, t, st]) => { const x = `<b>${num(s[k])}</b><span>${t}</span>`; return st ? `<a class="card stat ${st === 'overdue' && s[k] ? 'hot' : ''}" href="#/admin/loans?status=${st}">${x}<small>Xem danh sách ›</small></a>` : `<div class="card stat">${x}</div>`; }).join('')}</div>`;
      if (again) toast('Đã cập nhật số liệu.');
    } catch (e) { if (ok()) $('#list').innerHTML = alertBox(errText(e)); }
  }
  load();
}

// ---------- MH-06: quản lý đầu sách ----------
const mb = { q: '', category: '', page: 1 };
function viewAdminBooks() {
  const main = shell('mbooks', `<div class="head"><h1>Quản lý đầu sách</h1><button class="btn" id="add">+ Thêm sách</button></div><form class="toolbar"><input name="q" maxlength="100" placeholder="Tên sách hoặc tác giả" aria-label="Từ khóa" value="${esc(mb.q)}"><select name="category" aria-label="Thể loại">${catOptions('Tất cả thể loại').map(([v, t]) => `<option value="${esc(v)}" ${v === mb.category ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select><button class="btn">Tìm kiếm</button></form><div id="list"></div>`);
  const ok = live(), box = $('#list', main);
  $('form', main).onsubmit = e => { e.preventDefault(); Object.assign(mb, values(e.target), { page: 1 }); load(); };
  $('#add').onclick = () => form();
  function form(b) {
    const v = b || { copies: 1 }, d = openModal(`<h2>${b ? 'Sửa sách ' + b.code : 'Thêm sách'}</h2><form><div class="form-msg"></div><div class="grid2">
      ${field('title', 'Tên sách', { req: 1, value: v.title, cls: 'full' })}${field('author', 'Tác giả', { req: 1, value: v.author })}${field('category', 'Thể loại', { req: 1, value: v.category, options: catOptions('Chọn thể loại') })}
      ${field('publisher', 'Nhà xuất bản', { value: v.publisher })}${field('year', 'Năm xuất bản', { value: v.year, attr: 'inputmode="numeric"' })}${field('copies', 'Tổng số bản', { req: 1, value: v.copies, attr: 'inputmode="numeric"' })}${field('shelf', 'Vị trí kệ', { value: v.shelf })}</div>
      <div class="btns"><button type="button" class="btn ghost" data-close>Đóng</button><button class="btn">Lưu</button></div></form>`, true);
    onSubmit($('form', d), async x => { const r = b ? await api('/admin/books/' + b.code, x, 'PUT') : await api('/admin/books', x); closeModal(); toast(r.message); load(); });
  }
  async function load() {
    try {
      const d = await api('/books' + qs(mb)); if (!ok()) return;
      box.innerHTML = d.items.length ? table(['Mã sách', 'Tên sách', 'Tác giả', 'Thể loại', 'Còn / Tổng', 'Trạng thái', ''], d.items.map((b, i) => `<tr>${td('Mã sách', b.code)}${td('Tên sách', `<a href="#/book/${b.code}">${esc(b.title)}</a>`)}${td('Tác giả', esc(b.author))}${td('Thể loại', esc(b.category))}${td('Còn / Tổng', `${b.available} / ${b.copies}`)}${td('Trạng thái', bookBadge(b))}${td('', `<button class="btn ghost sm" data-edit="${i}">Sửa</button> <button class="btn ghost sm" data-tg="${i}">${b.status === 'stopped' ? 'Mở lại phục vụ' : 'Ngừng phục vụ'}</button>`, 'act')}</tr>`)) : empty('[BOOK-08] Không tìm thấy sách phù hợp.');
      box.append(pager(d, p => { mb.page = p; load(); }));
      $$('[data-edit]', box).forEach(x => x.onclick = () => form(d.items[x.dataset.edit]));
      $$('[data-tg]', box).forEach(x => x.onclick = () => { const b = d.items[x.dataset.tg], open = b.status === 'stopped', t = open ? 'Mở lại phục vụ' : 'Ngừng phục vụ'; confirmBox(t, `${t} sách "${b.title}"?`, t, async () => { const r = await api(`/admin/books/${b.code}/${open ? 'reopen' : 'stop'}`, {}); load(); return r; }); });
    } catch (e) { if (ok()) box.innerHTML = alertBox(errText(e)); }
  }
  load();
}

// ---------- MH-09: quản lý mượn/trả ----------
const ml = { q: '', status: '', page: 1 };
function viewAdminLoans(params) {
  if (params.has('status')) { Object.assign(ml, { status: params.get('status'), q: '', page: 1 }); history.replaceState(null, '', '#/admin/loans'); }
  const main = shell('loans', `<div class="head"><h1>Quản lý mượn/trả</h1></div><form class="toolbar"><input name="q" maxlength="100" placeholder="Mã phiếu, tên bạn đọc hoặc tên sách" aria-label="Từ khóa" value="${esc(ml.q)}"><select name="status" aria-label="Trạng thái">${statusOptions.map(([v, t]) => `<option value="${v}" ${v === ml.status ? 'selected' : ''}>${t}</option>`).join('')}</select><button class="btn">Tìm kiếm</button></form><div id="list"></div>`);
  const ok = live(), box = $('#list', main), f = $('form', main);
  f.onsubmit = e => { e.preventDefault(); Object.assign(ml, values(f), { page: 1 }); load(); };
  f.status.onchange = () => f.requestSubmit();
  function process(l) {
    const act = l.status === 'pending' ? 'approve' : ['borrowing', 'overdue'].includes(l.status) ? 'return' : 'note';
    const d = openModal(`<h2>Phiếu ${l.code} ${badge(l.status, LOAN[l.status])}</h2><dl class="mini">${[['Bạn đọc', `${l.reader_name} (${l.reader_code})`], ['Liên hệ', [l.phone, l.email].filter(Boolean).join(' · ')], ['Sách', `${l.title} (${l.book_code})`], ['Ngày mượn', l.borrow_date], ['Hạn trả', l.due_date + (l.status === 'overdue' ? ` – quá hạn ${l.overdue_days} ngày` : '')], ['Ngày trả thực tế', l.return_date], ['Ghi chú của bạn đọc', l.note], ['Lý do từ chối', l.reject_reason], ['Người xử lý', l.processed_by]].filter(x => x[1]).map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>
      <form><div class="form-msg"></div>${act === 'return' ? field('return_date', 'Ngày trả thực tế', { req: 1, date: 1, value: S.today }) : ''}${field('librarian_note', 'Ghi chú của thủ thư', { area: 1, value: l.librarian_note })}
      <div id="reject" hidden>${field('reject_reason', 'Lý do từ chối', { req: 1, area: 1 })}</div>
      <div class="btns"><button type="button" class="btn ghost" data-close>Đóng</button>${act === 'approve' ? '<button type="button" class="btn ghost" id="rj">Từ chối</button>' : ''}<button class="btn" id="go">${{ approve: 'Duyệt', return: 'Xác nhận đã trả', note: 'Lưu ghi chú' }[act]}</button></div></form>`, true);
    let cur = act; const fm = $('form', d), rj = $('#rj', d);
    if (rj) rj.onclick = () => { const on = cur === 'approve'; cur = on ? 'reject' : 'approve'; clearErrors(fm); $('#reject', d).hidden = !on; $('#go', d).textContent = on ? 'Xác nhận từ chối' : 'Duyệt'; rj.textContent = on ? 'Quay lại' : 'Từ chối'; if (on) $('#f-reject_reason').focus(); };
    onSubmit(fm, async v => { if (cur !== 'reject') delete v.reject_reason; const r = await api(`/admin/loans/${l.code}/${cur}`, { ...v, version: l.version }); closeModal(); toast(r.message); load(); });
  }
  async function load() {
    try {
      const [d, me] = await Promise.all([api('/admin/loans' + qs(ml)), api('/me')]); if (!ok()) return;
      S.today = me.today;
      box.innerHTML = d.items.length ? table(['Mã phiếu', 'Tên sách', 'Bạn đọc', 'Ngày mượn', 'Hạn trả', 'Trạng thái', ''], d.items.map((l, i) => `<tr class="${l.status === 'overdue' ? 'row-late' : ''}">${td('Mã phiếu', l.code)}${td('Tên sách', esc(l.title))}${td('Bạn đọc', `${esc(l.reader_name)}<div class="small muted">${esc(l.phone)}<br>${esc(l.email)}</div>`)}${td('Ngày mượn', l.borrow_date)}${td('Hạn trả', l.due_date)}${td('Trạng thái', loanBadge(l))}${td('', `<button class="btn sm ${['returned', 'cancelled'].includes(l.status) ? 'ghost' : ''}" data-i="${i}">${l.status === 'pending' ? 'Xử lý' : ['borrowing', 'overdue'].includes(l.status) ? 'Đánh dấu đã trả' : 'Chi tiết'}</button>`, 'act')}</tr>`)) : empty(ml.status === 'overdue' && !ml.q ? '[LOAN-08] Hiện không có sách quá hạn.' : 'Không có phiếu mượn phù hợp.');
      box.append(pager(d, p => { ml.page = p; load(); scrollTo(0, 0); }));
      $$('[data-i]', box).forEach(b => b.onclick = () => process(d.items[b.dataset.i]));
    } catch (e) { if (ok()) box.innerHTML = alertBox(errText(e)); }
  }
  load();
}

// ---------- MH-10, MH-11: bạn đọc ----------
const accBadge = s => badge({ active: 'returned', temp: 'pending', locked: 'overdue' }[s], ACCOUNT[s]);
const mr = { q: '', page: 1 };
function viewReaders() {
  const main = shell('readers', `<div class="head"><h1>Quản lý bạn đọc</h1></div><form class="toolbar"><input name="q" maxlength="100" placeholder="Mã bạn đọc, họ tên, email hoặc số điện thoại" aria-label="Từ khóa" value="${esc(mr.q)}"><button class="btn">Tìm kiếm</button></form><div id="list"></div>`);
  const ok = live(), box = $('#list', main);
  $('form', main).onsubmit = e => { e.preventDefault(); Object.assign(mr, values(e.target), { page: 1 }); load(); };
  async function load() {
    try {
      const d = await api('/admin/readers' + qs(mr)); if (!ok()) return;
      box.innerHTML = d.items.length ? table(['Mã bạn đọc', 'Họ và tên', 'Email', 'Số điện thoại', 'Ngày đăng ký', 'Trạng thái', 'Phiếu chưa hoàn tất', ''], d.items.map(u => `<tr>${td('Mã bạn đọc', u.code)}${td('Họ và tên', esc(u.full_name))}${td('Email', esc(u.email))}${td('Số điện thoại', esc(u.phone || '—'))}${td('Ngày đăng ký', u.created)}${td('Trạng thái', accBadge(u.status))}${td('Phiếu chưa hoàn tất', u.open_loans)}${td('', `<a class="btn ghost sm" href="#/admin/readers/${u.code}">Chi tiết</a>`, 'act')}</tr>`)) : empty('[USER-02] Không tìm thấy bạn đọc phù hợp.');
      box.append(pager(d, p => { mr.page = p; load(); scrollTo(0, 0); }));
    } catch (e) { if (ok()) box.innerHTML = alertBox(errText(e)); }
  }
  load();
}
function viewReader(code) {
  const ok = live(), main = shell('readers', '<p class="muted">Đang tải…</p>'), f = { status: '', page: 1 };
  async function load() {
    try {
      const d = await api(`/admin/readers/${encodeURIComponent(code)}` + qs(f)); if (!ok()) return;
      const u = d.reader, locked = u.status === 'locked';
      main.innerHTML = `<a class="back" href="#/admin/readers">‹ Quay lại danh sách</a><div class="card detail"><div class="head"><h1>${esc(u.full_name)}</h1><button class="btn ${locked ? '' : 'ghost'}" id="lk">${locked ? 'Mở khóa' : 'Khóa tài khoản'}</button></div>
        <dl>${[['Mã bạn đọc', u.code], ['Email', u.email], ['Số điện thoại', u.phone || '—'], ['Ngày đăng ký', u.created], ['Tổng số lượt mượn', d.borrow_count], ['Số phiếu từng quá hạn', d.overdue_count]].map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}<div><dt>Trạng thái</dt><dd>${accBadge(u.status)}${locked && u.lock_reason ? `<div class="small">${esc(u.lock_reason)}</div>` : ''}</dd></div></dl></div>
        <div class="head"><h2>Lịch sử mượn</h2><select id="st" aria-label="Lọc theo trạng thái">${statusOptions.map(([v, t]) => `<option value="${v}" ${v === f.status ? 'selected' : ''}>${t}</option>`).join('')}</select></div>
        <div id="hist">${d.history.items.length ? table(['Mã phiếu', 'Tên sách', 'Ngày mượn', 'Hạn trả', 'Ngày trả thực tế', 'Trạng thái'], d.history.items.map(l => `<tr class="${l.status === 'overdue' ? 'row-late' : ''}">${td('Mã phiếu', l.code)}${td('Tên sách', esc(l.title))}${td('Ngày mượn', l.borrow_date)}${td('Hạn trả', l.due_date)}${td('Ngày trả thực tế', l.return_date || '—')}${td('Trạng thái', loanBadge(l))}</tr>`)) : empty(d.all_loans ? 'Không có phiếu ở trạng thái này.' : '[USER-05] Bạn đọc này chưa có phiếu mượn nào.')}</div>
        ${d.logs.length ? `<h2>Nhật ký khóa / mở khóa</h2>${table(['Thời điểm', 'Thao tác', 'Lý do', 'Người thực hiện'], d.logs.map(x => `<tr>${td('Thời điểm', x.at)}${td('Thao tác', x.action)}${td('Lý do', esc(x.reason || '—'))}${td('Người thực hiện', esc(x.actor))}</tr>`))}` : ''}`;
      $('#hist').append(pager(d.history, p => { f.page = p; load(); }));
      $('#st').onchange = e => { f.status = e.target.value; f.page = 1; load(); };
      $('#lk').onclick = () => {
        if (locked) return confirmBox('Mở khóa tài khoản', `Mở khóa tài khoản của ${u.full_name}?`, 'Mở khóa', async () => { const r = await api(`/admin/readers/${u.code}/unlock`, {}); load(); return r; });
        const m = openModal(`<h2>Khóa tài khoản</h2><p>${esc(u.full_name)} sẽ không đăng nhập được cho đến khi mở khóa. Các phiếu đang có không bị hủy.</p><form><div class="form-msg"></div>${field('reason', 'Lý do khóa', { req: 1, area: 1 })}<div class="btns"><button type="button" class="btn ghost" data-close>Không</button><button class="btn">Xác nhận khóa</button></div></form>`);
        onSubmit($('form', m), async v => { const r = await api(`/admin/readers/${u.code}/lock`, v); closeModal(); toast(r.message); load(); });
      };
    } catch (e) { if (ok()) main.innerHTML = alertBox(errText(e)) + '<a class="btn" href="#/admin/readers">Về danh sách bạn đọc</a>'; }
  }
  load();
}

// ---------- MH-13: sách mượn nhiều nhất ----------
async function viewTop() {
  const ok = live(), main = shell('top', '<p class="muted">Đang tải…</p>');
  try { S.today = (await api('/me')).today; } catch (e) { if (ok()) main.innerHTML = alertBox(errText(e)); return; }
  if (!ok()) return;
  main.innerHTML = `<div class="head"><h1>Sách mượn nhiều nhất</h1></div><form class="card"><div class="form-msg"></div><div class="grid4">${field('from', 'Từ ngày', { date: 1, value: '01' + S.today.slice(2) })}${field('to', 'Đến ngày', { date: 1, value: S.today })}${field('top', 'Số lượng hiển thị', { value: '10', options: [['5', '5'], ['10', '10'], ['20', '20']] })}<div class="field align"><button class="btn">Xem thống kê</button></div></div></form><div id="list"></div>`;
  const f = $('form', main), box = $('#list', main);
  onSubmit(f, async v => {
    box.innerHTML = '';
    const d = await api('/admin/top-books?' + new URLSearchParams(v)); if (!ok()) return;
    box.innerHTML = d.items.length ? table(['#', 'Tên sách', 'Tác giả', 'Số lượt mượn'], d.items.map((b, i) => `<tr>${td('Hạng', i + 1)}${td('Tên sách', esc(b.title))}${td('Tác giả', esc(b.author))}${td('Số lượt mượn', num(b.count))}</tr>`)) : empty('[STAT-05] Không có dữ liệu trong khoảng thời gian đã chọn.');
  });
  f.requestSubmit();
}

// ---------- định tuyến ----------
function denied(main) { main.innerHTML = alertBox('[AUTH-10] Bạn không có quyền thực hiện thao tác này.') + `<a class="btn" href="${S.user ? '#/' : '#/login'}">${S.user ? 'Về trang chính' : 'Đăng nhập'}</a>`; }
function route() {
  ticket++; closeModal(); scrollTo(0, 0);
  const [path, query = ''] = (location.hash.slice(1) || '/').split('?'), p = path.split('/').filter(Boolean);
  if (p[0] === 'admin') {
    if (S.user?.role !== 'ADMIN') return denied(shell('', ''));
    if (!p[1]) return viewStats();
    if (p[1] === 'loans') return viewAdminLoans(new URLSearchParams(query));
    if (p[1] === 'books') return viewAdminBooks();
    if (p[1] === 'readers') return p[2] ? viewReader(p[2]) : viewReaders();
    if (p[1] === 'top') return viewTop();
  }
  if (p[0] === 'books') return viewBooks();
  if (p[0] === 'book' && p[1]) return viewBook(p[1]);
  if (p[0] === 'borrow' && p[1]) return viewBorrow(p[1]);
  if (p[0] === 'my') return viewMy();
  if (p[0] === 'register') return viewRegister();
  if (p[0] === 'login' || !S.user) return viewLogin();
  return go(S.user.role === 'ADMIN' ? '#/admin' : '#/books');
}
async function boot() {
  for (let i = 0; i < 2; i++) {
    try { const d = await api('/me'); Object.assign(S, d); break; } catch (e) { if (!['AUTH-11', 'AUTH-12'].includes(e.code)) { app.innerHTML = alertBox(errText(e)); return; } }
  }
  addEventListener('hashchange', route); route();
}
addEventListener('pageshow', e => { if (e.persisted) location.reload(); });
boot();
})();
