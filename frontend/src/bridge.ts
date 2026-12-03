export type Source = 'api' | 'excel'
export type Bootstrap = { training: boolean; source: Source; reduceMotion: boolean; desktop: boolean }
export type Event = { kind: string; detail: Record<string, string>; created_at: string }
export type Field = { name: string; label: string; type: string }
export type ObjectInfo = { name: string; label: string; fields: Field[] }
export type LookupResult = { position: number; input: string; status: string; matches: Record<string, string>[]; accountMatches?: (Record<string, string> | null)[] }
export type LookupResponse = { summary: { inputs: number; matched: number; unmatched: number; multiple: number; returnedRecords: number; notProcessed: number }; results: LookupResult[]; source: Source; object: string; fields: string[]; accountFields: string[]; completed: boolean }
export type DataStatus = { source: Source; ready: boolean; workbookUpdated: string; indexStatus: string; accountCount: number }
export type MergeCheck = { number: number; name: string; status: 'Pass' | 'Review' | 'Escalate' | 'Incomplete'; summary: string; evidence: Record<string, unknown>[] }
export type MergeResult = { retain_id: string; dissolve_id: string; retain_name: string; dissolve_name: string; verdict: string; error: string; checks: MergeCheck[] }
export type MergeReview = { reviewed: boolean; notes: string; updated_at: string }
export type LocationReason = { rule: string; kind: 'Exclusion' | 'Hold'; explanation: string; evidence: Record<string, unknown>[] }
export type LocationResult = {
  parent_id: string; parent_name: string; child_id: string; child_name: string;
  relationship_type: string; eligibility: string; reasons: LocationReason[];
  missing_data: string[]; completeness: string; opportunity_count: number;
  active_opportunity_count: number; case_count: number; quote_count: number;
  opportunities: Record<string, string>[]; cases: Record<string, string>[]; quotes: Record<string, string>[];
  parent: Record<string, string>; child: Record<string, string>;
  merge_checklist: MergeResult | null; error: string;
}
export type MatcherVerification = { npi: {status: string; evidence: string}; website: {status: string; evidence: string}; explanation: string }
export type MatcherCandidate = { account: Record<string, string>; confidence: string; score: number; scores: Record<string, number | null>; hard_conflicts: string[]; matching_paths: string[]; matching_path: string; explanation: string; verification?: MatcherVerification }
export type MatcherResult = { position: number; incoming: Record<string, string>; confidence: string; best_match: MatcherCandidate | null; top3_candidates: MatcherCandidate[]; rejected_candidates: MatcherCandidate[]; error: string; reviewer_decision?: string; reviewer_notes?: string; model_suggestion?: {suggestion: string; probability: number; note: string} | null }
export type MatcherFilePreview = { path: string; sheets: string[]; sheet: string; columns: string[]; rowCount: number; preview: string[][]; suggestedMapping: Record<string, string> }
export type MatcherInput = { type: 'training_ids'; ids: string[] } | { type: 'file'; path: string; sheet: string; mapping: Record<string, string> }
export type MatcherRequest = { mode: 'compare' | 'within'; incoming: MatcherInput; reference: {type: 'training'} | MatcherInput; matchingMode: 'basic' | 'detailed'; selectedFields: string[] }
export type HealthFilter = {field: string; condition: string; value: string; operator: 'AND' | 'OR'}
export type HealthRequest = {preset: string; start: string; end: string; filters: HealthFilter[]; creatorThreshold: number}
export type HealthCheckOutcome = {name: string; status: 'Pass' | 'Flagged' | 'Not checked'; evidence: string}
export type HealthAccount = {account: Record<string, string>; checks: HealthCheckOutcome[]; signoff: string; flagged: boolean; fully_checked: boolean}
export type HealthResult = {run_id?: number; start: string; end: string; completed: boolean; creator_threshold: number;
  summary: {pulled: number; eligible: number; flagged: number; fully_checked_without_flags: number; not_fully_checked: number; owner_signoff: number};
  creator_volume: {creator_id: string; count: number; highlight: boolean}[];
  chart: {name: string; count: number}[]; accounts: HealthAccount[]}
