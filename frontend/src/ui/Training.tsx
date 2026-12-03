import { useEffect, useMemo, useState } from 'react'
import { resetTrainingData, revealTraining, submitTraining, trainerView, trainingCatalog, trainingProgress,
  type TrainerView, type TrainingAnswer, type TrainingAttempt, type TrainingProgress, type TrainingScenario } from '../bridge'

const emptyProgress: TrainingProgress = {by_scenario: {}, attempts: 0, completed: 0, by_tool: {}, history: [], revealed: []}

export default function Training({visible, onOpenTool, onResetComplete, onResetState}: {
  visible: boolean; onOpenTool: (scenario: TrainingScenario) => void;
  onResetComplete: () => void; onResetState: (busy: boolean) => void
}) {
  const [catalog, setCatalog] = useState<TrainingScenario[]>([])
  const [progress, setProgress] = useState<TrainingProgress>(emptyProgress)
  const [trainer, setTrainer] = useState<TrainerView | null>(null)
  const [view, setView] = useState<'practice' | 'trainer'>('practice')
  const [tool, setTool] = useState('All tools')
  const [difficulty, setDifficulty] = useState('All levels')
  const [family, setFamily] = useState('All families')
  const [objective, setObjective] = useState('All objectives')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(0)
  const [historyPage, setHistoryPage] = useState(0)
  const [selectedId, setSelectedId] = useState('')
  const [decision, setDecision] = useState('')
  const [evidenceNotes, setEvidenceNotes] = useState('')
  const [attempt, setAttempt] = useState<TrainingAttempt | null>(null)
  const [answer, setAnswer] = useState<TrainingAnswer | null>(null)
  const [busy, setBusy] = useState(false)
  const [resetConfirm, setResetConfirm] = useState(false)
  const [resetProgress, setResetProgress] = useState(false)
  const [acknowledged, setAcknowledged] = useState(false)
  const [resetMessage, setResetMessage] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => { if (!visible) return
    Promise.all([trainingCatalog(), trainingProgress()]).then(([scenarios, state]) => {
      setCatalog(scenarios); setProgress(state)
    }).catch((cause) => setError((cause as Error).message))
  }, [visible])

  const tools = useMemo(() => [...new Set(catalog.map((item) => item.tool))].sort(), [catalog])
  const families = useMemo(() => [...new Set(catalog.filter((item) => tool === 'All tools' || item.tool === tool).map((item) => item.family))].sort(), [catalog, tool])
  const objectives = useMemo(() => [...new Set(catalog.filter((item) => tool === 'All tools' || item.tool === tool).map((item) => item.objective))].sort(), [catalog, tool])
  const filtered = useMemo(() => catalog.filter((item) =>
    (tool === 'All tools' || item.tool === tool) && (difficulty === 'All levels' || item.difficulty === difficulty) &&
    (family === 'All families' || item.family === family) && (objective === 'All objectives' || item.objective === objective) &&
    `${item.id} ${item.tool} ${item.family} ${item.task}`.toLowerCase().includes(search.toLowerCase())),
    [catalog, tool, difficulty, family, objective, search])
  const selected = catalog.find((item) => item.id === selectedId)
  const shown = filtered.slice(page * 25, page * 25 + 25)

  function select(scenarioId: string) {
    setSelectedId(scenarioId); setDecision(''); setEvidenceNotes(''); setAttempt(null); setAnswer(null); setError('')
  }
  function changeTool(value: string) {setTool(value); setFamily('All families'); setObjective('All objectives'); setPage(0)}
  async function submit() {
    if (!selected) return
    setBusy(true); setError('')
    try {
      const submitted = await submitTraining(selected.id, decision, evidenceNotes)
      setAttempt(submitted); setAnswer(null)
      setProgress(await trainingProgress())
      if (view === 'trainer') setTrainer(await trainerView())
      setMessage(submitted.correct ? 'Submitted. Your decision is correct. Reveal the answer key to review the evidence.' :
        'Submitted. Review the answer key to see the decisive evidence, then retry if you wish.')
    } catch (cause) { setError((cause as Error).message) }
    finally { setBusy(false) }
  }
  async function reveal() {
    if (!selected) return
    setBusy(true); setError('')
    try { setAnswer(await revealTraining(selected.id)); setProgress(await trainingProgress()); if (view === 'trainer') setTrainer(await trainerView()) }
    catch (cause) { setError((cause as Error).message) }
    finally { setBusy(false) }
  }
  async function openTrainer() {
    setView('trainer'); setError('')
    try { setTrainer(await trainerView()) }
    catch (cause) { setError((cause as Error).message) }
  }
  function retry() {
    setDecision(''); setEvidenceNotes(''); setAttempt(null); setAnswer(null); setMessage('Choose an outcome and run the tool again.')
    if (selected) onOpenTool({...selected})
  }
  async function confirmReset() {
    setBusy(true); onResetState(true); setError(''); setMessage(''); setResetMessage('Starting reset…')
    try {
      await resetTrainingData(resetProgress, setResetMessage)
      setCatalog(await trainingCatalog()); setProgress(await trainingProgress()); setTrainer(null)
      setSelectedId(''); setAnswer(null); setAttempt(null); setView('practice')
      setTool('All tools'); setDifficulty('All levels'); setFamily('All families'); setObjective('All objectives')
      setSearch(''); setPage(0); setHistoryPage(0); setDecision(''); setEvidenceNotes('')
      setResetConfirm(false); setAcknowledged(false)
      setResetProgress(false)
      onResetComplete()
      setMessage(`Training data restored. ${resetProgress ? 'Training progress cleared.' : 'Training progress kept.'}`)
    } catch (cause) { setError((cause as Error).message) }
    finally { setBusy(false); onResetState(false) }
  }

  return <section hidden={!visible}>
    <div className="eyebrow">LOCAL PRACTICE · GUIDED EXERCISES</div><h1>Training Center</h1>
    <p className="intro">Practice with fictional records in the actual analysis tools. Submit your decision before revealing an answer key.</p>
    <div className="training-toolbar"><button className={view === 'practice' ? 'active' : ''} onClick={() => setView('practice')}>Practice</button>
      <button className={view === 'trainer' ? 'active' : ''} onClick={() => void openTrainer()}>Trainer view</button>
      <button className="secondary compact" disabled={busy} onClick={() => {setResetConfirm(true); setAcknowledged(false)}}>Reset training data</button></div>
    {error && <div className="error" role="alert">{error}</div>}{message && <div className="data-status" role="status">{message}</div>}
    <div className="summary-grid training-summary"><div><strong>{catalog.length}</strong><span>Exercises</span></div>
      <div><strong>{progress.completed}</strong><span>Completed</span></div><div><strong>{progress.attempts}</strong><span>Attempts</span></div>
      <div><strong>{tools.length}</strong><span>Tools</span></div><div><strong>{progress.revealed.length}</strong><span>Answers revealed</span></div></div>
    <section className="results"><h2>{view === 'trainer' ? 'Trainer scenario catalog' : 'Choose an exercise'}</h2>
      <div className="training-filters"><label>Tool<select value={tool} onChange={(event) => changeTool(event.target.value)}><option>All tools</option>{tools.map((value) => <option key={value}>{value}</option>)}</select></label>
        <label>Difficulty<select value={difficulty} onChange={(event) => {setDifficulty(event.target.value); setPage(0)}}><option>All levels</option><option>Beginner</option><option>Intermediate</option><option>Advanced</option></select></label>
        <label>Scenario family<select value={family} onChange={(event) => {setFamily(event.target.value); setPage(0)}}><option>All families</option>{families.map((value) => <option key={value}>{value}</option>)}</select></label>
        <label>Learning objective<select value={objective} onChange={(event) => {setObjective(event.target.value); setPage(0)}}><option>All objectives</option>{objectives.map((value) => <option key={value}>{value}</option>)}</select></label>
        <label>Search<input className="text-input" value={search} onChange={(event) => {setSearch(event.target.value); setPage(0)}} placeholder="ID or task" /></label></div>
      <p className="health-help">{filtered.length} matching exercises · 500 scenarios per tool</p>
      <div className="table-wrap"><table><thead><tr><th>Scenario</th><th>Tool</th><th>Difficulty</th><th>Family</th><th>Objective</th><th>Progress</th>{view === 'trainer' && <th>Expected outcome</th>}</tr></thead><tbody>
        {shown.map((item) => <tr key={item.id} className={selectedId === item.id ? 'selected-row' : ''} onClick={() => select(item.id)}><td>{item.id}</td><td>{item.tool}</td><td>{item.difficulty}</td><td>{item.family.replaceAll('_', ' ')}</td><td>{item.objective}</td><td>{progress.by_scenario[item.id]?.completed ? 'Completed' : progress.by_scenario[item.id]?.attempts ? 'Attempted' : 'Not started'}</td>
          {view === 'trainer' && <td>{trainer?.scenarios.find((scenario) => scenario.id === item.id)?.expected_result ?? '…'}</td>}</tr>)}</tbody></table></div>
      <div className="pager"><span>{page * 25 + (filtered.length ? 1 : 0)}–{Math.min((page + 1) * 25, filtered.length)} of {filtered.length}</span>
        <button className="secondary compact" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button><button className="secondary compact" disabled={(page + 1) * 25 >= filtered.length} onClick={() => setPage(page + 1)}>Next</button></div>
    </section>
    {selected && <section className="results training-exercise"><div className="results-heading"><h2>{selected.id} · {selected.tool}</h2><span className="verdict">{selected.difficulty}</span></div>
      <p><strong>Learning objective:</strong> {selected.objective}</p><p>{selected.task}</p>
      <p className="detail-ids">Supplied ID(s): {selected.input_ids.join(' · ')}</p>
      <button className="primary" disabled={busy} onClick={() => onOpenTool({...selected})}>Open actual tool with these IDs</button>
      <div className="training-submit"><h3>Submit your decision</h3><p>Run the tool, review its findings, then return here to submit.</p>
        <label>Outcome<select value={decision} onChange={(event) => setDecision(event.target.value)}><option value="">Choose an outcome</option>{selected.decisions.map((value) => <option key={value}>{value}</option>)}</select></label>
        <label>Evidence you noticed<textarea rows={3} value={evidenceNotes} onChange={(event) => setEvidenceNotes(event.target.value)} placeholder="Record the checks or clues that support your decision" /></label>
        <div className="training-actions"><button className="secondary compact" disabled={!decision || busy} onClick={() => void submit()}>Submit exercise</button>
          <button className="secondary compact" disabled={busy || !(attempt || progress.by_scenario[selected.id]?.attempts)} onClick={() => void reveal()}>Reveal answer key</button>
          <button className="secondary compact" disabled={busy} onClick={retry}>Retry</button></div>
        {attempt && <p className={attempt.correct ? 'training-correct' : 'training-incorrect'}>{attempt.correct ? 'Correct decision' : 'Decision needs review'} · Attempt #{progress.by_scenario[selected.id]?.attempts ?? 1}</p>}
      </div>
      {answer && <div className="training-answer"><h3>Answer key · {answer.expected_result}</h3>
        <p>{answer.explanation}</p><p><strong>Why this outcome:</strong> {answer.why_review}</p>
        <p><strong>Relevant evidence:</strong> {Object.entries(answer.relevant_evidence).map(([key, value]) => `${key.replaceAll('_', ' ')}: ${value}`).join(' · ')}</p>
        <p><strong>Applied rules:</strong> {answer.applied_rules.map((rule) => rule.replaceAll('_', ' ')).join(', ')}</p>
        <p><strong>Incorrect alternatives:</strong> {answer.incorrect_alternatives.join(', ')}</p>
        <p><strong>Experienced reviewer:</strong> {answer.experienced_reviewer_note}</p>
        <p><strong>Evidence to revisit:</strong> {answer.missed_evidence.length ? answer.missed_evidence.map((rule) => rule.replaceAll('_', ' ')).join(', ') : 'Your notes mention the applied rule.'}</p></div>}
    </section>}
    {view === 'trainer' && trainer && <section className="results"><h2>Trainer overview</h2><div className="training-coverage">{tools.map((name) => <div key={name}><h3>{name}</h3><p>{trainer.counts[name]} exercises · {trainer.progress.by_tool[name]?.completed ?? 0} completed</p><p>Rule coverage: {trainer.rule_coverage[name]?.map((rule) => rule.replaceAll('_', ' ')).join(', ')}</p></div>)}</div>
      <h3>Completion history</h3><div className="table-wrap"><table><thead><tr><th>Scenario</th><th>Tool</th><th>Decision</th><th>Correct</th><th>Submitted</th></tr></thead><tbody>{trainer.progress.history.slice(historyPage * 25, historyPage * 25 + 25).map((item) => <tr key={item.id}><td>{item.scenario_id}</td><td>{item.tool}</td><td>{item.decision}</td><td>{item.correct ? 'Yes' : 'No'}</td><td>{item.created_at}</td></tr>)}</tbody></table></div>
      <div className="pager"><span>{trainer.progress.history.length} attempts</span><button className="secondary compact" disabled={!historyPage} onClick={() => setHistoryPage(historyPage - 1)}>Previous</button><button className="secondary compact" disabled={(historyPage + 1) * 25 >= trainer.progress.history.length} onClick={() => setHistoryPage(historyPage + 1)}>Next</button></div></section>}
    {resetConfirm && <div className="board-overlay" role="presentation"><div className="board-dialog" role="dialog" aria-modal="true" aria-label="Confirm training reset">
      <h2>Reset training data</h2><p>This recreates the fictional database, workbook, scenario catalog, and answer keys. It clears analysis history, reviews, board items and attachments, indexes, and the local matcher model.</p>
      <label><input type="checkbox" checked={resetProgress} disabled={busy} onChange={(event) => setResetProgress(event.target.checked)} /> Also clear training progress and attempts</label>
      <label><input type="checkbox" checked={acknowledged} disabled={busy} onChange={(event) => setAcknowledged(event.target.checked)} /> I understand this resets local training work</label>
      {resetMessage && <p role="status">{resetMessage}</p>}{error && <div className="error" role="alert">{error}</div>}
      <div className="lookup-actions"><button className="secondary compact" disabled={busy} onClick={() => setResetConfirm(false)}>Cancel</button>
        <button className="primary" disabled={!acknowledged || busy} onClick={() => void confirmReset()}>{busy ? 'Resetting…' : 'Reset training data'}</button></div>
    </div></div>}
  </section>
}
