import './style.css';
import Chart from 'chart.js/auto';
import {
  createIcons,
  LayoutDashboard,
  KeyRound,
  Terminal,
  LogOut,
  Activity,
  Clock,
  Database,
  ShieldCheck,
  User,
  Plus,
  Copy,
  AlertTriangle,
  Mail,
  Lock,
  Shield,
  ArrowRight,
  AlertCircle,
  CheckCircle,
  RefreshCw,
  TrendingUp,
  UserCircle,
  X,
  Gauge,
  Sparkles,
  Loader2,
  AlertOctagon,
  Sun,
  Moon,
  Waves,
  Palette,
  ChevronDown,
  Check,
  Menu,
  Trash2
} from 'lucide';

/* ─── Type Definitions ─── */
interface APIKey {
  id: number;
  hashed_key: string;
  rate_limit: number;
  is_active: boolean;
  created_at: string | null;
}

interface Analytics {
  total_requests: number;
  avg_latency: number;
  cache_hit_rate: number;
  hourly_labels: string[];
  hourly_counts: number[];
  hourly_latencies: number[];
}

interface TelemetryLog {
  id: string;
  timestamp: string;
  model: string;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  latency_ms: number;
  status_code: number;
  error_message: string;
}

/* ─── App State ─── */
let token: string | null = localStorage.getItem('portal_token');
let userEmail: string | null = localStorage.getItem('portal_email');
let activeAuthTab: 'LOGIN' | 'REGISTER' = 'LOGIN';
let volumeChart: Chart | null = null;
let latencyChart: Chart | null = null;

/* ─── DOM References ─── */
const authPanel        = document.getElementById('auth-panel')    as HTMLDivElement;
const portalLayout     = document.getElementById('portal-layout') as HTMLDivElement;
const authForm         = document.getElementById('auth-form')     as HTMLFormElement;
const authEmail        = document.getElementById('auth-email')    as HTMLInputElement;
const authPassword     = document.getElementById('auth-password') as HTMLInputElement;
const authConfirmPwd   = document.getElementById('auth-confirm-password') as HTMLInputElement;
const authError        = document.getElementById('auth-error')    as HTMLParagraphElement;
const authErrorWrap    = document.getElementById('auth-error-wrap') as HTMLDivElement;
const authSubmitBtn    = document.getElementById('auth-submit-btn') as HTMLButtonElement;
const authToggleLink   = document.getElementById('auth-toggle-link') as HTMLAnchorElement;
const authModeLabel    = document.getElementById('auth-mode-label') as HTMLSpanElement;
const authCardTitle    = document.getElementById('auth-card-title') as HTMLHeadingElement;
const authCardSub      = document.getElementById('auth-card-sub') as HTMLParagraphElement;
const logoutBtn        = document.getElementById('logout-btn')    as HTMLButtonElement;
const userEmailDisplay = document.getElementById('user-email-display') as HTMLSpanElement;
const topbarEmail      = document.getElementById('topbar-email')  as HTMLSpanElement;
const topbarTime       = document.getElementById('topbar-time')   as HTMLDivElement;

/* Nav & Tabs */
const navItems    = document.querySelectorAll('.nav-menu .nav-item');
const tabContents = document.querySelectorAll('.main-content .tab-content');

/* Modal */
const keyModal        = document.getElementById('key-modal')       as HTMLDivElement;
const openKeyModalBtn = document.getElementById('create-key-btn')  as HTMLButtonElement;
const closeModalBtn   = document.getElementById('close-modal-btn') as HTMLButtonElement;
const closeModalBtn2  = document.getElementById('close-modal-btn-2') as HTMLButtonElement;
const keyForm         = document.getElementById('key-form')        as HTMLFormElement;

/* Toast */
const toast     = document.getElementById('toast')     as HTMLDivElement;
const toastText = document.getElementById('toast-text') as HTMLSpanElement;