export type HealthHistory = {id: number; started_at: string; completed: boolean; start: string; end: string; source: Source; summary: HealthResult['summary']}
export type BoardItem = {id: number; retain_id: string; dissolve_id: string; 'CheckPoint_summary': string;
  'Retain account': string; 'Dissolve Account': string; R_Type: string; D_Type: string;
  Request_Type: string; Status: string; Priority: string; 'Created Date': string;
  'Assigned reviewer': string; Retain_Acc_AO: string; Dissolve_Acc_AO: string;
  Retain_Acc_URL: string; Dissolve_Acc_URL: string; Email_Body: string;
  Formatted_Email_Draft: string; Create_Email_Draft: boolean; subject: string;
  recipients: string[]; draft_status: string; checklist: MergeResult;
  notes: string; retry_status: string; last_error: string; created_at: string; updated_at: string;
  owner_emails: Record<string, string>; attachments: {kind: string; path: string; checksum: string; created_at: string}[]}
export type BoardFailureMode = 'none' | 'interrupted' | 'attachment_failure'
export type TrainingScenario = {id: string; tool: string; route: 'matcher' | 'location' | 'merge' | 'lookup' | 'health';
  difficulty: string; family: string; input_ids: string[]; objective: string; task: string;
  decisions: string[]; object_name?: string; lookup_field?: string}
export type TrainingAttempt = {id: number; scenario_id: string; tool: string; decision: string;
  evidence_notes: string; correct: boolean; created_at: string}
export type TrainingProgress = {by_scenario: Record<string, {attempts: number; completed: boolean; last_correct: boolean; last_attempt_at: string}>;
  attempts: number; completed: number; by_tool: Record<string, {total: number; completed: number}>;
  history: TrainingAttempt[]; revealed: string[]}
export type TrainingAnswer = {scenario_id: string; expected_result: string; relevant_evidence: Record<string, string>;
  explanation: string; applied_rules: string[]; incorrect_alternatives: string[]; why_review: string;
  experienced_reviewer_note: string; missed_evidence: string[]; your_decision: string; your_evidence_notes: string}
export type TrainerView = {counts: Record<string, number>; rule_coverage: Record<string, string[]>;
  scenarios: (TrainingScenario & {expected_result: string; applied_rules: string[]})[]; progress: TrainingProgress}
type Reply<T> = { ok: true; data: T } | { ok: false; error: string }

