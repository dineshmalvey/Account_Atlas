import { useEffect, useMemo, useState } from 'react'
import { describeObject, exportHealth, getHealthReview, healthHistory, healthRun, saveHealthReview,
  startHealth, stopHealth, type HealthFilter, type HealthHistory, type HealthResult, type HealthReview, type TrainingScenario } from '../bridge'

const conditions = ['equals', 'not equals', 'contains', 'not contains', 'starts with', 'is blank', 'is not blank']
const labels: Record<string, string> = {pulled: 'Pulled Accounts', flagged: 'Flagged Accounts',
  fully_checked_without_flags: 'Fully checked, no flags', not_fully_checked: 'Not fully checked', owner_signoff: 'Owner sign-off'}

export default function Health({ visible, exercise }: {visible: boolean; exercise?: TrainingScenario | null}) {
  const [preset, setPreset] = useState('last_3_months')
  const [start, setStart] = useState('2026-11-01')
  const [end, setEnd] = useState('2026-11-26')
  const [filters, setFilters] = useState<HealthFilter[]>([])
  const [threshold, setThreshold] = useState(25)
  const [fields, setFields] = useState<{name: string; label: string}[]>([])
  const [extra, setExtra] = useState<string[]>(['account_type', 'created_by_id'])
  const [result, setResult] = useState<HealthResult | null>(null)
  const [history, setHistory] = useState<HealthHistory[]>([])
  const [tab, setTab] = useState<'new' | 'summary' | 'accounts' | 'history'>('new')
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState({current: 0, total: 0})
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('All')
  const [chartFilter, setChartFilter] = useState('')
  const [page, setPage] = useState(0)
  const [selectedId, setSelectedId] = useState('')
  const [reviewed, setReviewed] = useState(false)
  const [notes, setNotes] = useState('')
  const [reviewHistory, setReviewHistory] = useState<HealthReview['history']>([])
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  useEffect(() => {
    if (!exercise || exercise.route !== 'health') return
    setPreset('custom'); setStart('2026-01-01'); setEnd('2026-11-25')
    setFilters([{field: 'id', condition: 'equals', value: exercise.input_ids[0] ?? '', operator: 'AND'}])
    setResult(null); setTab('new'); setError(''); setMessage('')
  }, [exercise])

  useEffect(() => { if (visible) {
    describeObject('Account').then((value) => setFields(value.fields)).catch((cause) => setError(cause.message))
    healthHistory().then(setHistory).catch((cause) => setError(cause.message))
  } }, [visible])
  useEffect(() => { if (selectedId) getHealthReview(selectedId).then((value) => {
    setReviewed(value.reviewed); setNotes(value.notes); setReviewHistory(value.history)
  }).catch((cause) => setError(cause.message)) }, [selectedId])

  const filtered = useMemo(() => (result?.accounts ?? []).filter((item) => {
    const account = item.account
    const text = `${account.id} ${account.name} ${account.created_by_id} ${item.checks.filter((check) => check.status === 'Flagged').map((check) => check.name).join(' ')}`.toLowerCase()
    return text.includes(search.toLowerCase()) && (!chartFilter || item.checks.some((check) => check.name === chartFilter && check.status === 'Flagged')) &&
      (statusFilter === 'All' || statusFilter === 'Flagged' && item.flagged || statusFilter === 'No flags' && !item.flagged ||
       statusFilter === 'Not fully checked' && !item.fully_checked || statusFilter === 'Sign-off' && item.signoff.startsWith('Needs'))
  }), [result, search, chartFilter, statusFilter])
  const selected = result?.accounts.find((item) => item.account.id === selectedId)
  const pageRows = filtered.slice(page * 25, page * 25 + 25)

  function updateFilter(index: number, patch: Partial<HealthFilter>) {
    setFilters((old) => old.map((item, position) => position === index ? {...item, ...patch} : item))
  }
  async function run() {
    setBusy(true); setError(''); setMessage(''); setResult(null); setProgress({current: 0, total: 0}); setSelectedId('')
    try {
      const next = await startHealth({preset, start, end, filters, creatorThreshold: threshold},
        (current, total) => setProgress({current, total}))
      setResult(next); setTab('summary'); setMessage(`Checked ${next.summary.pulled} Accounts.`)
      setHistory(await healthHistory())
    } catch (cause) { setError((cause as Error).message) }
    finally { setBusy(false) }
  }
  async function stop() {
    try { await stopHealth(); setMessage('Stopping after the current Account…') }
    catch (cause) { setError((cause as Error).message) }
  }
  async function load(runId: number) {
    try { const next = await healthRun(runId); setResult({...next, run_id: runId}); setTab('summary'); setSelectedId(''); setError('') }
    catch (cause) { setError((cause as Error).message) }
  }
  async function saveReview() {
    if (!selectedId) return
    try { const saved = await saveHealthReview(selectedId, reviewed, notes); setReviewHistory(saved.history); setMessage('Review saved locally.') }
    catch (cause) { setError((cause as Error).message) }
  }
  async function saveExport(flaggedOnly: boolean) {
    if (!result?.run_id) return
    try { const saved = await exportHealth(result.run_id, flaggedOnly, extra); if (saved.path) setMessage(`Exported ${saved.accounts} Accounts to ${saved.path}`) }
    catch (cause) { setError((cause as Error).message) }
  }
  function drill(name: string) { setChartFilter(name); setStatusFilter('All'); setPage(0); setTab('accounts') }

  return <section hidden={!visible}>
    <div className="eyebrow">TOOL 05 / 05 · OFFLINE QUALITY REVIEW</div><h1>Health Check</h1>
    <p className="intro">Inspect newly created fictional Accounts, review evidence, and save your findings locally.</p>
    <div className="health-tabs">{(['new', 'summary', 'accounts', 'history'] as const).map((value) =>
      <button key={value} className={tab === value ? 'active' : ''} onClick={() => setTab(value)}>{value === 'new' ? 'New Check' : value[0].toUpperCase() + value.slice(1)}</button>)}</div>
    {error && <div className="error" role="alert">{error}</div>}{message && <div className="data-status" role="status">{message}</div>}
    {tab === 'new' && <section className="lookup-panel">
      <h2>Choose Account dates</h2><div className="form-grid">
        <label>Date range<select value={preset} onChange={(event) => setPreset(event.target.value)}>
          <option value="last_week">Last complete week</option><option value="last_month">Last complete month</option>
          <option value="last_3_months">Last 3 complete months</option><option value="custom">Custom range</option>
          <option value="since_previous">Since previous completed run</option></select></label>
        <label>Creator volume threshold<input className="text-input" type="number" min="1" value={threshold} onChange={(event) => setThreshold(Number(event.target.value))} /></label>
        {preset === 'custom' && <><label>Start date<input className="text-input" type="date" value={start} onChange={(event) => setStart(event.target.value)} /></label>
          <label>End date<input className="text-input" type="date" value={end} onChange={(event) => setEnd(event.target.value)} /></label></>}
      </div><p className="health-help">Date and mandatory exclusions apply to every filter branch. AND is evaluated before OR. Test, System Admin owned, Archived, Third Party, and Vendor Accounts are excluded.</p>
      <div className="results-heading"><h2>Additional filters ({filters.length}/8)</h2><button className="secondary compact" disabled={filters.length >= 8} onClick={() => setFilters((old) => [...old, {field: 'account_type', condition: 'equals', value: '', operator: 'AND'}])}>Add filter</button></div>
      {filters.map((filter, index) => <div className="health-filter" key={index}>
        {index > 0 && <select aria-label="Filter operator" value={filter.operator} onChange={(event) => updateFilter(index, {operator: event.target.value as 'AND' | 'OR'})}><option>AND</option><option>OR</option></select>}
        <select aria-label="Account field" value={filter.field} onChange={(event) => updateFilter(index, {field: event.target.value})}>{fields.map((field) => <option key={field.name} value={field.name}>{field.label}</option>)}</select>
        <select aria-label="Condition" value={filter.condition} onChange={(event) => updateFilter(index, {condition: event.target.value})}>{conditions.map((condition) => <option key={condition}>{condition}</option>)}</select>
        <input className="text-input" aria-label="Filter value" value={filter.value} disabled={filter.condition.includes('blank')} onChange={(event) => updateFilter(index, {value: event.target.value})} />
        <button className="secondary compact" onClick={() => setFilters((old) => old.filter((_, position) => position !== index))}>Remove</button>
      </div>)}
      <div className="lookup-actions"><button className="primary" disabled={busy} onClick={() => void run()}>Run Health Check</button>{busy && <button className="secondary compact" onClick={() => void stop()}>Stop</button>}</div>
      {busy && <div className="progress-panel"><div><strong>Checking Accounts</strong><span>{progress.current} / {progress.total || '…'}</span></div><progress value={progress.current} max={progress.total || 1} /></div>}
    </section>}
    {tab === 'summary' && (result ? <>
      <section className="results"><div className="results-heading"><h2>Run summary</h2><span>{result.start} to {result.end} · {result.completed ? 'Completed' : 'Stopped'}</span></div>
        <div className="summary-grid">{Object.entries(labels).map(([key, label]) => <div key={key}><strong>{result.summary[key as keyof HealthResult['summary']]}</strong><span>{label}</span></div>)}</div>
        <div className="lookup-actions"><button className="secondary compact" onClick={() => void saveExport(true)}>Export flagged</button><button className="secondary compact" onClick={() => void saveExport(false)}>Export all</button></div>
      </section><section className="results"><h2>Flagged by check</h2><p className="health-help">Select a bar or count to open affected Accounts.</p>
        <div className="health-chart">{result.chart.map((item) => <button key={item.name} onClick={() => drill(item.name)} aria-label={`${item.name}: ${item.count} flagged Accounts`}>
          <span>{item.name}</span><i><b style={{width: `${result.chart[0]?.count ? Math.max(2, 100 * item.count / result.chart[0].count) : 2}%`}} /></i><strong>{item.count}</strong></button>)}</div>
      </section><section className="results"><h2>Creator volume</h2><p className="health-help">Creators at or above {result.creator_threshold} Accounts are highlighted.</p>
        <div className="health-creators">{result.creator_volume.map((creator) => <span className={creator.highlight ? 'highlight' : ''} key={creator.creator_id}>{creator.creator_id}: <strong>{creator.count}</strong></span>)}</div>
      </section></> : <section className="empty-panel">Run a new check or load one from History.</section>)}
    {tab === 'accounts' && (result ? <>
      <section className="results"><div className="results-heading"><h2>Accounts ({filtered.length})</h2><button className="secondary compact" onClick={() => {setChartFilter(''); setStatusFilter('All')}}>Clear filters</button></div>
        {chartFilter && <p className="health-help">Chart filter: {chartFilter}</p>}
        <div className="health-account-filters"><input className="text-input" placeholder="Search ID, name, creator, or check" value={search} onChange={(event) => {setSearch(event.target.value); setPage(0)}} />
          <select value={statusFilter} onChange={(event) => {setStatusFilter(event.target.value); setPage(0)}}><option>All</option><option>Flagged</option><option>No flags</option><option>Not fully checked</option><option>Sign-off</option></select></div>
        <div className="table-wrap"><table><thead><tr><th>Account</th><th>Created</th><th>Flagged checks</th><th>Not checked</th><th>Sign-off</th></tr></thead><tbody>
          {pageRows.map((item) => <tr key={item.account.id} className={selectedId === item.account.id ? 'selected-row' : ''} onClick={() => setSelectedId(item.account.id)}>
            <td>{item.account.name}<small>{item.account.id}</small></td><td>{item.account.created_date}</td>
            <td>{item.checks.filter((check) => check.status === 'Flagged').length}</td><td>{item.checks.filter((check) => check.status === 'Not checked').length}</td><td>{item.signoff}</td></tr>)}</tbody></table></div>
        <div className="pager"><span>{page * 25 + (filtered.length ? 1 : 0)}–{Math.min((page + 1) * 25, filtered.length)} of {filtered.length}</span>
          <button className="secondary compact" disabled={!page} onClick={() => setPage(page - 1)}>Previous</button><button className="secondary compact" disabled={(page + 1) * 25 >= filtered.length} onClick={() => setPage(page + 1)}>Next</button></div>
      </section>{selected && <section className="results merge-details"><h2>{selected.account.name}</h2><p className="detail-ids">{selected.account.id} · Created {selected.account.created_date}</p>
        <p>{selected.signoff}</p><div className="check-list">{selected.checks.map((check) => <details key={check.name}><summary>{check.name}<span className={`check-status ${check.status === 'Flagged' ? 'escalate' : check.status === 'Not checked' ? 'review' : ''}`}>{check.status}</span></summary><p>{check.evidence}</p></details>)}</div>
        <details className="extra-fields"><summary>Additional Account fields</summary><div className="field-choice"><div>{fields.filter((field) => field.name !== 'id').map((field) => <label key={field.name}><input type="checkbox" checked={extra.includes(field.name)} onChange={() => setExtra((old) => old.includes(field.name) ? old.filter((item) => item !== field.name) : [...old, field.name])} />{field.label}</label>)}</div></div>
          <pre>{JSON.stringify(Object.fromEntries(extra.map((field) => [field, selected.account[field] ?? ''])), null, 2)}</pre></details>
        <div className="review-panel"><label><input type="checkbox" checked={reviewed} onChange={(event) => setReviewed(event.target.checked)} /> Reviewed</label><label>Notes<textarea value={notes} onChange={(event) => setNotes(event.target.value)} /></label><button className="secondary compact" onClick={() => void saveReview()}>Save review</button></div>
        <details className="extra-fields"><summary>Review history ({reviewHistory.length})</summary>{reviewHistory.length ? reviewHistory.map((entry, index) => <p key={`${entry.created_at}-${index}`}>{entry.created_at} · {entry.reviewed ? 'Reviewed' : 'Not reviewed'} · {entry.notes || '(no note)'}</p>) : <p>No saved reviews yet.</p>}</details>
      </section>}</> : <section className="empty-panel">Run a new check or load one from History.</section>)}
    {tab === 'history' && <section className="results"><h2>Completed and stopped runs</h2><div className="table-wrap"><table><thead><tr><th>Run</th><th>Dates</th><th>Source</th><th>Accounts</th><th>Status</th></tr></thead><tbody>{history.map((item) => <tr key={item.id} onClick={() => void load(item.id)}><td>#{item.id} · {item.started_at}</td><td>{item.start} to {item.end}</td><td>{item.source}</td><td>{item.summary.pulled}</td><td>{item.completed ? 'Completed' : 'Stopped'}</td></tr>)}</tbody></table></div></section>}
  </section>
}