/* Theme Picker DOM refs */
const themePickerTrigger  = document.getElementById('theme-picker-trigger')  as HTMLButtonElement;
const themePickerPanel    = document.getElementById('theme-picker-panel')    as HTMLDivElement;
const themeOptionsList    = document.getElementById('theme-options-list')    as HTMLDivElement;
const themeTriggerSwatches = document.getElementById('theme-trigger-swatches') as HTMLDivElement;
const themeTriggerLabel   = document.getElementById('theme-trigger-label')   as HTMLSpanElement;
const authThemeOptions    = document.getElementById('auth-theme-options')    as HTMLDivElement;

/* Mobile Navigation */
const mobileMenuBtn = document.getElementById('mobile-menu-btn') as HTMLButtonElement;
const sidebarOverlay = document.getElementById('sidebar-overlay') as HTMLDivElement;
const sidebar = document.getElementById('sidebar') as HTMLElement;

/* ─── Icon Initialisation ─── */
function initIcons() {
  createIcons({
    icons: {
      LayoutDashboard,
      KeyRound,
      Terminal,
      LogOut,
      Activity,
      Clock,
      Database,
      ShieldCheck,
      User,
      Plus,
      Copy,
      AlertTriangle,
      Mail,
      Lock,
      Shield,
      ArrowRight,
      AlertCircle,
      CheckCircle,
      RefreshCw,
      TrendingUp,
      UserCircle,
      X,
      Gauge,
      Sparkles,
      Loader2,
      AlertOctagon,
      Sun,
      Moon,
      Waves,
      Palette,
      ChevronDown,
      Check,
      Menu,
      Trash2
    }
  });
}

/* ─── Theme System ─── */
type ThemeId = 'dark' | 'light' | 'ocean';

interface ThemeConfig {
  id: ThemeId;
  name: string;
  tagline: string;
  icon: string;
  swatches: string[];
  pillDot: string;
}

const THEMES: ThemeConfig[] = [
  {
    id:      'dark',
    name:    'Dark',
    tagline: 'DEEP SPACE',
    icon:    'moon',
    swatches: ['#07050F', '#120F1E', '#7C3AED', '#22D3EE', '#F0EEFF'],
    pillDot: '#7C3AED'
  },
  {
    id:      'light',
    name:    'Light',
    tagline: 'SOFT LAVENDER',
    icon:    'sun',
    swatches: ['#F0EEFF', '#FFFFFF', '#7C3AED', '#0891B2', '#1A1333'],
    pillDot: '#9B5CF6'
  },
  {
    id:      'ocean',
    name:    'Ocean',
    tagline: 'DEEP TEAL',
    icon:    'waves',
    swatches: ['#011425', '#1F4959', '#5C7C89', '#7FC4D8', '#EAF4F8'],
    pillDot: '#5C7C89'
  }
];

function getStoredTheme(): ThemeId {
  const saved = localStorage.getItem('portal_theme');
  return (['dark', 'light', 'ocean'].includes(saved ?? '')) ? saved as ThemeId : 'dark';
}

function applyTheme(id: ThemeId, skipRebuild = false) {
  document.documentElement.setAttribute('data-theme', id);
  localStorage.setItem('portal_theme', id);
  if (!skipRebuild) {
    updatePickerTrigger(id);
    updatePickerRows(id);
    updateAuthPills(id);
  }
}

/* ── Picker trigger (button with swatches) ── */
function updatePickerTrigger(id: ThemeId) {
  const cfg = THEMES.find(t => t.id === id)!;
  if (!themeTriggerLabel || !themeTriggerSwatches) return;
  themeTriggerLabel.textContent = cfg.name;

  themeTriggerSwatches.innerHTML = cfg.swatches.slice(0, 3).map(
    c => `<span class="trigger-swatch" style="background:${c}"></span>`
  ).join('');
}