type QtBridge = {
  bootstrap: (callback: (value: string) => void) => void
  setSource: (value: Source, callback: (value: string) => void) => void
  setReduceMotion: (value: boolean, callback: (value: string) => void) => void
  history: (callback: (value: string) => void) => void
  dataStatus: (callback: (value: string) => void) => void
  objects: (callback: (value: string) => void) => void
  describeObject: (value: string, callback: (value: string) => void) => void
  runLookup: (value: string, callback: (value: string) => void) => void
  startLookup: (value: string, callback: (value: string) => void) => void
  stopLookup: (callback: (value: string) => void) => void
  lookupProgress: { connect: (callback: (index: number, total: number) => void) => void; disconnect: (callback: (index: number, total: number) => void) => void }
  lookupFinished: { connect: (callback: (result: string) => void) => void; disconnect: (callback: (result: string) => void) => void }
  lookupFailed: { connect: (callback: (message: string) => void) => void; disconnect: (callback: (message: string) => void) => void }
  chooseLookupFile: (callback: (value: string) => void) => void
  chooseMergeFile: (callback: (value: string) => void) => void
  inspectLookupSheet: (path: string, sheet: string, callback: (value: string) => void) => void
  readLookupFile: (value: string, callback: (value: string) => void) => void
  readMergePairsFile: (value: string, callback: (value: string) => void) => void
  exportLookup: (value: string, callback: (value: string) => void) => void
  refreshWorkbook: (callback: (value: string) => void) => void
  refreshProgress: { connect: (callback: (message: string) => void) => void; disconnect: (callback: (message: string) => void) => void }
  refreshFinished: { connect: (callback: (ok: boolean, message: string) => void) => void; disconnect: (callback: (ok: boolean, message: string) => void) => void }
  startMerge: (request: string, callback: (value: string) => void) => void
  stopMerge: (callback: (value: string) => void) => void
  mergeProgress: { connect: (callback: (index: number, total: number, result: string) => void) => void; disconnect: (callback: (index: number, total: number, result: string) => void) => void }
  mergeFinished: { connect: (callback: (results: string) => void) => void; disconnect: (callback: (results: string) => void) => void }
  mergeFailed: { connect: (callback: (message: string) => void) => void; disconnect: (callback: (message: string) => void) => void }
  saveMergeReview: (request: string, callback: (value: string) => void) => void
  getMergeReview: (retainId: string, dissolveId: string, callback: (value: string) => void) => void
  exportMerge: (request: string, callback: (value: string) => void) => void
  startLocation: (request: string, callback: (value: string) => void) => void
  stopLocation: (callback: (value: string) => void) => void
  locationProgress: { connect: (callback: (index: number, total: number, result: string) => void) => void; disconnect: (callback: (index: number, total: number, result: string) => void) => void }
  locationFinished: { connect: (callback: (results: string) => void) => void; disconnect: (callback: (results: string) => void) => void }
  locationFailed: { connect: (callback: (message: string) => void) => void; disconnect: (callback: (message: string) => void) => void }
  exportLocation: (request: string, callback: (value: string) => void) => void
  previewMatcherFile: (path: string, sheet: string, callback: (value: string) => void) => void
  normalizedMatcherPreview: (request: string, callback: (value: string) => void) => void
  startMatcher: (request: string, callback: (value: string) => void) => void
  stopMatcher: (callback: (value: string) => void) => void
  matcherActivity: { connect: (callback: (message: string) => void) => void; disconnect: (callback: (message: string) => void) => void }
  matcherProgress: { connect: (callback: (index: number, total: number, result: string) => void) => void; disconnect: (callback: (index: number, total: number, result: string) => void) => void }
  matcherFinished: { connect: (callback: (results: string) => void) => void; disconnect: (callback: (results: string) => void) => void }
  matcherFailed: { connect: (callback: (message: string) => void) => void; disconnect: (callback: (message: string) => void) => void }
  saveMatcherReview: (request: string, callback: (value: string) => void) => void
  getMatcherReview: (incomingKey: string, candidateId: string, callback: (value: string) => void) => void
  verifyMatcherCandidate: (request: string, callback: (value: string) => void) => void
  exportMatcher: (request: string, callback: (value: string) => void) => void
  trainMatcher: (callback: (value: string) => void) => void
  matcherTrainingFinished: { connect: (callback: (report: string) => void) => void; disconnect: (callback: (report: string) => void) => void }
  matcherTrainingFailed: { connect: (callback: (message: string) => void) => void; disconnect: (callback: (message: string) => void) => void }
  startHealth: (request: string, callback: (value: string) => void) => void
  stopHealth: (callback: (value: string) => void) => void
  healthProgress: { connect: (callback: (index: number, total: number, item: string) => void) => void; disconnect: (callback: (index: number, total: number, item: string) => void) => void }
  healthFinished: { connect: (callback: (result: string) => void) => void; disconnect: (callback: (result: string) => void) => void }
  healthFailed: { connect: (callback: (message: string) => void) => void; disconnect: (callback: (message: string) => void) => void }
  healthHistory: (callback: (value: string) => void) => void
  healthRun: (runId: number, callback: (value: string) => void) => void
  saveHealthReview: (request: string, callback: (value: string) => void) => void
  getHealthReview: (accountId: string, callback: (value: string) => void) => void
  exportHealth: (request: string, callback: (value: string) => void) => void
  boardItems: (callback: (value: string) => void) => void
  addBoardItem: (request: string, callback: (value: string) => void) => void
  retryBoardItem: (request: string, callback: (value: string) => void) => void
  boardFinished: { connect: (callback: (item: string) => void) => void; disconnect: (callback: (item: string) => void) => void }
  boardFailed: { connect: (callback: (message: string) => void) => void; disconnect: (callback: (message: string) => void) => void }
  saveBoardNotes: (request: string, callback: (value: string) => void) => void
  openBoardAttachment: (itemId: number, kind: string, callback: (value: string) => void) => void
  openBoardAccount: (itemId: number, role: string, callback: (value: string) => void) => void
  trainingCatalog: (callback: (value: string) => void) => void
  trainingProgress: (callback: (value: string) => void) => void
  submitTraining: (request: string, callback: (value: string) => void) => void
  revealTraining: (scenarioId: string, callback: (value: string) => void) => void
  trainerView: (callback: (value: string) => void) => void
  resetTrainingData: (resetProgress: boolean, callback: (value: string) => void) => void
  resetProgress: { connect: (callback: (message: string) => void) => void; disconnect: (callback: (message: string) => void) => void }
  resetFinished: { connect: (callback: (result: string) => void) => void; disconnect: (callback: (result: string) => void) => void }
  resetFailed: { connect: (callback: (message: string) => void) => void; disconnect: (callback: (message: string) => void) => void }
}

