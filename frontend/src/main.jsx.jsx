
import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';
import './milestone2.css';

const ROLE_OPTIONS = ['Developer', 'Tester', 'Admin', 'Project Manager'];
const ISSUE_TYPES = ['Bug', 'Feature Request', 'Enhancement', 'Technical Debt'];
const SEVERITIES = ['Critical', 'High', 'Medium', 'Low'];
const PRIORITIES = ['P1', 'P2', 'P3', 'P4'];
const WORKFLOW = ['Open', 'In Progress', 'Testing', 'Resolved', 'Closed'];
const ALLOWED_NEXT = {
  Open: ['In Progress'],
  'In Progress': ['Testing'],
  Testing: ['In Progress', 'Resolved'],
  Resolved: ['Closed', 'In Progress'],
  Closed: [],
};
const TOKEN_KEY = 'bugflow.tokens';
const MANAGER_ROLES = ['Admin', 'Project Manager'];

const NAV_BY_ROLE = {
  Admin: ['Dashboard', 'Issues', 'Activity', 'Reports', 'Sprints', 'Projects', 'Users', 'Database'],
  'Project Manager': ['Dashboard', 'Issues', 'Activity', 'Reports', 'Sprints', 'Projects', 'Database'],
  Developer: ['Dashboard', 'Issues', 'Activity', 'Projects'],
  Tester: ['Dashboard', 'Issues', 'Activity', 'Projects'],
};

function readTokens() {
  try {
    return JSON.parse(localStorage.getItem(TOKEN_KEY) || 'null');
  } catch {
    return null;
  }
}

async function api(path, options = {}, retry = true) {
  const tokens = readTokens();
  const isForm = typeof FormData !== 'undefined' && options.body instanceof FormData;
  const headers = {
    ...(isForm ? {} : { 'Content-Type': 'application/json' }),
    ...(options.headers || {}),
  };

  if (tokens?.access) headers.Authorization = `Bearer ${tokens.access}`;

  const response = await fetch(`/api${path}`, { ...options, headers });
  const credentialCall = ['/auth/login/', '/auth/register/', '/auth/refresh/'].includes(path);

  if (response.status === 401 && retry && tokens?.refresh && !credentialCall) {
    const refreshed = await fetch('/api/auth/refresh/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh: tokens.refresh }),
    });

    if (refreshed.ok) {
      const data = await refreshed.json();
      localStorage.setItem(TOKEN_KEY, JSON.stringify({ ...tokens, ...data }));
      return api(path, options, false);
    }
  }

  if (response.status === 204) return null;

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    const detail =
      data.detail ||
      Object.values(data).flat().join(' ') ||
      'Request failed. Please try again.';
    throw new Error(detail);
  }

  return data;
}