/* ── Build the dropdown rows (once on init) ── */
function buildPickerDropdown() {
  if (!themeOptionsList) return;
  themeOptionsList.innerHTML = '';

  THEMES.forEach(cfg => {
    const btn = document.createElement('button');
    btn.className = 'theme-option-row';
    btn.setAttribute('role', 'option');
    btn.setAttribute('aria-selected', 'false');
    btn.dataset.themeId = cfg.id;

    btn.innerHTML = `
      <span class="theme-opt-icon">
        <i data-lucide="${cfg.icon}"></i>
      </span>
      <span class="theme-opt-info">
        <span class="theme-opt-name">${cfg.name}</span>
        <span class="theme-opt-tagline">${cfg.tagline}</span>
      </span>
      <span class="theme-opt-swatches">
        ${cfg.swatches.map(c =>
          `<span class="theme-opt-swatch" style="background:${c}"></span>`
        ).join('')}
      </span>
      <span class="theme-opt-check">
        <i data-lucide="check"></i>
      </span>`;

    btn.addEventListener('click', () => {
      applyTheme(cfg.id as ThemeId);
      closePickerPanel();
      initIcons();
    });

    themeOptionsList.appendChild(btn);
  });

  initIcons();
}

/* ── Sync the active class on rows ── */
function updatePickerRows(id: ThemeId) {
  themeOptionsList?.querySelectorAll<HTMLButtonElement>('.theme-option-row').forEach(row => {
    const isActive = row.dataset.themeId === id;
    row.classList.toggle('active', isActive);
    row.setAttribute('aria-selected', String(isActive));
  });
}

/* ── Build auth pills (once on init) ── */
function buildAuthPills() {
  if (!authThemeOptions) return;
  authThemeOptions.innerHTML = '';

  THEMES.forEach(cfg => {
    const pill = document.createElement('button');
    pill.className = 'auth-theme-pill';
    pill.dataset.themeId = cfg.id;
    pill.innerHTML = `
      <span class="pill-dot" style="background:${cfg.pillDot}"></span>
      ${cfg.name}`;

    pill.addEventListener('click', () => {
      applyTheme(cfg.id as ThemeId);
      initIcons();
    });

    authThemeOptions.appendChild(pill);
  });
}

/* ── Sync the active class on auth pills ── */
function updateAuthPills(id: ThemeId) {
  authThemeOptions?.querySelectorAll<HTMLButtonElement>('.auth-theme-pill').forEach(pill => {
    pill.classList.toggle('active', pill.dataset.themeId === id);
  });
}

/* ── Open / close the dropdown panel ── */
function openPickerPanel() {
  themePickerPanel?.classList.add('open');
  themePickerTrigger?.setAttribute('aria-expanded', 'true');
}

function closePickerPanel() {
  themePickerPanel?.classList.remove('open');
  themePickerTrigger?.setAttribute('aria-expanded', 'false');
}

function togglePickerPanel() {
  const isOpen = themePickerPanel?.classList.contains('open');
  isOpen ? closePickerPanel() : openPickerPanel();
}

/* ── Wire up events ── */
themePickerTrigger?.addEventListener('click', (e) => {
  e.stopPropagation();
  togglePickerPanel();
});

// Close when clicking outside
document.addEventListener('click', (e) => {
  const picker = document.getElementById('theme-picker');
  if (picker && !picker.contains(e.target as Node)) {
    closePickerPanel();
  }
});

// Close on Escape
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closePickerPanel();
});

/* ── Bootstrap the theme system ── */
function initTheme() {
  buildPickerDropdown();
  buildAuthPills();
  const saved = getStoredTheme();
  applyTheme(saved);
  initIcons();
}

/* ─── Topbar Clock ─── */
function startClock() {
  function tick() {
    const now = new Date();
    topbarTime.textContent = now.toLocaleTimeString('en-US', {
      hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false
    });
  }
  tick();
  setInterval(tick, 1000);
}

