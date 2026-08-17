import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import axios from 'axios';
import {
  AlertCircle, ArrowRight, CalendarDays, Check, CheckCircle2, Copy,
  ExternalLink, Globe2, Link2, LogOut, MousePointerClick, RefreshCw,
  Search, ShieldCheck, Sparkles, Trash2, X,
} from 'lucide-react';
import './index.css';

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000';
const TOKEN_KEY = 'nano_url_session';
const api = axios.create({ baseURL: API_BASE, withCredentials: true });
api.interceptors.request.use((config) => {
  const token = sessionStorage.getItem(TOKEN_KEY);
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

function takeLoginCode() {
  const code = new URLSearchParams(window.location.hash.slice(1)).get('login_code');
  if (code) window.history.replaceState(null, '', window.location.pathname + window.location.search);
  return code;
}

function errorMessage(error, fallback) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => item?.msg).filter(Boolean);
    if (messages.length) return messages.join('. ');
  }
  return fallback;
}

function formatDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Unknown date' : date.toLocaleDateString(undefined, {
    day: 'numeric', month: 'short', year: 'numeric',
  });
}

function App() {
  const authStarted = useRef(false);
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [links, setLinks] = useState([]);
  const [url, setUrl] = useState('');
  const [shortUrl, setShortUrl] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [notice, setNotice] = useState(null);
  const [copiedUrl, setCopiedUrl] = useState('');
  const [search, setSearch] = useState('');

  const loadLinks = useCallback(async () => {
    const response = await api.get('/api/links');
    setLinks(response.data);
  }, []);

  useEffect(() => {
    if (authStarted.current) return;
    authStarted.current = true;
    const code = takeLoginCode();
    const signIn = code
      ? api.post('/auth/exchange', { code }).then(({ data }) => {
        sessionStorage.setItem(TOKEN_KEY, data.access_token);
      })
      : Promise.resolve();
    signIn.then(() => api.get('/auth/me')).then(({ data }) => {
      setUser(data);
      return loadLinks().catch(() => {
        setNotice({ type: 'error', message: 'Signed in, but we could not load your links. Please refresh the page.' });
      });
    }).catch((error) => {
      if (code) sessionStorage.removeItem(TOKEN_KEY);
      if (error.response?.status !== 401) {
        setNotice({ type: 'error', message: 'We could not complete sign-in or load your links. Please try again.' });
      } else if (code) {
        setNotice({ type: 'error', message: 'Sign-in expired. Please try again.' });
      }
    }).finally(() => setAuthLoading(false));
  }, [loadLinks]);

  useEffect(() => {
    if (!user) return undefined;
    const refresh = () => loadLinks().catch(() => {});
    window.addEventListener('focus', refresh);
    return () => window.removeEventListener('focus', refresh);
  }, [user, loadLinks]);

  useEffect(() => {
    if (!deleteTarget) return undefined;
    const closeOnEscape = (event) => {
      if (event.key === 'Escape' && !deleting) setDeleteTarget(null);
    };
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [deleteTarget, deleting]);

  const totalClicks = links.reduce((total, link) => total + link.clicks, 0);
  const filteredLinks = useMemo(() => {
    const query = search.trim().toLowerCase();
    return query ? links.filter((link) =>
      `${link.short_url} ${link.original_url}`.toLowerCase().includes(query)) : links;
  }, [links, search]);

  const refreshLinks = async () => {
    setIsRefreshing(true);
    try {
      await loadLinks();
      setNotice(null);
    } catch {
      setNotice({ type: 'error', message: 'Could not refresh your links. Please try again.' });
    } finally {
      setIsRefreshing(false);
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!url.trim()) return;
    setIsLoading(true);
    setNotice(null);
    setShortUrl('');
    try {
      let submittedUrl = url.trim();
      if (!/^https?:\/\//i.test(submittedUrl)) submittedUrl = `https://${submittedUrl}`;
      const response = await api.post('/shorten', { original_url: submittedUrl });
      setShortUrl(response.data.short_url);
      setUrl('');
      try {
        await loadLinks();
      } catch {
        setNotice({ type: 'error', message: 'Your link was created, but the list could not refresh. Use Refresh to see it.' });
      }
    } catch (error) {
      setNotice({ type: 'error', message: errorMessage(error, 'Could not create this link. Check the URL and try again.') });
    } finally {
      setIsLoading(false);
    }
  };

  const copyUrl = async (value) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedUrl(value);
      window.setTimeout(() => setCopiedUrl((current) => current === value ? '' : current), 2000);
    } catch {
      setNotice({ type: 'error', message: 'Could not copy the link. Please copy it manually.' });
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await api.delete(`/api/links/${encodeURIComponent(deleteTarget.alias)}`);
      setNotice({ type: 'success', message: 'Link deleted. It will no longer redirect.' });
    } catch (error) {
      if (error.response?.status === 404) {
        setNotice({ type: 'success', message: 'This link was already deleted.' });
      } else {
        setNotice({ type: 'error', message: errorMessage(error, 'Could not delete this link. Please try again.') });
        setDeleting(false);
        return;
      }
    }
    setLinks((current) => current.filter((link) => link.alias !== deleteTarget.alias));
    if (shortUrl === deleteTarget.short_url) setShortUrl('');
    setDeleteTarget(null);
    setDeleting(false);
  };

  const handleLogout = async () => {
    try {
      await api.post('/auth/logout');
      sessionStorage.removeItem(TOKEN_KEY);
      setUser(null);
      setLinks([]);
      setShortUrl('');
      setNotice(null);
    } catch {
      setNotice({ type: 'error', message: 'Could not sign out. Please try again.' });
    }
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <a className="brand" href="/" aria-label="Nano URL home">
            <span className="brand-mark"><Link2 size={22} strokeWidth={2.7} /></span>
            <span>nano<span className="brand-accent">url</span></span>
          </a>
          <div className="topbar-actions">
            <span className="secure-note"><ShieldCheck size={15} /> Your links, your space</span>
            {user && <>
              <span className="account-chip">
                {user.picture ? <img src={user.picture} alt="" /> : <span className="avatar-fallback">{(user.name || user.email || 'U')[0].toUpperCase()}</span>}
                <span>{user.name || user.email}</span>
              </span>
              <button className="icon-button logout-button" onClick={handleLogout} type="button" title="Sign out" aria-label="Sign out"><LogOut size={18} /></button>
            </>}
          </div>
        </div>
      </header>

      <main className="main-content">
        {notice && <div className={`notice notice-${notice.type}`} role="alert">
          {notice.type === 'error' ? <AlertCircle size={19} /> : <CheckCircle2 size={19} />}
          <span>{notice.message}</span>
          <button type="button" onClick={() => setNotice(null)} aria-label="Dismiss message"><X size={17} /></button>
        </div>}
        {authLoading ? (
          <div className="loading-screen"><span className="loading-spinner" /> Loading your workspace...</div>
        ) : !user ? (
          <section className="welcome-layout">
            <div className="welcome-copy">
              <span className="eyebrow"><Sparkles size={15} /> A simpler way to share</span>
              <h1>Short links.<br /><span>Clear insights.</span></h1>
              <p>Turn long URLs into neat, shareable links. Keep every link in one place and see how often it gets opened.</p>
              <a className="primary-button welcome-button" href={`${API_BASE}/auth/google`}>Continue with Google <ArrowRight size={19} /></a>
              <span className="welcome-footnote"><ShieldCheck size={16} /> Sign in securely with your Google account</span>
            </div>
            <div className="welcome-art" aria-hidden="true">
              <div className="art-glow" />
              <div className="art-card art-card-back"><Globe2 size={20} /><span className="art-line long" /><span className="art-line" /></div>
              <div className="art-card art-card-front"><span className="art-icon"><Link2 size={26} /></span><span className="art-title">One link. More reach.</span><span className="art-line long" /><span className="art-line medium" /><div className="art-divider" /><span className="art-stat"><MousePointerClick size={18} /> Know every click</span></div>
            </div>
          </section>
        ) : (
          <div className="dashboard">
            <section className="dashboard-intro">
              <div><span className="eyebrow"><Sparkles size={15} /> Your workspace</span><h1>Make every link count.</h1><p>Create, share, and keep track of your links in one place.</p></div>
              <div className="welcome-avatar">{user.picture ? <img src={user.picture} alt="" /> : (user.name || 'U')[0].toUpperCase()}</div>
            </section>

            <section className="create-panel" aria-labelledby="create-heading">
              <div className="panel-heading"><div className="panel-icon"><Link2 size={22} /></div><div><h2 id="create-heading">Create a short link</h2><p>Paste a URL and get a link ready to share.</p></div></div>
              <form className="create-form" onSubmit={handleSubmit}>
                <label className="sr-only" htmlFor="long-url">Long URL</label>
                <div className="url-field"><Globe2 size={20} /><input id="long-url" type="text" inputMode="url" autoComplete="url" placeholder="https://example.com/your-long-link" value={url} onChange={(event) => setUrl(event.target.value)} disabled={isLoading} /></div>
                <button className="primary-button" type="submit" disabled={isLoading || !url.trim()}>{isLoading ? <><span className="loading-spinner" /> Creating...</> : <>Shorten link <ArrowRight size={19} /></>}</button>
              </form>
              {shortUrl && <div className="created-result"><div className="result-check"><Check size={18} /></div><div className="result-info"><span>Your link is ready</span><a href={shortUrl} target="_blank" rel="noopener noreferrer">{shortUrl}</a></div><button className="secondary-button" type="button" onClick={() => copyUrl(shortUrl)}>{copiedUrl === shortUrl ? <Check size={17} /> : <Copy size={17} />}{copiedUrl === shortUrl ? 'Copied' : 'Copy link'}</button></div>}
            </section>

            <section className="stats-grid" aria-label="Link summary">
              <div className="stat-card"><span className="stat-icon stat-icon-purple"><Link2 size={21} /></span><div><span className="stat-label">Active links</span><strong>{links.length.toLocaleString()}</strong></div></div>
              <div className="stat-card"><span className="stat-icon stat-icon-blue"><MousePointerClick size={21} /></span><div><span className="stat-label">Total clicks</span><strong>{totalClicks.toLocaleString()}</strong></div></div>
            </section>

            <section className="links-panel" aria-labelledby="links-heading">
              <div className="links-header"><div><span className="section-kicker">LINK LIBRARY</span><h2 id="links-heading">Your links <span>{links.length}</span></h2><p>All your short links and their performance.</p></div><button className="refresh-button" type="button" onClick={refreshLinks} disabled={isRefreshing}><RefreshCw size={17} className={isRefreshing ? 'spin' : ''} /> Refresh</button></div>
              {links.length > 0 && <div className="search-wrap"><Search size={19} /><input aria-label="Search links" placeholder="Search by short link or destination" value={search} onChange={(event) => setSearch(event.target.value)} /></div>}
              {links.length === 0 ? <div className="empty-state"><span className="empty-icon"><Link2 size={30} /></span><h3>No links yet</h3><p>Create your first short link above. It will show up here.</p></div> : filteredLinks.length === 0 ? <div className="empty-state"><span className="empty-icon"><Search size={28} /></span><h3>No matches found</h3><p>Try a different link or destination.</p></div> : (
                <div className="links-list">
                  {filteredLinks.map((link) => <article className="link-row" key={link.alias}>
                    <div className="link-main"><span className="link-favicon"><Link2 size={20} /></span><div className="link-text"><a className="link-short" href={link.short_url} target="_blank" rel="noopener noreferrer">{link.short_url} <ExternalLink size={14} /></a><span className="link-destination" title={link.original_url}>{link.original_url}</span></div></div>
                    <div className="link-details"><span className="detail-item"><MousePointerClick size={16} /><strong>{link.clicks.toLocaleString()}</strong> clicks</span><span className="detail-item"><CalendarDays size={16} />{formatDate(link.created_at)}</span></div>
                    <div className="row-actions"><button className="icon-button" type="button" onClick={() => copyUrl(link.short_url)} title={copiedUrl === link.short_url ? 'Copied' : 'Copy link'} aria-label={copiedUrl === link.short_url ? 'Copied link' : 'Copy link'}>{copiedUrl === link.short_url ? <Check size={18} /> : <Copy size={18} />}</button><button className="icon-button danger-button" type="button" onClick={() => setDeleteTarget(link)} title="Delete link" aria-label={`Delete ${link.short_url}`}><Trash2 size={18} /></button></div>
                  </article>)}
                </div>
              )}
            </section>
          </div>
        )}
      </main>

      <footer className="site-footer">Made for links that go further. <span>© {new Date().getFullYear()} Nano URL</span></footer>

      {deleteTarget && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !deleting) setDeleteTarget(null); }}><div className="delete-modal" role="dialog" aria-modal="true" aria-labelledby="delete-title"><span className="modal-icon"><Trash2 size={23} /></span><h2 id="delete-title">Delete this link?</h2><p><strong>{deleteTarget.short_url}</strong> will stop working immediately. This action cannot be undone.</p><div className="modal-actions"><button className="secondary-button" type="button" onClick={() => setDeleteTarget(null)} disabled={deleting}>Cancel</button><button className="delete-confirm" type="button" onClick={handleDelete} disabled={deleting}>{deleting ? 'Deleting...' : 'Delete link'}</button></div></div></div>}
    </div>
  );
}

export default App;
