'use strict';
/* Turizigame - shared frontend JavaScript.
   Handles: login tokens, navigation, signup, login and the dashboard. */

const documentTypeSelect = document.getElementById('documentType');
const reportForm = document.getElementById('reportForm');
const reportMessage = document.getElementById('reportMessage');
const foundList = document.getElementById('foundList');

const documentTypes = [
    'ID Card',
    'Passport',
    'Driver License / Car Permit',
    'Land Property Document',
    'Diploma / Certificate',
    'Bank Document',
    'Other Document',
];
const TOKEN_KEY = 'tg_token';
const $ = (id) => document.getElementById(id);

function fillDocumentTypes() {
    if (!documentTypeSelect) return;
    documentTypes.forEach(type => {
        const option = document.createElement('option');
        option.value = type;
        option.textContent = type;
        documentTypeSelect.append(option);
    });
}

/* ---------- token helpers ---------- */
function getToken() { return localStorage.getItem(TOKEN_KEY); }
function setToken(token) { localStorage.setItem(TOKEN_KEY, token); }
function clearToken() { localStorage.removeItem(TOKEN_KEY); }

/* ---------- API helper ---------- */
async function api(path, opts = {}) {
    const headers = Object.assign({ 'Content-Type': 'application/json' }, opts.headers || {});
    const token = getToken();
    if (token) headers['Authorization'] = 'Bearer ' + token;
    const res = await fetch(path, Object.assign({ headers }, opts));
    let data = {};
    try { data = await res.json(); } catch (e) { /* non-JSON response */ }
    if (!res.ok) throw new Error(data.message || 'Something went wrong. Please try again.');
    return data;
}

/* ---------- toast ---------- */
function toast(message, kind = 'info') {
    const el = $('toast');
    if (!el) return;
    el.textContent = message;
    el.className = 'toast show ' + kind;
    clearTimeout(el._timer);
    el._timer = setTimeout(() => { el.className = 'toast'; }, 4200);
}

/* ---------- escaping (prevent XSS when injecting user data) ---------- */
function esc(value) {
    return String(value == null ? '' : value)
        .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
        .replace(/\"/g, '&quot;').replace(/'/g, '&#39;');
}

function formatRWF(n) {
    const num = Number(n || 0);
    return new Intl.NumberFormat('en-RW').format(num) + ' RWF';
}

/* ---------- navigation ---------- */
function renderAuthNav() {
    const el = $('authLinks');
    if (!el) return;
    if (getToken()) {
        el.innerHTML = '<a href="/dashboard">Dashboard</a>' +
            '<button type="button" class="button button-small" id="logoutBtn">Logout</button>';
        const btn = $('logoutBtn');
        if (btn) btn.addEventListener('click', async () => {
            try { await api('/api/auth/logout', { method: 'POST' }); } catch (e) { /* ignore */ }
            clearToken();
            toast('You have been logged out.', 'success');
            setTimeout(() => { location.href = '/'; }, 600);
        });
    } else {
        el.innerHTML = '<a href="/login">Login</a>' +
            '<a href="/signup" class="button button-small">Sign Up</a>';
    }
}

function initNav() {
    const toggle = $('navToggle');
    const nav = $('siteNav');
    if (toggle && nav) {
        toggle.addEventListener('click', () => nav.classList.toggle('open'));
    }
}

/* ---------- signup ---------- */
function initSignup() {
    const form = $('signupForm');
    if (!form) return;
    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const password = $('password').value;
        if (password !== $('confirmPassword').value) {
            toast('Passwords do not match.', 'error');
            return;
        }
        const payload = {
            fullName: $('fullName').value.trim(),
            email: $('email').value.trim(),
            phone: $('phone').value.trim(),
            momoProvider: $('momoProvider').value,
            bankName: $('bankName').value,
            bankCardNumber: $('bankCardNumber').value.replace(/[^0-9]/g, ''),
            password: password,
        };
        const btn = form.querySelector('button[type="submit"]');
        btn.disabled = true;
        try {
            const data = await api('/api/auth/signup', { method: 'POST', body: JSON.stringify(payload) });
            setToken(data.token);
            toast(data.message, 'success');
            setTimeout(() => { location.href = '/dashboard'; }, 700);
        } catch (err) {
            toast(err.message, 'error');
        } finally {
            btn.disabled = false;
        }
    });
}