/* ─── View Manager ─── */
function setupView() {
  if (token && userEmail) {
    authPanel.classList.remove('active');
    portalLayout.classList.add('active');
    userEmailDisplay.textContent = userEmail;
    topbarEmail.textContent = userEmail;
    startClock();
    loadTabContent('overview');
  } else {
    portalLayout.classList.remove('active');
    authPanel.classList.add('active');
    setAuthMode('LOGIN');
    authEmail.value = '';
    authPassword.value = '';
    authConfirmPwd.value = '';
    hideAuthError();
  }
  initIcons();
}

/* ─── Auth Mode Toggle ─── */
function setAuthMode(mode: 'LOGIN' | 'REGISTER') {
  activeAuthTab = mode;

  if (mode === 'LOGIN') {
    authPanel.classList.remove('register-state');
    authPanel.classList.add('login-state');
    authModeLabel.textContent = 'SECURE LOGIN';
    authCardTitle.textContent = 'Welcome back';
    authCardSub.textContent = 'Enter your credentials to access the gateway portal.';
    (document.querySelector('.btn-label') as HTMLElement).textContent = 'LOGIN';
    authToggleLink.innerHTML = "Don't have an account? <strong>Register here</strong>";
    authConfirmPwd.required = false;
  } else {
    authPanel.classList.remove('login-state');
    authPanel.classList.add('register-state');
    authModeLabel.textContent = 'CREATE ACCOUNT';
    authCardTitle.textContent = 'Join the gateway';
    authCardSub.textContent = 'Create your portal account to start managing API credentials.';
    (document.querySelector('.btn-label') as HTMLElement).textContent = 'REGISTER';
    authToggleLink.innerHTML = 'Already have an account? <strong>Sign in</strong>';
    authConfirmPwd.required = true;
  }
}

function showAuthError(msg: string, isSuccess = false) {
  authErrorWrap.style.display = 'flex';
  authError.textContent = msg;
  if (isSuccess) {
    authErrorWrap.style.borderColor = 'rgba(16,185,129,0.25)';
    authErrorWrap.style.background = 'rgba(16,185,129,0.07)';
    authError.style.color = 'var(--green)';
  } else {
    authErrorWrap.style.borderColor = '';
    authErrorWrap.style.background = '';
    authError.style.color = '';
  }
  initIcons();
}

function hideAuthError() {
  authErrorWrap.style.display = 'none';
  authError.textContent = '';
}

/* ─── Auth Toggle ─── */
authToggleLink.addEventListener('click', (e) => {
  e.preventDefault();
  hideAuthError();
  setAuthMode(activeAuthTab === 'LOGIN' ? 'REGISTER' : 'LOGIN');
});

/* ─── Auth Submit ─── */
authForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  hideAuthError();

  const email = authEmail.value.trim();
  const password = authPassword.value;

  if (activeAuthTab === 'REGISTER') {
    const confirm = authConfirmPwd.value;
    if (password !== confirm) {
      showAuthError('Passwords do not match. Please try again.');
      return;
    }
    if (password.length < 6) {
      showAuthError('Password must be at least 6 characters.');
      return;
    }
  }

  authSubmitBtn.disabled = true;
  const url = activeAuthTab === 'LOGIN' ? '/api/portal/login' : '/api/portal/register';

  try {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password })
    });

    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Authentication failed');

    if (activeAuthTab === 'REGISTER') {
      setAuthMode('LOGIN');
      authPassword.value = '';
      authConfirmPwd.value = '';
      showAuthError('Registration successful! You can now sign in.', true);
    } else {
      token     = data.token;
      userEmail = data.email;
      if (token && userEmail) {
        localStorage.setItem('portal_token', token);
        localStorage.setItem('portal_email', userEmail);
        setupView();
      }
    }
  } catch (err: any) {
    showAuthError(err.message || 'An unexpected error occurred.');
  } finally {
    authSubmitBtn.disabled = false;
  }
});

/* ─── Logout ─── */
logoutBtn.addEventListener('click', () => {
  token     = null;
  userEmail = null;
  localStorage.removeItem('portal_token');
  localStorage.removeItem('portal_email');
  if (volumeChart)  { volumeChart.destroy();  volumeChart  = null; }
  if (latencyChart) { latencyChart.destroy(); latencyChart = null; }
  setupView();
});