declare global {
  interface Window {
    qt?: { webChannelTransport: unknown }
    QWebChannel?: new (transport: unknown, callback: (channel: { objects: { atlas: QtBridge } }) => void) => void
  }
}

let bridge: QtBridge | null = null
let bridgeReady: Promise<Bootstrap> | null = null

export async function connectBridge(): Promise<Bootstrap> {
  if (!bridgeReady) {
    bridgeReady = new Promise((resolve) => {
      if (!window.qt || !window.QWebChannel) {
        resolve({ training: true, source: 'api', reduceMotion: false, desktop: false })
        return
      }
      new window.QWebChannel(window.qt.webChannelTransport, (channel) => {
        bridge = channel.objects.atlas
        bridge.bootstrap((value) => resolve(JSON.parse(value) as Bootstrap))
      })
    })
  }
  return bridgeReady
}

export async function setSource(value: Source): Promise<boolean> {
  await connectBridge()
  if (!bridge) return false
  return new Promise((resolve) => bridge!.setSource(value, (result) => resolve(JSON.parse(result).ok === true)))
}

export async function setReduceMotion(value: boolean): Promise<boolean> {
  await connectBridge()
  if (!bridge) return false
  return new Promise((resolve) => bridge!.setReduceMotion(value, (result) => resolve(JSON.parse(result).ok === true)))
}

export async function getHistory(): Promise<Event[]> {
  await connectBridge()
  if (!bridge) return []
  return new Promise((resolve) => bridge!.history((value) => resolve(JSON.parse(value) as Event[])))
}

async function call<T>(method: (callback: (value: string) => void) => void): Promise<T> {
  await connectBridge()
  if (!bridge) throw new Error('Open Account Atlas in the desktop app.')
  return new Promise((resolve, reject) => method((value) => {
    const reply = JSON.parse(value) as Reply<T>
    if (reply.ok) resolve(reply.data)
    else reject(new Error(reply.error))
  }))
}

export const getDataStatus = () => call<DataStatus>((done) => bridge!.dataStatus(done))
export const getObjects = () => call<{name: string; label: string}[]>((done) => bridge!.objects(done))
export const describeObject = (name: string) => call<ObjectInfo>((done) => bridge!.describeObject(name, done))
export const runLookup = (request: { object: string; lookupField: string; fields: string[]; accountFields: string[]; values: string[] }) =>
  call<LookupResponse>((done) => bridge!.runLookup(JSON.stringify(request), done))