/* ---------- fetch found documents ---------- */
async function fetchFoundDocuments() {
    if (!foundList) return;
    try {
        const response = await fetch('/api/found-documents');
        const data = await response.json();
        if (data.foundDocuments && data.foundDocuments.length) {
            foundList.innerHTML = data.foundDocuments.map(doc => `
                <article class="found-card">
                    <h3>${esc(doc.title)}</h3>
                    <p><strong>Type:</strong> ${esc(doc.document_type)}</p>
                    <p><strong>Found at:</strong> ${esc(doc.location_found) || 'Unknown location'}</p>
                    <p><strong>Branch:</strong> ${esc(doc.branch) || 'Main branch'}</p>
                    <p><strong>Contact:</strong> ${esc(doc.contact_phone) || 'Not available'}</p>
                    <p>${esc(doc.description) || 'No additional details provided.'}</p>
                    <small>Posted: ${new Date(doc.posted_at).toLocaleDateString()}</small>
                </article>
            `).join('');
        } else {
            foundList.innerHTML = '<p>No found documents are available yet. Please check back soon.</p>';
        }
    } catch (error) {
        foundList.innerHTML = '<p>Unable to load found documents.</p>';
        console.error(error);
    }
}

/* ---------- login ---------- */
function initLogin() {
    const form = $('loginForm');
    if (!form) return;
    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const payload = {
            email: $('loginEmail').value.trim(),
            password: $('loginPassword').value,
        };
        const btn = form.querySelector('button[type="submit"]');
        btn.disabled = true;
        try {
            const data = await api('/api/auth/login', { method: 'POST', body: JSON.stringify(payload) });
            setToken(data.token);
            toast(data.message, 'success');
            setTimeout(() => { location.href = '/dashboard'; }, 700);
        } catch (err) {
            toast(err.message, 'error');
        } finally {
            btn.disabled = false;
        }
    });
}

/* ---------- dashboard ---------- */
function initDashboard() {
    const root = $('dashGreeting');
    if (!root) return;
    if (!getToken()) { location.href = '/login'; return; }

    loadDashboard();
    const planForm = $('planForm');
    if (planForm) planForm.addEventListener('submit', createPlan);
    const runBtn = $('runSavings');
    if (runBtn) runBtn.addEventListener('click', runSavings);
    const freq = $('planFrequency');
    if (freq) freq.addEventListener('change', () => {
        const wrap = $('dayOfMonthWrap');
        if (wrap) wrap.classList.toggle('hidden', freq.value !== 'monthly');
    });
}

async function loadDashboard() {
    try {
        const data = await api('/api/dashboard');
        renderDashboard(data);
    } catch (err) {
        toast(err.message, 'error');
        setTimeout(() => { location.href = '/login'; }, 1200);
    }
}

