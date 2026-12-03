import { useEffect, useRef, useState } from 'react'
import { connectBridge, getHistory, setReduceMotion, setSource, type Bootstrap, type Event, type Source, type TrainingScenario } from '../bridge'
import Lookup from './Lookup'
import Merge from './Merge'
import Location from './Location'
import Matcher from './Matcher'
import Health from './Health'
import Board from './Board'
import Training from './Training'

const tools = [
  { id: 'matcher', number: '01', name: 'Account Matcher', summary: 'Find likely duplicate accounts with explainable evidence.', stage: 'Available now' },
  { id: 'location', number: '02', name: 'Location Analyzer', summary: 'Review parent and child relationships and eligibility.', stage: 'Available now' },
  { id: 'merge', number: '03', name: 'Account Merge Checklist', summary: 'Check whether a proposed merge needs review or escalation.', stage: 'Available now' },
    { id: 'lookup', number: '04', name: 'Salesforce Data Lookup', summary: 'Find records and fields in the local training universe.', stage: 'Available now' },
  { id: 'health', number: '05', name: 'Health Check', summary: 'Inspect newly created accounts for data quality issues.', stage: 'Available now' },
] as const

type Page = 'home' | 'training' | 'board' | 'history' | 'settings' | typeof tools[number]['id']

