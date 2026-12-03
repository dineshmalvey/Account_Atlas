import { useEffect, useMemo, useState } from 'react'
import { chooseLookupFile, describeObject, exportMatcher, getMatcherReview, normalizedMatcherPreview, previewMatcherFile, saveMatcherReview, startMatcher, stopMatcher, trainMatcher, verifyMatcherCandidate, type MatcherCandidate, type MatcherFilePreview, type MatcherInput, type MatcherResult, type MatcherTrainingReport, type Source, type TrainingScenario } from '../bridge'

const fields = [
  ['id', 'Account ID'], ['name', 'Account Name'], ['billing_street', 'Billing Street'],
  ['billing_city', 'Billing City'], ['billing_state', 'Billing State'], ['billing_zip', 'Billing ZIP'],
  ['website', 'Website'], ['phone', 'Phone'], ['email', 'Email'], ['reported_npi', 'NPI'],
] as const
const defaultFields = ['name', 'billing_street', 'billing_city', 'billing_state', 'billing_zip', 'website']

export default function Matcher({ source, visible, exercise }: {source: Source; visible: boolean; exercise?: TrainingScenario | null}) {
  const [mode, setMode] = useState<'compare' | 'within'>('compare')
  const [incomingType, setIncomingType] = useState<'training_ids' | 'file'>('training_ids')
  const [referenceType, setReferenceType] = useState<'training' | 'file'>('training')
  const [incomingIds, setIncomingIds] = useState('')
  const [incomingFile, setIncomingFile] = useState<MatcherFilePreview | null>(null)
  const [referenceFile, setReferenceFile] = useState<MatcherFilePreview | null>(null)
  const [incomingMapping, setIncomingMapping] = useState<Record<string, string>>({})
  const [referenceMapping, setReferenceMapping] = useState<Record<string, string>>({})
  const [matchingMode, setMatchingMode] = useState<'basic' | 'detailed'>('detailed')
  const [selectedFields, setSelectedFields] = useState<string[]>(defaultFields)
  const [accountFields, setAccountFields] = useState<{name: string; label: string}[]>([])
  const [additionalFields, setAdditionalFields] = useState<string[]>(['account_type'])
  const [results, setResults] = useState<MatcherResult[]>([])
  const [runSource, setRunSource] = useState<Source>('api')
  const [busy, setBusy] = useState(false)
  const [stopping, setStopping] = useState(false)
  const [progress, setProgress] = useState({current: 0, total: 0})
  const [activity, setActivity] = useState('')
  const [seconds, setSeconds] = useState(0)
  const [selectedIndex, setSelectedIndex] = useState(0)
  const [candidateIndex, setCandidateIndex] = useState(0)
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(0)
  const [decision, setDecision] = useState('')
  const [notes, setNotes] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [trainingBusy, setTrainingBusy] = useState(false)
  const [verificationBusy, setVerificationBusy] = useState(false)
  const [trainingReport, setTrainingReport] = useState<MatcherTrainingReport | null>(null)
  useEffect(() => {
    if (!exercise || exercise.route !== 'matcher') return
    setMode('compare'); setIncomingType('training_ids'); setReferenceType('training')
    setIncomingIds(exercise.input_ids.join('\n')); setMatchingMode('detailed'); setResults([])
    setSelectedIndex(0); setError(''); setMessage('')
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
    `${result.incoming.id ?? ''} ${result.incoming.name ?? ''} ${result.best_match?.account.name ?? ''} ${result.confidence}`
      .toLowerCase().includes(search.toLowerCase())), [results, search])
  const selected = results[selectedIndex]
  const candidates = selected ? [...selected.top3_candidates, ...selected.rejected_candidates] : []
  const candidate: MatcherCandidate | undefined = candidates[candidateIndex]
  const incomingKey = selected ? (selected.incoming.id || `${selected.incoming.__source_file ?? 'row'}#${selected.incoming.__row_number ?? selected.position}`) : ''
  const candidateKey = candidate ? (candidate.account.id || `${candidate.account.__source_file ?? 'row'}#${candidate.account.__row_number ?? candidateIndex}`) : ''
  const counts = useMemo(() => ({
    high: results.filter((result) => result.confidence === 'High').length,
    medium: results.filter((result) => result.confidence === 'Medium / Review needed').length,
    noMatch: results.filter((result) => result.confidence === 'No Match').length,
    unprocessed: results.filter((result) => result.confidence === 'Not processed').length,
  }), [results])

  useEffect(() => {
    if (!incomingKey || !candidateKey) {setDecision(''); setNotes(''); return}
    getMatcherReview(incomingKey, candidateKey)
      .then((review) => {setDecision(review.decision); setNotes(review.notes)})
      .catch((cause) => setError(cause.message))
  }, [incomingKey, candidateKey])

  async function chooseFile(which: 'incoming' | 'reference') {
    setError('')
    try {
      const selected = await chooseLookupFile()
      if (selected.cancelled || !selected.path) return
      const preview = await previewMatcherFile(selected.path, selected.sheets?.[0] ?? '')
      if (which === 'incoming') {setIncomingFile(preview); setIncomingMapping(preview.suggestedMapping)}
      else {setReferenceFile(preview); setReferenceMapping(preview.suggestedMapping)}
    } catch (cause) {setError((cause as Error).message)}
  }

  async function changeSheet(which: 'incoming' | 'reference', sheet: string) {
    const file = which === 'incoming' ? incomingFile : referenceFile
    if (!file) return
    try {
      const preview = await previewMatcherFile(file.path, sheet)
      if (which === 'incoming') {setIncomingFile(preview); setIncomingMapping(preview.suggestedMapping)}
      else {setReferenceFile(preview); setReferenceMapping(preview.suggestedMapping)}
    } catch (cause) {setError((cause as Error).message)}
  }

  async function run() {
    setError(''); setMessage(''); setResults([]); setBusy(true); setStopping(false)
    setProgress({current: 0, total: 0}); setActivity('Preparing sources…'); setSeconds(0)
    setSelectedIndex(0); setCandidateIndex(0); setPage(0)
    try {
      const incoming: MatcherInput = incomingType === 'training_ids'
        ? {type: 'training_ids', ids: incomingIds.split(/\r?\n/)}
        : incomingFile ? {type: 'file', path: incomingFile.path, sheet: incomingFile.sheet, mapping: incomingMapping}
          : (() => {throw new Error('Choose an incoming CSV or Excel file.')})()
      const reference = mode === 'within' || referenceType === 'training'
        ? {type: 'training' as const}
        : referenceFile ? {type: 'file' as const, path: referenceFile.path, sheet: referenceFile.sheet, mapping: referenceMapping}
          : (() => {throw new Error('Choose a reference CSV or Excel file.')})()
      const completed = await startMatcher({mode, incoming, reference, matchingMode, selectedFields},
        setActivity, (current, total, result) => {
          setProgress({current, total})
          setResults((existing) => [...existing, result])
        })
      setResults(completed.results); setRunSource(completed.source)
      setMessage(`Matched ${completed.results.length} incoming record(s).`)
    } catch (cause) {setError((cause as Error).message)}
    finally {setBusy(false); setStopping(false)}
  }

  async function stop() {
    try {await stopMatcher(); setStopping(true); setMessage('Stopping after the current record…')}
    catch (cause) {setError((cause as Error).message)}
  }

  async function saveReview() {
    if (!candidate) return
    try {
      await saveMatcherReview(incomingKey, candidateKey, decision || 'Skip', notes)
      if (candidateIndex === 0) setResults((existing) => existing.map((result, index) =>
        index === selectedIndex ? {...result, reviewer_decision: decision || 'Skip', reviewer_notes: notes} : result))
      setMessage('Reviewer decision saved locally.')
    } catch (cause) {setError((cause as Error).message)}
  }

  async function verifySelected() {
    if (!selected || !candidate) return
    const rowIndex = selectedIndex
    const choiceIndex = candidateIndex
    setVerificationBusy(true); setError('')
    try {
      const verification = await verifyMatcherCandidate(selected.incoming, candidate)
      setResults((existing) => existing.map((result, index) => {
        if (index !== rowIndex) return result
        if (choiceIndex < result.top3_candidates.length) {
          const top3 = [...result.top3_candidates]
          top3[choiceIndex] = {...top3[choiceIndex], verification}
          return {...result, top3_candidates: top3,
            best_match: choiceIndex === 0 ? top3[0] : result.best_match}
        }
        const rejectedIndex = choiceIndex - result.top3_candidates.length
        const rejected = [...result.rejected_candidates]
        rejected[rejectedIndex] = {...rejected[rejectedIndex], verification}
        return {...result, rejected_candidates: rejected}
      }))
    } catch (cause) {setError((cause as Error).message)}
    finally {setVerificationBusy(false)}
  }

  async function exportResults() {
    if (!results.length || busy) return
    try {
      const saved = await exportMatcher(results, runSource, incomingMapping, referenceMapping, additionalFields)
      if (saved.path) setMessage(`Exported ${saved.incoming} incoming rows to ${saved.path}`)
    } catch (cause) {setError((cause as Error).message)}
  }

  async function trainLocalModel() {
    setTrainingBusy(true); setError(''); setMessage('Training local model from synthetic labels and saved reviews…')
    try {
      const report = await trainMatcher()
      setTrainingReport(report)
      setMessage(`Local model trained on ${report.samples} labeled pairs. Held-out accuracy: ${Math.round(report.held_out_test.accuracy * 100)}%.`)
    } catch (cause) {setError((cause as Error).message)}
    finally {setTrainingBusy(false)}
  }

  return <div hidden={!visible}>
    <div className="eyebrow">TOOL 01 / 05 · DUPLICATE DETECTION</div><h1>Account Matcher</h1>
    <p className="intro">Find possible duplicate Accounts using independent identity and location evidence. Hard contradictions always disqualify a pair.</p>
    <div className="data-status"><span className="status-dot" /> {source === 'api' ? 'Training API ready — Simulated' : 'Training Excel file'}<span>Review every suggested match before acting</span></div>
    <section className="lookup-panel"><h2>1 · Choose data</h2><div className="form-grid"><label>Workflow<select value={mode} disabled={busy} onChange={(event) => setMode(event.target.value as 'compare' | 'within')}><option value="compare">Compare incoming with reference</option><option value="within">Match within same file</option></select></label><label>Incoming source<select value={incomingType} disabled={busy} onChange={(event) => setIncomingType(event.target.value as 'training_ids' | 'file')}><option value="training_ids">Training Account IDs</option><option value="file">CSV or Excel file</option></select></label></div>
      {incomingType === 'training_ids' ? <label className="input-label matcher-ids">Incoming Account IDs <span>One synthetic ID per line</span><textarea rows={4} value={incomingIds} disabled={busy} onChange={(event) => setIncomingIds(event.target.value)} placeholder="ACC000000000001" /></label> : <FileMapper title="Incoming file" file={incomingFile} mapping={incomingMapping} onChoose={() => void chooseFile('incoming')} onSheet={(sheet) => void changeSheet('incoming', sheet)} onMapping={setIncomingMapping} />}
      {mode === 'compare' && <div className="reference-block"><label>Reference source<select value={referenceType} disabled={busy} onChange={(event) => setReferenceType(event.target.value as 'training' | 'file')}><option value="training">Selected Training API / Excel universe</option><option value="file">Separate CSV or Excel file</option></select></label>{referenceType === 'file' && <FileMapper title="Reference file" file={referenceFile} mapping={referenceMapping} onChoose={() => void chooseFile('reference')} onSheet={(sheet) => void changeSheet('reference', sheet)} onMapping={setReferenceMapping} />}</div>}
    </section>
    <section className="lookup-panel"><h2>2 · Configure matching</h2><div className="form-grid"><label>Matching method<select value={matchingMode} disabled={busy} onChange={(event) => setMatchingMode(event.target.value as 'basic' | 'detailed')}><option value="detailed">Detailed evidence matching</option><option value="basic">Exact normalized keys</option></select></label><div className="mode-help">Selected fields guide matching. State, city, ZIP, domain, and physical-address conflicts are always checked.</div></div>
      <div className="field-choice"><strong>Fields to use</strong><div>{fields.map(([key, label]) => <label key={key}><input type="checkbox" checked={selectedFields.includes(key)} onChange={(event) => setSelectedFields(event.target.checked ? [...selectedFields, key] : selectedFields.filter((field) => field !== key))} />{label}</label>)}</div></div>
      <div className="lookup-actions"><span className="mode-help">Loading or previewing files does not start analysis.</span>{busy ? <button className="secondary" disabled={stopping} onClick={() => void stop()}>{stopping ? 'Stopping…' : 'Stop'}</button> : <button className="primary" onClick={() => void run()}>Run matching</button>}</div>
      <div className="model-training"><button className="secondary compact" disabled={trainingBusy} onClick={() => void trainLocalModel()}>{trainingBusy ? 'Training local model…' : 'Train from saved reviews'}</button><span>Uses synthetic labels and local reviews. Model suggestions never override hard conflicts.</span>{trainingReport && <p>Train {trainingReport.train.samples} · Validation {trainingReport.validation.samples} ({Math.round(trainingReport.validation.accuracy * 100)}%) · Held-out {trainingReport.held_out_test.samples} ({Math.round(trainingReport.held_out_test.accuracy * 100)}%)</p>}</div>
    </section>
    {busy && <div className="progress-panel"><div><strong>{activity || `Matching ${progress.current} of ${progress.total || '…'}`}</strong><span>{progress.current}/{progress.total || '…'} · {seconds}s</span></div><progress value={progress.current} max={progress.total || 1} /></div>}
    {error && <div className="error" role="alert">{error}</div>}{message && <div className="notice" role="status">{message}</div>}
    {results.length > 0 && <section className="results"><div className="results-heading"><h2>3 · Review results</h2><button className="secondary" disabled={busy} onClick={() => void exportResults()}>Export all results</button></div>
      <div className="summary-grid"><div><strong>{results.length}</strong><span>Incoming</span></div><div><strong>{counts.high}</strong><span>High</span></div><div><strong>{counts.medium}</strong><span>Medium / Review</span></div><div><strong>{counts.noMatch}</strong><span>No Match</span></div><div><strong>{counts.unprocessed}</strong><span>Not processed</span></div></div>
      <details className="extra-fields"><summary>Additional Account fields for Excel export</summary><div className="field-choice"><div>{accountFields.map((field) => <label key={field.name}><input type="checkbox" checked={additionalFields.includes(field.name)} onChange={(event) => setAdditionalFields(event.target.checked ? [...additionalFields, field.name] : additionalFields.filter((name) => name !== field.name))} />{field.label}</label>)}</div></div></details>
      <label className="search-label">Search results<input value={search} onChange={(event) => {setSearch(event.target.value); setPage(0)}} placeholder="Incoming name, ID, candidate, or confidence" /></label>
      <div className="table-wrap"><table><thead><tr><th>Incoming</th><th>Best candidate</th><th>Confidence</th><th>Score</th><th>Viable candidates</th></tr></thead><tbody>{filtered.slice(page * 25, page * 25 + 25).map(({result, index}) => <tr key={result.position} className={selectedIndex === index ? 'selected-row' : ''} onClick={() => {setSelectedIndex(index); setCandidateIndex(0)}}><td>{result.incoming.name || result.incoming.id || `Row ${result.position}`}<small>{result.incoming.id || `Row ${result.position}`}</small></td><td>{result.best_match?.account.name || '—'}<small>{result.best_match?.account.id || ''}</small></td><td><span className={`verdict ${result.confidence.toLowerCase().replaceAll(' ', '-').replaceAll('/', '')}`}>{result.confidence}</span></td><td>{result.best_match?.score ?? '—'}</td><td>{result.top3_candidates.length}</td></tr>)}</tbody></table></div>
      <div className="pager"><span>{filtered.length} matching input(s)</span><button className="secondary compact" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button><button className="secondary compact" disabled={(page + 1) * 25 >= filtered.length} onClick={() => setPage(page + 1)}>Next</button></div>
    </section>}
    {selected && <section className="results matcher-detail"><div className="results-heading"><h2>{selected.incoming.name || selected.incoming.id || `Incoming row ${selected.position}`}</h2><span className={`verdict ${selected.confidence.toLowerCase().replaceAll(' ', '-')}`}>{selected.confidence}</span></div>
      <p className="detail-ids">Incoming {selected.incoming.id || `row ${selected.position}`} · Best candidate {selected.best_match?.account.id || 'none'}</p>
      <div className="candidate-tabs">{selected.top3_candidates.map((item, index) => <button key={`viable-${index}`} className={candidateIndex === index ? 'active' : ''} onClick={() => setCandidateIndex(index)}>{index + 1}. {item.account.name || item.account.id} · {item.confidence}</button>)}{selected.rejected_candidates.map((item, index) => <button key={`rejected-${index}`} className={candidateIndex === selected.top3_candidates.length + index ? 'active' : ''} onClick={() => setCandidateIndex(selected.top3_candidates.length + index)}>Rejected: {item.account.name || item.account.id}</button>)}</div>
      {candidate ? <><div className="comparison"><div><h3>Incoming</h3>{fields.map(([key, label]) => <p key={key}><span>{label}</span><strong>{selected.incoming[key] || '—'}</strong></p>)}</div><div><h3>Candidate</h3>{fields.map(([key, label]) => <p key={key}><span>{label}</span><strong>{candidate.account[key] || '—'}</strong></p>)}</div></div>
        <h3>Evidence scores</h3><div className="score-grid">{Object.entries(candidate.scores).map(([key, value]) => <div key={key}><span>{key.replaceAll('_', ' ')}</span><strong>{value ?? 'N/A'}</strong></div>)}</div>
        <p className="matcher-explanation">{candidate.explanation}</p><p>Matching path: <strong>{candidate.matching_path || 'None'}</strong></p>
        <div className="model-training"><button className="secondary compact" disabled={verificationBusy} onClick={() => void verifySelected()}>{verificationBusy ? 'Checking local evidence…' : 'Run local verification'}</button><span>TRAINING simulation · fictional NPI registry and .invalid website comparison · does not change confidence.</span></div>
        {candidate.verification && <div className="notice" role="status"><strong>Simulated NPI: {candidate.verification.npi.status}</strong><p>{candidate.verification.npi.evidence}</p><strong>Simulated website: {candidate.verification.website.status}</strong><p>{candidate.verification.website.evidence}</p><p>{candidate.verification.explanation}</p></div>}
        {candidateIndex === 0 && selected.model_suggestion && <p className="model-advice">Local model: {selected.model_suggestion.suggestion} ({Math.round(selected.model_suggestion.probability * 100)}% probability). {selected.model_suggestion.note}</p>}
        {candidate.hard_conflicts.length > 0 && <div className="error">Hard conflicts: {candidate.hard_conflicts.join('; ')}</div>}
        <div className="review-panel"><label>Reviewer decision<select value={decision} onChange={(event) => setDecision(event.target.value)}><option value="">Choose a decision</option><option>Not a match</option><option>Skip</option>{candidate.hard_conflicts.length === 0 && <option>Confirm match</option>}</select></label><label>Notes<textarea rows={3} value={notes} onChange={(event) => setNotes(event.target.value)} /></label><button className="secondary" onClick={() => void saveReview()}>Save decision</button></div>
      </> : <p>No viable candidate. The best-match export leaves matched Account fields blank.</p>}
    </section>}
  </div>
}