function renderDashboard(data) {
    if (!data) return;
    const user = data.user || {};
    $('dashGreeting').textContent = 'Muraho, ' + esc(user.full_name) + '!';
    const profile = $('dashProfile');
    if (profile) profile.textContent =
        esc(user.momo_provider) + ' · ' + esc(user.bank_name) +
        ' · card ending ' + String(user.bank_card_number || '').slice(-4);
    const balance = $('dashBalance');
    if (balance) balance.textContent = formatRWF(data.balance);

    const badge = $('testModeBadge');
    if (badge) badge.classList.toggle('hidden', !data.testMode);

    const planList = $('planList');
    if (planList) {
        if (data.plans && data.plans.length) {
            planList.innerHTML = data.plans.map((p) =>
                '<li class="plan-item">' +
                '<strong>' + formatRWF(p.amount) + '</strong> ' +
                '<span>' + esc(p.frequency) + '</span>' +
                (p.day_of_month ? ' · day ' + esc(p.day_of_month) : '') +
                '</li>'
            ).join('');
        } else {
            planList.innerHTML = '<li class="muted">No plans yet - create your first one below.</li>';
        }
    }

    const body = $('txBody');
    if (body) {
        if (data.transactions && data.transactions.length) {
            body.innerHTML = data.transactions.map((t) =>
                '<tr>' +
                '<td>' + esc(new Date(t.created_at).toLocaleString()) + '</td>' +
                '<td>' + formatRWF(t.amount) + '</td>' +
                '<td><span class="badge badge-' + esc(t.status) + '">' + esc(t.status) + '</span></td>' +
                '<td class="refs">' +
                (t.momo_reference ? esc(t.momo_reference) + '<br/>' : '') +
                (t.bank_reference ? esc(t.bank_reference) : '') +
                '</td>' +
                '</tr>'
            ).join('');
        } else {
            body.innerHTML = '<tr><td colspan="4" class="muted">No transactions yet.</td></tr>';
        }
    }
}

async function createPlan(event) {
    event.preventDefault();
    if (reportMessage) reportMessage.textContent = '';
    const frequency = $('planFrequency') ? $('planFrequency').value : 'weekly';
    const payload = {
        amount: $('planAmount') ? $('planAmount').value : '',
        frequency: frequency,
        dayOfMonth: frequency === 'monthly' && $('planDayOfMonth') ? $('planDayOfMonth').value : null,
    };
    const btn = event.target.querySelector('button[type="submit"]');
    if (btn) btn.disabled = true;
    try {
        const data = await api('/api/plans', { method: 'POST', body: JSON.stringify(payload) });
        toast(data.message, 'success');
        loadDashboard();
    } catch (err) {
        toast(err.message, 'error');
    } finally {
        if (btn) btn.disabled = false;
    }
}

async function runSavings() {
    const btn = $('runSavings');
    if (!btn) return;
    btn.disabled = true;
    const origText = btn.textContent;
    btn.textContent = 'Running...';
    try {
        const data = await api('/api/savings/run', { method: 'POST' });
        const ok = (data.results || []).filter((r) => r.status === 'completed').length;
        toast('Savings cycle done: ' + ok + ' plan(s) saved.', 'success');
        loadDashboard();
    } catch (err) {
        toast(err.message || 'Savings run failed', 'error');
    } finally {
        btn.disabled = false;
        btn.textContent = origText || 'Run test deduction';
    }
}

/* ---------- report form ---------- */
if (reportForm) {
    reportForm.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (reportMessage) reportMessage.textContent = '';
        const payload = {
            fullName: $('fullName') ? $('fullName').value.trim() : '',
            email: $('email') ? $('email').value.trim() : '',
            phone: $('phone') ? $('phone').value.trim() : '',
            documentType: documentTypeSelect ? documentTypeSelect.value : '',
            description: $('description') ? $('description').value.trim() : '',
            lostLocation: $('lostLocation') ? $('lostLocation').value.trim() : '',
            lostDate: $('lostDate') ? $('lostDate').value : '',
        };
        const btn = reportForm.querySelector('button[type="submit"]');
        if (btn) btn.disabled = true;
        try {
            const response = await fetch('/api/report', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload),
            });
            const data = await response.json();
            if (reportMessage) reportMessage.textContent = data.message || 'Report submitted.';
            if (response.ok) {
                if (reportMessage) reportMessage.style.color = 'green';
                reportForm.reset();
            } else {
                if (reportMessage) reportMessage.style.color = '#dc2626';
            }
        } catch (err) {
            if (reportMessage) {
                reportMessage.textContent = 'An error occurred while sending your report.';
                reportMessage.style.color = '#dc2626';
            }
            console.error(err);
        } finally {
            if (btn) btn.disabled = false;
        }
    });
}

fillDocumentTypes();
fetchFoundDocuments();

/* ---------- boot ---------- */
document.addEventListener('DOMContentLoaded', () => {
    renderAuthNav();
    initNav();
    initSignup();
    initLogin();
    initDashboard();
});