export async function startLookup(
  request: { object: string; lookupField: string; fields: string[]; accountFields: string[]; values: string[] },
  onProgress: (index: number, total: number) => void,
): Promise<LookupResponse> {
  await connectBridge()
  if (!bridge) return Promise.reject(new Error('Open Account Atlas in the desktop app.'))
  return new Promise((resolve, reject) => {
    const active = bridge!
    const progress = (index: number, total: number) => onProgress(index, total)
    const cleanup = () => {
      active.lookupProgress.disconnect(progress)
      active.lookupFinished.disconnect(finished)
      active.lookupFailed.disconnect(failed)
    }
    const finished = (result: string) => { cleanup(); resolve(JSON.parse(result) as LookupResponse) }
    const failed = (message: string) => { cleanup(); reject(new Error(message)) }
    active.lookupProgress.connect(progress)
    active.lookupFinished.connect(finished)
    active.lookupFailed.connect(failed)
    active.startLookup(JSON.stringify(request), (value) => {
      const reply = JSON.parse(value) as Reply<{started: boolean; inputs: number; source: Source}>
      if (!reply.ok) { cleanup(); reject(new Error(reply.error)) }
    })
  })
}
export const stopLookup = () => call<{stopping: boolean}>((done) => bridge!.stopLookup(done))
export const chooseLookupFile = () => call<{ cancelled?: boolean; path?: string; sheets?: string[]; columns?: string[] }>((done) => bridge!.chooseLookupFile(done))
export const chooseMergeFile = () => call<{ cancelled?: boolean; path?: string; sheets?: string[]; columns?: string[] }>((done) => bridge!.chooseMergeFile(done))
export const inspectLookupSheet = (path: string, sheet: string) =>
  call<{columns: string[]}>((done) => bridge!.inspectLookupSheet(path, sheet, done))
export const readLookupFile = (path: string, sheet: string, column: number) =>
  call<{ values: string[]; count: number }>((done) => bridge!.readLookupFile(JSON.stringify({path, sheet, column}), done))
export const readMergePairsFile = (path: string, sheet: string, retainColumn: number, dissolveColumn: number) =>
  call<{ retained: string[]; dissolving: string[]; count: number }>((done) =>
    bridge!.readMergePairsFile(JSON.stringify({path, sheet, retainColumn, dissolveColumn}), done))
export const exportLookup = (request: { object: string; source: Source; fields: string[]; accountFields: string[]; results: LookupResult[] }) =>
  call<{ cancelled?: boolean; path?: string; rows?: number }>((done) => bridge!.exportLookup(JSON.stringify(request), done))
export async function refreshWorkbook(onProgress: (message: string) => void): Promise<string> {
  await connectBridge()
  if (!bridge) return Promise.reject(new Error('Open Account Atlas in the desktop app.'))
  return new Promise((resolve, reject) => {
    const active = bridge!
    const progress = (message: string) => onProgress(message)
    const finish = (ok: boolean, message: string) => {
      active.refreshProgress.disconnect(progress)
      active.refreshFinished.disconnect(finish)
      if (ok) resolve(message)
      else reject(new Error(message))
    }
    active.refreshProgress.connect(progress)
    active.refreshFinished.connect(finish)
    active.refreshWorkbook((value) => {
      const reply = JSON.parse(value) as Reply<{status: string}>
      if (!reply.ok) {
        active.refreshProgress.disconnect(progress)
        active.refreshFinished.disconnect(finish)
        reject(new Error(reply.error))
      }
    })
  })
}

export async function startMerge(
  request: { mode: string; retained: string[]; dissolving: string[] },
  onProgress: (index: number, total: number, result: MergeResult) => void,
): Promise<{ results: MergeResult[]; source: Source }> {
  await connectBridge()
  if (!bridge) return Promise.reject(new Error('Open Account Atlas in the desktop app.'))
  return new Promise((resolve, reject) => {
    const active = bridge!
    let source: Source = 'api'
    const progress = (index: number, total: number, result: string) => onProgress(index, total, JSON.parse(result) as MergeResult)
    const cleanup = () => {
      active.mergeProgress.disconnect(progress)
      active.mergeFinished.disconnect(finished)
      active.mergeFailed.disconnect(failed)
    }
    const finished = (results: string) => { cleanup(); resolve({ results: JSON.parse(results) as MergeResult[], source }) }
    const failed = (message: string) => { cleanup(); reject(new Error(message)) }
    active.mergeProgress.connect(progress)
    active.mergeFinished.connect(finished)
    active.mergeFailed.connect(failed)
    active.startMerge(JSON.stringify(request), (value) => {
      const reply = JSON.parse(value) as Reply<{started: boolean; pairs: number; source: Source}>
      if (reply.ok) source = reply.data.source
      else { cleanup(); reject(new Error(reply.error)) }
    })
  })
}