export default function App() {
  const ambientVideo = useRef<HTMLVideoElement>(null)
  const [systemReduceMotion, setSystemReduceMotion] = useState(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches)
  const [page, setPage] = useState<Page>('home')
  const [boot, setBoot] = useState<Bootstrap | null>(null)
  const [events, setEvents] = useState<Event[]>([])
  const [notice, setNotice] = useState('')
  const [activeExercise, setActiveExercise] = useState<TrainingScenario | null>(null)
  const [resetEpoch, setResetEpoch] = useState(0)
  const [resetBusy, setResetBusy] = useState(false)

  useEffect(() => { connectBridge().then(setBoot) }, [])
  useEffect(() => {
    if (page === 'history') getHistory().then(setEvents)
  }, [page])
  useEffect(() => {
    document.documentElement.classList.toggle('reduce-motion', boot?.reduceMotion ?? false)
  }, [boot?.reduceMotion])
  useEffect(() => {
    const preference = window.matchMedia('(prefers-reduced-motion: reduce)')
    const update = () => setSystemReduceMotion(preference.matches)
    preference.addEventListener('change', update)
    return () => preference.removeEventListener('change', update)
  }, [])
  useEffect(() => {
    const video = ambientVideo.current
    if (!video) return
    const update = () => {
      if (!boot || document.hidden || boot.reduceMotion || systemReduceMotion) video.pause()
      else void video.play().catch(() => { /* The still background remains visible. */ })
    }
    document.addEventListener('visibilitychange', update)
    window.addEventListener('focus', update)
    const pause = () => video.pause()
    window.addEventListener('blur', pause)
    update()
    return () => {
      document.removeEventListener('visibilitychange', update)
      window.removeEventListener('focus', update)
      window.removeEventListener('blur', pause)
      video.pause()
    }
  }, [boot, systemReduceMotion])

  async function changeSource(source: Source) {
    if (!boot) return
    if (!boot.desktop) { setNotice('Source selection is available in the desktop app.'); return }
    if (await setSource(source)) setBoot({ ...boot, source })
  }

  async function changeMotion(value: boolean) {
    if (!boot) return
    if (!boot.desktop || await setReduceMotion(value)) setBoot({ ...boot, reduceMotion: value })
  }

  function openExercise(scenario: TrainingScenario) {
    setActiveExercise(scenario)
    setPage(scenario.route)
  }

  function resetComplete() {
    setResetEpoch((value) => value + 1)
    setActiveExercise(null)
    setBoot((existing) => existing ? {...existing, source: 'api'} : existing)
    setPage('training')
  }

  const currentTool = tools.find((tool) => tool.id === page)
  const heading = page === 'home' ? 'Explore the account universe' :
    currentTool?.name ?? ({ training: 'Training Center', board: 'Training Review Board', history: 'History', settings: 'Settings' } as Record<string, string>)[page]

  return <div className="app-shell">
    <video ref={ambientVideo} className="ambient-video" muted loop playsInline preload="metadata" poster="./orbital-still.svg" aria-hidden="true">
      <source src="./orbital-loop.webm" type="video/webm" />
    </video>
    <aside className="sidebar">
      <button className="brand" disabled={resetBusy} onClick={() => setPage('home')} aria-label="Account Atlas home">
        <span className="brand-icon">✦</span><span>ACCOUNT<br /><strong>ATLAS</strong></span>
      </button>
      <div className="training-pill">TRAINING ENVIRONMENT</div>
      <nav aria-label="Main navigation">
        <NavButton label="Home" active={page === 'home'} disabled={resetBusy} onClick={() => setPage('home')} />
        <div className="nav-heading">TOOLS</div>
        {tools.map((tool) => <NavButton key={tool.id} label={tool.name} active={page === tool.id} disabled={resetBusy} onClick={() => setPage(tool.id)} />)}
        <div className="nav-heading">WORKSPACE</div>
        <NavButton label="Training Center" active={page === 'training'} disabled={resetBusy} onClick={() => setPage('training')} />
        <NavButton label="Training Review Board" active={page === 'board'} disabled={resetBusy} onClick={() => setPage('board')} />
        <NavButton label="History" active={page === 'history'} disabled={resetBusy} onClick={() => setPage('history')} />
        <NavButton label="Settings" active={page === 'settings'} disabled={resetBusy} onClick={() => setPage('settings')} />
      </nav>
      <div className="sidebar-footer"><span className="status-dot" /> OFFLINE · LOCAL TRAINING</div>
    </aside>

    <main>
      <header className="topbar">
        <div className="breadcrumb">WORKSPACE <span>/</span> {heading.toUpperCase()}</div>
        <div className="top-actions">
          <span className="training-tag">TRAINING</span>
          <label htmlFor="source">DATA SOURCE</label>
          <select id="source" disabled={resetBusy} value={boot?.source ?? 'api'} onChange={(event) => void changeSource(event.target.value as Source)}>
            <option value="api">Training API</option><option value="excel">Training Excel file</option>
          </select>
        </div>
      </header>

      <div className="content">
        {notice && <div className="notice" role="status">{notice}<button onClick={() => setNotice('')}>Dismiss</button></div>}
        {page === 'home' && <>
          <div className="eyebrow">ACCOUNT INTELLIGENCE · SIMULATED</div>
          <h1>Explore the account<br /><em>universe.</em></h1>
          <p className="intro">Five connected tools for practicing account matching, relationship analysis, merge review, record lookup, and data quality.</p>
          <div className="section-head"><h2>Analysis tools</h2><span>ALL DATA IS FICTIONAL</span></div>
          <div className="cards">{tools.map((tool) => <button className="tool-card" disabled={resetBusy} key={tool.id} onClick={() => setPage(tool.id)}>
            <span className="card-top"><span>{tool.number} / 05</span><span className="arrow">↗</span></span>
            <span className="card-body"><strong>{tool.name}</strong><small>{tool.summary}</small></span>
            <span className="card-foot">OPEN TOOL</span>
          </button>)}</div>
          <div className="stage-banner"><strong>Build status: Guided training</strong><span>Five tools, the local review board, and 2,500 guided scenarios use fictional data.</span></div>
        </>}

        {activeExercise && page === activeExercise.route && <div className="training-context"><strong>Exercise {activeExercise.id}</strong><span>Run this tool, review the result, then submit your decision in Training Center.</span><button className="secondary compact" onClick={() => setPage('training')}>Return to exercise</button></div>}

        <Lookup key={`lookup-${resetEpoch}`} source={boot?.source ?? 'api'} visible={page === 'lookup'} exercise={activeExercise} />
        <Merge key={`merge-${resetEpoch}`} source={boot?.source ?? 'api'} visible={page === 'merge'} exercise={activeExercise} />
        <Location key={`location-${resetEpoch}`} source={boot?.source ?? 'api'} visible={page === 'location'} exercise={activeExercise} />
        <Matcher key={`matcher-${resetEpoch}`} source={boot?.source ?? 'api'} visible={page === 'matcher'} exercise={activeExercise} />
        <Health key={`health-${resetEpoch}`} visible={page === 'health'} exercise={activeExercise} />

        {currentTool && !['lookup', 'merge', 'location', 'matcher', 'health'].includes(currentTool.id) && <>
          <div className="eyebrow">TOOL {currentTool.number} / 05</div><h1>{currentTool.name}</h1>
          <p className="intro">{currentTool.summary}</p>
          <section className="empty-panel"><div className="empty-symbol">◇</div><h2>Scheduled for {currentTool.stage}</h2>
            <p>This workflow has not been implemented yet. The source selector above is a saved preference; training records will be available after the data foundation is complete.</p>
            <button className="secondary" onClick={() => setPage('home')}>Back to home</button></section>
        </>}

        <Training visible={page === 'training'} onOpenTool={openExercise} onResetComplete={resetComplete} onResetState={setResetBusy} />
        <Board visible={page === 'board'} />
        {page === 'history' && <><div className="eyebrow">LOCAL RECORD</div><h1>History</h1><p className="intro">Preference changes saved on this computer.</p><div className="history-list">
          {events.length === 0 ? <p>No events recorded yet.</p> : events.map((event, index) => <div className="history-row" key={`${event.created_at}-${index}`}><strong>{event.kind.replaceAll('_', ' ')}</strong><span>{event.created_at}</span></div>)}
        </div></>}
        {page === 'settings' && <><div className="eyebrow">LOCAL PREFERENCES</div><h1>Settings</h1><p className="intro">Preferences remain on this computer.</p><div className="settings-panel">
          <div><h2>Reduce motion</h2><p>Minimize decorative movement throughout the interface.</p></div>
          <label className="switch"><input type="checkbox" checked={boot?.reduceMotion ?? false} onChange={(event) => void changeMotion(event.target.checked)} /><span>Reduce motion</span></label>
        </div></>}
      </div>
    </main>
  </div>
}

function NavButton({ label, active, disabled, onClick }: { label: string; active: boolean; disabled?: boolean; onClick: () => void }) {
  return <button className={`nav-button ${active ? 'active' : ''}`} disabled={disabled} onClick={onClick} aria-current={active ? 'page' : undefined}>{label}</button>
}