function FileMapper({title, file, mapping, onChoose, onSheet, onMapping}: {
  title: string; file: MatcherFilePreview | null; mapping: Record<string, string>;
  onChoose: () => void; onSheet: (sheet: string) => void; onMapping: (mapping: Record<string, string>) => void;
}) {
  const [normalized, setNormalized] = useState<{row: number; name: string; street: string; zip: string; domain: string}[]>([])
  const [error, setError] = useState('')
  useEffect(() => {setNormalized([])}, [file?.path, file?.sheet, mapping])
  async function showNormalized() {
    if (!file) return
    try {setNormalized(await normalizedMatcherPreview(file.path, file.sheet, mapping)); setError('')}
    catch (cause) {setError((cause as Error).message)}
  }
  return <div className="file-mapper"><div className="results-heading"><h3>{title}</h3><button className="secondary compact" onClick={onChoose}>{file ? 'Change file' : 'Choose CSV or Excel'}</button></div>
    {file && <><p>{file.path} · {file.rowCount} data rows</p><label>Worksheet<select value={file.sheet} onChange={(event) => onSheet(event.target.value)}>{file.sheets.map((sheet) => <option key={sheet}>{sheet}</option>)}</select></label>
      <h4>Map columns</h4><div className="mapping-grid">{fields.map(([key, label]) => <label key={key}>{label}<select value={mapping[key] ?? ''} onChange={(event) => onMapping({...mapping, [key]: event.target.value})}><option value="">Not mapped</option>{file.columns.map((column) => <option key={column} value={column}>{column}</option>)}</select></label>)}</div>
      <div className="table-wrap"><table><thead><tr>{file.columns.map((column) => <th key={column}>{column}</th>)}</tr></thead><tbody>{file.preview.map((row, index) => <tr key={index}>{file.columns.map((column, columnIndex) => <td key={column}>{row[columnIndex] || '—'}</td>)}</tr>)}</tbody></table></div>
      <button className="secondary compact" onClick={() => void showNormalized()}>Preview normalized values</button>{error && <div className="error">{error}</div>}
      {normalized.length > 0 && <div className="table-wrap"><table><thead><tr><th>Row</th><th>Name</th><th>Street</th><th>ZIP</th><th>Domain</th></tr></thead><tbody>{normalized.map((row) => <tr key={row.row}><td>{row.row}</td><td>{row.name}</td><td>{row.street}</td><td>{row.zip}</td><td>{row.domain}</td></tr>)}</tbody></table></div>}
    </>}
  </div>
}