/* ─── Sidebar Navigation ─── */
navItems.forEach(item => {
  item.addEventListener('click', () => {
    const targetTab = item.getAttribute('data-tab');
    if (!targetTab) return;

    navItems.forEach(n => {
      n.classList.remove('active');
      n.removeAttribute('aria-current');
    });
    item.classList.add('active');
    item.setAttribute('aria-current', 'page');

    tabContents.forEach(c => c.classList.remove('active'));
    document.getElementById(`tab-${targetTab}`)?.classList.add('active');

    loadTabContent(targetTab);

    // Close mobile sidebar on navigation
    if (window.innerWidth < 1024) {
      sidebar.classList.remove('open');
      sidebarOverlay.classList.remove('active');
    }
  });
});

/* ─── Mobile Sidebar Toggle ─── */
if (mobileMenuBtn && sidebar && sidebarOverlay) {
  mobileMenuBtn.addEventListener('click', () => {
    sidebar.classList.add('open');
    sidebarOverlay.classList.add('active');
  });

  sidebarOverlay.addEventListener('click', () => {
    sidebar.classList.remove('open');
    sidebarOverlay.classList.remove('active');
  });
}

/* ─── Tab Content Loader ─── */
async function loadTabContent(tabName: string) {
  if (!token) return;
  try {
    if (tabName === 'overview') await fetchOverviewAnalytics();
    else if (tabName === 'keys')    await fetchApiKeys();
    else if (tabName === 'logs')    await fetchRequestLogs();
  } catch (err: any) {
    if (err.status === 401) logoutBtn.click();
  }
}

/* ─── Toast ─── */
function showToast(message: string, isError = false) {
  toastText.textContent = message;
  toast.classList.remove('toast-error');
  if (isError) toast.classList.add('toast-error');
  toast.classList.add('show');
  setTimeout(() => toast.classList.remove('show'), 2500);
}