export const stopMerge = () => call<{stopping: boolean}>((done) => bridge!.stopMerge(done))
export const getMergeReview = (retainId: string, dissolveId: string) =>
  call<MergeReview>((done) => bridge!.getMergeReview(retainId, dissolveId, done))
export const saveMergeReview = (retainId: string, dissolveId: string, reviewed: boolean, notes: string) =>
  call<MergeReview>((done) => bridge!.saveMergeReview(JSON.stringify({retainId, dissolveId, reviewed, notes}), done))
export const exportMerge = (results: MergeResult[], source: Source) =>
  call<{cancelled?: boolean; path?: string; pairs?: number}>((done) => bridge!.exportMerge(JSON.stringify({results, source}), done))

export async function startLocation(
  request: { mode: 'hierarchy' | 'manual'; parentId: string; childIds: string[] },
  onProgress: (index: number, total: number, result: LocationResult) => void,
): Promise<{ results: LocationResult[]; source: Source }> {
  await connectBridge()
  if (!bridge) return Promise.reject(new Error('Open Account Atlas in the desktop app.'))
  return new Promise((resolve, reject) => {
    const active = bridge!
    let source: Source = 'api'
    const progress = (index: number, total: number, value: string) => onProgress(index, total, JSON.parse(value) as LocationResult)
    const cleanup = () => {
      active.locationProgress.disconnect(progress)
      active.locationFinished.disconnect(finished)
      active.locationFailed.disconnect(failed)
    }
    const finished = (value: string) => { cleanup(); resolve({results: JSON.parse(value) as LocationResult[], source}) }
    const failed = (message: string) => { cleanup(); reject(new Error(message)) }
    active.locationProgress.connect(progress)
    active.locationFinished.connect(finished)
    active.locationFailed.connect(failed)
    active.startLocation(JSON.stringify(request), (value) => {
      const reply = JSON.parse(value) as Reply<{started: boolean; source: Source}>
      if (reply.ok) source = reply.data.source
      else { cleanup(); reject(new Error(reply.error)) }
    })
  })
}

export const stopLocation = () => call<{stopping: boolean}>((done) => bridge!.stopLocation(done))
export const exportLocation = (results: LocationResult[], source: Source, additionalFields: string[]) =>
  call<{cancelled?: boolean; path?: string; children?: number}>((done) => bridge!.exportLocation(JSON.stringify({results, source, additionalFields}), done))

export const previewMatcherFile = (path: string, sheet = '') =>
  call<MatcherFilePreview>((done) => bridge!.previewMatcherFile(path, sheet, done))
export const normalizedMatcherPreview = (path: string, sheet: string, mapping: Record<string, string>) =>
  call<{row: number; name: string; street: string; zip: string; domain: string}[]>((done) =>
    bridge!.normalizedMatcherPreview(JSON.stringify({path, sheet, mapping}), done))

export async function startMatcher(request: MatcherRequest,
  onActivity: (message: string) => void,
  onProgress: (index: number, total: number, result: MatcherResult) => void,
): Promise<{results: MatcherResult[]; source: Source}> {
  await connectBridge()
  if (!bridge) return Promise.reject(new Error('Open Account Atlas in the desktop app.'))
  return new Promise((resolve, reject) => {
    const active = bridge!
    let source: Source = 'api'
    const activity = (message: string) => onActivity(message)
    const progress = (index: number, total: number, value: string) => onProgress(index, total, JSON.parse(value) as MatcherResult)
    const cleanup = () => {
      active.matcherActivity.disconnect(activity)
      active.matcherProgress.disconnect(progress)
      active.matcherFinished.disconnect(finished)
      active.matcherFailed.disconnect(failed)
    }
    const finished = (value: string) => { cleanup(); resolve({results: JSON.parse(value) as MatcherResult[], source}) }
    const failed = (message: string) => { cleanup(); reject(new Error(message)) }
    active.matcherActivity.connect(activity)
    active.matcherProgress.connect(progress)
    active.matcherFinished.connect(finished)
    active.matcherFailed.connect(failed)
    active.startMatcher(JSON.stringify(request), (value) => {
      const reply = JSON.parse(value) as Reply<{started: boolean; source: Source}>
      if (reply.ok) source = reply.data.source
      else { cleanup(); reject(new Error(reply.error)) }
    })
  })
}

