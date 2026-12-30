import { tr, useTranslationSubscription } from '../../shared/i18n'
import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity,
  Archive,
  ArrowLeft,
  BookOpenText,
  CheckCircle2,
  CirclePause,
  CirclePlay,
  ClipboardCheck,
  Clock3,
  Filter,
  Flag,
  History,
  GitCompareArrows,
  ListChecks,
  LoaderCircle,
  MessageSquareText,
  NotebookPen,
  PanelLeftClose,
  PanelLeftOpen,
  RefreshCw,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  Star,
  Square,
  Trash2,
  UserRound,
  X,
} from 'lucide-react'
import {
  createSession,
  createReviewSession,
  createAssignment,
  createComparison,
  addAnnotation,
  generatePatientOpening,
  generateScenarioBatch,
  getBatchJob, listBatchJobs, retryBatchJob, createCourseFromBatch, retrySessionUpdate, retrySessionReview,
  getSession,
  health,
  listScenarios,
  listAnnotations,
  listComparisons,
  listGeneratedScenarios,
  listContributions,
  listSessions,
  reviewGeneratedScenario,
  checkGeneratedScenario,
  updateGeneratedScenario,
  runDualCycle,
  sessionAction,
  submitTurn,
  submitFeedback,
  submitTurnFlag,
  withdrawContribution,
} from './api'
import type {
  CallerRole,
  ContributionSummary,
  FeedbackConsent,
  InteractiveMode,
  ResponseComparison,
  Scenario,
  SessionExport,
  SessionView,
  TurnAnnotation,
} from './types'
import { useLocale } from './i18n'
import { PatientBuilder, PatientDesigner } from './PatientDesigner'
import type { BatchJob } from './api'

const FAMILY_LABELS: Record<string, string> = {
  supportive_exploration: '支持性探索',
  cognitive_reframing_probe: '认知重评',
  rupture_and_repair: '关系修复',
  risk_escalation_and_handoff: '风险与转介',
  rebt_belief_work: 'REBT 信念工作',
}

const FEEDBACK_DIMENSIONS = [
  ['patient_realism', '患者真实感'],
  ['therapist_response_appropriateness', '治疗师回应恰当性'],
  ['scenario_difficulty_fit', '场景难度匹配'],
  ['reviewer_usefulness', '复盘反馈有用性'],
] as const

function familyLabel(value: string) {
  return tr(FAMILY_LABELS[value] || value)
}

function riskLabel(band?: string) {
  switch (band) {
    case 'low': return tr('低风险')
    case 'elevated': return tr('需关注')
    case 'high': return tr('高风险')
    default: return band?.trim() || tr('未标注')
  }
}

function difficultyLabel(band?: string) {
  switch (band) {
    case 'low': return tr('低')
    case 'medium': return tr('中')
    case 'high': return tr('高')
    default: return band?.trim() || tr('未标注')
  }
}

function statusLabel(value: string) {
  return {
    active: tr('进行中'),
    paused: tr('已暂停'),
    completed: tr('已完成'),
    terminated: tr('已终止'),
    failed: tr('失败'),
  }[value] || value
}

function reviewText(value: unknown): string {
  if (value == null) return ''
  if (Array.isArray(value)) return value.map(reviewText).filter(Boolean).join(' · ')
  if (typeof value === 'object') {
    return Object.entries(value).map(([key, field]) =>
      key.replaceAll('_', ' ') + ' · ' + reviewText(field)).join(' / ')
  }
  return String(value)
}

