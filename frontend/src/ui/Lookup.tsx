import { useEffect, useMemo, useState } from 'react'
import { chooseLookupFile, describeObject, exportLookup, getDataStatus, getObjects, inspectLookupSheet, readLookupFile, refreshWorkbook, startLookup, stopLookup, type DataStatus, type LookupResponse, type ObjectInfo, type Source, type TrainingScenario } from '../bridge'

export default function Lookup({ source, visible, exercise }: { source: Source; visible: boolean; exercise?: TrainingScenario | null }) {
  const [status, setStatus] = useState<DataStatus | null>(null)
  const [objects, setObjects] = useState<{name: string; label: string}[]>([])
  const [object, setObject] = useState('Account')
  const [metadata, setMetadata] = useState<ObjectInfo | null>(null)
  const [accountMetadata, setAccountMetadata] = useState<ObjectInfo | null>(null)
  const [lookupField, setLookupField] = useState('id')
  const [fields, setFields] = useState<string[]>(['id', 'name'])
  const [accountFields, setAccountFields] = useState<string[]>([])
  const [raw, setRaw] = useState('')
  const [result, setResult] = useState<LookupResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [stopping, setStopping] = useState(false)
  const [progress, setProgress] = useState({current: 0, total: 0})
  const [seconds, setSeconds] = useState(0)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [importInfo, setImportInfo] = useState<{path: string; sheets: string[]; columns: string[]} | null>(null)
  const [importSheet, setImportSheet] = useState('')
  const [importColumn, setImportColumn] = useState(0)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState<'all' | 'matched' | 'unmatched' | 'multiple' | 'not_processed'>('all')
  const [page, setPage] = useState(0)
  const pageSize = 25

  useEffect(() => {
    getObjects().then(setObjects).catch((cause) => setError(cause.message))
    describeObject('Account').then(setAccountMetadata).catch((cause) => setError(cause.message))
  }, [])
  useEffect(() => {
    describeObject(object).then((info) => {
      setMetadata(info)
      setLookupField('id')
      setFields(info.fields.filter((field) => ['id', 'name'].includes(field.name)).map((field) => field.name))
      setResult(null)
    }).catch((cause) => setError(cause.message))
  }, [object])
  useEffect(() => { getDataStatus().then(setStatus).catch((cause) => setError(cause.message)) }, [source])
  useEffect(() => {
    if (!busy) return
    const timer = window.setInterval(() => setSeconds((value) => value + 1), 1000)
    return () => window.clearInterval(timer)
  }, [busy])
  useEffect(() => {
    if (!exercise || exercise.route !== 'lookup') return
    setObject(exercise.object_name ?? 'Account')
    setLookupField(exercise.lookup_field ?? 'id')
    setRaw(exercise.input_ids.join('\n'))
    setResult(null); setSearch(''); setStatusFilter('all'); setPage(0); setError('')
  }, [exercise])

  const values = useMemo(() => raw.split(/\r?\n/), [raw])
  const resultRows = result?.results ?? []
  const filteredRows = useMemo(() => {
    if (!result) return []
    const term = search.trim().toLocaleLowerCase()
    return result.results.filter((item) => {
      if (statusFilter === 'matched' && item.status !== 'Matched') return false
      if (statusFilter === 'unmatched' && item.status !== 'Unmatched') return false
      if (statusFilter === 'multiple' && item.matches.length < 2) return false
      if (statusFilter === 'not_processed' && item.status !== 'Not processed') return false
      if (!term) return true
      const searchable = [item.input, item.status,
        ...item.matches.flatMap((match) => result.fields.map((field) => match[field] ?? '')),
        ...(item.accountMatches ?? []).flatMap((account) => result.accountFields.map((field) => account?.[field] ?? ''))]
      return searchable.some((value) => value.toLocaleLowerCase().includes(term))
    })
  }, [result, search, statusFilter])
  const visibleRows = filteredRows.slice(page * pageSize, (page + 1) * pageSize)
  const canEnrich = object === 'Account' || metadata?.fields.some((field) => field.name === 'account_id')

  async function run() {
    if (!fields.length) { setError('Select at least one output field.'); return }
    setBusy(true); setStopping(false); setError(''); setMessage(''); setResult(null)
    setProgress({current: 0, total: values.length}); setSeconds(0)
    try {
      const data = await startLookup({ object, lookupField, fields, accountFields: canEnrich ? accountFields : [], values },
        (current, total) => setProgress({current, total}))
      setResult(data); setSearch(''); setStatusFilter('all'); setPage(0)
      setMessage(data.completed ? `Looked up ${data.summary.inputs} input(s).`
        : `Stopped with ${data.summary.notProcessed} input(s) not processed. Completed rows are preserved.`)
      getDataStatus().then(setStatus).catch((cause) => setError(cause.message))
    } catch (cause) { setError((cause as Error).message) }
    finally { setBusy(false); setStopping(false) }
  }

  async function stop() {
    try { await stopLookup(); setStopping(true); setMessage('Stopping after the current input…') }
    catch (cause) { setError((cause as Error).message) }
  }

  async function chooseFile() {
    setError('')
    try {
      const file = await chooseLookupFile()
      if (file.cancelled || !file.path) return
      setImportInfo({ path: file.path, sheets: file.sheets ?? [], columns: file.columns ?? [] })
      setImportSheet(file.sheets?.[0] ?? '')
      setImportColumn(0)
    } catch (cause) { setError((cause as Error).message) }
  }

  async function importValues() {
    if (!importInfo) return
    setError('')
    try {
      const data = await readLookupFile(importInfo.path, importSheet, importColumn)
      setRaw(data.values.join('\n'))
      setMessage(`Imported ${data.count} values. Review them, then run lookup.`)
      setImportInfo(null)
    } catch (cause) { setError((cause as Error).message) }
  }

  async function changeImportSheet(sheet: string) {
    if (!importInfo) return
    setImportSheet(sheet); setImportColumn(0)
    if (sheet === 'CSV') return
    try {
      const info = await inspectLookupSheet(importInfo.path, sheet)
      setImportInfo({ ...importInfo, columns: info.columns })
    } catch (cause) { setError((cause as Error).message) }
  }

  async function exportResults() {
    if (!result) return
    setError('')
    try {
      const saved = await exportLookup({ object: result.object, source: result.source, fields: result.fields,
        accountFields: result.accountFields, results: result.results })
      if (saved.path) setMessage(`Saved ${saved.rows} result rows to ${saved.path}`)
    } catch (cause) { setError((cause as Error).message) }
  }

  async function refresh() {
    setBusy(true); setError(''); setMessage('')
    try {
      const value = await refreshWorkbook(setMessage)
      setMessage(value)
      setStatus(await getDataStatus())
    } catch (cause) { setError((cause as Error).message) }
    finally { setBusy(false) }
  }

  return <div hidden={!visible}>
    <div className="eyebrow">TOOL 04 / 05 · LOCAL DATA</div><h1>Salesforce Data Lookup</h1>
    <p className="intro">Retrieve fictional records by exact field value. Input order, duplicates, and unmatched values are retained.</p>
    <div className="data-status"><span className="status-dot" /> {source === 'api' ? 'Training API ready — Simulated' : 'Training Excel file'}
      {status && <span>{status.accountCount.toLocaleString()} Accounts · Workbook updated {new Date(status.workbookUpdated).toLocaleString()} · {status.indexStatus}</span>}
      <button className="secondary compact" disabled={busy} onClick={() => void refresh()}>Refresh Excel data</button>
    </div>
    <section className="lookup-panel">
      <div className="form-grid">
        <label>Object<select value={object} disabled={busy} onChange={(event) => setObject(event.target.value)}>{objects.map((item) => <option value={item.name} key={item.name}>{item.label}</option>)}</select></label>
        <label>Exact lookup field<select value={lookupField} disabled={busy} onChange={(event) => setLookupField(event.target.value)}>{metadata?.fields.map((field) => <option value={field.name} key={field.name}>{field.label}</option>)}</select></label>
      </div>
      <div className="field-choice"><strong>Output fields</strong><div>{metadata?.fields.map((field) => <label key={field.name}><input type="checkbox" disabled={busy} checked={fields.includes(field.name)} onChange={(event) => setFields(event.target.checked ? [...fields, field.name] : fields.filter((name) => name !== field.name))} />{field.label}</label>)}</div></div>
      {canEnrich && <div className="field-choice"><strong>Additional Account fields</strong><span className="mode-help">Included for Account rows or rows with a related Account ID.</span><div>{accountMetadata?.fields.filter((field) => field.name !== 'id').map((field) => <label key={field.name}><input type="checkbox" disabled={busy} checked={accountFields.includes(field.name)} onChange={(event) => setAccountFields(event.target.checked ? [...accountFields, field.name] : accountFields.filter((name) => name !== field.name))} />{field.label}</label>)}</div></div>}
      <label className="input-label">Lookup values <span>One per line; blank lines are preserved</span><textarea value={raw} disabled={busy} onChange={(event) => setRaw(event.target.value)} placeholder="ACC000000000001\nACC000000000002TNG" rows={6} /></label>
      <div className="lookup-actions"><button className="secondary" disabled={busy} onClick={() => void chooseFile()}>Import CSV or Excel</button>{busy ? <button className="secondary" disabled={stopping} onClick={() => void stop()}>{stopping ? 'Stopping…' : 'Stop'}</button> : <button className="primary" onClick={() => void run()}>Run lookup</button>}</div>
      {importInfo && <div className="import-box"><strong>{importInfo.path}</strong><div className="form-grid"><label>Worksheet<select value={importSheet} onChange={(event) => void changeImportSheet(event.target.value)}>{importInfo.sheets.map((sheet) => <option key={sheet}>{sheet}</option>)}</select></label><label>Input column<select value={importColumn} onChange={(event) => setImportColumn(Number(event.target.value))}>{importInfo.columns.map((column, index) => <option value={index} key={index}>{column || `Column ${index + 1}`}</option>)}</select></label></div><button className="secondary" onClick={() => void importValues()}>Use these values</button></div>}
    </section>
    {busy && <div className="progress-panel"><div><strong>Looking up input {progress.current} of {progress.total}</strong><span>{seconds}s elapsed</span></div><progress value={progress.current} max={progress.total || 1} /></div>}
    {error && <div className="error" role="alert">{error}</div>}{message && <div className="notice" role="status">{message}</div>}
    {result && <section className="results"><div className="results-heading"><h2>Results</h2><button className="secondary" onClick={() => void exportResults()}>Export all results</button></div>
      <div className="summary-grid lookup-summary">{Object.entries(result.summary).map(([name, value]) => <div key={name}><strong>{value}</strong><span>{name.replace(/([A-Z])/g, ' $1')}</span></div>)}</div>
      <div className="form-grid lookup-result-filters"><label>Search inputs and returned fields<input className="text-input" type="search" value={search} onChange={(event) => {setSearch(event.target.value); setPage(0)}} placeholder="ID, name, status, or Account field" /></label><label>Status filter<select value={statusFilter} onChange={(event) => {setStatusFilter(event.target.value as typeof statusFilter); setPage(0)}}><option value="all">All inputs</option><option value="matched">Matched</option><option value="unmatched">Unmatched</option><option value="multiple">Multiple matches</option><option value="not_processed">Not processed</option></select></label></div>
      <div className="table-wrap"><table><thead><tr><th>#</th><th>Input</th><th>Status</th><th>Matches</th>{result.fields.map((field) => <th key={field}>{field}</th>)}{result.accountFields.map((field) => <th key={`account-${field}`}>Account.{field}</th>)}</tr></thead><tbody>{visibleRows.map((item) => <tr key={item.position}><td>{item.position}</td><td>{item.input || '— blank —'}</td><td>{item.status}</td><td>{item.matches.length}</td>{result.fields.map((field) => <td key={field}>{item.matches.map((match) => match[field] ?? '').join('; ')}</td>)}{result.accountFields.map((field) => <td key={`account-${field}`}>{item.accountMatches?.map((account) => account?.[field] ?? '').join('; ') ?? ''}</td>)}</tr>)}{filteredRows.length === 0 && <tr><td colSpan={4 + result.fields.length + result.accountFields.length}>No inputs match the current search and filter.</td></tr>}</tbody></table></div>
      <div className="pager"><span>Showing {filteredRows.length ? page * pageSize + 1 : 0}–{Math.min((page + 1) * pageSize, filteredRows.length)} of {filteredRows.length} matching inputs ({resultRows.length} total)</span><button className="secondary compact" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button><button className="secondary compact" disabled={(page + 1) * pageSize >= filteredRows.length} onClick={() => setPage(page + 1)}>Next</button></div>
    </section>}
  </div>
}
