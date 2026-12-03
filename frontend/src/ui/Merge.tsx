import { useEffect, useMemo, useState } from 'react'
import { addBoardItem, chooseMergeFile, exportMerge, getMergeReview, inspectLookupSheet, readMergePairsFile, saveMergeReview, startMerge, stopMerge, type BoardFailureMode, type MergeResult, type Source, type TrainingScenario } from '../bridge'

type Mode = 'one_to_one' | 'one_to_many' | 'row_pairs'
type ImportInfo = { path: string; sheets: string[]; columns: string[] }

export default function Merge({ source, visible, exercise }: { source: Source; visible: boolean; exercise?: TrainingScenario | null }) {
  const [mode, setMode] = useState<Mode>('one_to_one')
  const [retained, setRetained] = useState('')
  const [dissolving, setDissolving] = useState('')
  const [importInfo, setImportInfo] = useState<ImportInfo | null>(null)
  const [importSheet, setImportSheet] = useState('')
  const [retainColumn, setRetainColumn] = useState(0)
  const [dissolveColumn, setDissolveColumn] = useState(1)
  const [results, setResults] = useState<MergeResult[]>([])
  const [runSource, setRunSource] = useState<Source>('api')
  const [busy, setBusy] = useState(false)
  const [stopping, setStopping] = useState(false)
  const [progress, setProgress] = useState({ current: 0, total: 0 })
  const [seconds, setSeconds] = useState(0)
  const [selectedIndex, setSelectedIndex] = useState(0)
  const [page, setPage] = useState(0)
  const [search, setSearch] = useState('')
  const [reviewed, setReviewed] = useState(false)
  const [notes, setNotes] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [boardTarget, setBoardTarget] = useState<MergeResult | null>(null)
  const [requestType, setRequestType] = useState('')
  const [failureMode, setFailureMode] = useState<BoardFailureMode>('none')
  const [boardBusy, setBoardBusy] = useState(false)
  useEffect(() => {
    if (!exercise || exercise.route !== 'merge') return
    setMode('one_to_one'); setRetained(exercise.input_ids[0] ?? ''); setDissolving(exercise.input_ids[1] ?? '')
    setImportInfo(null); setResults([]); setSelectedIndex(0); setError(''); setMessage('')
  }, [exercise])

  useEffect(() => {
    if (!busy) return
    const timer = window.setInterval(() => setSeconds((value) => value + 1), 1000)
    return () => window.clearInterval(timer)
  }, [busy])

  const filtered = useMemo(() => results.map((result, index) => ({ result, index })).filter(({ result }) =>
    `${result.retain_id} ${result.dissolve_id} ${result.retain_name} ${result.dissolve_name} ${result.verdict}`
      .toLowerCase().includes(search.toLowerCase())), [results, search])
  const selected = results[selectedIndex]
  const summary = useMemo(() => ({
    ready: results.filter((result) => result.verdict === 'Ready to Merge').length,
    review: results.filter((result) => result.verdict === 'Manual Review').length,
    escalate: results.filter((result) => result.verdict === 'Escalate').length,
    unprocessed: results.filter((result) => result.verdict === 'Not processed').length,
  }), [results])

  useEffect(() => {
    if (!selected) return
    getMergeReview(selected.retain_id, selected.dissolve_id)
      .then((review) => { setReviewed(review.reviewed); setNotes(review.notes) })
      .catch((cause) => setError(cause.message))
  }, [selected?.retain_id, selected?.dissolve_id])

  async function run() {
    setBusy(true); setStopping(false); setError(''); setMessage(''); setResults([])
    setProgress({current: 0, total: 0}); setSeconds(0); setSelectedIndex(0); setPage(0)
    try {
      const completed = await startMerge({ mode, retained: retained.split(/\r?\n/), dissolving: dissolving.split(/\r?\n/) },
        (current, total, result) => {
          setProgress({current, total})
          setResults((existing) => [...existing, result])
        })
      setResults(completed.results); setRunSource(completed.source)
      setMessage(`Completed ${completed.results.length} pair(s). No Accounts were merged.`)
    } catch (cause) { setError((cause as Error).message) }
    finally { setBusy(false); setStopping(false) }
  }

  async function stop() {
    try { await stopMerge(); setStopping(true); setMessage('Stopping after the current pair…') }
    catch (cause) { setError((cause as Error).message) }
  }

  async function chooseFile() {
    setError('')
    try {
      const file = await chooseMergeFile()
      if (file.cancelled || !file.path) return
      const columns = file.columns ?? []
      setImportInfo({path: file.path, sheets: file.sheets ?? [], columns})
      setImportSheet(file.sheets?.[0] ?? '')
      setRetainColumn(0); setDissolveColumn(columns.length > 1 ? 1 : 0)
    } catch (cause) { setError((cause as Error).message) }
  }

  async function changeSheet(sheet: string) {
    if (!importInfo) return
    setImportSheet(sheet); setRetainColumn(0); setDissolveColumn(1)
    if (sheet === 'CSV') return
    try {
      const info = await inspectLookupSheet(importInfo.path, sheet)
      setImportInfo({...importInfo, columns: info.columns})
      setDissolveColumn(info.columns.length > 1 ? 1 : 0)
    } catch (cause) { setError((cause as Error).message) }
  }

  async function importPairs() {
    if (!importInfo) return
    setError('')
    try {
      const pairs = await readMergePairsFile(importInfo.path, importSheet, retainColumn, dissolveColumn)
      setMode('row_pairs'); setRetained(pairs.retained.join('\n')); setDissolving(pairs.dissolving.join('\n'))
      setResults([]); setSelectedIndex(0); setImportInfo(null)
      setMessage(`Imported ${pairs.count} same-row pair(s). Review the direction, then run the checklist.`)
    } catch (cause) { setError((cause as Error).message) }
  }

  async function saveReview() {
    if (!selected) return
    try {
      await saveMergeReview(selected.retain_id, selected.dissolve_id, reviewed, notes)
      setMessage('Review saved locally.')
    } catch (cause) { setError((cause as Error).message) }
  }

  async function exportResults() {
    if (!results.length || busy) return
    try {
      const saved = await exportMerge(results, runSource)
      if (saved.path) setMessage(`Exported ${saved.pairs} pairs to ${saved.path}`)
    } catch (cause) { setError((cause as Error).message) }
  }

  async function addToBoard() {
    if (!boardTarget) return
    setBoardBusy(true); setError('')
    try {
      const item = await addBoardItem(boardTarget.retain_id, boardTarget.dissolve_id, requestType, failureMode)
      setMessage(`Review item #${item.id} is on the local board. ${item.retry_status}${item.last_error ? `: ${item.last_error}` : ''}`)
      setBoardTarget(null); setRequestType(''); setFailureMode('none')
      window.dispatchEvent(new Event('atlas-board-updated'))
    } catch (cause) { setError((cause as Error).message) }
    finally { setBoardBusy(false) }
  }

  function openBoardForm(item: MergeResult) { setBoardTarget(item); setRequestType(''); setFailureMode('none'); setError('') }

  return <div hidden={!visible}>
    <div className="eyebrow">TOOL 03 / 05 · PRE-MERGE REVIEW</div><h1>Account Merge Checklist</h1>
    <p className="intro">Inspect fictional Accounts before a proposed merge. This tool never changes or merges Account records.</p>
    <div className="data-status"><span className="status-dot" /> {source === 'api' ? 'Training API ready — Simulated' : 'Training Excel file'}<span>15 checks · Retain ← Dissolve</span></div>
    <section className="lookup-panel">
      <div className="form-grid"><label>Pairing mode<select value={mode} disabled={busy} onChange={(event) => setMode(event.target.value as Mode)}>
        <option value="one_to_one">One retained, one dissolving</option><option value="one_to_many">One retained, multiple dissolving</option><option value="row_pairs">Same-row pairs</option>
      </select></label><div className="mode-help">{mode === 'row_pairs' ? 'Line 1 matches line 1, line 2 matches line 2, and so on.' : mode === 'one_to_many' ? 'The retained Account is checked against each dissolving Account.' : 'Enter one Account ID in each box.'}</div></div>
      <div className="form-grid merge-inputs"><label>Retained Account ID(s)<textarea value={retained} disabled={busy} onChange={(event) => setRetained(event.target.value)} rows={5} placeholder="ACC000000002001" /></label>
      <label>Dissolving Account ID(s)<textarea value={dissolving} disabled={busy} onChange={(event) => setDissolving(event.target.value)} rows={5} placeholder="ACC000000002002" /></label></div>
      <button className="secondary" disabled={busy} onClick={() => void chooseFile()}>Import same-row pairs from CSV or Excel</button>
      {importInfo && <div className="import-box"><strong>{importInfo.path}</strong><div className="form-grid"><label>Worksheet<select value={importSheet} onChange={(event) => void changeSheet(event.target.value)}>{importInfo.sheets.map((sheet) => <option key={sheet}>{sheet}</option>)}</select></label><label>Retained ID column<select value={retainColumn} onChange={(event) => setRetainColumn(Number(event.target.value))}>{importInfo.columns.map((column, index) => <option value={index} key={index}>{column || `Column ${index + 1}`}</option>)}</select></label><label>Dissolving ID column<select value={dissolveColumn} onChange={(event) => setDissolveColumn(Number(event.target.value))}>{importInfo.columns.map((column, index) => <option value={index} key={index}>{column || `Column ${index + 1}`}</option>)}</select></label></div><button className="secondary" disabled={importInfo.columns.length < 2 || retainColumn === dissolveColumn} onClick={() => void importPairs()}>Use these pairs</button></div>}
      <div className="lookup-actions"><div className="mode-help">Synthetic 15- or 18-character IDs only. Blank, duplicate, missing, and self-merge pairs are reported.</div>
        {busy ? <button className="secondary" disabled={stopping} onClick={() => void stop()}>{stopping ? 'Stopping…' : 'Stop'}</button> : <button className="primary" onClick={() => void run()}>Run checklist</button>}</div>
    </section>
    {busy && <div className="progress-panel"><div><strong>Checking pair {progress.current} of {progress.total || '…'}</strong><span>{seconds}s elapsed</span></div><progress value={progress.current} max={progress.total || 1} /></div>}
    {error && <div className="error" role="alert">{error}</div>}{message && <div className="notice" role="status">{message}</div>}
    {results.length > 0 && <section className="results">
      <div className="results-heading"><h2>Batch results</h2><button className="secondary" disabled={busy} onClick={() => void exportResults()}>Export all results</button></div>
      <div className="summary-grid merge-summary"><div><strong>{results.length}</strong><span>Pairs</span></div><div><strong>{summary.ready}</strong><span>Ready to Merge</span></div><div><strong>{summary.review}</strong><span>Manual Review</span></div><div><strong>{summary.escalate}</strong><span>Escalate</span></div><div><strong>{summary.unprocessed}</strong><span>Not processed</span></div></div>
      <label className="search-label">Search results<input value={search} onChange={(event) => {setSearch(event.target.value); setPage(0)}} placeholder="Name, ID, or verdict" /></label>
      <div className="table-wrap"><table><thead><tr><th>Retain</th><th>Direction</th><th>Dissolve</th><th>Verdict</th><th>Findings</th><th>Review board</th></tr></thead><tbody>
        {filtered.slice(page * 25, page * 25 + 25).map(({result, index}) => <tr key={`${result.retain_id}-${result.dissolve_id}`} className={selectedIndex === index ? 'selected-row' : ''} onClick={() => setSelectedIndex(index)}>
          <td>{result.retain_name || result.retain_id}<small>{result.retain_id}</small></td><td>←</td><td>{result.dissolve_name || result.dissolve_id}<small>{result.dissolve_id}</small></td><td><span className={`verdict ${result.verdict.toLowerCase().replaceAll(' ', '-')}`}>{result.verdict}</span></td><td>{result.checks.filter((check) => check.status !== 'Pass').length}</td><td>{['Manual Review', 'Escalate'].includes(result.verdict) && <button className="secondary compact" onClick={(event) => {event.stopPropagation(); openBoardForm(result)}}>Add this pair to Monday board</button>}</td></tr>)}
      </tbody></table></div><div className="pager"><span>{filtered.length} matching pair(s)</span><button className="secondary compact" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button><button className="secondary compact" disabled={(page + 1) * 25 >= filtered.length} onClick={() => setPage(page + 1)}>Next</button></div>
    </section>}
    {selected && <section className="results merge-details"><div className="results-heading"><h2>{selected.retain_name || selected.retain_id} ← {selected.dissolve_name || selected.dissolve_id}</h2><span className={`verdict ${selected.verdict.toLowerCase().replaceAll(' ', '-')}`}>{selected.verdict}</span></div>
      <p className="detail-ids">{selected.retain_id} ← {selected.dissolve_id}</p>{selected.error && <div className="error">{selected.error}</div>}
      {['Manual Review', 'Escalate'].includes(selected.verdict) && <button className="secondary compact" onClick={() => openBoardForm(selected)}>Add this pair to Monday board</button>}
      {selected.checks.length ? <div className="check-list">{selected.checks.map((check) => <details key={check.number} open={check.status !== 'Pass'}><summary><span>{String(check.number).padStart(2, '0')} · {check.name}</span><span className={`check-status ${check.status.toLowerCase()}`}>{check.status}</span></summary><p>{check.summary}</p>{check.evidence.length > 0 && <pre>{JSON.stringify(check.evidence, null, 2)}</pre>}</details>)}</div> : <p>No checks were completed for this pair.</p>}
      <div className="review-panel"><label><input type="checkbox" checked={reviewed} onChange={(event) => setReviewed(event.target.checked)} /> Reviewed</label><label>Review notes<textarea rows={3} value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Record a local training decision or follow-up…" /></label><button className="secondary" onClick={() => void saveReview()}>Save review</button></div>
    </section>}
    {boardTarget && <div className="board-overlay" role="presentation"><div className="board-dialog" role="dialog" aria-modal="true" aria-label="Add pair to local review board">
      <h2>Add this pair to Monday board</h2><p>{boardTarget.retain_name} ← {boardTarget.dissolve_name}</p>
      {error && <div className="error" role="alert">{error}</div>}
      <label>Request Type<input className="text-input" value={requestType} maxLength={500} autoFocus onChange={(event) => setRequestType(event.target.value)} placeholder="Describe why review is needed" /></label>
      <label>Training failure simulation<select value={failureMode} onChange={(event) => setFailureMode(event.target.value as BoardFailureMode)}><option value="none">Normal attempt</option><option value="interrupted">Interrupted upload</option><option value="attachment_failure">Attachment failure</option></select></label>
      <p className="health-help">This creates a local training item and an unsent owner draft. It never contacts Monday.com or sends email.</p>
      <div className="lookup-actions"><button className="secondary compact" disabled={boardBusy} onClick={() => setBoardTarget(null)}>Cancel</button><button className="primary" disabled={boardBusy || !requestType.trim()} onClick={() => void addToBoard()}>{boardBusy ? 'Adding…' : 'Add review item'}</button></div>
    </div></div>}
  </div>
}