async function downloadAttachment(attachment) {
  let tokens = readTokens();

  const getFile = () =>
    fetch(attachment.download_url, {
      headers: tokens?.access ? { Authorization: `Bearer ${tokens.access}` } : {},
    });

  let response = await getFile();

  if (response.status === 401 && tokens?.refresh) {
    const refreshed = await fetch('/api/auth/refresh/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh: tokens.refresh }),
    });

    if (refreshed.ok) {
      const freshTokens = await refreshed.json();
      tokens = { ...tokens, ...freshTokens };
      localStorage.setItem(TOKEN_KEY, JSON.stringify(tokens));
      response = await getFile();
    }
  }

  if (!response.ok) {
    throw new Error('Unable to download attachment. Please sign in again.');
  }

  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = attachment.name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function AuthScreen({ onAuth }) {
  const [mode, setMode] = useState('login');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError('');

    const payload = Object.fromEntries(new FormData(event.currentTarget).entries());

    try {
      const result = await api(
        `/auth/${mode}/`,
        { method: 'POST', body: JSON.stringify(payload) },
        false
      );

      localStorage.setItem(
        TOKEN_KEY,
        JSON.stringify({ access: result.access, refresh: result.refresh })
      );

      onAuth(result.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-screen">
      <section className="auth-brand">
        <div className="brand-lockup">
          <span className="brand-mark">🐞</span>
          <span>BugFlow</span>
        </div>

        <div className="brand-message">
          <span className="eyebrow">SOFTWARE QUALITY WORKSPACE</span>
          <h1>
            Find it.<br />
            <em>Fix it.</em><br />
            Ship with confidence.
          </h1>
          <p>
            Track issues, collaborate with your team, plan sprints, and move every fix toward resolution.
          </p>
          <div className="brand-stats">
            <span><strong>01</strong> Track</span>
            <span><strong>02</strong> Collaborate</span>
            <span><strong>03</strong> Resolve</span>
          </div>
        </div>

        <div className="brand-footer">BugFlow · Milestone 3</div>
      </section>

      <section className="auth-side">
        <div className="auth-card">
          <div className="auth-tabs">
            <button
              className={mode === 'login' ? 'selected' : ''}
              onClick={() => { setMode('login'); setError(''); }}
            >
              Log in
            </button>
            <button
              className={mode === 'register' ? 'selected' : ''}
              onClick={() => { setMode('register'); setError(''); }}
            >
              Create account
            </button>
          </div>

          <h2>{mode === 'login' ? 'Welcome back' : 'Join your team'}</h2>
          <p className="muted">
            {mode === 'login'
              ? 'Sign in to your BugFlow workspace.'
              : 'Create an account to start tracking issues.'}
          </p>

          <form onSubmit={submit} className="auth-form">
            {mode === 'register' && (
              <label>
                Full name
                <input name="name" autoComplete="name" placeholder="e.g. Ravi Kumar" required maxLength="100" />
              </label>
            )}

            <label>
              Email address
              <input name="email" type="email" autoComplete="email" placeholder="you@example.com" required maxLength="255" />
            </label>

            <label>
              Password
              <input
                name="password"
                type="password"
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                placeholder={mode === 'login' ? 'Enter your password' : 'At least 8 characters'}
                minLength="8"
                required
              />
            </label>

            {mode === 'register' && (
              <div className="default-role">
                <span className="role-icon">♙</span>
                <span>
                  <strong>Default role: Tester</strong>
                  <small>An Admin can update your role later.</small>
                </span>
              </div>
            )}

            {error && <div className="form-error" role="alert">{error}</div>}

            <button className="button-primary full" disabled={busy}>
              {busy ? 'Please wait…' : mode === 'login' ? 'Log in to BugFlow' : 'Create account'}
            </button>
          </form>

          <div className="auth-foot">
            By continuing, you agree to use this internship demo responsibly.
          </div>
        </div>
      </section>
    </main>
  );
}

function CreateIssueForm({ projects, users, onCreated }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError('');

    const formElement = event.currentTarget;
    const payload = Object.fromEntries(new FormData(formElement).entries());

    try {
      const created = await api('/issues/', {
        method: 'POST',
        body: JSON.stringify(payload),
      });

      formElement.reset();
      onCreated(created);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel">
      <div className="panel-title">
        <div>
          <h2>Create a new issue</h2>
          <p>Classify, prioritize, and provide the context needed to resolve it</p>
        </div>
      </div>

      {projects.length === 0 && (
        <div className="form-error">Create a project before reporting an issue.</div>
      )}

      <form className="auth-form m2-form-grid" onSubmit={submit}>
        <label className="m2-span-2">
          Issue title
          <input name="title" placeholder="Enter a short issue title" required maxLength="255" />
        </label>

        <label className="m2-span-2">
          Description
          <textarea name="description" placeholder="Describe the issue clearly" rows="3" required />
        </label>

        <label>
          Project
          <select name="project_id" required defaultValue="">
            <option value="" disabled>Select a project</option>
            {projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </label>

        <label>
          Issue type
          <select name="issue_type" defaultValue="Bug">
            {ISSUE_TYPES.map(x => <option key={x}>{x}</option>)}
          </select>
        </label>

        <label>
          Severity
          <select name="severity" defaultValue="Medium">
            {SEVERITIES.map(x => <option key={x}>{x}</option>)}
          </select>
        </label>

        <label>
          Priority
          <select name="priority" defaultValue="P3">
            {PRIORITIES.map(x => <option key={x}>{x}</option>)}
          </select>
        </label>

        <label>
          Affected module
          <input name="affected_module" placeholder="e.g. Login, Dashboard, Payment" required />
        </label>

        <label>
          Assign to
          <select name="assigned_to" defaultValue="">
            <option value="">Unassigned</option>
            {users.map(u => <option key={u.id} value={u.id}>{u.name}</option>)}
          </select>
        </label>

        <label className="m2-span-2">
          Business impact
          <textarea name="business_impact" rows="2" placeholder="Who or what is affected? What is the business consequence?" />
        </label>

        <label>
          Environment
          <input name="environment" placeholder="e.g. Chrome on Windows 11" />
        </label>

        <label>
          Steps to reproduce
          <textarea name="steps_to_reproduce" rows="3" />
        </label>

        <label>
          Expected result
          <textarea name="expected_result" rows="2" />
        </label>

        <label>
          Actual result
          <textarea name="actual_result" rows="2" />
        </label>

        {error && <div className="form-error m2-span-2" role="alert">{error}</div>}

        <button
          className="button-primary m2-span-2"
          type="submit"
          disabled={busy || projects.length === 0}
        >
          {busy ? 'Creating issue…' : 'Create issue'}
        </button>
      </form>
    </section>
  );
}

function Metric({ label, value, icon, tone, onClick, active }) {
  return (
    <button
      type="button"
      className={`metric-card m2-metric-button ${active ? 'is-active' : ''}`}
      onClick={onClick}
    >
      <div className={`metric-icon ${tone}`}>{icon}</div>
      <div>
        <span>{label}</span>
        <strong>{value}</strong>
      </div>
    </button>
  );
}

function PanelTitle({ title, subtitle, action, actionLabel }) {
  return (
    <div className="panel-title">
      <div>
        <h2>{title}</h2>
        <p>{subtitle}</p>
      </div>
      {action && (
        <button className="text-button" onClick={action}>
          {actionLabel} →
        </button>
      )}
    </div>
  );
}

function IssueTable({ issues, compact = false, onOpen }) {
  if (!issues.length) {
    return <div className="empty-state">No issue records match these filters.</div>;
  }

  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Key</th>
            <th>Issue</th>
            {!compact && <th>Project</th>}
            <th>Type</th>
            <th>Severity</th>
            <th>Priority</th>
            <th>Status</th>
            {!compact && <th>Module</th>}
            {!compact && <th>Assigned to</th>}
          </tr>
        </thead>
        <tbody>
          {issues.map(issue => (
            <tr key={issue.id} className="m2-click-row" onClick={() => onOpen?.(issue)}>
              <td className="mono">{issue.issue_key}</td>
              <td>
                <button
                  className="m2-issue-link"
                  onClick={event => {
                    event.stopPropagation();
                    onOpen?.(issue);
                  }}
                >
                  {issue.title}
                </button>
              </td>
              {!compact && <td>{issue.project || '—'}</td>}
              <td><span className="cell-sub">{issue.issue_type || 'Issue'}</span></td>
              <td>
                <span className={`m2-severity ${String(issue.severity || '').toLowerCase()}`}>
                  {issue.severity || '—'}
                </span>
              </td>
              <td>
                <span className={`priority ${String(issue.priority || '').toLowerCase()}`}>
                  {issue.priority || '—'}
                </span>
              </td>
              <td>
                <span className={`pill ${String(issue.status || '').toLowerCase().replaceAll(' ', '-')}`}>
                  {issue.status || 'Unknown'}
                </span>
              </td>
              {!compact && <td>{issue.affected_module || issue.component || '—'}</td>}
              {!compact && <td>{issue.assigned_to || 'Unassigned'}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ProjectTable({ projects }) {
  if (!projects.length) {
    return <div className="empty-state">No projects found in the connected database.</div>;
  }

  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr><th>Project</th><th>Description</th><th>Created</th></tr>
        </thead>
        <tbody>
          {projects.map(p => (
            <tr key={p.id}>
              <td><strong>{p.name}</strong></td>
              <td>{p.description || '—'}</td>
              <td>{p.created_date || '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function UserTable({ users, canManage, onChangeRole }) {
  if (!users.length) return <div className="empty-state">No users found.</div>;

  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr><th>Team member</th><th>Email</th><th>Role</th><th>Joined</th></tr>
        </thead>
        <tbody>
          {users.map(u => (
            <tr key={u.id}>
              <td>
                <div className="member-cell">
                  <span className="mini-avatar">{u.name[0]?.toUpperCase()}</span>
                  <strong>{u.name}</strong>
                </div>
              </td>
              <td>{u.email}</td>
              <td>
                {canManage ? (
                  <select
                    className="role-select"
                    value={u.role}
                    onChange={e => onChangeRole(u.id, e.target.value)}
                    aria-label={`Role for ${u.name}`}
                  >
                    {ROLE_OPTIONS.map(role => <option key={role}>{role}</option>)}
                  </select>
                ) : (
                  <span className="role-badge">{u.role}</span>
                )}
              </td>
              <td>{u.created_date || '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function IssueDetails({ issueId, users, canManage, onBack, onUpdated, onDeleted, onDownload }) {
  const [issue, setIssue] = useState(null);
  const [comments, setComments] = useState([]);
  const [attachments, setAttachments] = useState([]);
  const [activities, setActivities] = useState([]);
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function load() {
    setBusy(true);
    setError('');

    try {
      const [detail, commentRows, fileRows, activityRows] = await Promise.all([
        api(`/issues/${issueId}/`),
        api(`/issues/${issueId}/comments/`),
        api(`/issues/${issueId}/attachments/`),
        api(`/issues/${issueId}/activities/`),
      ]);

      setIssue(detail);
      setComments(commentRows);
      setAttachments(fileRows);
      setActivities(activityRows);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { load(); }, [issueId]);

  async function saveDetails(event) {
    event.preventDefault();
    setSaving(true);
    setError('');
    setNotice('');

    const form = new FormData(event.currentTarget);
    const payload = Object.fromEntries(form.entries());

    try {
      const updated = await api(`/issues/${issueId}/`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });

      setIssue(updated);
      onUpdated(updated);
      setNotice('Issue details saved.');
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function addComment(event) {
    event.preventDefault();
    if (!comment.trim()) return;

    setSaving(true);
    setError('');

    try {
      await api(`/issues/${issueId}/comments/`, {
        method: 'POST',
        body: JSON.stringify({ body: comment.trim() }),
      });
      setComment('');
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function uploadFile(event) {
    event.preventDefault();

    const formElement = event.currentTarget;
    const form = new FormData(formElement);

    setSaving(true);
    setError('');

    try {
      await api(`/issues/${issueId}/attachments/`, {
        method: 'POST',
        body: form,
      });
      formElement.reset();
      await load();
      setNotice('Attachment uploaded.');
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function moveTo(nextStatus) {
    setSaving(true);
    setError('');
    setNotice('');

    try {
      const updated = await api(`/issues/${issueId}/transition/`, {
        method: 'POST',
        body: JSON.stringify({ status: nextStatus }),
      });

      setIssue(updated);
      onUpdated(updated);
      setNotice(`Status changed to ${nextStatus}.`);
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function removeIssue() {
    if (!window.confirm(`Delete issue ${issue.issue_key}? This cannot be undone.`)) return;

    setSaving(true);
    setError('');

    try {
      await api(`/issues/${issueId}/`, { method: 'DELETE' });
      onDeleted(issueId);
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  }

  if (busy && !issue) {
    return <section className="panel">Loading issue details…</section>;
  }

  if (!issue) {
    return (
      <section className="panel">
        <button className="text-button" onClick={onBack}>← Back to issues</button>
        <div className="form-error">{error || 'Issue not found.'}</div>
      </section>
    );
  }

  const nextStatuses = ALLOWED_NEXT[issue.status] || [];

  return (
    <>
      <div className="m2-detail-heading">
        <div>
          <button className="text-button" onClick={onBack}>← Back to issues</button>
          <div className="eyebrow">{issue.issue_key} · {issue.project}</div>
          <h2>{issue.title}</h2>
          <p>{issue.description}</p>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span className={`pill ${String(issue.status).toLowerCase().replaceAll(' ', '-')}`}>
            {issue.status}
          </span>
          {canManage && (
            <button className="button-secondary" disabled={saving} onClick={removeIssue}>
              Delete issue
            </button>
          )}
        </div>
      </div>

      {error && <div className="notice m2-error-notice" role="alert">{error}</div>}
      {notice && <div className="notice" role="status">{notice}</div>}

      <section className="panel">
        <PanelTitle
          title="Issue classification & workflow"
          subtitle={canManage
            ? 'Update classification fields and move the issue through its permitted lifecycle'
            : 'Only an Admin or Project Manager can edit classification. You can still move the issue through its workflow below.'}
        />

        {canManage ? (
          <form className="auth-form m2-form-grid" onSubmit={saveDetails}>
            <label>
              Issue type
              <select name="issue_type" defaultValue={issue.issue_type}>
                {!ISSUE_TYPES.includes(issue.issue_type) && issue.issue_type && (
                  <option value={issue.issue_type}>{issue.issue_type} (legacy)</option>
                )}
                {ISSUE_TYPES.map(x => <option key={x}>{x}</option>)}
              </select>
            </label>

            <label>
              Severity
              <select name="severity" defaultValue={issue.severity}>
                {SEVERITIES.map(x => <option key={x}>{x}</option>)}
              </select>
            </label>

            <label>
              Priority
              <select name="priority" defaultValue={PRIORITIES.includes(issue.priority) ? issue.priority : 'P3'}>
                {PRIORITIES.map(x => <option key={x}>{x}</option>)}
              </select>
            </label>

            <label>
              Affected module
              <input name="affected_module" defaultValue={issue.affected_module || issue.component || ''} />
            </label>

            <label>
              Assign to
              <select name="assigned_to" defaultValue={issue.assigned_to_id || ''}>
                <option value="">Unassigned</option>
                {users.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
              </select>
            </label>

            <label className="m2-span-2">
              Business impact
              <textarea name="business_impact" rows="2" defaultValue={issue.business_impact || ''} />
            </label>

            <label>
              Environment
              <input name="environment" defaultValue={issue.environment || ''} />
            </label>

            <label>
              Steps to reproduce
              <textarea name="steps_to_reproduce" rows="2" defaultValue={issue.steps_to_reproduce || ''} />
            </label>

            <label>
              Expected result
              <textarea name="expected_result" rows="2" defaultValue={issue.expected_result || ''} />
            </label>

            <label>
              Actual result
              <textarea name="actual_result" rows="2" defaultValue={issue.actual_result || ''} />
            </label>

            <button className="button-primary" type="submit" disabled={saving}>
              {saving ? 'Saving…' : 'Save issue details'}
            </button>
          </form>
        ) : (
          <div className="m2-form-grid">
            <div><small className="muted">Severity</small><p>{issue.severity}</p></div>
            <div><small className="muted">Priority</small><p>{issue.priority}</p></div>
            <div><small className="muted">Affected module</small><p>{issue.affected_module || issue.component || '—'}</p></div>
            <div><small className="muted">Assigned to</small><p>{issue.assigned_to || 'Unassigned'}</p></div>
          </div>
        )}

        <div className="m2-transition-row">
          <div>
            <strong>Workflow status: {issue.status}</strong>
            <small>Only valid next steps are enabled. Invalid transitions are rejected by the server.</small>
          </div>

          {nextStatuses.length ? nextStatuses.map(next => (
            <button
              key={next}
              className="button-secondary"
              disabled={saving}
              onClick={() => moveTo(next)}
            >
              {next === 'In Progress' && issue.status === 'Resolved'
                ? 'Reopen → In Progress'
                : `Move to ${next}`}
            </button>
          )) : <span className="muted">No further transitions</span>}
        </div>
      </section>

      <div className="m2-detail-grid">
        <section className="panel">
          <PanelTitle title="Comments" subtitle="Team discussion and updates" />

          <form className="m2-comment-form" onSubmit={addComment}>
            <textarea
              value={comment}
              onChange={e => setComment(e.target.value)}
              rows="3"
              placeholder="Write a comment…"
              required
            />
            <button className="button-primary" disabled={saving || !comment.trim()}>
              Post comment
            </button>
          </form>

          <div className="m2-timeline">
            {comments.length ? comments.map(c => (
              <article className="m2-comment" key={c.id}>
                <div className="m2-timeline-head">
                  <strong>{c.author}</strong>
                  <time>{new Date(c.created_at).toLocaleString()}</time>
                </div>
                <p>{c.body}</p>
              </article>
            )) : <div className="empty-state">No comments yet.</div>}
          </div>
        </section>

        <section className="panel">
          <PanelTitle title="Attachments" subtitle="Screenshots, logs and supporting files (10 MB max per file)" />

          <form className="m2-upload-form" onSubmit={uploadFile}>
            <input
              type="file"
              name="file"
              accept=".png,.jpg,.jpeg,.gif,.webp,.pdf,.txt,.log,.csv,.json,.zip"
              required
            />
            <button className="button-secondary" disabled={saving}>Upload file</button>
          </form>

          <div className="m2-attachment-list">
            {attachments.length ? attachments.map(a => (
              <div className="m2-attachment" key={a.id}>
                <div>
                  <strong>{a.name}</strong>
                  <small>{a.uploaded_by} · {(a.file_size / 1024).toFixed(1)} KB</small>
                </div>
                <button className="text-button" onClick={() => onDownload(a)}>Download</button>
              </div>
            )) : <div className="empty-state">No attachments uploaded.</div>}
          </div>
        </section>
      </div>

      <section className="panel">
        <PanelTitle title="Activity history" subtitle="Chronological record of issue changes and collaboration" />
        <div className="m2-timeline">
          {activities.length ? activities.map(a => (
            <article className="m2-activity" key={a.id}>
              <span className="m2-activity-dot" />
              <div>
                <div className="m2-timeline-head">
                  <strong>{a.actor}</strong>
                  <time>{new Date(a.created_at).toLocaleString()}</time>
                </div>
                <p>
                  {a.message || a.action}
                  {a.from_value || a.to_value
                    ? ` · ${a.from_value || '—'} → ${a.to_value || '—'}`
                    : ''}
                </p>
              </div>
            </article>
          )) : <div className="empty-state">No activity recorded yet.</div>}
        </div>
      </section>
    </>
  );
}

function SprintsPage({ canManage }) {
  const [sprints, setSprints] = useState([]);
  const [selectedSprintId, setSelectedSprintId] = useState('');
  const [sprintDetail, setSprintDetail] = useState(null);
  const [backlog, setBacklog] = useState([]);
  const [selectedIssueIds, setSelectedIssueIds] = useState([]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function loadList() {
    const [sprintRows, backlogRows] = await Promise.all([
      api('/sprints/'),
      api('/backlog/'),
    ]);

    setSprints(sprintRows);
    setBacklog(backlogRows);

    if (!selectedSprintId && sprintRows.length) {
      setSelectedSprintId(String(sprintRows[0].id));
    }
  }

  async function loadDetail(id) {
    if (!id) {
      setSprintDetail(null);
      return;
    }

    const detail = await api(`/sprints/${id}/`);
    setSprintDetail(detail);
  }

  useEffect(() => {
    setLoading(true);
    loadList().catch(e => setError(e.message)).finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadDetail(selectedSprintId).catch(e => setError(e.message));
  }, [selectedSprintId]);

  async function createSprint(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');

    const formElement = event.currentTarget;
    const payload = Object.fromEntries(new FormData(formElement).entries());

    try {
      const created = await api('/sprints/', {
        method: 'POST',
        body: JSON.stringify(payload),
      });

      formElement.reset();
      await loadList();
      setSelectedSprintId(String(created.id));
      setNotice(`Sprint ${created.name} created.`);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function addSelected() {
    if (!selectedSprintId || !selectedIssueIds.length) return;

    setBusy(true);
    setError('');
    setNotice('');

    try {
      for (const id of selectedIssueIds) {
        await api(`/sprints/${selectedSprintId}/issues/`, {
          method: 'POST',
          body: JSON.stringify({ issue_id: id }),
        });
      }

      setSelectedIssueIds([]);
      await loadList();
      await loadDetail(selectedSprintId);
      setNotice('Selected backlog issues added to the sprint.');
    } catch (e) {
      setError(e.message);
      await loadList().catch(() => {});
      await loadDetail(selectedSprintId).catch(() => {});
    } finally {
      setBusy(false);
    }
  }

  async function transition(issueId, nextStatus) {
    setBusy(true);
    setError('');

    try {
      await api(`/issues/${issueId}/transition/`, {
        method: 'POST',
        body: JSON.stringify({ status: nextStatus }),
      });

      await loadDetail(selectedSprintId);
      await loadList();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const board = sprintDetail?.board || {
    'To Do': [],
    'In Progress': [],
    Done: [],
  };

  return (
    <>
      {canManage && (
        <section className="panel">
          <PanelTitle title="Sprint planning" subtitle="Create a time-boxed sprint for selected backlog issues" />

          <form className="auth-form m2-form-grid" onSubmit={createSprint}>
            <label>
              Sprint name
              <input name="name" placeholder="e.g. Sprint 01" required maxLength="120" />
            </label>

            <label>
              Sprint goal
              <input name="goal" placeholder="What should this sprint deliver?" />
            </label>

            <label>
              Start date
              <input name="start_date" type="date" required />
            </label>

            <label>
              End date
              <input name="end_date" type="date" required />
            </label>

            <button className="button-primary" disabled={busy}>Create sprint</button>
          </form>
        </section>
      )}

      {error && <div className="notice m2-error-notice">{error}</div>}
      {notice && <div className="notice">{notice}</div>}

      <section className="panel">
        <PanelTitle
          title="Sprint board"
          subtitle="To Do, In Progress and Done columns. Lifecycle transitions are validated by the backend."
        />

        <div className="m2-sprint-select">
          <label>
            Choose sprint
            <select value={selectedSprintId} onChange={e => setSelectedSprintId(e.target.value)}>
              <option value="">Select a sprint</option>
              {sprints.map(s => (
                <option key={s.id} value={s.id}>
                  {s.name} · {s.start_date} to {s.end_date}
                </option>
              ))}
            </select>
          </label>

          {sprintDetail && (
            <span className="role-badge">
              {sprintDetail.issues.length} issues · {sprintDetail.status}
            </span>
          )}
        </div>

        {!sprints.length && !loading && (
          <div className="empty-state">Create your first sprint above.</div>
        )}

        {sprintDetail && (
          <div className="m2-board">
            {['To Do', 'In Progress', 'Done'].map(column => (
              <div className="m2-board-column" key={column}>
                <div className="m2-board-column-title">
                  <strong>{column}</strong>
                  <span>{board[column]?.length || 0}</span>
                </div>

                {(board[column] || []).map(issue => (
                  <article className="m2-board-card" key={issue.id}>
                    <small>{issue.issue_key} · {issue.priority}</small>
                    <strong>{issue.title}</strong>
                    <span>{issue.affected_module || issue.component} · {issue.severity}</span>

                    <div className="m2-board-card-actions">
                      {(ALLOWED_NEXT[issue.status] || []).map(next => (
                        <button
                          key={next}
                          className="text-button"
                          disabled={busy}
                          onClick={() => transition(issue.id, next)}
                        >
                          {next === 'In Progress' && issue.status === 'Resolved'
                            ? 'Reopen'
                            : `→ ${next}`}
                        </button>
                      ))}
                    </div>
                  </article>
                ))}

                {!(board[column] || []).length && (
                  <div className="m2-board-empty">No issues</div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="panel">
        <PanelTitle
          title="Product backlog"
          subtitle={`${backlog.length} issues not assigned to any sprint`}
        />

        {canManage && (
          <div className="m2-backlog-toolbar">
            <span className="muted">Select issues and add them to the chosen sprint.</span>
            <button
              className="button-primary"
              disabled={busy || !selectedSprintId || !selectedIssueIds.length}
              onClick={addSelected}
            >
              Add selected ({selectedIssueIds.length})
            </button>
          </div>
        )}

        {backlog.length ? (
          <div className="m2-backlog-list">
            {backlog.map(issue => (
              <label className="m2-backlog-item" key={issue.id}>
                {canManage ? (
                  <input
                    type="checkbox"
                    checked={selectedIssueIds.includes(issue.id)}
                    onChange={e => setSelectedIssueIds(current =>
                      e.target.checked
                        ? [...current, issue.id]
                        : current.filter(id => id !== issue.id)
                    )}
                  />
                ) : <span />}

                <span className="mono">{issue.issue_key}</span>
                <strong>{issue.title}</strong>
                <span>{issue.priority}</span>
                <span>{issue.status}</span>
              </label>
            ))}
          </div>
        ) : (
          <div className="empty-state">No unassigned issues remain in the backlog.</div>
        )}
      </section>
    </>
  );
}

function ActivityPage() {
  const [activities, setActivities] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  async function loadActivities() {
    setLoading(true);
    setError('');

    try {
      const rows = await api('/activities/');
      setActivities(Array.isArray(rows) ? rows : (rows.results || []));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { loadActivities(); }, []);

  return (
    <section className="panel">
      <PanelTitle
        title="Project activity"
        subtitle="Recent issue changes and collaboration across your workspace"
        action={loadActivities}
        actionLabel="Refresh"
      />

      {error && <div className="notice m2-error-notice" role="alert">{error}</div>}

      {loading ? (
        <div className="empty-state">Loading activity…</div>
      ) : activities.length ? (
        <div className="m2-timeline">
          {activities.map(item => (
            <article className="m2-activity" key={item.id}>
              <span className="m2-activity-dot" />
              <div style={{ minWidth: 0, flex: 1 }}>
                <div className="m2-timeline-head">
                  <strong>{item.actor || 'A team member'}</strong>
                  <time>{item.created_at ? new Date(item.created_at).toLocaleString() : ''}</time>
                </div>

                <p>
                  {item.message || item.action || 'Updated an issue'}
                  {item.from_value || item.to_value
                    ? ` · ${item.from_value || '—'} → ${item.to_value || '—'}`
                    : ''}
                </p>

                {(item.issue_key || item.issue_title) && (
                  <small className="muted">
                    {item.issue_key || 'Issue'}
                    {item.issue_title ? ` · ${item.issue_title}` : ''}
                  </small>
                )}
              </div>
            </article>
          ))}
        </div>
      ) : (
        <div className="empty-state">No activity has been recorded yet.</div>
      )}
    </section>
  );
}

function ReportGroup({ title, rows }) {
  const entries = Array.isArray(rows)
    ? rows
    : Object.entries(rows || {}).map(([label, count]) => ({ label, count }));

  const normalized = entries.map((item, index) => ({
    label:
      item.label ||
      item.name ||
      item.status ||
      item.severity ||
      item.priority ||
      item.project ||
      item.component ||
      `Item ${index + 1}`,
    count: Number(item.count ?? item.issue_count ?? item.total ?? item.issues ?? item.value ?? 0),
  }));

  const max = Math.max(1, ...normalized.map(item => item.count));

  return (
    <section className="panel">
      <PanelTitle title={title} subtitle="Issue distribution" />

      {normalized.length ? (
        <div style={{ display: 'grid', gap: 16 }}>
          {normalized.map((item, index) => (
            <div key={`${item.label}-${index}`}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 7 }}>
                <span>{item.label}</span>
                <strong>{item.count}</strong>
              </div>

              <div style={{
                height: 10,
                background: 'var(--surface-muted, #edf0f5)',
                borderRadius: 99,
                overflow: 'hidden',
              }}>
                <div style={{
                  width: `${item.count / max * 100}%`,
                  height: '100%',
                  background: ['#5479c7', '#22a06b', '#e6a23c', '#d65b66', '#8064bd'][index % 5],
                  borderRadius: 99,
                }} />
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="empty-state">No report data available.</div>
      )}
    </section>
  );
}

function StatusPieChart({ rows }) {
  const entries = (Array.isArray(rows) ? rows : []).map(item => ({
    label: item.status || item.label || 'Unknown',
    count: Number(item.count || 0),
  })).filter(item => item.count > 0);

  const total = entries.reduce((sum, item) => sum + item.count, 0);
  const colors = ['#5479c7', '#e6a23c', '#8064bd', '#22a06b', '#d65b66'];

  let current = 0;

  const gradient = entries.map((item, index) => {
    const start = current;
    current += item.count / (total || 1) * 100;
    return `${colors[index % colors.length]} ${start}% ${current}%`;
  }).join(', ');

  return (
    <section className="panel">
      <PanelTitle title="Issue status overview" subtitle="Distribution across workflow stages" />

      {total ? (
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: 28,
          flexWrap: 'wrap',
          padding: '12px 0',
        }}>
          <div style={{
            width: 170,
            height: 170,
            borderRadius: '50%',
            background: `conic-gradient(${gradient})`,
            display: 'grid',
            placeItems: 'center',
            flexShrink: 0,
          }}>
            <div style={{
              width: 105,
              height: 105,
              borderRadius: '50%',
              background: 'var(--surface, #fff)',
              display: 'grid',
              placeContent: 'center',
              textAlign: 'center',
            }}>
              <strong style={{ fontSize: 25 }}>{total}</strong>
              <small className="muted">Total issues</small>
            </div>
          </div>

          <div style={{ display: 'grid', gap: 12 }}>
            {entries.map((item, index) => (
              <div key={item.label} style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
                <span style={{
                  width: 11,
                  height: 11,
                  borderRadius: 3,
                  background: colors[index % colors.length],
                }} />
                <span>{item.label}</span>
                <strong>{item.count}</strong>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="empty-state">No status data available.</div>
      )}
    </section>
  );
}

function MonthlyTrendChart({ rows }) {
  const entries = (Array.isArray(rows) ? rows : []).map(item => ({
    month: item.month || '',
    count: Number(item.issue_count || 0),
  }));

  if (!entries.length) {
    return (
      <section className="panel">
        <PanelTitle title="Monthly defect trend" subtitle="Issues reported over time" />
        <div className="empty-state">No monthly trend data available.</div>
      </section>
    );
  }

  const max = Math.max(1, ...entries.map(item => item.count));
  const width = 650;
  const height = 220;
  const padding = 30;

  const points = entries.map((item, index) => {
    const x = entries.length === 1
      ? width / 2
      : padding + index * (width - padding * 2) / (entries.length - 1);

    const y = height - padding - (item.count / max) * (height - padding * 2);

    return { x, y, ...item };
  });

  const linePoints = points.map(point => `${point.x},${point.y}`).join(' ');

  return (
    <section className="panel">
      <PanelTitle title="Monthly defect trend" subtitle="Number of issues created each month" />

      <div style={{ width: '100%', overflowX: 'auto' }}>
        <svg
          viewBox={`0 0 ${width} ${height}`}
          style={{ width: '100%', minWidth: 300, display: 'block' }}
          role="img"
          aria-label="Monthly issue trend line chart"
        >
          {[0, 1, 2, 3, 4].map(index => {
            const y = padding + index * (height - padding * 2) / 4;

            return (
              <line
                key={index}
                x1={padding}
                x2={width - padding}
                y1={y}
                y2={y}
                stroke="currentColor"
                opacity="0.12"
                strokeDasharray="4 4"
              />
            );
          })}

          <polyline
            points={linePoints}
            fill="none"
            stroke="#5479c7"
            strokeWidth="3"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

          {points.map((point, index) => (
            <g key={`${point.month}-${index}`}>
              <circle cx={point.x} cy={point.y} r="5" fill="#5479c7" />
              <text
                x={point.x}
                y={point.y - 12}
                textAnchor="middle"
                fontSize="11"
                fill="currentColor"
              >
                {point.count}
              </text>
              <text
                x={point.x}
                y={height - 5}
                textAnchor="middle"
                fontSize="10"
                fill="currentColor"
              >
                {point.month}
              </text>
            </g>
          ))}
        </svg>
      </div>
    </section>
  );
}

// New Milestone 3 analytics section displayed directly on the main Dashboard.
function DashboardAnalytics({ report }) {
  if (!report) {
    return (
      <section className="panel">
        <PanelTitle
          title="Project analytics"
          subtitle="Milestone 3 · Software quality monitoring"
        />
        <div className="empty-state">
          Analytics data is not available yet. Refresh the dashboard to try again.
        </div>
      </section>
    );
  }

  const total = Number(report.total_issues || 0);
  const resolved = Number(report.resolved_issues || 0);
  const closed = Number(report.closed_issues || 0);
  const averageHours = report.average_resolution_hours;
  const resolutionRate = Number(report.resolution_rate || 0);

  return (
    <>
      <section className="panel">
        <PanelTitle
          title="Project analytics"
          subtitle="Milestone 3 · Software quality monitoring"
        />

        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))',
          gap: 20,
        }}>
          <div>
            <small className="muted">Total issues</small>
            <h2 style={{ fontSize: 28, margin: '8px 0' }}>{total}</h2>
          </div>

          <div>
            <small className="muted">Resolution rate</small>
            <h2 style={{ fontSize: 28, margin: '8px 0' }}>{resolutionRate}%</h2>
          </div>

          <div>
            <small className="muted">Average resolution time</small>
            <h2 style={{ fontSize: 28, margin: '8px 0' }}>
              {averageHours == null ? '—' : `${averageHours} hrs`}
            </h2>
          </div>

          <div>
            <small className="muted">Resolved and closed</small>
            <h2 style={{ fontSize: 28, margin: '8px 0' }}>{resolved}</h2>
          </div>

          <div>
            <small className="muted">Reopened issues</small>
            <h2 style={{ fontSize: 28, margin: '8px 0' }}>
              {Number(report.reopened_issues || 0)}
            </h2>
          </div>
        </div>
      </section>

      <StatusPieChart rows={report.status_summary} />

      <div className="content-grid">
        <ReportGroup
          title="Severity-wise defects"
          rows={report.severity_summary}
        />
        <ReportGroup
          title="Priority-wise defects"
          rows={report.priority_summary}
        />
      </div>

      <MonthlyTrendChart rows={report.monthly_trends} />

      <div className="content-grid">
        <ReportGroup
          title="Module-wise defects"
          rows={report.component_summary}
        />
        <ReportGroup
          title="Project performance"
          rows={report.project_summary}
        />
      </div>

      <section className="panel">
        <PanelTitle
          title="Defect density"
          subtitle="Software quality measurement"
        />
        <div className="empty-state">
          {report.defect_density_message ||
            'Module size or lines-of-code data is required to calculate true defect density.'}
        </div>
      </section>
    </>
  );
}

function ReportsPage() {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  async function loadReports() {
    setLoading(true);
    setError('');

    try {
      setReport(await api('/reports/'));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { loadReports(); }, []);

  if (loading) return <section className="panel">Loading reports…</section>;

  if (error) {
    return (
      <section className="panel">
        <div className="notice m2-error-notice" role="alert">{error}</div>
        <button className="button-secondary" onClick={loadReports}>Try again</button>
      </section>
    );
  }

  if (!report) {
    return <section className="panel"><div className="empty-state">No report data available.</div></section>;
  }

  const total = Number(report.total_issues || 0);
  const open = Number(report.open_issues || 0);
  const progress = Number(report.in_progress_issues || 0);
  const testing = Number(report.testing_issues || 0);
  const resolved = Number(report.resolved_issues || 0);
  const closed = Number(report.closed_issues || 0);
  const reopened = Number(report.reopened_issues || 0);
  const resolutionRate = Number(report.resolution_rate || 0);
  const averageHours = report.average_resolution_hours;

  return (
    <>
      <div className="m2-toolbar">
        <span className="muted">Milestone 3 · Project analytics and quality monitoring</span>
        <button className="button-secondary" onClick={loadReports}>↻ Refresh reports</button>
      </div>

      <div className="metric-grid">
        <Metric label="Total issues" value={total} icon="▣" tone="blue" />
        <Metric label="Open issues" value={open} icon="◷" tone="red" />
        <Metric label="In progress" value={progress} icon="◉" tone="amber" />
        <Metric label="Testing" value={testing} icon="⌕" tone="blue" />
        <Metric label="Resolved" value={resolved + closed} icon="✓" tone="green" />
        <Metric label="Reopened issues" value={reopened} icon="↻" tone="red" />
      </div>

      <div className="content-grid">
        <section className="panel">
          <PanelTitle title="Resolution performance" subtitle="Overall project resolution metrics" />
          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))',
            gap: 20,
          }}>
            <div>
              <small className="muted">Resolution rate</small>
              <h2 style={{ fontSize: 30, margin: '8px 0' }}>{resolutionRate}%</h2>
            </div>

            <div>
              <small className="muted">Average resolution time</small>
              <h2 style={{ fontSize: 30, margin: '8px 0' }}>
                {averageHours == null ? '—' : `${averageHours} hrs`}
              </h2>
            </div>

            <div>
              <small className="muted">Total reopen events</small>
              <h2 style={{ fontSize: 30, margin: '8px 0' }}>
                {Number(report.total_reopen_events || 0)}
              </h2>
            </div>
          </div>
        </section>

        <section className="panel">
          <PanelTitle title="Workflow summary" subtitle="Current issue lifecycle counts" />
          {[
            ['Open', open],
            ['In Progress', progress],
            ['Testing', testing],
            ['Resolved', resolved],
            ['Closed', closed],
          ].map(([label, count]) => (
            <div
              key={label}
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                padding: '9px 0',
                borderBottom: '1px solid var(--border, #eee)',
              }}
            >
              <span>{label}</span>
              <strong>{count}</strong>
            </div>
          ))}
        </section>
      </div>

      <StatusPieChart rows={report.status_summary} />

      <div className="content-grid">
        <ReportGroup title="Severity-wise defects" rows={report.severity_summary} />
        <ReportGroup title="Priority-wise defects" rows={report.priority_summary} />
      </div>

      <MonthlyTrendChart rows={report.monthly_trends} />

      <div className="content-grid">
        <ReportGroup title="Module-wise defects" rows={report.component_summary} />
        <ReportGroup title="Project performance" rows={report.project_summary} />
      </div>

      <section className="panel">
        <PanelTitle title="Defect density" subtitle="Software quality measurement" />
        <div className="empty-state">
          {report.defect_density_message ||
            'Module size or lines-of-code data is required to calculate true defect density.'}
        </div>
      </section>
    </>
  );
}

function App() {
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(true);
  const [page, setPage] = useState('Dashboard');
  const [selectedIssueId, setSelectedIssueId] = useState(null);

  const [data, setData] = useState({
    issues: [],
    projects: [],
    users: [],
    workflow: [],
    database: null,
    reports: null,
  });

  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState('');

  const [issueFilters, setIssueFilters] = useState({
    search: '',
    status: '',
    priority: '',
    severity: '',
    issue_type: '',
  });

  useEffect(() => {
    const tokens = readTokens();

    if (!tokens?.access) {
      setBooting(false);
      return;
    }

    api('/auth/me/')
      .then(setUser)
      .catch(() => localStorage.removeItem(TOKEN_KEY))
      .finally(() => setBooting(false));
  }, []);


async function loadDashboard() {
  setLoading(true);
  setNotice('');

  try {
    const [issues, projects, users, workflow, database] = await Promise.all([
      api('/issues/'),
      api('/projects/'),
      api('/users/'),
      api('/workflow-states/'),
      api('/database/'),
    ]);

    let reports = null;

    try {
      reports = await api('/reports/');
    } catch (error) {
      console.error('Analytics loading failed:', error);
    }

    setData({ issues, projects, users, workflow, database, reports });
  } catch (error) {
    setNotice(error.message);
  } finally {
    setLoading(false);
  }
}

  useEffect(() => {
    if (user) loadDashboard();
  }, [user]);

  const counts = useMemo(() => {
    const byStatus = data.issues.reduce((all, issue) => {
      const key = issue.status || 'Unknown';
      all[key] = (all[key] || 0) + 1;
      return all;
    }, {});

    return {
      total: data.issues.length,
      open: byStatus.Open || 0,
      progress: byStatus['In Progress'] || 0,
      testing: byStatus.Testing || 0,
      resolved: byStatus.Resolved || 0,
      closed: byStatus.Closed || 0,
      byStatus,
    };
  }, [data.issues]);

  function issueCreated(issue) {
    setData(current => ({
      ...current,
      issues: [issue, ...current.issues],
    }));
    setNotice(`Issue ${issue.issue_key} created successfully.`);
  }

  function issueUpdated(updated) {
    setData(current => ({
      ...current,
      issues: current.issues.map(i => i.id === updated.id ? updated : i),
    }));
  }

  async function changeRole(userId, role) {
    try {
      const updated = await api(`/users/${userId}/role/`, {
        method: 'PATCH',
        body: JSON.stringify({ role }),
      });

      setData(current => ({
        ...current,
        users: current.users.map(item =>
          item.id === updated.id ? { ...item, ...updated } : item
        ),
      }));

      if (Number(userId) === Number(user.id)) {
        setUser(current => ({ ...current, ...updated }));
      }

      setNotice(`Updated ${updated.name} to ${role}.`);
    } catch (e) {
      setNotice(e.message);
    }
  }

  function openIssue(issue) {
    setSelectedIssueId(issue.id);
    setPage('Issue detail');
  }

  function openIssuesWithStatus(status) {
    setIssueFilters(current => ({ ...current, status }));
    setPage('Issues');
  }

  function issueDeleted(issueId) {
    setData(current => ({
      ...current,
      issues: current.issues.filter(i => i.id !== issueId),
    }));
    setSelectedIssueId(null);
    setPage('Issues');
    setNotice('Issue deleted.');
  }

  function logout() {
    localStorage.removeItem(TOKEN_KEY);
    setUser(null);
    setPage('Dashboard');
    setSelectedIssueId(null);
  }

  async function onDownload(file) {
    try {
      await downloadAttachment(file);
    } catch (e) {
      setNotice(e.message);
    }
  }

  if (booting) {
    return (
      <div className="boot-screen">
        <span className="spinner" /> Loading BugFlow…
      </div>
    );
  }

  if (!user) return <AuthScreen onAuth={setUser} />;

  const canManage = MANAGER_ROLES.includes(user.role);

  const allNavItems = [
    ['Dashboard', '▦'],
    ['Issues', '⚑'],
    ['Activity', '◷'],
    ['Reports', '▤'],
    ['Sprints', '◫'],
    ['Projects', '▣'],
    ['Users', '♙'],
    ['Database', '◉'],
  ];

  const allowedPages = NAV_BY_ROLE[user.role] || allNavItems.map(([label]) => label);
  const navItems = allNavItems.filter(([label]) => allowedPages.includes(label));

  const filteredIssues = data.issues.filter(issue => {
    if (user.role === 'Developer' && issue.assigned_to_id !== user.id) return false;

    const term = issueFilters.search.toLowerCase();

    const matchesText =
      !term ||
      [
        issue.issue_key,
        issue.title,
        issue.description,
        issue.affected_module,
        issue.component,
      ].some(x => String(x || '').toLowerCase().includes(term));

    const matchesStatus =
      !issueFilters.status ||
      (issueFilters.status === 'In Progress' &&
        ['In Progress', 'Testing'].includes(issue.status)) ||
      (issueFilters.status === 'Resolved / Closed' &&
        ['Resolved', 'Closed'].includes(issue.status)) ||
      issue.status === issueFilters.status;

    return (
      matchesText &&
      matchesStatus &&
      (!issueFilters.priority || issue.priority === issueFilters.priority) &&
      (!issueFilters.severity || issue.severity === issueFilters.severity) &&
      (!issueFilters.issue_type || issue.issue_type === issueFilters.issue_type)
    );
  });

  return (
    <div className="workspace">
      <aside className="sidebar">
        <div className="brand-lockup">
          <span className="brand-mark">🐞</span>
          <span>BugFlow</span>
        </div>

        <div className="side-label">WORKSPACE</div>

        <nav>
          {navItems.map(([label, icon]) => (
            <button
              key={label}
              className={
                page === label || (page === 'Issue detail' && label === 'Issues')
                  ? 'nav-item active'
                  : 'nav-item'
              }
              onClick={() => {
                setPage(label);
                setSelectedIssueId(null);
              }}
            >
              <span>{icon}</span>
              {label}
            </button>
          ))}
        </nav>

        <div className="side-bottom">
          <div className="online-dot" /> PostgreSQL workspace
          <br />
          <small>Milestone 3 · Analytics enabled</small>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div>
            <div className="eyebrow">BUGFLOW / {page.toUpperCase()}</div>
            <h1>
              {page === 'Dashboard'
                ? `Good to see you, ${user.name.split(' ')[0]}`
                : page === 'Issue detail'
                  ? 'Issue details'
                  : page}
            </h1>
            <p>
              {page === 'Dashboard'
                ? 'Here is the latest issue tracking and software quality overview.'
                : `Manage your ${page.toLowerCase()} workspace.`}
            </p>
          </div>

          <div className="profile-menu">
            <div className="avatar">{user.name[0]?.toUpperCase()}</div>
            <div className="profile-text">
              <strong>{user.name}</strong>
              <span>{user.role}</span>
            </div>
            <button className="logout-button" onClick={logout}>Log out</button>
          </div>
        </header>

        {notice && (
          <div className="notice" role="status">
            {notice}
            <button onClick={() => setNotice('')} aria-label="Dismiss">×</button>
          </div>
        )}

        {loading && <div className="loading-bar"><span /></div>}

        {page === 'Dashboard' && (
          <>
            <div className="m2-toolbar">
              <span className="muted">Live issue summary and project analytics</span>
              <button className="button-secondary" onClick={loadDashboard}>
                ↻ Refresh dashboard
              </button>
            </div>

            <div className="metric-grid">
              <Metric
                label="Total issues"
                value={counts.total}
                icon="▣"
                tone="blue"
                onClick={() => {
                  setIssueFilters({
                    search: '',
                    status: '',
                    priority: '',
                    severity: '',
                    issue_type: '',
                  });
                  setPage('Issues');
                }}
              />

              <Metric
                label="Open"
                value={counts.open}
                icon="◷"
                tone="red"
                onClick={() => openIssuesWithStatus('Open')}
              />

              <Metric
                label="In progress"
                value={counts.progress}
                icon="◉"
                tone="amber"
                onClick={() => openIssuesWithStatus('In Progress')}
              />

              <Metric
                label="Testing"
                value={counts.testing}
                icon="⌕"
                tone="blue"
                onClick={() => openIssuesWithStatus('Testing')}
              />

              <Metric
                label="Resolved"
                value={counts.resolved}
                icon="✓"
                tone="green"
                onClick={() => openIssuesWithStatus('Resolved')}
              />

              <Metric
                label="Closed"
                value={counts.closed}
                icon="✔"
                tone="green"
                onClick={() => openIssuesWithStatus('Closed')}
              />
            </div>

            <div className="content-grid">
              <section className="panel status-panel">
                <PanelTitle
                  title="Issue status"
                  subtitle="Select a status to filter the issue list"
                />

                <div className="status-summary">
                  <div
                    className="donut"
                    style={{ '--total': Math.max(counts.total, 1) }}
                  >
                    <div>
                      <strong>{counts.total}</strong>
                      <small>Total issues</small>
                    </div>
                  </div>

                  <div className="status-list">
                    {Object.entries(counts.byStatus).length ? (
                      Object.entries(counts.byStatus).map(([label, value], index) => (
                        <button
                          className="status-row m2-status-button"
                          key={label}
                          onClick={() => openIssuesWithStatus(label)}
                        >
                          <span className={`status-dot s${index % 5}`} />
                          <span>{label}</span>
                          <strong>{value}</strong>
                        </button>
                      ))
                    ) : (
                      <p className="muted">No issues found.</p>
                    )}
                  </div>
                </div>
              </section>

              <section className="panel">
                <PanelTitle
                  title="Recent issues"
                  subtitle="Latest tickets in your projects"
                  action={() => setPage('Issues')}
                  actionLabel="View all"
                />
                <IssueTable
                  issues={data.issues.slice(0, 5)}
                  compact
                  onOpen={openIssue}
                />
              </section>
            </div>

            <section className="panel">
              <PanelTitle
                title="Projects"
                subtitle="Your active workspaces"
                action={() => setPage('Projects')}
                actionLabel="View projects"
              />
              <ProjectTable projects={data.projects.slice(0, 5)} />
            </section>

            {/* Milestone 3 analytics are now part of the main Dashboard. */}
            <DashboardAnalytics report={data.reports} />
          </>
        )}

        {page === 'Issues' && (
          <>
            {user.role !== 'Developer' && (
              <CreateIssueForm
                projects={data.projects}
                users={data.users}
                onCreated={issueCreated}
              />
            )}

            <section className="panel">
              <PanelTitle
                title={user.role === 'Developer' ? 'My issues' : 'All issues'}
                subtitle={
                  user.role === 'Developer'
                    ? `${filteredIssues.length} issues assigned to you`
                    : `${filteredIssues.length} of ${data.issues.length} issues`
                }
                action={loadDashboard}
                actionLabel="Refresh"
              />

              <div className="m2-filter-bar">
                <input
                  value={issueFilters.search}
                  onChange={e => setIssueFilters(c => ({ ...c, search: e.target.value }))}
                  placeholder="Search key, title or module…"
                />

                <select
                  value={issueFilters.status}
                  onChange={e => setIssueFilters(c => ({ ...c, status: e.target.value }))}
                >
                  <option value="">All statuses</option>
                  <option value="In Progress">In Progress (incl. Testing)</option>
                  <option value="Resolved / Closed">Resolved / Closed</option>
                  {WORKFLOW
                    .filter(s => !['In Progress', 'Resolved', 'Closed'].includes(s))
                    .map(s => <option key={s}>{s}</option>)}
                </select>

                <select
                  value={issueFilters.priority}
                  onChange={e => setIssueFilters(c => ({ ...c, priority: e.target.value }))}
                >
                  <option value="">All priorities</option>
                  {PRIORITIES.map(p => <option key={p}>{p}</option>)}
                </select>

                <select
                  value={issueFilters.severity}
                  onChange={e => setIssueFilters(c => ({ ...c, severity: e.target.value }))}
                >
                  <option value="">All severities</option>
                  {SEVERITIES.map(s => <option key={s}>{s}</option>)}
                </select>

                <select
                  value={issueFilters.issue_type}
                  onChange={e => setIssueFilters(c => ({ ...c, issue_type: e.target.value }))}
                >
                  <option value="">All types</option>
                  {ISSUE_TYPES.map(t => <option key={t}>{t}</option>)}
                </select>

                <button
                  className="text-button"
                  onClick={() => setIssueFilters({
                    search: '',
                    status: '',
                    priority: '',
                    severity: '',
                    issue_type: '',
                  })}
                >
                  Clear
                </button>
              </div>

              <IssueTable issues={filteredIssues} onOpen={openIssue} />
            </section>
          </>
        )}

        {page === 'Activity' && <ActivityPage />}

        {page === 'Reports' && canManage && <ReportsPage />}

        {page === 'Issue detail' && selectedIssueId && (
          <IssueDetails
            issueId={selectedIssueId}
            users={data.users}
            canManage={canManage}
            onBack={() => setPage('Issues')}
            onUpdated={issueUpdated}
            onDeleted={issueDeleted}
            onDownload={onDownload}
          />
        )}

        {page === 'Sprints' && <SprintsPage canManage={canManage} />}

        {page === 'Projects' && (
          <section className="panel">
            <PanelTitle
              title="Projects"
              subtitle={`${data.projects.length} projects in this workspace`}
            />
            <ProjectTable projects={data.projects} />
          </section>
        )}

        {page === 'Users' && (
          <section className="panel">
            <PanelTitle
              title="Team members"
              subtitle="Role assignments and account status"
            />
            <UserTable
              users={data.users}
              canManage={user.role === 'Admin'}
              onChangeRole={changeRole}
            />
          </section>
        )}

        {page === 'Database' && (
          <section className="panel db-panel">
            <PanelTitle
              title="Database connection"
              subtitle="Live connection details from Django REST Framework"
            />

            <div className="db-success">
              <span>✓</span>
              <div>
                <strong>
                  {data.database?.status === 'connected'
                    ? 'PostgreSQL connected'
                    : 'Connection pending'}
                </strong>
                <small>{data.database?.name || 'Waiting for the API response'}</small>
              </div>
            </div>

            <div className="db-cards">
              <div>
                <small>Database</small>
                <strong>{data.database?.name || '—'}</strong>
              </div>
              <div>
                <small>Host</small>
                <strong>{data.database?.host || '—'}</strong>
              </div>
              <div>
                <small>Port</small>
                <strong>{data.database?.port || '—'}</strong>
              </div>
            </div>
          </section>
        )}

        <footer className="footer">
          BugFlow · Python Full Stack Development · <span>JWT protected API</span>
        </footer>
      </main>
    </div>
  );
}

createRoot(document.getElementById('root')).render(<App />);