/* ─── Overview Analytics ─── */
async function fetchOverviewAnalytics() {
  const lastRefreshed = document.getElementById('last-refreshed');

  const res = await fetch('/api/portal/analytics', {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (res.status === 401) throw { status: 401 };

  const data: Analytics = await res.json();

  /* KPI Cards */
  animateCount('stat-total-requests', data.total_requests);
  animateCount('stat-avg-latency', data.avg_latency);
  animateCount('stat-cache-rate', data.cache_hit_rate);

  /* Active keys count */
  const keysRes = await fetch('/api/portal/keys', {
    headers: { Authorization: `Bearer ${token}` }
  });
  const keysData: APIKey[] = await keysRes.json();
  animateCount('stat-active-keys', keysData.filter(k => k.is_active).length);

  /* Refresh badge */
  if (lastRefreshed) {
    const now = new Date();
    const t = now.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' });
    lastRefreshed.querySelector('span')!.textContent = `Updated ${t}`;
  }

  /* Volume Chart */
  const volCtx = (document.getElementById('chart-volume') as HTMLCanvasElement).getContext('2d');
  if (volCtx) {
    if (volumeChart) volumeChart.destroy();
    const grad = volCtx.createLinearGradient(0, 0, 0, 220);
    grad.addColorStop(0, 'rgba(34,211,238,0.22)');
    grad.addColorStop(1, 'rgba(34,211,238,0.00)');

    volumeChart = new Chart(volCtx, {
      type: 'line',
      data: {
        labels: data.hourly_labels,
        datasets: [{
          label: 'Requests / Hr',
          data: data.hourly_counts,
          borderColor: '#22D3EE',
          borderWidth: 2,
          pointBackgroundColor: '#22D3EE',
          pointRadius: 3,
          pointHoverRadius: 6,
          fill: true,
          backgroundColor: grad,
          tension: 0.4
        }]
      },
      options: chartOptions('#22D3EE')
    });
  }

  /* Latency Chart */
  const latCtx = (document.getElementById('chart-latency') as HTMLCanvasElement).getContext('2d');
  if (latCtx) {
    if (latencyChart) latencyChart.destroy();
    latencyChart = new Chart(latCtx, {
      type: 'bar',
      data: {
        labels: data.hourly_labels,
        datasets: [{
          label: 'Avg Latency (ms)',
          data: data.hourly_latencies,
          backgroundColor: 'rgba(168, 85, 247, 0.40)',
          borderColor: '#A855F7',
          borderWidth: 1,
          borderRadius: 5,
          borderSkipped: false
        }]
      },
      options: chartOptions('#A855F7', false)
    });
  }

  initIcons();
}

/* Chart Shared Options */
function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function chartOptions(_color: string, showGrid = true): any {
  return {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { display: false },
      tooltip: {
        backgroundColor: 'rgba(18, 15, 30, 0.95)',
        borderColor: 'rgba(140, 120, 220, 0.2)',
        borderWidth: 1,
        titleColor: '#9B95BE',
        bodyColor: '#F0EEFF',
        padding: 10,
        titleFont: { family: "'JetBrains Mono'", size: 10 },
        bodyFont: { family: "'JetBrains Mono'", size: 12, weight: '600' }
      }
    },
    scales: {
      x: {
        grid: { color: showGrid ? cssVar('--border-subtle') : 'transparent' },
        border: { display: false },
        ticks: { color: cssVar('--text-muted'), font: { family: "'JetBrains Mono'", size: 10 } }
      },
      y: {
        grid: { color: cssVar('--border-subtle') },
        border: { display: false },
        ticks: { color: cssVar('--text-muted'), font: { family: "'JetBrains Mono'", size: 10 } }
      }
    }
  };
}

/* Smooth number animation */
function animateCount(elId: string, target: number, duration = 700) {
  const el = document.getElementById(elId);
  if (!el) return;
  const start  = 0;
  const startT = performance.now();
  const step = (now: number) => {
    const p = Math.min((now - startT) / duration, 1);
    const ease = 1 - Math.pow(1 - p, 3);
    el.textContent = Math.round(start + (target - start) * ease).toLocaleString();
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

/* ─── API Keys Table ─── */
async function fetchApiKeys() {
  const body       = document.getElementById('keys-table-body') as HTMLTableSectionElement;
  const countLabel = document.getElementById('keys-count-label') as HTMLSpanElement;

  body.innerHTML = `<tr><td colspan="5" class="table-empty">
    <div class="empty-state">
      <div class="empty-icon"><i data-lucide="loader-2" class="spin-icon"></i></div>
      <span>Querying credential store...</span>
    </div>
  </td></tr>`;
  initIcons();

  const res = await fetch('/api/portal/keys', {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (res.status === 401) throw { status: 401 };

  const keys: APIKey[] = await res.json();

  countLabel.textContent = `${keys.length} credential${keys.length !== 1 ? 's' : ''}`;

  if (keys.length === 0) {
    body.innerHTML = `<tr><td colspan="5" class="table-empty">
      <div class="empty-state">
        <div class="empty-icon"><i data-lucide="key-round"></i></div>
        <span>No credentials found. Generate one above.</span>
      </div>
    </td></tr>`;
    initIcons();
    return;
  }

  body.innerHTML = '';

  keys.forEach(k => {
    const tr = document.createElement('tr');

    /* Keyway Hash */
    const keyTd = document.createElement('td');
    keyTd.className = 'font-mono';
    keyTd.style.color = 'var(--text-muted)';
    keyTd.style.fontSize = '11px';
    keyTd.textContent = k.hashed_key;
    tr.appendChild(keyTd);

    /* Rate Limit */
    const rlTd = document.createElement('td');
    rlTd.innerHTML = `<span class="badge badge-neutral">${k.rate_limit} RPM</span>`;
    tr.appendChild(rlTd);

    /* Created At */
    const dateTd = document.createElement('td');
    dateTd.className = 'font-mono';
    dateTd.style.fontSize = '11px';
    dateTd.style.color = 'var(--text-muted)';
    dateTd.textContent = k.created_at
      ? new Date(k.created_at).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })
      : '—';
    tr.appendChild(dateTd);

    /* Status Toggle */
    const statusTd = document.createElement('td');
    const label = document.createElement('label');
    label.className = 'switch';
    label.title = k.is_active ? 'Click to deactivate' : 'Click to activate';

    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.checked = k.is_active;
    checkbox.addEventListener('change', () => toggleKeyStatus(k.id, checkbox));

    const sliderSpan = document.createElement('span');
    sliderSpan.className = 'slider';

    label.appendChild(checkbox);
    label.appendChild(sliderSpan);
    statusTd.appendChild(label);
    tr.appendChild(statusTd);

    /* Actions */
    const actionsTd = document.createElement('td');
    actionsTd.innerHTML = `
      <div class="row-actions">
        <button class="btn-copy" title="Copy key identifier">
          <i data-lucide="copy"></i>
        </button>
        <button class="btn-delete" title="Delete key" style="color: var(--red); opacity: 0.8; transition: opacity 0.2s; background: none; border: none; cursor: pointer; display: flex; align-items: center; justify-content: center; width: 28px; height: 28px; border-radius: var(--radius-sm);">
          <i data-lucide="trash-2" style="width: 16px; height: 16px;"></i>
        </button>
      </div>`;
      
    // Copy
    actionsTd.querySelector('.btn-copy')!.addEventListener('click', () => {
      navigator.clipboard.writeText(k.hashed_key);
      showToast('Key identifier copied');
    });
    
    // Delete
    actionsTd.querySelector('.btn-delete')!.addEventListener('click', async () => {
      if (!confirm('Are you sure you want to permanently delete this key?')) return;
      try {
        const res = await fetch(`/api/portal/keys/${k.id}`, {
          method: 'DELETE',
          headers: { Authorization: `Bearer ${token}` }
        });
        if (!res.ok) throw new Error();
        tr.remove();
        showToast('Key deleted permanently');
      } catch {
        showToast('Failed to delete key', true);
      }
    });
    
    tr.appendChild(actionsTd);

    body.appendChild(tr);
  });

  initIcons();
}

/* ─── Toggle API Key Status ─── */
async function toggleKeyStatus(id: number, checkbox: HTMLInputElement) {
  try {
    const res = await fetch(`/api/portal/keys/${id}/toggle`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` }
    });
    if (!res.ok) throw new Error();
    const data = await res.json();
    checkbox.checked = data.is_active;
    showToast(data.is_active ? 'Key activated' : 'Key deactivated');
  } catch {
    checkbox.checked = !checkbox.checked;
    showToast('Failed to toggle key status', true);
  }
}

/* ─── Telemetry Logs ─── */
async function fetchRequestLogs() {
  const body       = document.getElementById('logs-table-body') as HTMLTableSectionElement;
  const countLabel = document.getElementById('logs-count-label') as HTMLSpanElement;

  body.innerHTML = `<tr><td colspan="6" class="table-empty">
    <div class="empty-state">
      <div class="empty-icon"><i data-lucide="loader-2" class="spin-icon"></i></div>
      <span>Connecting to analytical stream...</span>
    </div>
  </td></tr>`;
  initIcons();

  const res = await fetch('/api/portal/logs', {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (res.status === 401) throw { status: 401 };

  const logs: TelemetryLog[] = await res.json();

  countLabel.textContent = `${logs.length} event${logs.length !== 1 ? 's' : ''}`;

  if (logs.length === 0) {
    body.innerHTML = `<tr><td colspan="6" class="table-empty">
      <div class="empty-state">
        <div class="empty-icon"><i data-lucide="terminal"></i></div>
        <span>No telemetry recorded yet.</span>
      </div>
    </td></tr>`;
    initIcons();
    return;
  }

  body.innerHTML = '';

  logs.forEach(l => {
    const tr = document.createElement('tr');

    /* Timestamp */
    const tsTd = document.createElement('td');
    tsTd.textContent = new Date(l.timestamp).toLocaleString('en-US', {
      month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false
    });
    tsTd.style.color = 'var(--text-muted)';
    tr.appendChild(tsTd);

    /* Model */
    const modelTd = document.createElement('td');
    modelTd.style.color = 'var(--cyan)';
    modelTd.textContent = l.model;
    tr.appendChild(modelTd);

    /* Tokens */
    const tokensTd = document.createElement('td');
    tokensTd.textContent = `${l.prompt_tokens} / ${l.completion_tokens} / ${l.total_tokens}`;
    tr.appendChild(tokensTd);

    /* Latency */
    const latTd = document.createElement('td');
    const latMs = l.latency_ms;
    latTd.style.color = latMs > 1000 ? 'var(--amber)' : latMs > 2000 ? 'var(--red)' : 'var(--text-secondary)';
    latTd.textContent = `${latMs}ms`;
    tr.appendChild(latTd);

    /* Status Code */
    const codeTd = document.createElement('td');
    const codeBadge = document.createElement('span');
    codeBadge.textContent = l.status_code.toString();
    codeBadge.className   = `badge ${l.status_code === 200 ? 'badge-success' : 'badge-error'}`;
    codeTd.appendChild(codeBadge);
    tr.appendChild(codeTd);

    /* State / Cache */
    const stateTd = document.createElement('td');
    if (l.error_message === 'CACHED') {
      stateTd.innerHTML = `<span class="badge badge-cached">⚡ CACHE HIT</span>`;
    } else if (l.error_message) {
      stateTd.innerHTML = `<span class="badge badge-error">${escHtml(l.error_message)}</span>`;
    } else {
      stateTd.innerHTML = `<span class="badge badge-neutral">DIRECT</span>`;
    }
    tr.appendChild(stateTd);

    body.appendChild(tr);
  });
}

function escHtml(str: string): string {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

/* ─── Modal Controls ─── */
function openModal() {
  const existing = keyModal.querySelector('.new-key-alert');
  if (existing) existing.remove();
  keyModal.classList.add('active');
  initIcons();
}

function closeModal() {
  keyModal.classList.remove('active');
}

openKeyModalBtn.addEventListener('click', openModal);
closeModalBtn.addEventListener('click', closeModal);
closeModalBtn2.addEventListener('click', closeModal);
keyModal.querySelector('.modal-backdrop')!.addEventListener('click', closeModal);

/* ─── Key Generation Submit ─── */
keyForm.addEventListener('submit', async (e) => {
  e.preventDefault();

  try {
    const res = await fetch('/api/portal/keys', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`
      },
      body: JSON.stringify({})
    });

    if (!res.ok) throw new Error('Failed to create key');
    const data = await res.json();

    /* Show key reveal alert */
    const alert = document.createElement('div');
    alert.className = 'new-key-alert';
    alert.innerHTML = `
      <div class="key-alert-header">
        <i data-lucide="alert-triangle"></i>
        SAVE THIS KEY — SHOWN ONLY ONCE
      </div>
      <div class="key-display-row">
        <span class="raw-key-text">${escHtml(data.api_key)}</span>
        <button type="button" class="btn-copy" id="btn-copy-raw" title="Copy key">
          <i data-lucide="copy"></i>
        </button>
      </div>`;

    keyForm.appendChild(alert);
    initIcons();

    document.getElementById('btn-copy-raw')?.addEventListener('click', () => {
      navigator.clipboard.writeText(data.api_key);
      showToast('Private key copied to clipboard');
    });

    /* Refresh keys table */
    fetchApiKeys();
  } catch {
    showToast('Key generation failed', true);
  }
});

/* ─── Boot ─── */
initTheme();
setupView();
