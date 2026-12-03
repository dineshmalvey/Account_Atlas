import { useEffect, useMemo, useState } from 'react'
import { chooseLookupFile, describeObject, exportLocation, inspectLookupSheet, readLookupFile, startLocation, stopLocation, type LocationResult, type Source, type TrainingScenario } from '../bridge'

type ImportInfo = { path: string; sheets: string[]; columns: string[] }

export default function Location({ source, visible, exercise }: { source: Source; visible: boolean; exercise?: TrainingScenario | null }) {
  const [mode, setMode] = useState<'hierarchy' | 'manual'>('hierarchy')
  const [parentId, setParentId] = useState('')
  const [childRaw, setChildRaw] = useState('')
  const [importInfo, setImportInfo] = useState<ImportInfo | null>(null)
  const [importSheet, setImportSheet] = useState('')
  const [importColumn, setImportColumn] = useState(0)
  const [accountFields, setAccountFields] = useState<{name: string; label: string}[]>([])
  const [additionalFields, setAdditionalFields] = useState<string[]>(['account_type', 'pm_system'])
  const [results, setResults] = useState<LocationResult[]>([])
  const [runSource, setRunSource] = useState<Source>('api')
  const [busy, setBusy] = useState(false)
  const [stopping, setStopping] = useState(false)
  const [progress, setProgress] = useState({current: 0, total: 0})
  const [seconds, setSeconds] = useState(0)
  const [selectedIndex, setSelectedIndex] = useState(0)
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(0)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  useEffect(() => {
    if (!exercise || exercise.route !== 'location') return
    setMode('manual'); setParentId(exercise.input_ids[0] ?? ''); setChildRaw(exercise.input_ids[1] ?? '')
    setResults([]); setSelectedIndex(0); setError(''); setMessage('')
  }, [exercise])

  useEffect(() => {
    describeObject('Account').then((info) => setAccountFields(info.fields.filter((field) => field.name !== 'id')))
      .catch((cause) => setError(cause.message))
  }, [])
  useEffect(() => {
    if (!busy) return
    const timer = window.setInterval(() => setSeconds((value) => value + 1), 1000)
    return () => window.clearInterval(timer)
  }, [busy])

  const filtered = useMemo(() => results.map((result, index) => ({result, index})).filter(({result}) =>
    `${result.parent_id} ${result.child_id} ${result.child_name} ${result.eligibility} ${result.reasons.map((reason) => reason.rule).join(' ')}`
      .toLowerCase().includes(search.toLowerCase())), [results, search])
  const selected = results[selectedIndex]
  const counts = useMemo(() => ({
    eligible: results.filter((value) => value.eligibility === 'Eligible').length,
    hold: results.filter((value) => value.eligibility === 'Hold - Review').length,
    excluded: results.filter((value) => value.eligibility === 'Excluded').length,
    unprocessed: results.filter((value) => value.eligibility === 'Not processed').length,
  }), [results])

  async function run() {
    setBusy(true); setStopping(false); setError(''); setMessage(''); setResults([])
    setProgress({current: 0, total: 0}); setSeconds(0); setSelectedIndex(0); setPage(0)
    try {
      const completed = await startLocation({ mode, parentId, childIds: mode === 'manual' ? childRaw.split(/\r?\n/) : [] },
        (current, total, result) => {
          setProgress({current, total})
          setResults((existing) => [...existing, result])
        })
      setResults(completed.results); setRunSource(completed.source)
      setMessage(completed.results.length ? `Analyzed ${completed.results.length} child Account(s).` : 'No linked child Accounts were found.')
    } catch (cause) { setError((cause as Error).message) }
    finally { setBusy(false); setStopping(false) }
  }

  async function stop() {
    try { await stopLocation(); setStopping(true); setMessage('Stopping after the current child…') }
    catch (cause) { setError((cause as Error).message) }
  }

  async function chooseFile() {
    setError('')
    try {
      const file = await chooseLookupFile()
      if (file.cancelled || !file.path) return
      setImportInfo({path: file.path, sheets: file.sheets ?? [], columns: file.columns ?? []})
      setImportSheet(file.sheets?.[0] ?? '')
      setImportColumn(0)
    } catch (cause) { setError((cause as Error).message) }
  }

  async function changeSheet(sheet: string) {
    if (!importInfo) return
    setImportSheet(sheet); setImportColumn(0)
    if (sheet === 'CSV') return
    try {
      const info = await inspectLookupSheet(importInfo.path, sheet)
      setImportInfo({...importInfo, columns: info.columns})
    } catch (cause) { setError((cause as Error).message) }
  }

  async function importChildren() {
    if (!importInfo) return
    try {
      const values = await readLookupFile(importInfo.path, importSheet, importColumn)
      setChildRaw(values.values.join('\n'))
      setMessage(`Imported ${values.count} child IDs. Review them, then run analysis.`)
      setImportInfo(null)
    } catch (cause) { setError((cause as Error).message) }
  }

  async function exportResults() {
    if (!results.length || busy) return
    try {
      const saved = await exportLocation(results, runSource, additionalFields)
      if (saved.path) setMessage(`Exported ${saved.children} child rows to ${saved.path}`)
    } catch (cause) { setError((cause as Error).message) }
  }

  return <div hidden={!visible}>
    <div className="eyebrow">TOOL 02 / 05 · RELATIONSHIP ANALYSIS</div><h1>Location Analyzer</h1>
    <p className="intro">Evaluate fictional child Accounts against a selected parent. Eligibility and merge readiness are reported separately.</p>
    <div className="data-status"><span className="status-dot" /> {source === 'api' ? 'Training API ready — Simulated' : 'Training Excel file'}<span>Exclusions take precedence over holds</span></div>
    <section className="lookup-panel">
      <div className="form-grid"><label>Selection mode<select value={mode} disabled={busy} onChange={(event) => setMode(event.target.value as 'hierarchy' | 'manual')}>
        <option value="hierarchy">Use Salesforce hierarchy</option><option value="manual">Choose parent &amp; children</option>
      </select></label><label>Parent Account ID<input className="text-input" value={parentId} disabled={busy} onChange={(event) => setParentId(event.target.value)} placeholder="ACC000000001001" /></label></div>
      {mode === 'manual' && <><label className="input-label location-children">Child Account IDs <span>One per line; unlinked children are allowed</span><textarea value={childRaw} disabled={busy} onChange={(event) => setChildRaw(event.target.value)} rows={6} placeholder="ACC000000001002" /></label>
        <button className="secondary" disabled={busy} onClick={() => void chooseFile()}>Import child IDs from CSV or Excel</button>
        {importInfo && <div className="import-box"><strong>{importInfo.path}</strong><div className="form-grid"><label>Worksheet<select value={importSheet} onChange={(event) => void changeSheet(event.target.value)}>{importInfo.sheets.map((sheet) => <option key={sheet}>{sheet}</option>)}</select></label><label>Input column<select value={importColumn} onChange={(event) => setImportColumn(Number(event.target.value))}>{importInfo.columns.map((column, index) => <option value={index} key={index}>{column || `Column ${index + 1}`}</option>)}</select></label></div><button className="secondary" onClick={() => void importChildren()}>Use these child IDs</button></div>}
      </>}
      <div className="lookup-actions"><span className="mode-help">Results include every applicable exclusion and hold reason.</span>
        {busy ? <button className="secondary" disabled={stopping} onClick={() => void stop()}>{stopping ? 'Stopping…' : 'Stop'}</button> : <button className="primary" onClick={() => void run()}>Analyze locations</button>}</div>
    </section>
    {busy && <div className="progress-panel"><div><strong>Analyzing child {progress.current} of {progress.total || '…'}</strong><span>{seconds}s elapsed</span></div><progress value={progress.current} max={progress.total || 1} /></div>}
    {error && <div className="error" role="alert">{error}</div>}{message && <div className="notice" role="status">{message}</div>}
    {results.length > 0 && <section className="results"><div className="results-heading"><h2>Child analysis</h2><button className="secondary" disabled={busy} onClick={() => void exportResults()}>Export all results</button></div>
      <div className="summary-grid"><div><strong>{results.length}</strong><span>Children</span></div><div><strong>{counts.eligible}</strong><span>Eligible</span></div><div><strong>{counts.hold}</strong><span>Hold - Review</span></div><div><strong>{counts.excluded}</strong><span>Excluded</span></div><div><strong>{counts.unprocessed}</strong><span>Not processed</span></div></div>
      <details className="extra-fields"><summary>Additional Account fields for Excel export</summary><div className="field-choice"><div>{accountFields.map((field) => <label key={field.name}><input type="checkbox" checked={additionalFields.includes(field.name)} onChange={(event) => setAdditionalFields(event.target.checked ? [...additionalFields, field.name] : additionalFields.filter((name) => name !== field.name))} />{field.label}</label>)}</div></div></details>
      <label className="search-label">Search children<input value={search} onChange={(event) => {setSearch(event.target.value); setPage(0)}} placeholder="Name, ID, outcome, or reason" /></label>
      <div className="table-wrap"><table><thead><tr><th>Parent</th><th>Child</th><th>Relationship</th><th>Eligibility</th><th>Merge readiness</th><th>Reasons</th></tr></thead><tbody>{filtered.slice(page * 25, page * 25 + 25).map(({result, index}) => <tr key={`${result.parent_id}-${result.child_id}`} className={selectedIndex === index ? 'selected-row' : ''} onClick={() => setSelectedIndex(index)}><td>{result.parent_name}<small>{result.parent_id}</small></td><td>{result.child_name || result.child_id}<small>{result.child_id}</small></td><td>{result.relationship_type}</td><td><span className={`verdict ${result.eligibility.toLowerCase().replaceAll(' ', '-').replaceAll(' - ', '-')}`}>{result.eligibility}</span></td><td>{result.merge_checklist?.verdict ?? '—'}</td><td>{result.reasons.length}</td></tr>)}</tbody></table></div>
      <div className="pager"><span>{filtered.length} matching child(ren)</span><button className="secondary compact" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button><button className="secondary compact" disabled={(page + 1) * 25 >= filtered.length} onClick={() => setPage(page + 1)}>Next</button></div>
    </section>}
    {selected && <section className="results merge-details"><div className="results-heading"><h2>{selected.child_name || selected.child_id}</h2><span className={`verdict ${selected.eligibility.toLowerCase().replaceAll(' ', '-')}`}>{selected.eligibility}</span></div>
      <p className="detail-ids">{selected.parent_id} → {selected.child_id} · {selected.relationship_type}</p>{selected.error && <div className="error">{selected.error}</div>}
      <div className="location-stats"><span>Opportunities <strong>{selected.opportunity_count}</strong></span><span>Active <strong>{selected.active_opportunity_count}</strong></span><span>Cases <strong>{selected.case_count}</strong></span><span>Quotes <strong>{selected.quote_count}</strong></span><span>Data <strong>{selected.completeness}</strong></span></div>
      <h3>Eligibility reasons</h3>{selected.reasons.length ? <div className="reason-list">{selected.reasons.map((reason, index) => <details key={`${reason.rule}-${index}`} open><summary><span>{reason.rule}</span><span className={`check-status ${reason.kind === 'Exclusion' ? 'escalate' : 'review'}`}>{reason.kind}</span></summary><p>{reason.explanation}</p>{reason.evidence.length > 0 && <pre>{JSON.stringify(reason.evidence, null, 2)}</pre>}</details>)}</div> : <p>No exclusion or hold conditions found.</p>}
      {selected.missing_data.length > 0 && <p className="missing-data">Missing data: {selected.missing_data.join(', ')}</p>}
      <h3>Merge checklist</h3>{selected.merge_checklist ? <><p>Merge readiness: <strong>{selected.merge_checklist.verdict}</strong>. This is separate from location eligibility.</p><div className="check-list">{selected.merge_checklist.checks.map((check) => <details key={check.number}><summary><span>{String(check.number).padStart(2, '0')} · {check.name}</span><span className={`check-status ${check.status.toLowerCase()}`}>{check.status}</span></summary><p>{check.summary}</p>{check.evidence.length > 0 && <pre>{JSON.stringify(check.evidence, null, 2)}</pre>}</details>)}</div></> : <p>Merge checks run for eligible children only.</p>}
    </section>}
  </div>
}
