import { useEffect, useMemo, useState } from 'react'
import { boardItems, openBoardAccount, openBoardAttachment, retryBoardItem, saveBoardNotes,
  type BoardFailureMode, type BoardItem } from '../bridge'

export default function Board({visible}: {visible: boolean}) {
  const [items, setItems] = useState<BoardItem[]>([])
  const [selectedId, setSelectedId] = useState(0)
  const [notes, setNotes] = useState('')
  const [mode, setMode] = useState<BoardFailureMode>('none')
  const [busy, setBusy] = useState(false)
  const [search, setSearch] = useState('')
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const selected = items.find((item) => item.id === selectedId)
  const filtered = useMemo(() => items.filter((item) =>
    `${item['Retain account']} ${item['Dissolve Account']} ${item.Request_Type} ${item.Status} ${item.retry_status}`
      .toLowerCase().includes(search.toLowerCase())), [items, search])

  async function refresh() {
    try { setItems(await boardItems()); setError('') }
    catch (cause) { setError((cause as Error).message) }
  }
  useEffect(() => { if (visible) void refresh() }, [visible])
  useEffect(() => {
    const listener = () => { if (visible) void refresh() }
    window.addEventListener('atlas-board-updated', listener)
    return () => window.removeEventListener('atlas-board-updated', listener)
  }, [visible])
  useEffect(() => { setNotes(selected?.notes ?? '') }, [selectedId, selected?.notes])

  async function retry() {
    if (!selected) return
    setBusy(true); setError(''); setMessage('')
    try {
      const updated = await retryBoardItem(selected.id, mode)
      setItems((old) => old.map((item) => item.id === updated.id ? updated : item))
      setMessage(`Item #${updated.id}: ${updated.retry_status}${updated.last_error ? ` — ${updated.last_error}` : ''}`)
    } catch (cause) { setError((cause as Error).message) }
    finally { setBusy(false) }
  }
  async function saveNotes() {
    if (!selected) return
    try { const updated = await saveBoardNotes(selected.id, notes); setItems((old) => old.map((item) => item.id === updated.id ? updated : item)); setMessage('Board notes saved locally.') }
    catch (cause) { setError((cause as Error).message) }
  }
  async function openAttachment(kind: string) {
    if (!selected) return
    try { await openBoardAttachment(selected.id, kind) }
    catch (cause) { setError((cause as Error).message) }
  }
  async function openAccount(role: 'retain' | 'dissolve') {
    if (!selected) return
    try { await openBoardAccount(selected.id, role) }
    catch (cause) { setError((cause as Error).message) }
  }
  function draftClick(event: React.MouseEvent<HTMLDivElement>) {
    const anchor = (event.target as HTMLElement).closest('a')
    if (!anchor || !selected) return
    event.preventDefault()
    if (anchor.href === selected.Retain_Acc_URL) void openAccount('retain')
    else if (anchor.href === selected.Dissolve_Acc_URL) void openAccount('dissolve')
  }

  return <section hidden={!visible}>
    <div className="eyebrow">LOCAL WORKSPACE · SIMULATED MONDAY BOARD</div><h1>Training Review Board</h1>
    <p className="intro">Review fictional merge requests, checklist evidence, attachments, and unsent owner drafts. No Monday.com or email service is contacted.</p>
    {error && <div className="error" role="alert">{error}</div>}{message && <div className="data-status" role="status">{message}</div>}
    <section className="results"><div className="results-heading"><h2>Review items ({items.length})</h2><button className="secondary compact" onClick={() => void refresh()}>Refresh</button></div>
      <label className="search-label">Search items<input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Account, Request Type, or status" /></label>
      <div className="table-wrap"><table><thead><tr><th>Retain Account</th><th>Dissolve Account</th><th>Request Type</th><th>Status</th><th>Priority</th><th>Created</th><th>Retry status</th></tr></thead><tbody>
        {filtered.map((item) => <tr key={item.id} className={selectedId === item.id ? 'selected-row' : ''} onClick={() => setSelectedId(item.id)}><td>{item['Retain account']}<small>{item.retain_id}</small></td><td>{item['Dissolve Account']}<small>{item.dissolve_id}</small></td><td>{item.Request_Type}</td><td>{item.Status}</td><td>{item.Priority}</td><td>{item['Created Date']}</td><td><span className={`verdict ${item.retry_status === 'Complete' ? 'ready-to-merge' : 'manual-review'}`}>{item.retry_status}</span></td></tr>)}
      </tbody></table></div>{filtered.length === 0 && <p className="health-help">No items found. Add a Manual Review or Escalate pair from Account Merge Checklist.</p>}
    </section>
    {selected && <section className="results board-detail"><div className="results-heading"><h2>#{selected.id} · {selected['Retain account']}</h2><span className="verdict manual-review">{selected.Status}</span></div>
      <p className="detail-ids">{selected.retain_id} ← {selected.dissolve_id} · {selected['Assigned reviewer']}</p>
      <div className="board-meta"><span><strong>Request Type</strong>{selected.Request_Type}</span><span><strong>Priority</strong>{selected.Priority}</span><span><strong>Created</strong>{selected['Created Date']}</span><span><strong>Retry</strong>{selected.retry_status}</span></div>
      {selected.last_error && <div className="error">{selected.last_error}</div>}
      <div className="form-grid"><section><h3>Retained Account</h3><p><button className="board-link" onClick={() => void openAccount('retain')}>{selected['Retain account']}</button> · {selected.R_Type}</p><p>Owner: {selected.Retain_Acc_AO || 'Unavailable'}<br />Owner email: {selected.owner_emails.retain || 'Unavailable'}</p></section>
        <section><h3>Dissolving Account</h3><p><button className="board-link" onClick={() => void openAccount('dissolve')}>{selected['Dissolve Account']}</button> · {selected.D_Type}</p><p>Owner: {selected.Dissolve_Acc_AO || 'Unavailable'}<br />Owner email: {selected.owner_emails.dissolve || 'Unavailable'}</p></section></div>
      <h3>Checklist summary</h3><p>{selected.CheckPoint_summary}</p><div className="check-list">{selected.checklist.checks.filter((check) => check.status !== 'Pass').map((check) => <details key={check.number}><summary>{check.name}<span className={`check-status ${check.status.toLowerCase()}`}>{check.status}</span></summary><p>{check.summary}</p>{check.evidence.length > 0 && <pre>{JSON.stringify(check.evidence, null, 2)}</pre>}</details>)}</div>
      <h3>Unsent owner email draft</h3><p className="health-help">{selected.draft_status} · To: {selected.recipients.join('; ') || 'No verified fictional address'} · Subject: {selected.subject}</p>
      <div className="board-draft" onClick={draftClick} dangerouslySetInnerHTML={{__html: selected.Formatted_Email_Draft}} />
      <h3>Attachments</h3>{selected.attachments.length ? <div className="board-attachments">{selected.attachments.map((attachment) => <button className="secondary compact" key={attachment.kind} onClick={() => void openAttachment(attachment.kind)}>{attachment.kind === 'outlook_template' ? 'Open verified unsent .oft' : 'Open checklist workbook'}</button>)}</div> : <p className="health-help">No attachment saved yet.</p>}
      <div className="review-panel"><label>Board notes<textarea rows={3} value={notes} onChange={(event) => setNotes(event.target.value)} /></label><button className="secondary compact" onClick={() => void saveNotes()}>Save notes</button></div>
      <div className="board-retry"><label>Retry simulation<select value={mode} disabled={busy} onChange={(event) => setMode(event.target.value as BoardFailureMode)}><option value="none">Normal retry</option><option value="interrupted">Interrupt upload</option><option value="attachment_failure">Fail attachment</option></select></label><button className="primary" disabled={busy} onClick={() => void retry()}>{busy ? 'Retrying…' : 'Retry this item'}</button></div>
    </section>}
  </section>
}