export const stopMatcher = () => call<{stopping: boolean}>((done) => bridge!.stopMatcher(done))
export const getMatcherReview = (incomingKey: string, candidateId: string) =>
  call<{decision: string; notes: string; updated_at: string}>((done) => bridge!.getMatcherReview(incomingKey, candidateId, done))
export const verifyMatcherCandidate = (incoming: Record<string, string>, candidate: MatcherCandidate) =>
  call<MatcherVerification>((done) => bridge!.verifyMatcherCandidate(JSON.stringify({incoming, candidate}), done))
export const saveMatcherReview = (incomingKey: string, candidateId: string, decision: string, notes: string) =>
  call<{decision: string; notes: string; updated_at: string}>((done) =>
    bridge!.saveMatcherReview(JSON.stringify({incomingKey, candidateId, decision, notes}), done))
export const exportMatcher = (results: MatcherResult[], source: Source, mainMapping: Record<string, string>,
  secondaryMapping: Record<string, string>, additionalFields: string[]) =>
  call<{cancelled?: boolean; path?: string; incoming?: number}>((done) =>
    bridge!.exportMatcher(JSON.stringify({results, source, mainMapping, secondaryMapping, additionalFields}), done))

export type MatcherTrainingReport = {samples: number; synthetic_labels: number; review_labels: number;
  train: {samples: number; accuracy: number; precision: number; recall: number};
  validation: {samples: number; accuracy: number; precision: number; recall: number};
  held_out_test: {samples: number; accuracy: number; precision: number; recall: number};
  grouping: string; safety: string}

export async function trainMatcher(): Promise<MatcherTrainingReport> {
  await connectBridge()
  if (!bridge) return Promise.reject(new Error('Open Account Atlas in the desktop app.'))
  return new Promise((resolve, reject) => {
    const active = bridge!
    const cleanup = () => {
      active.matcherTrainingFinished.disconnect(finished)
      active.matcherTrainingFailed.disconnect(failed)
    }
    const finished = (value: string) => {cleanup(); resolve(JSON.parse(value) as MatcherTrainingReport)}
    const failed = (message: string) => {cleanup(); reject(new Error(message))}
    active.matcherTrainingFinished.connect(finished)
    active.matcherTrainingFailed.connect(failed)
    active.trainMatcher((value) => {
      const reply = JSON.parse(value) as Reply<{started: boolean}>
      if (!reply.ok) {cleanup(); reject(new Error(reply.error))}
    })
  })
}

export async function startHealth(request: HealthRequest, onProgress: (index: number, total: number, item: HealthAccount) => void): Promise<HealthResult> {
  await connectBridge()
  if (!bridge) return Promise.reject(new Error('Open Account Atlas in the desktop app.'))
  return new Promise((resolve, reject) => {
    const active = bridge!
    const progress = (index: number, total: number, value: string) => onProgress(index, total, JSON.parse(value) as HealthAccount)
    const cleanup = () => {active.healthProgress.disconnect(progress); active.healthFinished.disconnect(finished); active.healthFailed.disconnect(failed)}
    const finished = (value: string) => {cleanup(); resolve(JSON.parse(value) as HealthResult)}
    const failed = (message: string) => {cleanup(); reject(new Error(message))}
    active.healthProgress.connect(progress); active.healthFinished.connect(finished); active.healthFailed.connect(failed)
    active.startHealth(JSON.stringify(request), (value) => {
      const reply = JSON.parse(value) as Reply<{started: boolean}>
      if (!reply.ok) {cleanup(); reject(new Error(reply.error))}
    })
  })
}
export const stopHealth = () => call<{stopping: boolean}>((done) => bridge!.stopHealth(done))
export const healthHistory = () => call<HealthHistory[]>((done) => bridge!.healthHistory(done))
export const healthRun = (runId: number) => call<HealthResult>((done) => bridge!.healthRun(runId, done))
export type HealthReview = {reviewed: boolean; notes: string; updated_at: string; history: {reviewed: boolean; notes: string; created_at: string}[]}
export const getHealthReview = (accountId: string) => call<HealthReview>((done) => bridge!.getHealthReview(accountId, done))
export const saveHealthReview = (accountId: string, reviewed: boolean, notes: string) =>
  call<HealthReview>((done) => bridge!.saveHealthReview(JSON.stringify({accountId, reviewed, notes}), done))