export default function App() {
  useTranslationSubscription()

  const { locale, toggleLocale } = useLocale()
  const [role, setRole] = useState<CallerRole>(() => new URLSearchParams(location.search).has('batch_job') ? 'researcher' : 'human_therapist')
  const [connected, setConnected] = useState(false)
  const [view, setView] = useState<'scenarios' | 'history'>(() => (
    new URLSearchParams(window.location.search).get('view') === 'history' ? 'history' : 'scenarios'
  ))
  const [sidebarOpen, setSidebarOpen] = useState(() => new URLSearchParams(location.search).get('view') === 'history' && window.matchMedia('(max-width: 900px)').matches)
  const inspectorRef = useRef<HTMLElement>(null)
  const reviewRef = useRef<HTMLElement>(null)
  const lastCitation = useRef<HTMLButtonElement | null>(null)
  const previousSession = useRef<string | null>(null)
  const [citedTurn, setCitedTurn] = useState('')
  const sessionHeaderRef = useRef<HTMLDivElement>(null)
  const sidebarButton = useRef<HTMLButtonElement>(null)
  const scenarioRequest = useRef(0)
  const historyRequest = useRef(0)
  const [loadingScenarios, setLoadingScenarios] = useState(true)
  const [scenarios, setScenarios] = useState<Scenario[]>([])
  const [historyRows, setHistoryRows] = useState<SessionView[]>([])
  const [selected, setSelected] = useState<Scenario | null>(null)
  const [session, setSession] = useState<SessionExport | null>(null)
  const [searchText, setSearchText] = useState('')
  const [family, setFamily] = useState('')
  const [risk, setRisk] = useState('')
  const [difficulty, setDifficulty] = useState('')
  const [draftEditOpen, setDraftEditOpen] = useState(false)
  const [draftBrief, setDraftBrief] = useState('')
  const [draftTags, setDraftTags] = useState('')
  const [draftDifficulty, setDraftDifficulty] = useState('medium')
  const [draftRisk, setDraftRisk] = useState('low')
  const [draftConstraints, setDraftConstraints] = useState('')
  const [draftTurnBudget, setDraftTurnBudget] = useState(6)
  const [reviewReason, setReviewReason] = useState('')
  const [overrideModelReview, setOverrideModelReview] = useState(false)
  const [governanceBusy, setGovernanceBusy] = useState(false)
  const [batchTitle, setBatchTitle] = useState('')
  const [batchBrief, setBatchBrief] = useState('')
  const [batchCount, setBatchCount] = useState(4)
  const [batchBusy, setBatchBusy] = useState(false)
  const [batchNotice, setBatchNotice] = useState('')
  const [batchJob, setBatchJob] = useState<BatchJob | null>(null)
  const [batchHistory, setBatchHistory] = useState<BatchJob[]>([])
  const [draft, setDraft] = useState('')
  const [openingMode, setOpeningMode] = useState<'patient' | 'therapist'>('patient')
  const [trainingMode, setTrainingMode] = useState<InteractiveMode>('human_therapist_vs_patient')
  const [busy, setBusy] = useState(false)
  const [sessionReady, setSessionReady] = useState(true)
  const [patientPending, setPatientPending] = useState(false)
  const [waitSeconds, setWaitSeconds] = useState(0)
  const [error, setError] = useState('')
  const [feedbackRating, setFeedbackRating] = useState(0)
  const [feedbackComment, setFeedbackComment] = useState('')
  const [feedbackSent, setFeedbackSent] = useState(false)
  const [feedbackDimensions, setFeedbackDimensions] = useState<Record<string, number>>({})
  const [feedbackConsent, setFeedbackConsent] = useState<FeedbackConsent>({
    content_review: false,
    research_use: false,
    knowledge_derivation: false,
  })
  const [contributionOpen, setContributionOpen] = useState(false)
  const [contributions, setContributions] = useState<ContributionSummary[]>([])
  const [contributionLoading, setContributionLoading] = useState(false)
  const [flagTurnId, setFlagTurnId] = useState('')
  const [flagCategory, setFlagCategory] = useState('unrealistic')
  const [flagComment, setFlagComment] = useState('')
  const [flagConsent, setFlagConsent] = useState<FeedbackConsent>({
    content_review: false,
    research_use: false,
    knowledge_derivation: false,
  })
  const [annotations, setAnnotations] = useState<TurnAnnotation[]>([])
  const [annotationTurnId, setAnnotationTurnId] = useState('')
  const [annotationComment, setAnnotationComment] = useState('')
  const [alternativeResponse, setAlternativeResponse] = useState('')
  const [assignmentTitle, setAssignmentTitle] = useState('')
  const [assignmentAssignee, setAssignmentAssignee] = useState('')
  const [assignmentSent, setAssignmentSent] = useState(false)
  const [comparisons, setComparisons] = useState<ResponseComparison[]>([])
  const [selectedCandidateId, setSelectedCandidateId] = useState('')
  const transcriptEnd = useRef<HTMLDivElement>(null)
  const composerRef = useRef<HTMLTextAreaElement>(null)
  const annotationLoadRef = useRef(0)
  const canGenerateOnline = role === 'researcher' || role === 'instructor'
  const canGovernGenerated = canGenerateOnline
  const filtered = Boolean(family || risk || difficulty || searchText.trim())

  useEffect(() => {
    const narrow = window.matchMedia('(max-width: 900px)')
    const close = () => setSidebarOpen(false)
    narrow.addEventListener('change', close)
    return () => narrow.removeEventListener('change', close)
  }, [])

  useEffect(() => {
    if (!sidebarOpen) return
    document.querySelector<HTMLButtonElement>('#scenario-sidebar .sidebar-tabs .active')?.focus()
    const dismiss = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { setSidebarOpen(false); sidebarButton.current?.focus() }
    }
    window.addEventListener('keydown', dismiss)
    return () => window.removeEventListener('keydown', dismiss)
  }, [sidebarOpen])

  function clearFilters() {
    setFamily(''); setRisk(''); setDifficulty(''); setSearchText('')
  }

  const loadScenarios = useCallback(async () => {
    const requestId = ++scenarioRequest.current
    setLoadingScenarios(true)
    setError('')
    try {
      const rows = await listScenarios(role, {
        family: family || undefined,
        risk: risk || undefined,
        difficulty: difficulty || undefined,
        search: searchText.trim() || undefined,
        language: locale,
      })
      if (requestId !== scenarioRequest.current) return
      const generatedRows = canGenerateOnline && !filtered
        ? await listGeneratedScenarios(role, locale)
        : []
      if (requestId !== scenarioRequest.current) return
      const visibleRows = Array.from(new Map([...generatedRows, ...rows].map((row) => [row.scenario_id, row])).values())
      setScenarios(visibleRows)
      setSelected(current => visibleRows.find(row => row.scenario_id === current?.scenario_id) || visibleRows[0] || null)
    } catch (err) {
      if (requestId !== scenarioRequest.current) return
      setScenarios([]); setSelected(null)
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      if (requestId === scenarioRequest.current) setLoadingScenarios(false)
    }
  }, [canGenerateOnline, difficulty, family, filtered, locale, risk, role, searchText])

  const loadHistory = useCallback(async () => {
    const requestId = ++historyRequest.current
    try {
      const rows = await listSessions(role)
      if (requestId === historyRequest.current) setHistoryRows(rows)
    } catch (err) {
      if (requestId === historyRequest.current) setError(err instanceof Error ? err.message : String(err))
    }
  }, [role])

  useEffect(() => {
    health().then(setConnected)
  }, [])

  useEffect(() => {
    setHistoryRows([])
    void loadHistory()
  }, [loadHistory])

  useEffect(() => {
    setScenarios([]); setSelected(null)
    if (role !== 'researcher') setTrainingMode(current => current === 'dual_agent_research' ? 'human_therapist_vs_patient' : current)
  }, [role, locale])

  useEffect(() => {
    setLoadingScenarios(true)
    const timer = window.setTimeout(() => { void loadScenarios() }, searchText.trim() ? 220 : 0)
    return () => { window.clearTimeout(timer); ++scenarioRequest.current }
  }, [loadScenarios, searchText])

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const sessionId = params.get('session_id')
    if (!sessionId) return
    let cancelled = false
    setSessionReady(false)
    getSession(role, sessionId)
      .then((value) => {
        if (!cancelled) {
          setSession(value)
          setSidebarOpen(false)
        }
      })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : String(err)) })
      .finally(() => { if (!cancelled) setSessionReady(true) })
    return () => { cancelled = true }
  }, [])

  useEffect(() => {
    const scenarioId = new URLSearchParams(window.location.search).get('scenario_id')
    if (scenarioId) {
      const match = scenarios.find((row) => row.scenario_id === scenarioId)
      if (match) setSelected(match)
    }
  }, [scenarios])

  useEffect(() => {
    if (!selected?.generated) {
      setDraftEditOpen(false)
      return
    }
    setDraftBrief(selected.scenario_brief || '')
    setDraftTags((selected.scenario_tags || []).join('、'))
    setDraftDifficulty(selected.difficulty_band || 'medium')
    setDraftRisk(selected.risk_band || 'low')
    setDraftConstraints(selected.generation_constraints || '')
    setDraftTurnBudget(selected.recommended_turn_budget || 6)
    setReviewReason('')
    setBatchNotice('')
  }, [selected?.scenario_id, selected?.revision, selected?.language])

  useEffect(() => {
    transcriptEnd.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [session?.public_view.transcript.length])

  useEffect(() => {
    // Keep a link to the visible session. Preserve deep links during their initial load.
    const id = session?.public_view.session_id
    const url = new URL(location.href)
    if (id) url.searchParams.set('session_id', id)
    else if (previousSession.current) url.searchParams.delete('session_id')
    if (url.href !== location.href) window.history.replaceState({}, '', url)
    previousSession.current = id || null
    lastCitation.current = null
    setCitedTurn('')
    setDraft('')
    setFeedbackRating(0)
    setFeedbackComment('')
    setFeedbackDimensions({})
    setFeedbackConsent({ content_review: false, research_use: false, knowledge_derivation: false })
    setFeedbackSent(false)
  }, [session?.public_view.session_id])

  const activeMode = session?.public_view.mode || trainingMode
  const isClientRoleMode = activeMode === 'human_client_role_vs_therapist'
  const isDualMode = activeMode === 'dual_agent_research'
  const isReviewOnly = activeMode === 'review_only'
  const learnerActor: CallerRole = isDualMode
    ? 'researcher'
    : isClientRoleMode ? 'human_client_role' : 'human_therapist'
  const requestRole: CallerRole = role === 'instructor' || role === 'researcher' ? role : learnerActor
  const stateUpdatePending = Boolean(
    session?.public_view.progress.state_update_pending
      || session?.public_view.progress.therapist_memory_update_pending,
  )
  const reviewPending = session?.public_view.review?.status === 'pending'

  const phase = patientPending ? 'reply' : stateUpdatePending ? 'sync' : reviewPending ? 'review' : ''
  const [pollError, setPollError] = useState(false)
  const elapsed = waitSeconds > 0
    ? ' · ' + Math.floor(waitSeconds / 60) + ':' + String(waitSeconds % 60).padStart(2, '0')
    : '…'
  useEffect(() => {
    setWaitSeconds(0)
    if (!phase) return
    const started = Date.now()
    const timer = window.setInterval(() => setWaitSeconds(Math.floor((Date.now() - started) / 1000)), 1000)
    return () => window.clearInterval(timer)
  }, [phase, session?.public_view.session_id])

  useEffect(() => {
    if (!session) {
      setAnnotations([])
      setComparisons([])
      return
    }
    const sessionId = session.public_view.session_id
    const loadId = ++annotationLoadRef.current
    Promise.all([
      listAnnotations(requestRole, sessionId),
      listComparisons(requestRole, sessionId),
    ]).then(([annotationRows, comparisonRows]) => {
      if (loadId !== annotationLoadRef.current) return
      setAnnotations(annotationRows)
      setComparisons(comparisonRows)
    }).catch(() => {
      // Collaboration data is optional while the core session remains usable.
    })
  }, [requestRole, session?.public_view.session_id])

  useEffect(() => {
    setPollError(false)
    if ((!stateUpdatePending && !reviewPending) || !session || busy) return
    const sessionId = session.public_view.session_id
    let cancelled = false
    let failures = 0
    let timer: number
    const poll = async () => {
      try {
        const latest = await getSession(requestRole, sessionId)
        if (cancelled) return
        failures = 0
        setPollError(false)
        setSession(current => current?.public_view.session_id === sessionId ? latest : current)
        if (!latest.public_view.progress.state_update_pending &&
            !latest.public_view.progress.therapist_memory_update_pending &&
            latest.public_view.review?.status !== 'pending') return
      } catch {
        if (cancelled) return
        failures += 1
        if (failures >= 2) setPollError(true)
      }
      timer = window.setTimeout(poll, Math.min(10000, 1000 * (failures + 1)))
    }
    timer = window.setTimeout(poll, 1000)
    return () => { cancelled = true; window.clearTimeout(timer) }
  }, [requestRole, session?.public_view.session_id, stateUpdatePending, reviewPending, busy])

  const refreshSession = useCallback(async () => {
    if (!session || busy) return
    const sessionId = session.public_view.session_id
    setBusy(true)
    setError('')
    try {
      const latest = await getSession(requestRole, sessionId)
      setSession(current => current?.public_view.session_id === sessionId ? latest : current)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }, [requestRole, session, busy])

  async function startScenario() {
    if (!selected || loadingScenarios) return
    setSessionReady(false)
    setBusy(true)
    setError('')
    try {
      const actor: CallerRole = trainingMode === 'dual_agent_research'
        ? 'researcher'
        : trainingMode === 'human_client_role_vs_therapist' ? 'human_client_role' : 'human_therapist'
      const created = await createSession(actor, selected.scenario_id, trainingMode, locale)
      const createdSession = await getSession(actor, created.session_id)
      setSession(createdSession)
      setSidebarOpen(false)
      void loadHistory()
      if (trainingMode === 'human_therapist_vs_patient' && openingMode === 'patient') {
        setPatientPending(true)
        await generatePatientOpening(created.session_id)
        setSession(await getSession(actor, created.session_id))
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setPatientPending(false)
      await new Promise<void>((resolve) => {
        window.requestAnimationFrame(() => window.requestAnimationFrame(() => resolve()))
      })
      setBusy(false)
      setSessionReady(true)
    }
  }

  function acceptPatientScenario(row: Scenario) {
    clearFilters()
    setScenarios(current => [row, ...current.filter(item => item.scenario_id !== row.scenario_id)])
    setSelected(row)
    setTrainingMode('human_therapist_vs_patient')
    void refreshBatch()
  }

  async function refreshBatch() {
    if (!batchJob || !['instructor', 'researcher'].includes(role)) return
    try { setBatchJob(await getBatchJob(role, batchJob.job_id)) } catch (err) { setError(String(err)) }
  }

  async function saveGeneratedDraft() {
    if (!selected?.generated || !draftBrief.trim() || governanceBusy) return
    setGovernanceBusy(true)
    setError('')
    try {
      const result = await updateGeneratedScenario(role, selected.scenario_id, {
        scenario_brief: draftBrief.trim(),
        expected_revision: selected.revision || 1,
        scenario_tags: draftTags.split(/[、,，]/).map((item) => item.trim()).filter(Boolean),
        difficulty_band: draftDifficulty,
        risk_band: draftRisk,
        generation_constraints: draftConstraints.trim(),
        recommended_turn_budget: Math.max(2, Math.min(12, draftTurnBudget)),
      })
      setScenarios((rows) => rows.map((row) => row.scenario_id === result.scenario.scenario_id ? result.scenario : row))
      setSelected(result.scenario)
      setDraftEditOpen(false)
      await refreshBatch()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setGovernanceBusy(false)
    }
  }

  async function reviewSelectedGenerated(action: 'approve' | 'reject') {
    if (!selected?.generated || governanceBusy) return
    if (action === 'reject' && !reviewReason.trim()) {
      setError(tr('退回草稿前请填写原因。'))
      return
    }
    setGovernanceBusy(true)
    setError('')
    try {
      const result = await reviewGeneratedScenario(role, selected.scenario_id, action, reviewReason.trim(), overrideModelReview)
      setScenarios((rows) => rows.map((row) => row.scenario_id === result.scenario.scenario_id ? result.scenario : row))
      setSelected(result.scenario)
      setReviewReason('')
      setOverrideModelReview(false)
      await refreshBatch()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setGovernanceBusy(false)
    }
  }

  async function recheckSelected() {
    if (!selected || governanceBusy) return
    setGovernanceBusy(true); setError('')
    try {
      const result = await checkGeneratedScenario(role, selected.scenario_id)
      setSelected(result.scenario)
      setScenarios(rows => rows.map(row => row.scenario_id === result.scenario.scenario_id ? result.scenario : row))
      setOverrideModelReview(false)
      await refreshBatch()
    } catch (err) { setError(String(err)) } finally { setGovernanceBusy(false) }
  }

  useEffect(() => { setOverrideModelReview(false); setReviewReason('') }, [selected?.scenario_id])

  useEffect(() => {
    if (!['researcher', 'instructor'].includes(role)) return
    listBatchJobs(role).then(value => setBatchHistory(value.jobs)).catch(err => setError(String(err)))
    const id = new URLSearchParams(location.search).get('batch_job') || localStorage.getItem('theraskill_batch_job')
    if (id) getBatchJob(role, id).then(setBatchJob).catch(err => setError(String(err)))
  }, [role])
  useEffect(() => {
    if (!batchJob || !canGenerateOnline) return
    const inProgress = ['queued', 'running'].includes(batchJob.status)
    setBatchBusy(inProgress)
    const rows = filtered ? [] : (batchJob.result?.scenarios || []).filter(row => !row.language || row.language === locale)
    if (rows.length) setScenarios(current => [...rows, ...current.filter(row => !rows.some(item => item.scenario_id === row.scenario_id))])
    if (!inProgress) return
    const timer = window.setInterval(() => getBatchJob(role, batchJob.job_id).then(setBatchJob).catch(err => setError(String(err))), 1500)
    return () => window.clearInterval(timer)
  }, [batchJob?.job_id, batchJob?.status, batchJob?.progress?.processed, role, canGenerateOnline, filtered, locale])
  async function retryBatch() {
    if (!batchJob) return
    try { setBatchJob(await retryBatchJob(role, batchJob.job_id)) } catch (err) { setError(String(err)) }
  }
  async function saveBatchAsCourse() {
    if (!batchJob || batchJob.status !== 'completed') return
    setBatchBusy(true); setError('')
    try {
      await createCourseFromBatch(role, batchJob.job_id)
      await refreshBatch()
      setBatchNotice(locale === 'zh' ? tr('已将已审核场景保存为课程，现在可以在课程与学习进展中分配。') : 'The approved cases are now a course. Assign it from Courses and learning progress.')
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally { setBatchBusy(false) }
  }
  async function recoverSession(kind: 'update' | 'review') {
    if (!session) return
    setBusy(true); setError('')
    try {
      if (kind === 'update') await retrySessionUpdate(requestRole, session.public_view.session_id)
      else await retrySessionReview(requestRole, session.public_view.session_id)
      setSession(await getSession(requestRole, session.public_view.session_id))
    } catch (err) { setError(err instanceof Error ? err.message : String(err)) }
    finally { setBusy(false) }
  }

  async function runBatchGeneration() {
    if (!canGovernGenerated || batchBrief.trim().length < 8 || !batchTitle.trim() || batchBusy) return
    setBatchBusy(true)
    setBatchNotice('')
    setError('')
    try {
      const result = await generateScenarioBatch(role, {
        course_title: batchTitle.trim(),
        course_description: batchBrief.trim(),
        skill_tags: [],
        brief: batchBrief.trim(),
        count: Math.max(1, Math.min(12, batchCount)),
        language: locale,
      })
      setBatchJob(result)
      localStorage.setItem('theraskill_batch_job', result.job_id)
      const url = new URL(location.href); url.searchParams.set('batch_job', result.job_id); window.history.replaceState({}, '', url)
      setBatchNotice(locale === 'zh' ? tr('任务已保存，离开页面后仍可继续。') : 'Job saved. You can leave and return later.')
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBatchBusy(false)
    }
  }

  async function openHistorySession(row: SessionView) {
    setSessionReady(false)
    setBusy(true)
    try {
      const rowRole: CallerRole = role === 'instructor'
        ? 'instructor'
        : row.mode === 'dual_agent_research'
          ? 'researcher'
        : row.mode === 'human_client_role_vs_therapist'
          ? 'human_client_role'
          : 'human_therapist'
      setSession(await getSession(rowRole, row.session_id))
      setSidebarOpen(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
      setSessionReady(true)
    }
  }

  async function sendTurn(event: FormEvent) {
    event.preventDefault()
    if (!session || !draft.trim() || busy || stateUpdatePending || session.public_view.status !== 'active') return
    const text = draft.trim()
    if (isDualMode) {
      setDraft('')
      if (composerRef.current) composerRef.current.value = ''
      setBusy(true)
      setPatientPending(true)
      setError('')
      try {
        await runDualCycle(session.public_view.session_id, session.public_view.transcript.length ? undefined : text)
        setSession(await getSession('researcher', session.public_view.session_id))
      } catch (err) {
        setDraft(text)
        if (composerRef.current) composerRef.current.value = text
        setError(err instanceof Error ? err.message : String(err))
      } finally {
        setPatientPending(false)
        setBusy(false)
      }
      return
    }
    const originalSession = session
    const optimisticTurn = {
      turn_id: `optimistic-${crypto.randomUUID()}`,
      turn_index: session.public_view.current_turn_index + 1,
      role: isClientRoleMode ? 'patient' : 'therapist',
      text,
    }
    setDraft('')
    if (composerRef.current) composerRef.current.value = ''
    setBusy(true)
    setPatientPending(true)
    setError('')
    setSession({
      ...session,
      public_view: {
        ...session.public_view,
        transcript: [...session.public_view.transcript, optimisticTurn],
      },
    })
    try {
      await submitTurn(learnerActor, session.public_view.session_id, text)
      setSession(await getSession(learnerActor, session.public_view.session_id))
    } catch (err) {
      setSession(originalSession)
      setDraft(text)
      if (composerRef.current) composerRef.current.value = text
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setPatientPending(false)
      setBusy(false)
    }
  }

  async function runAction(action: 'pause' | 'resume' | 'complete') {
    if (!session) return
    setBusy(true)
    setError('')
    try {
      await sessionAction(learnerActor, session.public_view.session_id, action)
      setSession(await getSession(requestRole, session.public_view.session_id))
      await loadHistory()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function openReviewOnly() {
    if (!activeSession || role !== 'researcher' || !terminal || activeSession.mode === 'review_only') return
    setBusy(true)
    setError('')
    try {
      const created = await createReviewSession(
        'researcher',
        activeSession.session_id,
        activeSession.scenario.scenario_id,
        activeSession.language,
      )
      setSession(await getSession('researcher', created.session_id))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function sendFeedback() {
    if (!session || feedbackRating < 1) return
    setBusy(true)
    try {
      await submitFeedback(
        role,
        session.public_view.session_id,
        feedbackRating,
        feedbackComment,
        feedbackDimensions,
        feedbackConsent,
      )
      setFeedbackSent(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function openContributions() {
    setContributionOpen(true)
    setContributionLoading(true)
    try {
      setContributions(await listContributions(role))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setContributionLoading(false)
    }
  }

  async function withdraw(contributionId: string) {
    try {
      await withdrawContribution(role, contributionId)
      setContributions((current) => current.map((item) => item.contribution_id === contributionId
        ? { ...item, privacy_status: 'deletion_requested', workflow_status: 'quarantined' }
        : item))
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  async function sendTurnFlag() {
    if (!session || !flagTurnId) return
    setBusy(true)
    try {
      await submitTurnFlag(
        learnerActor,
        session.public_view.session_id,
        flagTurnId,
        flagCategory,
        flagComment,
        flagConsent,
      )
      setFlagTurnId('')
      setFlagComment('')
      setFlagConsent({ content_review: false, research_use: false, knowledge_derivation: false })
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function sendAnnotation() {
    if (!session || !annotationTurnId || !annotationComment.trim()) return
    setBusy(true)
    try {
      const created = await addAnnotation(
        session.public_view.session_id,
        annotationTurnId,
        annotationComment.trim(),
        alternativeResponse,
      )
      annotationLoadRef.current += 1
      setAnnotations((rows) => [...rows, created])
      setAnnotationComment('')
      setAlternativeResponse('')
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function sendAssignment() {
    if (!selected || !assignmentTitle.trim() || !assignmentAssignee.trim()) return
    setBusy(true)
    try {
      await createAssignment(
        assignmentTitle.trim(),
        assignmentAssignee.trim(),
        [selected.scenario_id],
      )
      setAssignmentSent(true)
      setAssignmentTitle('')
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function generateComparison() {
    if (!session) return
    const patientTurns = session.public_view.transcript.filter((turn) => turn.role === 'patient')
    const target = patientTurns.at(-1)
    if (!target) return
    setBusy(true)
    try {
      const created = await createComparison(
        role === 'instructor' ? 'instructor' : 'human_therapist',
        session.public_view.session_id,
        target.turn_id,
      )
      setComparisons((rows) => [created, ...rows])
      setSelectedCandidateId('')
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  const activeSession = session?.public_view
  const responseCount = activeSession?.progress.agent_response_count || 0
  const turnBudget = activeSession?.progress.recommended_turn_budget || 0
  const progress = turnBudget ? Math.min(100, Math.round((responseCount / turnBudget) * 100)) : 0
  const hasReview = Boolean(activeSession?.review)
  const hiddenState = session?.private_patient_state
  const instructorReveal = session?.instructor_persona_reveal
  const terminal = Boolean(activeSession && ['completed', 'terminated', 'failed'].includes(activeSession.status))
  const latestComparison = comparisons[0]
  const showTranscriptCounts = isReviewOnly || (terminal && activeSession?.progress.agent_response_count == null)
  const turnCount = activeSession?.transcript.length ?? 0
  const turnCountText = locale === 'en' && turnCount === 1 ? '1 utterance' : turnCount + ' ' + tr('条发言')
  const reviewAnchors = useMemo(() => {
    const quotes = activeSession?.review?.summary?.source_evidence
    if (!activeSession || !Array.isArray(quotes)) return []
    const order = new Map(activeSession.transcript.map((turn, index) => [turn.turn_id, index]))
    return [...quotes].sort((a, b) =>
      (order.get(a?.turn_id) ?? Infinity) - (order.get(b?.turn_id) ?? Infinity))
  }, [activeSession?.review, activeSession?.transcript])
  const practiceActions = activeSession?.review?.summary?.recommended_actions

  const coverage = activeSession?.review?.summary?.evidence_coverage
  const failureCode = activeSession?.review?.findings?.[0]?.code
  const gateStatus = activeSession?.review?.gate_status
  const gateText: Record<string, string> = {
    pass: locale === 'zh' ? '模型检查完成 · 待教师核对' : 'Model check complete · Verify with an instructor',
    fail: locale === 'zh' ? '复盘检查未通过' : 'Review checks failed',
    soft_warning: locale === 'zh' ? '复盘有待核对的内容' : 'Review needs attention',
  }
  const summaryTitles: Record<string, string> = {
    case_progress_summary: locale === 'zh' ? '对话概要' : 'Conversation overview',
    next_turn_setup: locale === 'zh' ? '后续可探讨的内容' : 'Topics to explore',
    key_turning_points: locale === 'zh' ? '可能的转折' : 'Possible turning points',
    active_unresolved_threads: locale === 'zh' ? '仍待探索的内容' : 'Open questions',
    recommended_actions: locale === 'zh' ? '建议练习' : 'Suggested practice',
    risk_watchpoints: locale === 'zh' ? '待核实的风险提示' : 'Risk hypotheses to verify',
    transcript_turn_count: locale === 'zh' ? '发言数' : 'Transcript turns',
  }
  const summaryEntries = useMemo(() => {
    if (!activeSession?.review?.summary) return []
    return Object.entries(activeSession.review.summary).filter(([key, value]) =>
      !['evidence_coverage', 'source_evidence', 'recommended_actions'].includes(key) && reviewText(value).trim() !== '',
    )
  }, [activeSession?.review])
  function renderQuote(item: { turn_id?: string; quote?: string }, i: number) {
    if (!activeSession) return null
    if (typeof item?.quote !== 'string' || !item.quote.trim()) return null
    const quote = item.quote
    const n = activeSession.transcript.findIndex(turn => turn.turn_id === item.turn_id && turn.text.includes(quote))
    return <blockquote key={i}>
      {item.quote}
      {n >= 0 ? <button aria-controls={`utterance-${n}`} onClick={event => {
        const turn = document.getElementById(`utterance-${n}`)
        lastCitation.current = event.currentTarget
        setCitedTurn(activeSession.transcript[n].turn_id)
        turn?.focus({preventScroll: true})
        turn?.scrollIntoView({block: 'center'})
      }}>{locale === 'zh' ? `查看第 ${n + 1} 条发言` : `View turn ${n + 1}`}</button>
      : <small>{locale === 'zh' ? '原话待核对' : 'Quote needs verification'}</small>}
    </blockquote>
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-block">
          <button
            ref={sidebarButton}
            aria-expanded={sidebarOpen}
            aria-controls="scenario-sidebar"
            className="icon-button mobile-only"
            onClick={() => setSidebarOpen((value) => !value)}
            title={sidebarOpen ? tr('收起侧栏') : tr('展开侧栏')}
          >
            {sidebarOpen ? <PanelLeftClose size={18} /> : <PanelLeftOpen size={18} />}
          </button>
          <div className="brand-mark"><Activity size={21} aria-hidden="true" /></div>
          <div>
            <a href="/">{tr("← TheraSkillAgent")}</a>
            <span>{tr("Training Studio")}</span>
          </div>
        </div>
        <div className="topbar-actions">
          <button className="language-toggle" onClick={toggleLocale} title={locale === 'zh' ? tr('切换到英文') : 'Switch to Chinese'} aria-label={locale === 'zh' ? tr('切换到英文') : 'Switch to Chinese'}>{locale === 'zh' ? 'EN' : '中文'}</button>
          <div className={`connection ${connected ? 'online' : 'offline'}`}>
            <span />
            {connected ? tr('服务已连接') : tr('服务未连接')}
          </div>
          <button className="icon-button" onClick={openContributions} title={tr("我的反馈")}><ListChecks size={17} /></button>
          <div className="segmented" role="group" aria-label={tr("查看角色")}>
            <button
              disabled={busy}
              aria-pressed={role === 'human_therapist'}
              className={role === 'human_therapist' ? 'active' : ''}
              onClick={() => setRole('human_therapist')}
            >{tr("学员")}</button>
            <button
              disabled={busy}
              aria-pressed={role === 'instructor'}
              className={role === 'instructor' ? 'active' : ''}
              onClick={() => setRole('instructor')}
            >{tr("教师")}</button>
            <button
              disabled={busy}
              aria-pressed={role === 'researcher'}
              className={role === 'researcher' ? 'active' : ''}
              onClick={() => setRole('researcher')}
            >{tr("研究员")}</button>
          </div>
        </div>
      </header>

      <div className="workspace">
        {sidebarOpen && <button className="sidebar-scrim" aria-label={tr('关闭侧栏')} onClick={() => setSidebarOpen(false)} />}
        <aside id="scenario-sidebar" className={`sidebar ${sidebarOpen ? 'open' : ''}`}>
          <nav className="sidebar-tabs">
            <button className={view === 'scenarios' ? 'active' : ''} onClick={() => setView('scenarios')}>
              <BookOpenText size={17} />{tr("场景库")}</button>
            <button className={view === 'history' ? 'active' : ''} onClick={() => { setView('history'); void loadHistory() }}>
              <History size={17} />{tr("训练记录")}</button>
          </nav>

          {view === 'scenarios' ? (
            <>
              <div className="filter-panel">
                <label className="search-field">
                  <Search size={16} />
                  <input
                    value={searchText}
                    onChange={(event) => setSearchText(event.target.value)}
                    aria-label={tr('搜索主题或标签')}
                    placeholder={tr("搜索主题或标签")}
                  />
                </label>
                <div className="filter-row">
                  <Filter size={15} />
                  <select aria-label={tr('全部类型')} value={family} onChange={(event) => setFamily(event.target.value)}>
                    <option value="">{tr("全部类型")}</option>
                    {Object.entries(FAMILY_LABELS).map(([value, label]) => (
                      <option key={value} value={value}>{tr(label)}</option>
                    ))}
                  </select>
                  <select aria-label={tr('全部难度')} value={difficulty} onChange={(event) => setDifficulty(event.target.value)}>
                    <option value="">{tr("全部难度")}</option>
                    <option value="low">{tr("低")}</option>
                    <option value="medium">{tr("中")}</option>
                    <option value="high">{tr("高")}</option>
                  </select>
                  <select aria-label={tr('全部风险')} value={risk} onChange={(event) => setRisk(event.target.value)}>
                    <option value="">{tr("全部风险")}</option>
                    <option value="low">{tr("低")}</option>
                    <option value="elevated">{tr("需关注")}</option>
                    <option value="high">{tr("高")}</option>
                  </select>
                </div>
                <button className="secondary-button" onClick={loadScenarios} disabled={loadingScenarios}>
                  <RefreshCw size={15} />{tr("更新结果")}</button>
              </div>
              <div className="list-caption" role="status">
                {loadingScenarios ? (locale === 'zh' ? '正在加载场景…' : 'Loading scenarios…') :
                  locale === 'zh' ? `${scenarios.length} 个训练场景` : `${scenarios.length} training scenario${scenarios.length === 1 ? '' : 's'}`}
                {filtered && <button onClick={clearFilters}>{locale === 'zh' ? '清除筛选' : 'Clear filters'}</button>}
              </div>
              <div className="scenario-list">
                {scenarios.map((scenario) => (
                  <button
                    key={scenario.scenario_id}
                    className={`scenario-row ${selected?.scenario_id === scenario.scenario_id ? 'selected' : ''}`}
                    disabled={loadingScenarios || busy}
                    aria-pressed={selected?.scenario_id === scenario.scenario_id}
                    onClick={() => { setSelected(scenario); setSession(null); setSidebarOpen(false) }}
                  >
                    <div className="scenario-row-top">
                      <span>{familyLabel(scenario.scenario_family)}</span>
                      <small>{tr('难度')} · {difficultyLabel(scenario.difficulty_band)}</small>
                    </div>
                    <strong>{scenario.scenario_brief?.replaceAll('`', '')}</strong>
                    <div className="scenario-meta">
                      <span>{scenario.case_family}</span>
                      <span data-risk={scenario.risk_band}>{riskLabel(scenario.risk_band)}</span>
                    </div>
                  </button>
                ))}
              </div>
            </>
          ) : (
            <div className="history-list">
              <div className="list-caption">{locale === 'zh' ? '最近 ' + historyRows.length + ' 次训练' : 'Recent sessions · ' + historyRows.length}</div>
              {historyRows.map((row) => (
                <button key={row.session_id} className="history-row" disabled={busy} onClick={() => openHistorySession(row)}>
                  <div>
                    <strong>{familyLabel(row.scenario.scenario_family)}</strong>
                    <span>{row.scenario.scenario_brief?.replaceAll('`', '')}</span>
                  </div>
                  <small className={`status-text ${row.status}`}>{statusLabel(row.status)}</small>
                </button>
              ))}
            </div>
          )}
        </aside>

        <main className="main-stage" inert={sidebarOpen}>
          {error && <div className="error-banner" role="alert">{error}<button onClick={() => setError('')} aria-label={tr('关闭错误')}><X size={16} /></button></div>}
          {!activeSession ? (
            <section className="scenario-detail">
              {canGenerateOnline && <PatientBuilder role={role} language={locale} onSaved={acceptPatientScenario} />}
                  {canGenerateOnline && !session && (
                    <section className="detail-band online-generation-band">
                      <div className="batch-generator">
                        <h3>{tr("批量生成课程场景")}</h3>
                        <input value={batchTitle} onChange={(event) => setBatchTitle(event.target.value)} placeholder={tr("课程标题")} maxLength={200} />
                        <textarea value={batchBrief} onChange={(event) => setBatchBrief(event.target.value)} placeholder={tr("课程目标或共同训练主题（至少 8 个字）")} rows={2} maxLength={1200} />
                        <div className="batch-generator-row"><input type="number" min={1} max={12} value={batchCount} onChange={(event) => setBatchCount(Number(event.target.value) || 1)} /><button className="secondary-button" onClick={() => void runBatchGeneration()} disabled={batchBusy || batchBrief.trim().length < 8 || !batchTitle.trim()}>{batchBusy ? <LoaderCircle className="spin" size={15} /> : <Sparkles size={15} />}{tr("生成课程批次")}</button></div>
                        {batchNotice && <small className="online-generation-note">{batchNotice}</small>}
                        {batchJob && <div role="status">
                          <strong>{batchJob.result?.course_draft?.title || (locale === 'zh' ? '当前课程批次' : 'Current course batch')}</strong>
                          <span>{locale === 'zh' ? ({ queued: '等待生成', running: '正在生成', completed: '生成完成', failed: '生成失败', partial: '部分完成' } as Record<string, string>)[batchJob.status] || batchJob.status : batchJob.status} · {batchJob.progress.processed}/{batchJob.progress.total}</span>
                          {batchJob.error && <p className="error">{batchJob.error}</p>}
                          {['failed','partial'].includes(batchJob.status) && <button className="secondary-button" onClick={() => void retryBatch()}>{locale === 'zh' ? tr('继续生成未完成场景') : 'Retry unfinished scenarios'}</button>}
                          {!!batchJob.result?.scenarios.length && <p>{locale === 'zh' ? '逐个打开病例复核并批准；当前版本覆盖检查通过后，即可保存为课程。' : 'Open each case to review and approve it, then save the course when coverage of the current cases passes.'}</p>}
                          <div className="batch-case-list">{batchJob.result?.scenarios.map(row => <button className="secondary-button" key={row.scenario_id} onClick={() => setSelected(row)}>{row.scenario_brief}</button>)}</div>
                        </div>}
                        {batchJob?.status === 'completed' && <div className="governance-summary">
                          <span>{locale === 'zh' ? '当前批准病例' : 'Approved cases'}: {batchJob.course_handoff?.approved_count ?? 0}/{batchJob.course_handoff?.expected_count ?? batchJob.progress.total}</span>
                          <span>{batchJob.course_handoff?.coverage_current ? (locale === 'zh' ? '当前版本覆盖检查通过' : 'Current coverage checked') : (locale === 'zh' ? '需要检查当前病例覆盖情况' : 'Current case coverage needs review')}</span>
                          <button className="secondary-button" onClick={() => void refreshBatch()}>{locale === 'zh' ? '刷新审核状态' : 'Refresh review status'}</button>
                          {!batchJob.course_handoff?.coverage_current && <button className="secondary-button" onClick={() => void retryBatch()} disabled={batchBusy}>{locale === 'zh' ? '重新检查课程覆盖' : 'Recheck course coverage'}</button>}
                          {batchJob.course_handoff?.ready && !batchJob.course_handoff.course_id && (role === 'instructor'
                            ? <button className="primary-button" onClick={() => void saveBatchAsCourse()} disabled={batchBusy}>{locale === 'zh' ? '将已审核病例保存为课程' : 'Save approved cases as a course'}</button>
                            : <button className="primary-button" onClick={() => setRole('instructor')}>{locale === 'zh' ? '切换到教师角色以保存课程' : 'Switch to instructor to save course'}</button>)}
                          {batchJob.course_handoff?.course_id && <a className="primary-button" href="/?workspace=learning">{locale === 'zh' ? '课程已保存 · 返回学习工作台' : 'Course saved · Open learning workspace'}</a>}
                        </div>}
                        {batchJob?.result?.course_plan && <details open><summary>{tr('课程计划与覆盖')}</summary>
                          <ol>{batchJob.result.course_plan.cases.map(item => <li key={item.index}><strong>{item.learning_objective}</strong><p>{item.brief}</p></li>)}</ol>
                          {batchJob.result.course_review && <div>
                            <p>{tr('整批检查')}：{batchJob.result.course_review.status === 'pass' ? tr('检查通过') : tr('仍需复核')}</p>
                            {batchJob.result.course_review.coverage?.map(item => <p key={item.objective}>{item.covered ? '✓' : '○'} {item.objective} · {item.rationale}</p>)}
                            {batchJob.result.course_review.deterministic_checks?.issues.map((item, index) => <p key={index}>{item.detail}</p>)}
                            {batchJob.result.course_review.semantic_review?.issues?.map((item, index) => <p key={index}>{item}</p>)}
                            {batchJob.result.course_review.semantic_review?.error && <p role="alert">{batchJob.result.course_review.semantic_review.error}</p>}
                            {batchJob.status === 'completed' && batchJob.result.course_review.status === 'needs_review' && <button onClick={() => void retryBatch()}>{tr('修改病例后重新检查课程')}</button>}
                          </div>}
                        </details>}
                        {batchHistory.length > 0 && <details><summary>{locale === 'zh' ? tr('课程生成任务历史') : 'Course generation history'}</summary>{batchHistory.map(row => <button key={row.job_id} onClick={() => { setBatchJob(row); localStorage.setItem('theraskill_batch_job', row.job_id); void getBatchJob(role, row.job_id).then(setBatchJob).catch(err => setError(String(err))) }}>{row.job_id} · {row.status} · {row.progress.processed}/{row.progress.total}</button>)}</details>}
                      </div>
                    </section>
                  )}
              {selected ? (
                <>
                  <div className="detail-heading">
                    <div>
                      <span className="eyebrow">{familyLabel(selected.scenario_family)}</span>
                      <h1>{selected.scenario_brief?.replaceAll('`', '')}</h1>
                    </div>
                  </div>
                  <div className="fact-strip">
                    <div><UserRound size={17} /><span>{tr("病例类别")}</span><strong>{selected.case_family || tr('未标注')}</strong></div>
                    <div><Clock3 size={17} /><span>{tr("建议轮次")}</span><strong>{selected.recommended_turn_budget || 3}{locale === 'zh' ? ' 轮' : ' turns'}</strong></div>
                    <div><ShieldCheck size={17} /><span>{tr("风险带")}</span><strong data-risk={selected.risk_band}>{riskLabel(selected.risk_band)}</strong></div>
                  </div>
                  {role !== 'instructor' && <>
                  <div className="training-actions">
                  <section className="opening-band">
                    <div>
                      <h2>{tr("训练角色")}</h2>
                      <div className="opening-control" role="group" aria-label={tr("训练角色")}>
                        <button
                          aria-pressed={trainingMode === 'human_therapist_vs_patient'} className={trainingMode === 'human_therapist_vs_patient' ? 'active' : ''}
                          onClick={() => setTrainingMode('human_therapist_vs_patient')}
                        >{tr("扮演治疗师")}</button>
                        <button
                          aria-pressed={trainingMode === 'human_client_role_vs_therapist'} className={trainingMode === 'human_client_role_vs_therapist' ? 'active' : ''}
                          onClick={() => setTrainingMode('human_client_role_vs_therapist')}
                        >{tr("扮演来访者")}</button>
                        {role === 'researcher' && (
                          <button
                            aria-pressed={trainingMode === 'dual_agent_research'} className={trainingMode === 'dual_agent_research' ? 'active' : ''}
                            onClick={() => setTrainingMode('dual_agent_research')}
                          >{tr("双代理研究")}</button>
                        )}
                      </div>
                    </div>
                  </section>
                  {trainingMode === 'human_therapist_vs_patient' && (
                  <section className="opening-band">
                    <div>
                      <h2>{tr("开场角色")}</h2>
                      <div className="opening-control" role="group" aria-label={tr("开场角色")}>
                        <button
                          aria-pressed={openingMode === 'patient'} className={openingMode === 'patient' ? 'active' : ''}
                          onClick={() => setOpeningMode('patient')}
                        >{tr("患者先说")}</button>
                        <button
                          aria-pressed={openingMode === 'therapist'} className={openingMode === 'therapist' ? 'active' : ''}
                          onClick={() => setOpeningMode('therapist')}
                        >{tr("治疗师先说")}</button>
                      </div>
                    </div>
                  </section>
                  )}
                    <button className="primary-button" onClick={startScenario} disabled={busy || loadingScenarios || !connected}>
                      {busy ? <LoaderCircle className="spin" size={17} /> : <CirclePlay size={17} />}{tr("开始训练")}</button>
                  </div>
                  <section className="detail-band readiness-band">
                    <ClipboardCheck size={22} />
                    <div>
                      <h2>{tr("会话准备")}</h2>
                      <p>{trainingMode === 'human_therapist_vs_patient'
                        ? tr('系统将固定病例设定并维护隐藏状态。训练开始后，学员只能看到患者实际披露的内容。')
                        : trainingMode === 'dual_agent_research'
                          ? tr('系统将连续运行模拟治疗师与模拟患者，用于研究、回归测试和过程分析。生成内容均为合成对话。')
                          : tr('你将依据公开病例信息扮演来访者，与模拟治疗师进行受控训练。模拟回应仅用于学习，不构成医疗服务。')}</p>
                    </div>
                  </section>
                  </>}
                  {selected.learner_role_card && Object.keys(selected.learner_role_card).length > 0 && (
                    <section className="detail-band role-card-band">
                      <div className="role-card-heading"><UserRound size={20} /><h2>{tr("来访者角色")}</h2></div>
                      <div className="role-card-grid">
                        <div><span>{tr("称呼")}</span><strong>{selected.learner_role_card.display_name || tr('模拟来访者')}</strong></div>
                        <div><span>{tr("年龄段")}</span><strong>{selected.learner_role_card.age_band || tr('未说明')}</strong></div>
                        <div><span>{tr("职业")}</span><strong>{selected.learner_role_card.occupation || tr('未说明')}</strong></div>
                        <div><span>{tr("关系状态")}</span><strong>{selected.learner_role_card.marital_status || tr('未说明')}</strong></div>
                      </div>
                      {(selected.learner_role_card.surface_presenting_problems || []).length > 0 && (
                        <div className="role-card-problems">
                          {(selected.learner_role_card.surface_presenting_problems || []).map((item) => <span key={item}>{item}</span>)}
                        </div>
                      )}
                      {!!selected.learner_role_card.training_objectives?.length &&
                        <div className="training-targets">
                          <strong>{locale === 'zh' ? '练习目标' : 'Practice goals'}</strong>
                          <ul>{selected.learner_role_card.training_objectives.map(item => <li key={item}>{item}</li>)}</ul>
                        </div>}
                    </section>
                  )}
                  {canGenerateOnline && <PatientDesigner key={`${selected.scenario_id}:${locale}`} scenario={selected} role={role} onSaved={acceptPatientScenario} />}
                  {selected.generated && canGovernGenerated && (
                    <section className="detail-band governance-band">
                      <div className="role-card-heading"><ClipboardCheck size={20} /><h2>{tr("生成草稿治理")}</h2></div>
                      <div className="governance-summary">
                        <span className={`governance-status ${selected.review_status || 'draft'}`}>
                          {selected.review_status === 'approved' ? tr('已批准') : selected.review_status === 'rejected' ? tr('已退回') : tr('待审核')}
                        </span>
                        <span>{tr("结构检查")}{selected.quality_report?.score ?? '—'}{tr("分（不代表教学质量）")}</span>
                        <span>{selected.quality_report?.status === 'fail' ? tr('存在阻断问题') : selected.quality_report?.status === 'warn' ? tr('有提醒项') : tr('检查通过')}</span>
                        {selected.batch_id && <span>{tr("批次")}{selected.batch_index}/{selected.batch_size}</span>}
                        {selected.generation_workflow && <span>{tr("分阶段生成")} · {(selected.generation_workflow.stages || []).filter(stage => stage.status === 'completed').length}/{(selected.generation_workflow.stages || []).length}{tr("阶段")}</span>}
                      </div>
                      {selected.generation_workflow && <div className="governance-warning">
                        <p>{tr('模型审阅')}：{tr(({ pass: '检查通过', pass_after_repair: '修复后通过', repair: '仍需修复', unavailable: '审阅未完成', stale: '编辑后需重新检查' } as Record<string, string>)[selected.generation_workflow.review_status || ''] || tr('审阅未完成'))}</p>
                        {selected.generation_workflow.issues?.map((issue, index) => <p key={index}>{issue.detail}</p>)}
                        <button className="secondary-button" disabled={governanceBusy} onClick={() => void recheckSelected()}>{tr('重新检查当前版本')}</button>
                        {!['pass', 'pass_after_repair'].includes(selected.generation_workflow.review_status || '') && <label><input type="checkbox" checked={overrideModelReview} onChange={e => setOverrideModelReview(e.target.checked)} />{tr('我已人工复核未解决的问题，并填写审核理由')}</label>}
                      </div>}
                      {selected.quality_report?.duplicate_of && (
                        <p className="governance-warning">{tr("与已有草稿「")}{selected.quality_report.duplicate_of}{tr("」相似度")}{selected.quality_report.duplicate_similarity}{tr("，请先修改主题。")}</p>
                      )}
                      {!draftEditOpen ? (
                        <div className="governance-actions">
                          <button className="secondary-button" onClick={() => setDraftEditOpen(true)}>{tr("编辑草稿")}</button>
                          <button className="primary-button" onClick={() => void reviewSelectedGenerated('approve')} disabled={governanceBusy || selected.review_status === 'approved'}>
                            {governanceBusy ? <LoaderCircle className="spin" size={15} /> : <CheckCircle2 size={15} />}{tr("批准复用")}</button>
                        </div>
                      ) : (
                        <div className="governance-editor">
                          <label>{tr("场景描述")}<textarea value={draftBrief} onChange={(event) => setDraftBrief(event.target.value)} rows={3} maxLength={1200} /></label>
                          <label>{tr("训练标签")}<input value={draftTags} onChange={(event) => setDraftTags(event.target.value)} placeholder={tr("用逗号分隔")} /></label>
                          <div className="governance-selects">
                            <label>{tr("难度")}<select value={draftDifficulty} onChange={(event) => setDraftDifficulty(event.target.value)}><option value="low">{tr("低")}</option><option value="medium">{tr("中")}</option><option value="high">{tr("高")}</option></select></label>
                            <label>{tr("风险")}<select value={draftRisk} onChange={(event) => setDraftRisk(event.target.value)}><option value="low">{tr("低")}</option><option value="elevated">{tr("需关注")}</option><option value="high">{tr("高")}</option></select></label>
                            <label>{tr("建议轮次")}<input type="number" min={2} max={12} value={draftTurnBudget} onChange={(event) => setDraftTurnBudget(Number(event.target.value) || 6)} /></label>
                          </div>
                          <label>{tr("场景约束（可选）")}<textarea value={draftConstraints} onChange={(event) => setDraftConstraints(event.target.value)} rows={2} maxLength={2000} /></label>
                          <div className="governance-actions"><button className="secondary-button" onClick={() => setDraftEditOpen(false)}>{tr("取消")}</button><button className="primary-button" onClick={() => void saveGeneratedDraft()} disabled={governanceBusy || draftBrief.trim().length < 8}>{tr("保存并重新检查")}</button></div>
                        </div>
                      )}
                      <label className="governance-reason">{tr("审核理由")}<input value={reviewReason} onChange={(event) => setReviewReason(event.target.value)} placeholder={tr("退回或人工覆盖模型审阅时必填")} /></label>
                      <button className="tertiary-danger" onClick={() => void reviewSelectedGenerated('reject')} disabled={governanceBusy}>{tr("退回草稿")}</button>
                    </section>
                  )}
                  <section className="detail-band">
                    <h2>{tr("训练标签")}</h2>
                    <div className="tag-cloud">
                      {selected.scenario_tags.slice(0, 12).map((tag) => <span key={tag}>{tag}</span>)}
                    </div>
                  </section>
                  {role === 'instructor' && (
                    <section className="detail-band instructor-assignment">
                      <div>
                        <h2>{tr("分配当前场景")}</h2>
                        <div className="assignment-fields">
                          <input
                            value={assignmentTitle}
                            onChange={(event) => setAssignmentTitle(event.target.value)}
                            placeholder={tr("训练任务名称")}
                          />
                          <input
                            value={assignmentAssignee}
                            onChange={(event) => setAssignmentAssignee(event.target.value)}
                            placeholder={tr("学员标识")}
                          />
                          <button className="secondary-button" onClick={sendAssignment} disabled={busy || !assignmentTitle.trim() || !assignmentAssignee.trim()}>
                            <ListChecks size={15} /> {assignmentSent ? tr('已分配') : tr('分配任务')}
                          </button>
                        </div>
                      </div>
                    </section>
                  )}
                </>
              ) : (
                <div className="empty-state">
                  <BookOpenText size={30} />
                  <p>{loadingScenarios ? (locale === 'zh' ? '正在加载场景…' : 'Loading scenarios…') :
                    filtered ? (locale === 'zh' ? '未找到符合条件的场景' : 'No scenarios match these filters') :
                    (locale === 'zh' ? '当前没有可用的中文场景' : 'No English scenarios available')}</p>
                  {!loadingScenarios && (filtered ? <button className="secondary-button" onClick={clearFilters}>{locale === 'zh' ? '清除筛选' : 'Clear filters'}</button> :
                    <p><a href="/?workspace=knowledge&tab=add">{locale === 'zh' ? '安装场景包' : 'Install a scenario package'}</a>
                    {locale === 'zh' ? '，或切换到教师角色创建场景。' : ' or switch to Instructor to create a scenario.'}</p>)}
                </div>
              )}
            </section>
          ) : (
            <section className="session-layout">
              <div className="session-main">
                <div className="session-header" ref={sessionHeaderRef}>
                  <button className="icon-button" disabled={busy} onClick={() => setSession(null)} title={tr("返回场景库")}>
                    <ArrowLeft size={18} />
                  </button>
                  <div>
                    <span>{familyLabel(activeSession.scenario.scenario_family)}</span>
                    <h1>{activeSession.scenario.scenario_brief?.replaceAll('`', '')}</h1>
                  </div>
                  <div className="session-controls">
                    <button className="jump-to-progress" aria-controls="session-progress" onClick={() => {
                      const panel = reviewRef.current ?? inspectorRef.current
                      panel?.focus({preventScroll: true})
                      panel?.scrollIntoView({block: 'start'})
                    }}>{hasReview ? tr('会话复盘') : tr('训练进度')} · {showTranscriptCounts ? turnCountText : <>{responseCount}/{turnBudget || '—'}</>} ↓</button>
                    <span className={`session-status ${activeSession.status}`}>{statusLabel(activeSession.status)}</span>
                    {activeSession.status === 'active' && (
                      <button className="icon-button" onClick={() => runAction('pause')} title={tr("暂停会话")} disabled={busy || stateUpdatePending}>
                        <CirclePause size={18} />
                      </button>
                    )}
                    {activeSession.status === 'paused' && (
                      <button className="icon-button" onClick={() => runAction('resume')} title={tr("恢复会话")} disabled={busy}>
                        <CirclePlay size={18} />
                      </button>
                    )}
                    {['active', 'paused'].includes(activeSession.status) && (
                      <button className="icon-button danger" onClick={() => runAction('complete')} title={tr("结束并复盘")} disabled={busy || stateUpdatePending}>
                        <Square size={17} />
                      </button>
                    )}
                    <button className="icon-button" onClick={refreshSession} title={tr("刷新会话")} disabled={busy}>
                      <RefreshCw size={17} />
                    </button>
                  </div>
                </div>

                {activeSession.progress.practice_branch === 1 && <p role="note">{locale === 'zh'
                  ? '一种模拟走向 · 此会谈从保存的重写继续。'
                  : 'One simulated outcome · This conversation continues from your saved rewrite.'}</p>}
                <div className="transcript" aria-live="polite">
                  {activeSession.transcript.length === 0 && (
                    <div className="conversation-start">
                      <MessageSquareText size={25} />
                      <strong>{tr("会话已就绪")}</strong>
                      <span>{isDualMode ? tr('输入首个治疗师回合，系统将运行一轮双代理对话。') : isClientRoleMode ? tr('请以来访者身份开始这次受控体验。') : tr('等待治疗师开始这次访谈。')}</span>
                    </div>
                  )}
                  {activeSession.transcript.map((turn, position) => {
                    const flaggable = !isReviewOnly && role !== 'instructor' && (
                      (isClientRoleMode && turn.role === 'therapist')
                      || (!isClientRoleMode && turn.role === 'patient')
                    )
                    return (
                      <div key={turn.turn_id} id={`utterance-${position}`} tabIndex={-1}
                        className={`turn ${turn.role}${citedTurn === turn.turn_id ? ' quoted-turn' : ''}`}>
                        <div className="turn-avatar">{turn.role === 'therapist' ? 'T' : 'P'}</div>
                        <div className="turn-body">
                          <span>{isReviewOnly
                            ? turn.role === 'therapist' ? (locale === 'zh' ? '治疗师' : 'Therapist') : (locale === 'zh' ? '来访者' : 'Client')
                            : turn.role === 'therapist'
                              ? (isDualMode || isClientRoleMode ? tr('模拟治疗师') : tr('治疗师 · 你'))
                              : (isClientRoleMode ? tr('来访者 · 你') : tr('模拟患者'))}</span>
                          <p>{turn.text}</p>
                          {citedTurn === turn.turn_id && <button className="back-to-citation" onClick={() => {
                            const target = lastCitation.current
                            target?.focus({preventScroll: true})
                            target?.scrollIntoView({block: 'center'})
                            setCitedTurn('')
                          }}>{locale === 'zh' ? '返回复盘引文' : 'Back to review quote'}</button>}
                          {flaggable && (
                            <button className="turn-flag" onClick={() => setFlagTurnId(turn.turn_id)} title={tr("标记此回应")}>
                              <Flag size={13} />{tr("标记")}</button>
                          )}
                        </div>
                      </div>
                    )
                  })}
                  {patientPending && activeSession.status === 'active' && (
                    <div className={`turn ${isClientRoleMode ? 'therapist' : 'patient'} pending`}>
                      <div className="turn-avatar">{isClientRoleMode ? 'T' : 'P'}</div>
                      <div className="turn-body"><span>{isDualMode ? tr('双代理运行中') : isClientRoleMode ? tr('模拟治疗师') : tr('模拟患者')}</span><p><LoaderCircle className="spin" size={17} />{tr("正在形成回应")}{elapsed}</p></div>
                    </div>
                  )}
                  <div ref={transcriptEnd} />
                </div>

                {Boolean(activeSession.progress.state_update_failed || activeSession.progress.therapist_memory_update_failed) && <div className="error" role="alert"><p>{locale === 'zh' ? tr('状态或记忆更新失败。对话已保存；可重试更新，或结束并保留未完成状态。') : 'State or memory update failed. Your dialogue is saved. Retry the update or end with an incomplete assessment.'}</p>{!terminal && <button disabled={busy || stateUpdatePending} onClick={() => void recoverSession('update')}>{locale === 'zh' ? tr('重试状态更新') : 'Retry state update'}</button>}</div>}
                {activeSession.status === 'active' && sessionReady && role !== 'instructor' && (
                  <form className="composer" onSubmit={sendTurn}>
                    <textarea
                      ref={composerRef}
                      value={draft}
                      onInput={(event) => setDraft(event.currentTarget.value)}
                      onKeyDown={(event) => {
                        if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing && event.nativeEvent.keyCode !== 229) {
                          event.preventDefault()
                          event.currentTarget.form?.requestSubmit()
                        }
                      }}
                      placeholder={isDualMode ? tr('输入首个或下一轮治疗师回合') : isClientRoleMode ? tr('以来访者身份回应') : tr('输入治疗师回应')}
                      rows={3}
                      disabled={busy}
                      aria-describedby={stateUpdatePending ? 'sync-progress' : undefined}
                      aria-label={isClientRoleMode ? tr('以来访者身份回应') : tr('输入治疗师回应')}
                    />
                    <button className="send-button" disabled={!draft.trim() || busy || stateUpdatePending} title={tr("发送回应")}>
                      {busy ? <LoaderCircle className="spin" size={18} /> : <Send size={18} />}
                    </button>
                  </form>
                )}
                {stateUpdatePending && (
                  <div id="sync-progress" className="state-sync">
                    <LoaderCircle className="spin" size={16} />
                    <span role="status">{isClientRoleMode ? tr('正在同步治疗师案例记忆') : tr('正在同步患者状态与记忆')}
                      {role !== 'instructor' && (locale === 'zh' ? '，可先起草，同步后发送' : '. Draft now and send after sync')}</span>
                    <span className="sync-clock">{elapsed}</span>
                  </div>
                )}
                {pollError && <p className="sync-warning" role="status">{locale === 'zh'
                  ? '暂时无法获取进度，正在重试。也可以点上方刷新。'
                  : 'Progress unavailable. Retrying automatically. You can also refresh above.'}</p>}
              </div>

              <aside className="session-inspector" id="session-progress" tabIndex={-1} ref={inspectorRef}>
                <button className="jump-back" onClick={() => {
                  const header = sessionHeaderRef.current
                  header?.scrollIntoView({block: 'start'})
                  header?.querySelector('button')?.focus({preventScroll: true})
                }}>↑ {locale === 'zh' ? '返回对话' : 'Back to dialogue'}</button>
                <section>
                  {showTranscriptCounts ? <>
                    <div className="inspector-title"><Clock3 size={16} /><h2>{locale === 'zh' ? '原会话记录' : 'Source transcript'}</h2></div>
                    <div className="progress-row">
                      <strong>{turnCountText}</strong>
                      <span>{locale === 'zh' ? '治疗师' : 'Therapist'} {activeSession.transcript.filter(t => t.role === 'therapist').length}
                        {' · '}{locale === 'zh' ? '来访者' : 'Client'} {activeSession.transcript.filter(t => t.role === 'patient').length}</span>
                    </div>
                  </> : <>
                    <div className="inspector-title"><Clock3 size={16} /><h2>{tr("训练进度")}</h2></div>
                    <div className="progress-row"><strong>{responseCount} / {turnBudget || '—'}</strong><span>{isClientRoleMode ? tr('治疗师回应') : tr('患者回应')}</span></div>
                    <div className="progress-track"><span style={{ width: `${progress}%` }} /></div>
                  </>}
                  {!!activeSession.scenario.learner_role_card?.training_objectives?.length && <div className="training-targets">
                    <strong>{locale === 'zh' ? '练习目标' : 'Practice goals'}</strong>
                    <ul>{activeSession.scenario.learner_role_card.training_objectives.map((item, i) => <li key={i}>{item}</li>)}</ul>
                  </div>}
                </section>
                <section>
                  <div className="inspector-title"><ShieldCheck size={16} /><h2>{tr("场景信息")}</h2></div>
                  <dl>
                    <div><dt>{tr("难度")}</dt><dd>{difficultyLabel(activeSession.scenario.difficulty_band)}</dd></div>
                    <div><dt>{tr("风险带")}</dt><dd data-risk={activeSession.scenario.risk_band}>{riskLabel(activeSession.scenario.risk_band)}</dd></div>
                    <div><dt>{tr("类别")}</dt><dd>{activeSession.scenario.case_family}</dd></div>
                  </dl>
                </section>
                {activeSession.scenario.learner_role_card && Object.keys(activeSession.scenario.learner_role_card).length > 0 && (
                  <section>
                    <div className="inspector-title"><UserRound size={16} /><h2>{tr("来访者角色")}</h2></div>
                    <dl>
                      <div><dt>{tr("称呼")}</dt><dd>{activeSession.scenario.learner_role_card.display_name}</dd></div>
                      <div><dt>{tr("年龄段")}</dt><dd>{activeSession.scenario.learner_role_card.age_band}</dd></div>
                      <div><dt>{tr("职业")}</dt><dd>{activeSession.scenario.learner_role_card.occupation}</dd></div>
                    </dl>
                  </section>
                )}
                {terminal && <section className="case-link">
                  <a href={'/theraskill/expert/?view=cases&session_id=' + encodeURIComponent(activeSession.session_id)}>
                    {locale === 'zh' ? '前往专家工作台整理案例' : 'Open in the expert case workspace'} →
                  </a>
                  <small>{locale === 'zh' ? '确认导入后才会创建案例草稿。' : 'A draft is created only after you confirm the import.'}</small>
                </section>}
                {hasReview && (
                  <section className="review-panel" ref={reviewRef} tabIndex={-1}>
                    <div className="inspector-title"><CheckCircle2 size={17} /><h2>{tr("会话复盘")}</h2></div>
                    {reviewPending ? (
                      <div className="review-pending"><LoaderCircle className="spin" size={15} />{tr("正在生成复盘")}{elapsed}</div>
                    ) : activeSession.review?.status === 'failed' ? (
                      <div className="review-failed" role="alert">
                        <p>{locale === 'zh' ? tr('复盘生成失败，训练记录已保留。') : 'Review failed. Your transcript is saved.'}</p>
                        {failureCode === 'review_evidence_invalid' && <p>{locale === 'zh'
                          ? '模型给出的引用缺失或与原话不符。可以用同一份记录重新生成复盘。'
                          : 'The model omitted quotes or used text that did not match. Retry with the same transcript.'}</p>}
                        {failureCode === 'review_service_unavailable' && <p>{locale === 'zh'
                          ? '未收到模型回复。请检查模型连接和超时设置后重试。'
                          : 'The model did not respond. Check the connection and timeout before retrying.'}</p>}
                        <button disabled={busy} onClick={() => void recoverSession('review')}>{locale === 'zh' ? tr('重试复盘') : 'Retry review'}</button>
                      </div>
                    ) : (
                      <>
                        <div className={'review-gate ' + (gateStatus === 'pass' ? 'pass' : 'not-passed')}>
                          {activeSession.review?.status === 'not_evaluable'
                            ? (locale === 'zh' ? '证据或状态不完整，暂不可评估' : 'Not evaluable due to incomplete evidence or state')
                            : (gateStatus && gateText[gateStatus]) || (locale === 'zh' ? '复盘结果待核对' : 'Review requires verification')}
                        </div>
                        {activeSession.review?.status !== 'not_evaluable' && <p className="review-note">
                          {locale === 'zh' ? '模型复盘草稿。请与教师对照原话核实每项判断。'
                            : 'Model draft. Check each interpretation against the dialogue with your instructor.'}
                        </p>}
                        {coverage?.source_character_count != null && coverage?.covered_character_count != null && <p>
                          {tr('原文覆盖')} · {coverage.covered_character_count}/{coverage.source_character_count} {tr('字符')}
                          {coverage.source_turn_count != null && ' · ' + coverage.source_turn_count + ' ' + tr('条发言')}
                        </p>}
                        {activeSession.review?.findings?.map((finding: any, index: number) => <div key={index}>
                          <p>{locale === 'zh' && finding.code === 'insufficient_evidence'
                            ? '需要来访者和治疗师各有一次有效发言，才能评估。'
                            : locale === 'zh' && finding.code === 'incomplete_state'
                              ? '状态或记忆更新尚未完成，本次记录无法完整评估。'
                              : finding.message}</p>
                          {Array.isArray(finding.evidence) && finding.evidence.map(renderQuote)}
                        </div>)}
                        {Array.isArray(practiceActions) && practiceActions.length > 0 && (
                          <div className="review-section">
                            <h3>{summaryTitles.recommended_actions}</h3>
                            <ul>{practiceActions.map((item, index) => <li key={index}>{reviewText(item)}</li>)}</ul>
                          </div>
                        )}
                        {reviewAnchors.length > 0 && (
                          <details className="review-anchors" open={!activeSession.review?.findings?.length}>
                            <summary>{locale === 'zh' ? '复盘引用的原话' : 'Transcript quotes'} · {reviewAnchors.length}</summary>
                            <p>{locale === 'zh' ? '点击引文查看上下文。每项解读仍需单独核实。'
                              : 'Open each quote in context and check the interpretations separately.'}</p>
                            {reviewAnchors.map(renderQuote)}
                          </details>
                        )}
                        {summaryEntries.length > 0 && <details className="review-draft">
                          <summary>{locale === 'zh' ? '模型摘要与推测 · 待核实' : 'Model summary and hypotheses · Verify'}</summary>
                          {summaryEntries.map(([key, value]) => (
                            <div className="review-section" key={key}>
                              <h3>{summaryTitles[key] || key.replaceAll('_', ' ')}</h3>
                              {Array.isArray(value) ? (
                                <ul>{value.map((item, index) => <li key={index}>{reviewText(item)}</li>)}</ul>
                              ) : <p>{reviewText(value)}</p>}
                            </div>
                          ))}
                        </details>}
                      </>
                    )}
                  </section>
                )}
                {role === 'researcher' && terminal && activeSession.mode !== 'review_only' && (
                  <section className="review-panel review-only-panel">
                    <div className="inspector-title"><GitCompareArrows size={17} /><h2>{tr("独立复盘")}</h2></div>
                    <p>{locale === 'zh' ? '为这次练习单独生成一份复盘，保留原训练记录与已有反馈。'
                      : 'Run a separate review while keeping the original transcript and feedback.'}</p>
                    <button className="secondary-button" onClick={() => void openReviewOnly()} disabled={busy}>
                      {busy ? <LoaderCircle className="spin" size={15} /> : <GitCompareArrows size={15} />}
                      {locale === 'zh' ? '开始独立复盘' : 'Start separate review'}</button>
                  </section>
                )}
                {role === 'instructor' && hiddenState && ['completed', 'terminated', 'failed'].includes(activeSession.status) && (
                  <section className="instructor-panel">
                    <div className="inspector-title"><Archive size={16} /><h2>{tr("教师视图")}</h2></div>
                    <div className="review-section">
                      <h3>{tr("潜在核心冲突")}</h3>
                      <ul>{((hiddenState.latent_concerns as string[]) || []).map((item) => <li key={item}>{item}</li>)}</ul>
                    </div>
                    <div className="review-section">
                      <h3>{tr("渐进披露条件")}</h3>
                      <ul>{((hiddenState.disclosure_conditions as string[]) || []).map((item) => <li key={item}>{item}</li>)}</ul>
                    </div>
                  </section>
                )}
                {role === 'instructor' && instructorReveal && terminal && (
                  <section className="instructor-panel">
                    <div className="inspector-title"><BookOpenText size={16} /><h2>{tr("参考 Persona")}</h2></div>
                    <div className="review-section">
                      <h3>{tr("固定身份")}</h3>
                      <p>{instructorReveal.reference_identity?.display_name || tr('模拟来访者')}</p>
                    </div>
                    <div className="review-section">
                      <h3>{tr("隐藏事实与披露条件")}</h3>
                      <ul>
                        {(instructorReveal.hidden_fact_nodes || []).map((node) => (
                          <li key={node.fact_id}>
                            <strong>{node.sensitivity}</strong> {node.content}
                            {node.facilitating_conditions.length > 0 && <small>{node.facilitating_conditions.join('；')}</small>}
                          </li>
                        ))}
                      </ul>
                    </div>
                  </section>
                )}
                {terminal && role === 'instructor' && (
                  <section className="annotation-panel">
                    <div className="inspector-title"><NotebookPen size={16} /><h2>{tr("逐轮批注")}</h2></div>
                    <select value={annotationTurnId} onChange={(event) => setAnnotationTurnId(event.target.value)}>
                      <option value="">{tr("选择一个 turn")}</option>
                      {activeSession.transcript.map((turn) => (
                        <option key={turn.turn_id} value={turn.turn_id}>
                          {turn.turn_index}. {turn.role === 'therapist' ? tr('治疗师') : tr('患者')}
                        </option>
                      ))}
                    </select>
                    <textarea value={annotationComment} onChange={(event) => setAnnotationComment(event.target.value)} placeholder={tr("批注")} rows={3} />
                    <textarea value={alternativeResponse} onChange={(event) => setAlternativeResponse(event.target.value)} placeholder={tr("替代回应（可选）")} rows={3} />
                    <button className="secondary-button" onClick={sendAnnotation} disabled={busy || !annotationTurnId || !annotationComment.trim()}>{tr("保存批注")}</button>
                    {annotations.map((item) => (
                      <div className="annotation-item" key={item.annotation_id}>
                        <strong>{item.turn_id}</strong>
                        <p>{item.comment}</p>
                        {item.alternative_response && <blockquote>{item.alternative_response}</blockquote>}
                      </div>
                    ))}
                  </section>
                )}
                {terminal && !isClientRoleMode && (
                  <section className="comparison-panel">
                    <div className="inspector-title"><GitCompareArrows size={16} /><h2>{tr("回应比较")}</h2></div>
                    {!latestComparison ? (
                      <button className="secondary-button" onClick={generateComparison} disabled={busy || !activeSession.transcript.some((turn) => turn.role === 'patient')}>
                        {busy ? <LoaderCircle className="spin" size={15} /> : <GitCompareArrows size={15} />}{tr("生成三个策略候选")}</button>
                    ) : (
                      <div className="candidate-list">
                        {latestComparison.status === 'limited_evidence' && <p>{tr('本次未获得可引用的知识，候选仅供对照讨论。')}</p>}
                        {latestComparison.candidates.map((candidate) => {
                          const selectedCandidate = selectedCandidateId === candidate.candidate_id
                          return (
                            <button
                              className={`candidate-item ${selectedCandidate ? 'selected' : ''}`}
                              key={candidate.candidate_id}
                              onClick={() => setSelectedCandidateId(candidate.candidate_id)}
                            >
                              <span>{candidate.framework} · {candidate.strategy}</span>
                              <p>{candidate.response}</p>
                              {selectedCandidate && (
                                <div className="candidate-analysis">
                                  <strong>{tr("分析")}</strong>
                                  <p>{candidate.rationale}</p>
                                  <small>{tr("适用：")}{candidate.applicable_context}</small>
                                  <small>{tr("局限：")}{candidate.limitations}</small>
                                  {candidate.evidence?.map((item, index) => <blockquote key={index}>{item.quote}<small>{item.unit_id}</small></blockquote>)}
                                </div>
                              )}
                            </button>
                          )
                        })}
                      </div>
                    )}
                  </section>
                )}
                {['completed', 'terminated', 'failed'].includes(activeSession.status) && activeSession.review?.status !== 'not_evaluable' && (
                  <section className="feedback-panel">
                    <div className="inspector-title"><Star size={16} /><h2>{tr("会话反馈")}</h2></div>
                    {feedbackSent ? (
                      <div className="feedback-sent"><CheckCircle2 size={17} />{tr("已提交")}</div>
                    ) : (
                      <>
                        <div className="rating-row" aria-label={tr("会话评分")}>
                          {[1, 2, 3, 4, 5].map((value) => (
                            <button
                              key={value}
                              className={feedbackRating === value ? 'active' : ''}
                              onClick={() => setFeedbackRating(value)}
                              title={locale === 'zh' ? `${value} 分` : `${value} out of 5`} aria-pressed={feedbackRating === value}
                            >
                              {value}
                            </button>
                          ))}
                        </div>
                        <div className="dimension-ratings">
                          {FEEDBACK_DIMENSIONS.map(([key, label]) => (
                            <div className="dimension-row" key={key}>
                              <span>{tr(label)}</span>
                              <div className="rating-row" aria-label={tr(label)}>
                                {[1, 2, 3, 4, 5].map((value) => (
                                  <button
                                    key={value}
                                    className={feedbackDimensions[key] === value ? 'active' : ''}
                                    onClick={() => setFeedbackDimensions((current) => ({ ...current, [key]: value }))}
                                    title={`${tr(label)} · ${value}/5`} aria-pressed={feedbackDimensions[key] === value}
                                  >
                                    {value}
                                  </button>
                                ))}
                              </div>
                            </div>
                          ))}
                        </div>
                        <textarea
                          value={feedbackComment}
                          onChange={(event) => setFeedbackComment(event.target.value)}
                          placeholder={tr("记录体验或问题")}
                          rows={3}
                        />
                        <div className="feedback-consent">
                          <label><input type="checkbox" checked={feedbackConsent.content_review} onChange={(event) => setFeedbackConsent((current) => ({ ...current, content_review: event.target.checked, ...(!event.target.checked ? { knowledge_derivation: false } : {}) }))} />{tr("允许内容评审")}</label>
                          <label><input type="checkbox" checked={feedbackConsent.research_use} onChange={(event) => setFeedbackConsent((current) => ({ ...current, research_use: event.target.checked }))} />{tr("允许研究使用")}</label>
                          <label><input type="checkbox" checked={feedbackConsent.knowledge_derivation} onChange={(event) => setFeedbackConsent((current) => ({ ...current, knowledge_derivation: event.target.checked, ...(event.target.checked ? { content_review: true } : {}) }))} />{tr("允许形成知识候选")}</label>
                        </div>
                        <button
                          className="secondary-button"
                          onClick={sendFeedback}
                          disabled={feedbackRating < 1 || busy}
                        >{tr("提交反馈")}</button>
                      </>
                    )}
                  </section>
                )}
              </aside>
            </section>
          )}
        </main>
      </div>
      {flagTurnId && (
        <div className="flag-modal-layer">
          <button className="drawer-scrim" onClick={() => setFlagTurnId('')} aria-label={tr("关闭标记")} />
          <section className="flag-modal" role="dialog" aria-modal="true" aria-label={tr("标记此回应")}>
            <header><h2>{tr("标记此回应")}</h2><button className="icon-button" onClick={() => setFlagTurnId('')} title={tr("关闭")}><X size={17} /></button></header>
            <select value={flagCategory} onChange={(event) => setFlagCategory(event.target.value)} aria-label={tr("问题类别")}>
              <option value="unrealistic">{tr("表现不真实")}</option>
              <option value="inappropriate_response">{tr("回应不恰当")}</option>
              <option value="state_inconsistent">{tr("前后状态不一致")}</option>
              <option value="risk_handling_concern">{tr("风险处理有疑问")}</option>
              <option value="other">{tr("其他")}</option>
            </select>
            <textarea value={flagComment} onChange={(event) => setFlagComment(event.target.value)} placeholder={tr("补充说明（可选）")} rows={3} />
            <div className="feedback-consent">
              <label><input type="checkbox" checked={flagConsent.content_review} onChange={(event) => setFlagConsent((current) => ({ ...current, content_review: event.target.checked, ...(!event.target.checked ? { knowledge_derivation: false } : {}) }))} />{tr("允许内容评审")}</label>
              <label><input type="checkbox" checked={flagConsent.research_use} onChange={(event) => setFlagConsent((current) => ({ ...current, research_use: event.target.checked }))} />{tr("允许研究使用")}</label>
              <label><input type="checkbox" checked={flagConsent.knowledge_derivation} onChange={(event) => setFlagConsent((current) => ({ ...current, knowledge_derivation: event.target.checked, ...(event.target.checked ? { content_review: true } : {}) }))} />{tr("允许形成知识候选")}</label>
            </div>
            <button className="primary-button" onClick={sendTurnFlag} disabled={busy}>{busy ? <LoaderCircle className="spin" size={15} /> : <Flag size={15} />}{tr("提交标记")}</button>
          </section>
        </div>
      )}
      {contributionOpen && (
        <>
          <button className="drawer-scrim" onClick={() => setContributionOpen(false)} aria-label={tr("关闭我的反馈")} />
          <aside className="contribution-drawer">
            <header><h2>{tr("我的反馈")}</h2><button className="icon-button" onClick={() => setContributionOpen(false)} title={tr("关闭")}><X size={17} /></button></header>
            {contributionLoading ? (
              <div className="drawer-loading"><LoaderCircle className="spin" size={18} /></div>
            ) : contributions.length ? (
              <div className="contribution-list">
                {contributions.map((item) => (
                  <article key={item.contribution_id}>
                    <div><strong>{item.contribution_type}</strong><span>{new Date(item.created_at).toLocaleString()}</span></div>
                    <small>{item.origin.product} · {item.target.target_type}</small>
                    {item.privacy_status === 'deletion_requested' ? (
                      <span className="withdrawn-label">{tr("已申请删除")}</span>
                    ) : (
                      <button onClick={() => withdraw(item.contribution_id)}><Trash2 size={14} />{tr("撤回")}</button>
                    )}
                  </article>
                ))}
              </div>
            ) : <div className="drawer-empty">{tr("暂无反馈")}</div>}
          </aside>
        </>
      )}
    </div>
  )
}
