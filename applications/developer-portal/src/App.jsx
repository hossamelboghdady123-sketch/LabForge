import { useCallback, useEffect, useMemo, useState } from 'react'
import './App.css'

const API = '/api/v1'

async function apiRequest(path, options = {}) {
  const response = await fetch(`${API}${path}`, {
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options,
  })

  if (response.status === 204) return null

  const data = await response.json().catch(() => ({}))

  if (!response.ok) {
    throw new Error(data.detail || `Request failed (${response.status})`)
  }

  return data
}

function Icon({ children }) {
  return <span className="icon" aria-hidden="true">{children}</span>
}

function StatusBadge({ status }) {
  const normalized = (status || 'unknown').toLowerCase()
  return <span className={`status-badge status-${normalized}`}>{normalized}</span>
}

function formatTimestamp(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString()
}

function formatDuration(start, finish) {
  if (!start) return '—'
  const startTime = new Date(start).getTime()
  const endTime = finish ? new Date(finish).getTime() : Date.now()

  if (Number.isNaN(startTime) || Number.isNaN(endTime) || endTime < startTime) {
    return '—'
  }

  const seconds = Math.floor((endTime - startTime) / 1000)
  if (seconds < 60) return `${seconds}s`

  const minutes = Math.floor(seconds / 60)
  const remainingSeconds = seconds % 60
  if (minutes < 60) return `${minutes}m ${remainingSeconds}s`

  const hours = Math.floor(minutes / 60)
  return `${hours}h ${minutes % 60}m`
}