export const exportHealth = (runId: number, flaggedOnly: boolean, additionalFields: string[]) =>
  call<{cancelled?: boolean; path?: string; accounts?: number}>((done) =>
    bridge!.exportHealth(JSON.stringify({runId, flaggedOnly, additionalFields}), done))

export const boardItems = () => call<BoardItem[]>((done) => bridge!.boardItems(done))
async function boardAction(method: (request: string, callback: (value: string) => void) => void, request: object): Promise<BoardItem> {
  await connectBridge()
  if (!bridge) return Promise.reject(new Error('Open Account Atlas in the desktop app.'))
  return new Promise((resolve, reject) => {
    const active = bridge!
    const cleanup = () => {active.boardFinished.disconnect(finished); active.boardFailed.disconnect(failed)}
    const finished = (value: string) => {cleanup(); resolve(JSON.parse(value) as BoardItem)}
    const failed = (message: string) => {cleanup(); reject(new Error(message))}
    active.boardFinished.connect(finished); active.boardFailed.connect(failed)
    method(JSON.stringify(request), (value) => {
      const reply = JSON.parse(value) as Reply<{started: boolean}>
      if (!reply.ok) {cleanup(); reject(new Error(reply.error))}
    })
  })
}
export const addBoardItem = (retainId: string, dissolveId: string, requestType: string, failureMode: BoardFailureMode) =>
  boardAction((request, done) => bridge!.addBoardItem(request, done), {retainId, dissolveId, requestType, failureMode})
export const retryBoardItem = (itemId: number, failureMode: BoardFailureMode) =>
  boardAction((request, done) => bridge!.retryBoardItem(request, done), {itemId, failureMode})
export const saveBoardNotes = (itemId: number, notes: string) =>
  call<BoardItem>((done) => bridge!.saveBoardNotes(JSON.stringify({itemId, notes}), done))
export const openBoardAttachment = (itemId: number, kind: string) =>
  call<{opened: boolean}>((done) => bridge!.openBoardAttachment(itemId, kind, done))
export const openBoardAccount = (itemId: number, role: 'retain' | 'dissolve') =>
  call<{opened: boolean}>((done) => bridge!.openBoardAccount(itemId, role, done))

export const trainingCatalog = () => call<TrainingScenario[]>((done) => bridge!.trainingCatalog(done))
export const trainingProgress = () => call<TrainingProgress>((done) => bridge!.trainingProgress(done))
export const submitTraining = (scenarioId: string, decision: string, evidenceNotes: string) =>
  call<TrainingAttempt>((done) => bridge!.submitTraining(JSON.stringify({scenarioId, decision, evidenceNotes}), done))
export const revealTraining = (scenarioId: string) => call<TrainingAnswer>((done) => bridge!.revealTraining(scenarioId, done))
export const trainerView = () => call<TrainerView>((done) => bridge!.trainerView(done))
export async function resetTrainingData(resetProgress: boolean, onProgress: (message: string) => void): Promise<{progress_reset: boolean}> {
  await connectBridge()
  if (!bridge) return Promise.reject(new Error('Open Account Atlas in the desktop app.'))
  return new Promise((resolve, reject) => {
    const active = bridge!
    const progress = (message: string) => onProgress(message)
    const cleanup = () => {active.resetProgress.disconnect(progress); active.resetFinished.disconnect(finished); active.resetFailed.disconnect(failed)}
    const finished = (value: string) => {cleanup(); resolve(JSON.parse(value) as {progress_reset: boolean})}
    const failed = (message: string) => {cleanup(); reject(new Error(message))}
    active.resetProgress.connect(progress); active.resetFinished.connect(finished); active.resetFailed.connect(failed)
    active.resetTrainingData(resetProgress, (value) => {
      const reply = JSON.parse(value) as Reply<{started: boolean}>
      if (!reply.ok) {cleanup(); reject(new Error(reply.error))}
    })
  })
}