function App() {
  const [environments, setEnvironments] = useState([])
  const [jobs, setJobs] = useState([])
  const [jobStatusFilter, setJobStatusFilter] = useState('all')
  const [jobPage, setJobPage] = useState(0)
  const [jobsTotal, setJobsTotal] = useState(0)
  const JOBS_PER_PAGE = 10
  const [health, setHealth] = useState('checking')
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [showCreate, setShowCreate] = useState(false)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('all')
  const [notice, setNotice] = useState(null)
  const [form, setForm] = useState({
    name: '',
    environment_type: 'development',
    owner: '',
  })

  const notify = (message, type = 'success') => {
    setNotice({ message, type })
    window.setTimeout(() => setNotice(null), 4500)
  }

  const loadEnvironments = useCallback(async () => {
    try {
      const data = await apiRequest('/environments')
      setEnvironments(data.environments || [])
    } catch (error) {
      notify(error.message, 'error')
    } finally {
      setLoading(false)
    }
  }, [])

  const loadJobs = useCallback(async () => {
    try {
      const params = new URLSearchParams({
        limit: String(JOBS_PER_PAGE),
        offset: String(jobPage * JOBS_PER_PAGE),
      })

      if (jobStatusFilter !== 'all') {
        params.set('status', jobStatusFilter)
      }

      const data = await apiRequest(`/jobs?${params.toString()}`)
      setJobs(data.jobs || [])
      setJobsTotal(data.total || 0)
    } catch (error) {
      notify(error.message, 'error')
    }
  }, [jobPage, jobStatusFilter])

  const checkHealth = useCallback(async () => {
    try {
      const response = await fetch('/health')
      if (!response.ok) throw new Error('API unavailable')
      setHealth('online')
    } catch {
      setHealth('offline')
    }
  }, [])

  useEffect(() => {
    loadEnvironments()
    loadJobs()
    checkHealth()

    const refresh = window.setInterval(() => {
      loadEnvironments()
      loadJobs()
      checkHealth()
    }, 10000)

    return () => window.clearInterval(refresh)
  }, [loadEnvironments, loadJobs, checkHealth])

  // Poll active jobs until the worker completes or fails them.
  useEffect(() => {
    const activeJobs = jobs.filter(
      (job) => job.status === 'pending' || job.status === 'running'
    )

    if (!activeJobs.length) return undefined

    const timer = window.setInterval(async () => {
      for (const currentJob of activeJobs) {
        try {
          const updated = await apiRequest(`/jobs/${currentJob.job_id}`)
          setJobs((previous) =>
            previous.map((job) =>
              job.job_id === updated.job_id ? { ...job, ...updated } : job
            )
          )

          if (updated.status === 'completed' || updated.status === 'failed') {
            loadEnvironments()
            loadJobs()
            notify(
              updated.status === 'completed'
                ? 'Provisioning completed successfully.'
                : updated.error_message || 'Provisioning failed.',
              updated.status === 'completed' ? 'success' : 'error'
            )
          }
        } catch (error) {
          notify(error.message, 'error')
        }
      }
    }, 2000)

    return () => window.clearInterval(timer)
  }, [jobs, loadEnvironments, loadJobs])

  const stats = useMemo(() => ({
    total: environments.length,
    ready: environments.filter((env) => env.status === 'ready').length,
    provisioning: environments.filter((env) => env.status === 'provisioning').length,
    failed: environments.filter((env) => env.status === 'failed').length,
  }), [environments])

  const filteredEnvironments = useMemo(() => {
    return environments.filter((env) => {
      const matchesSearch =
        env.name.toLowerCase().includes(search.toLowerCase()) ||
        env.owner.toLowerCase().includes(search.toLowerCase())

      const matchesFilter = filter === 'all' || env.status === filter
      return matchesSearch && matchesFilter
    })
  }, [environments, search, filter])

  async function createEnvironment(event) {
    event.preventDefault()
    setSubmitting(true)

    try {
      await apiRequest('/environments', {
        method: 'POST',
        body: JSON.stringify(form),
      })
      setForm({ name: '', environment_type: 'development', owner: '' })
      setShowCreate(false)
      notify('Environment created successfully.')
      await loadEnvironments()
    } catch (error) {
      notify(error.message, 'error')
    } finally {
      setSubmitting(false)
    }
  }

  async function provisionEnvironment(environment) {
    try {
      await apiRequest(
        `/environments/${environment.id}/provision`,
        { method: 'POST' }
      )

      notify(`Provisioning queued for ${environment.name}.`)
      await Promise.all([loadEnvironments(), loadJobs()])
    } catch (error) {
      notify(error.message, 'error')
    }
  }

  async function deleteEnvironment(environment) {
    const confirmed = window.confirm(
      `Delete environment "${environment.name}"? This action cannot be undone.`
    )
    if (!confirmed) return

    try {
      await apiRequest(`/environments/${environment.id}`, { method: 'DELETE' })
      notify(`${environment.name} deleted.`)
      await loadEnvironments()
    } catch (error) {
      notify(error.message, 'error')
    }
  }

  // Environment Details state and data loader.
  const [selectedEnvironment, setSelectedEnvironment] = useState(null)
  const [environmentJobs, setEnvironmentJobs] = useState([])
  const [detailsLoading, setDetailsLoading] = useState(false)

  async function openEnvironmentDetails(environment) {
    setSelectedEnvironment(environment)
    setEnvironmentJobs([])
    setDetailsLoading(true)

    try {
      const [environmentData, jobsData] = await Promise.all([
        apiRequest(`/environments/${environment.id}`),
        apiRequest(
          `/jobs?environment_id=${encodeURIComponent(environment.id)}&limit=100&offset=0`
        )
      ])

      setSelectedEnvironment(environmentData.environment || environmentData)
      setEnvironmentJobs(jobsData.jobs || [])
    } catch (error) {
      notify(error.message, 'error')
    } finally {
      setDetailsLoading(false)
    }
  }

  const latestEnvironmentJob = environmentJobs[0] || null

  const recentJobs = [...jobs].sort(
    (a, b) => (b.created_at || '').localeCompare(a.created_at || '')
  )

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">L</div>
          <div>
            <strong>LabForge</strong>
            <span>PLATFORM ENGINEERING</span>
          </div>
        </div>

        <div className="side-label">WORKSPACE</div>
        <nav>
          <a className="nav-item active" href="#dashboard"><Icon>▦</Icon> Overview</a>
          <a className="nav-item" href="#environments"><Icon>◫</Icon> Environments</a>
          <a className="nav-item" href="#jobs"><Icon>⇄</Icon> Provisioning Jobs</a>
        </nav>

        <div className="sidebar-bottom">
          <div className="connection-card">
            <span className={`connection-dot ${health}`} />
            <div>
              <strong>Platform API</strong>
              <small>{health === 'online' ? 'Connected' : health === 'offline' ? 'Unavailable' : 'Checking...'}</small>
            </div>
          </div>
          <div className="user-profile">
            <div className="avatar">H</div>
            <div><strong>Platform Admin</strong><small>Administrator</small></div>
          </div>
        </div>
      </aside>

      <main className="main-content" id="dashboard">
        <header className="topbar">
          <div className="breadcrumb">Workspace <span>/</span> Overview</div>
          <div className="topbar-right">
            <span className="environment-tag">LOCAL DEVELOPMENT</span>
            <button className="icon-button" onClick={() => { loadEnvironments(); checkHealth() }} title="Refresh">
              ↻
            </button>
          </div>
        </header>

        <section className="page-heading">
          <div>
            <div className="eyebrow">PLATFORM CONTROL CENTER</div>
            <h1>Developer Portal</h1>
            <p>Provision, manage, and monitor your development environments.</p>
          </div>
          <button className="primary-button" onClick={() => setShowCreate(true)}>
            <span>＋</span> Create environment
          </button>
        </section>

        {notice && (
          <div className={`toast ${notice.type}`} role="alert">
            <span>{notice.type === 'success' ? '✓' : '!'}</span>
            {notice.message}
            <button onClick={() => setNotice(null)}>×</button>
          </div>
        )}

        <section className="stats-grid">
          <StatCard label="Total environments" value={stats.total} icon="◫" detail="Across your workspace" />
          <StatCard label="Ready" value={stats.ready} icon="✓" detail="Successfully provisioned" tone="green" />
          <StatCard label="Provisioning" value={stats.provisioning} icon="◷" detail="Currently in progress" tone="blue" />
          <StatCard label="Failed" value={stats.failed} icon="!" detail="Require attention" tone="red" />
        </section>

        <section className="panel environments-panel" id="environments">
          <div className="panel-heading">
            <div>
              <h2>Environments</h2>
              <p>Manage your platform environments and lifecycle.</p>
            </div>
            <span className="count-label">{environments.length} total</span>
          </div>

          <div className="toolbar">
            <div className="search-box">
              <Icon>⌕</Icon>
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search by name or owner..."
              />
            </div>
            <select value={filter} onChange={(event) => setFilter(event.target.value)}>
              <option value="all">All statuses</option>
              <option value="requested">Requested</option>
              <option value="provisioning">Provisioning</option>
              <option value="ready">Ready</option>
              <option value="failed">Failed</option>
            </select>
          </div>

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ENVIRONMENT</th>
                  <th>TYPE</th>
                  <th>OWNER</th>
                  <th>STATUS</th>
                  <th>CREATED</th>
                  <th className="actions-heading">ACTIONS</th>
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr><td colSpan="6" className="empty-state">Loading environments...</td></tr>
                ) : filteredEnvironments.length === 0 ? (
                  <tr>
                    <td colSpan="6" className="empty-state">
                      <div className="empty-icon">◫</div>
                      <strong>No environments found</strong>
                      <span>Create an environment to get started.</span>
                    </td>
                  </tr>
                ) : filteredEnvironments.map((env) => (
                  <tr key={env.id}>
                    <td>
                      <button
                        type="button"
                        className="env-name env-name-trigger"
                        onClick={() => openEnvironmentDetails(env)}
                        title="View environment details"
                      >
                        <span className="env-icon">{env.environment_type === 'production' ? '◆' : '◇'}</span>
                        <span className="env-name-copy">
                          <strong>{env.name}</strong>
                          <small>{env.id.slice(0, 8)}...</small>
                        </span>
                      </button>
                    </td>
                    <td><span className={`type-pill ${env.environment_type}`}>{env.environment_type}</span></td>
                    <td>{env.owner}</td>
                    <td><StatusBadge status={env.status} /></td>
                    <td className="date-cell">{new Date(env.created_at).toLocaleString()}</td>
                    <td>
                      <div className="row-actions">
                        {(env.status === 'requested' || env.status === 'failed') && (
                          <button className="action-button provision" onClick={() => provisionEnvironment(env)}>
                            ▶ Provision
                          </button>
                        )}
                        <button className="action-button delete" onClick={() => deleteEnvironment(env)} title="Delete environment">
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="panel-footer">
            <span>Showing {filteredEnvironments.length} of {environments.length} environments</span>
            <span>Auto-refresh every 10 seconds</span>
          </div>
        </section>

        <section className="panel jobs-panel" id="jobs">
          <div className="panel-heading">
            <div>
              <h2>Provisioning Job History</h2>
              <p>Persistent job records stored in PostgreSQL.</p>
            </div>
            <span className="live-label"><span /> LIVE UPDATES</span>
          </div>

          <div className="job-toolbar">
            <div className="job-total">
              Total jobs: <strong>{jobsTotal}</strong>
            </div>

            <select
              value={jobStatusFilter}
              onChange={(event) => {
                setJobStatusFilter(event.target.value)
                setJobPage(0)
              }}
              aria-label="Filter jobs by status"
            >
              <option value="all">All statuses</option>
              <option value="pending">Pending</option>
              <option value="running">Running</option>
              <option value="completed">Completed</option>
              <option value="failed">Failed</option>
            </select>

            <button
              className="action-button"
              onClick={loadJobs}
              type="button"
            >
              ↻ Refresh
            </button>
          </div>

          <div className="table-wrap">
            <table className="jobs-table">
              <thead>
                <tr>
                  <th>JOB / ENVIRONMENT</th>
                  <th>STATUS</th>
                  <th>ATTEMPTS</th>
                  <th>CREATED</th>
                  <th>STARTED</th>
                  <th>FINISHED</th>
                </tr>
              </thead>
              <tbody>
                {recentJobs.length === 0 ? (
                  <tr>
                    <td colSpan="6" className="empty-state">
                      No provisioning jobs found.
                    </td>
                  </tr>
                ) : recentJobs.map((job) => (
                  <tr key={job.job_id}>
                    <td>
                      <div className="job-details">
                        <strong>{job.environment_name || 'Unknown environment'}</strong>
                        <small>{job.job_id}</small>
                      </div>
                    </td>
                    <td><StatusBadge status={job.status} /></td>
                    <td>{job.attempts}</td>
                    <td className="date-cell">
                      {job.created_at ? new Date(job.created_at).toLocaleString() : '—'}
                    </td>
                    <td className="date-cell">
                      {job.started_at ? new Date(job.started_at).toLocaleString() : '—'}
                    </td>
                    <td className="date-cell">
                      {job.finished_at ? new Date(job.finished_at).toLocaleString() : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {recentJobs.some((job) => job.error_message) && (
            <div className="job-errors">
              {recentJobs.filter((job) => job.error_message).map((job) => (
                <div className="job-error" key={job.job_id}>
                  <strong>{job.environment_name}</strong>
                  <span>{job.error_message}</span>
                </div>
              ))}
            </div>
          )}

          <div className="panel-footer job-pagination">
            <span>
              Showing {jobsTotal === 0 ? 0 : jobPage * JOBS_PER_PAGE + 1}
              {' - '}
              {Math.min((jobPage + 1) * JOBS_PER_PAGE, jobsTotal)}
              {' of '}
              {jobsTotal} jobs
            </span>

            <div className="row-actions">
              <button
                className="action-button"
                type="button"
                disabled={jobPage === 0}
                onClick={() => setJobPage((page) => Math.max(0, page - 1))}
              >
                Previous
              </button>
              <button
                className="action-button"
                type="button"
                disabled={(jobPage + 1) * JOBS_PER_PAGE >= jobsTotal}
                onClick={() => setJobPage((page) => page + 1)}
              >
                Next
              </button>
            </div>
          </div>
        </section>

        <footer className="footer">
          <span>LabForge Platform Engineering</span>
          <span>Developer Portal · v1.0.0</span>
        </footer>
      </main>

      {showCreate && (
        <div className="modal-backdrop" onMouseDown={(event) => {
          if (event.target === event.currentTarget) setShowCreate(false)
        }}>
          <form className="modal" onSubmit={createEnvironment}>
            <div className="modal-heading">
              <div>
                <div className="eyebrow">NEW RESOURCE</div>
                <h2>Create environment</h2>
                <p>Register a new environment in the LabForge platform.</p>
              </div>
              <button type="button" className="close-button" onClick={() => setShowCreate(false)}>×</button>
            </div>

            <label>
              Environment name
              <input
                required minLength="3" maxLength="50"
                placeholder="e.g. payments-staging"
                value={form.name}
                onChange={(event) => setForm({ ...form, name: event.target.value })}
              />
            </label>

            <label>
              Environment type
              <select
                value={form.environment_type}
                onChange={(event) => setForm({ ...form, environment_type: event.target.value })}
              >
                <option value="development">Development</option>
                <option value="staging">Staging</option>
              </select>
            </label>

            <label>
              Owner
              <input
                required minLength="2" maxLength="100"
                placeholder="e.g. platform-team"
                value={form.owner}
                onChange={(event) => setForm({ ...form, owner: event.target.value })}
              />
            </label>

            <div className="modal-actions">
              <button type="button" className="secondary-button" onClick={() => setShowCreate(false)}>Cancel</button>
              <button type="submit" className="primary-button" disabled={submitting}>
                {submitting ? 'Creating...' : 'Create environment'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Environment Details Modal */}
      {selectedEnvironment && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setSelectedEnvironment(null)
          }}
        >
          <section
            className="modal details-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="environment-details-title"
          >
            <div className="modal-heading">
              <div>
                <div className="eyebrow">ENVIRONMENT RESOURCE</div>
                <h2 id="environment-details-title">{selectedEnvironment.name}</h2>
                <p>Environment configuration, lifecycle and provisioning history.</p>
              </div>
              <button
                type="button"
                className="close-button"
                onClick={() => setSelectedEnvironment(null)}
                aria-label="Close environment details"
              >
                ×
              </button>
            </div>

            <div className="details-section">
              <div className="details-section-heading">
                <h3>Environment Overview</h3>
                <button
                  type="button"
                  className="action-button"
                  onClick={() => openEnvironmentDetails(selectedEnvironment)}
                  disabled={detailsLoading}
                >
                  {detailsLoading ? 'Refreshing...' : '↻ Refresh'}
                </button>
              </div>

              <div className="details-grid">
                <div className="detail-item">
                  <span>Environment name</span>
                  <strong>{selectedEnvironment.name}</strong>
                </div>
                <div className="detail-item">
                  <span>Type</span>
                  <strong>{selectedEnvironment.environment_type}</strong>
                </div>
                <div className="detail-item">
                  <span>Owner</span>
                  <strong>{selectedEnvironment.owner}</strong>
                </div>
                <div className="detail-item">
                  <span>Current status</span>
                  <StatusBadge status={selectedEnvironment.status} />
                </div>
                <div className="detail-item detail-wide">
                  <span>Environment ID</span>
                  <code>{selectedEnvironment.id}</code>
                </div>
                <div className="detail-item detail-wide">
                  <span>Created at</span>
                  <strong>{formatTimestamp(selectedEnvironment.created_at)}</strong>
                </div>
              </div>
            </div>

            <div className="details-section">
              <h3>Lifecycle Timeline</h3>
              <div className="lifecycle-timeline">
                {[
                  {
                    label: 'Requested',
                    timestamp: selectedEnvironment.created_at,
                    state: 'complete'
                  },
                  {
                    label: 'Provisioning',
                    timestamp: latestEnvironmentJob?.started_at,
                    state: selectedEnvironment.status === 'requested'
                      ? 'pending'
                      : selectedEnvironment.status === 'provisioning'
                        ? 'active'
                        : 'complete'
                  },
                  {
                    label: selectedEnvironment.status === 'failed' ? 'Failed' : 'Ready',
                    timestamp: latestEnvironmentJob?.finished_at,
                    state: selectedEnvironment.status === 'ready'
                      ? 'complete'
                      : selectedEnvironment.status === 'failed'
                        ? 'failed'
                        : 'pending'
                  }
                ].map((step) => (
                  <div className={`lifecycle-step ${step.state}`} key={step.label}>
                    <span className="lifecycle-marker" />
                    <div>
                      <strong>{step.label}</strong>
                      <small>{formatTimestamp(step.timestamp)}</small>
                    </div>
                  </div>
                ))}
              </div>
              <p className="details-note">
                Timeline timestamps use the environment creation time and the latest job record.
              </p>
            </div>

            <div className="details-section">
              <div className="details-section-heading">
                <h3>Provisioning Jobs</h3>
                <span className="count-label">{environmentJobs.length} jobs</span>
              </div>

              {detailsLoading ? (
                <div className="details-empty">Loading environment details...</div>
              ) : environmentJobs.length === 0 ? (
                <div className="details-empty">No provisioning jobs recorded for this environment.</div>
              ) : (
                <div className="table-wrap details-jobs-wrap">
                  <table className="jobs-table details-jobs-table">
                    <thead>
                      <tr>
                        <th>JOB</th>
                        <th>STATUS</th>
                        <th>ATTEMPTS</th>
                        <th>DURATION</th>
                        <th>CREATED</th>
                      </tr>
                    </thead>
                    <tbody>
                      {environmentJobs.map((job) => (
                        <tr key={job.job_id}>
                          <td>
                            <div className="job-details">
                              <strong>{job.job_id.slice(0, 8)}...</strong>
                              <small>{job.job_id}</small>
                            </div>
                          </td>
                          <td><StatusBadge status={job.status} /></td>
                          <td>{job.attempts}</td>
                          <td>{formatDuration(job.started_at, job.finished_at)}</td>
                          <td className="date-cell">{formatTimestamp(job.created_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {environmentJobs.filter((job) => job.error_message).map((job) => (
                <div className="details-error" key={`${job.job_id}-error`}>
                  <strong>Job error · {job.job_id.slice(0, 8)}</strong>
                  <p>{job.error_message}</p>
                </div>
              ))}
            </div>

            <div className="modal-actions">
              <button
                type="button"
                className="secondary-button"
                onClick={() => setSelectedEnvironment(null)}
              >
                Close
              </button>
            </div>
          </section>
        </div>
      )}
    </div>
  )
}

function StatCard({ label, value, icon, detail, tone = '' }) {
  return (
    <div className="stat-card">
      <div className={`stat-icon ${tone}`}>{icon}</div>
      <div className="stat-copy">
        <span>{label}</span>
        <strong>{value}</strong>
        <small>{detail}</small>
      </div>
    </div>
  )
}

export default App
