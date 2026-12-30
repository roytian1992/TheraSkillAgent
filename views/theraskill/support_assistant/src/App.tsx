import AnswerText from '../../shared/AnswerText'
import { tr, useTranslationSubscription } from '../../shared/i18n'
import { useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  Activity,
  BookMarked,
  BookOpen,
  ClipboardList,
  Check,
  Database,
  Download,
  ExternalLink,
  FileText,
  ListChecks,
  LoaderCircle,
  Menu,
  MessageCircle,
  MoreHorizontal,
  Plus,
  RefreshCw,
  Send,
  Square,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  X,
} from 'lucide-react'
import MemoryDrawer from './MemoryDrawer'
import KnowledgeEntry from '../../shared/KnowledgeEntry'
import { knowledgeLabel, knowledgePreview } from '../../shared/knowledgePresentation'
import { professionalStarters } from '../../shared/professionalTasks'
import {
  completeSession,
  createSession,
  deleteSession,
  exportSession,
  getDiagnostics,
  getSession,
  health,
  listContributions,
  listSessions,
  retryResponse,
  recordSafetyAction,
  recordSafetyCheckIn,
  routeWorkspace,
  submitMessage,
  submitResponseFeedback,
  SupportRequestError,
  updatePlan,
  withdrawContribution,
} from './api'
import type { ContributionSummary, EvidenceSummary, FeedbackConsent, SessionDiagnostics, SupportMessage, SupportSession, WorkspaceRoute } from './types'
import { useLocale } from './i18n'

function downloadJson(filename: string, value: unknown) {
  const blob = new Blob([`${JSON.stringify(value, null, 2)}\n`], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

function workbenchHref(workspace: string) {
  const path = `/?workspace=${encodeURIComponent(workspace)}`
  return import.meta.env.DEV
    ? `${window.location.protocol}//${window.location.hostname}:5176${path}`
    : path
}

function readableRole(role: string) {
  const labels: Record<string, string> = {
    process_guidance: tr('过程参考'),
    therapy_process_pattern: tr('互动模式'),
    psychoeducation_or_support_guidance: tr('支持参考'),
    method_rubric: tr('方法参考'),
    risk_boundary: tr('边界参考'),
  }
  return labels[role] || tr('参考依据')
}

function StructuredContent({ value }: { value: Record<string, unknown> }) {
  useTranslationSubscription()

  const entries = Object.entries(value).filter(([, item]) => item !== null && item !== '')
  if (!entries.length) return null
  return (
    <div className="structured-content">
      {entries.map(([key, item]) => (
        <div className="structured-row" key={key}>
          <span>{key.replaceAll('_', ' ')}</span>
          {Array.isArray(item) ? (
            <ul>{item.map((entry, index) => <li key={index}>{typeof entry === 'string' ? entry : JSON.stringify(entry)}</li>)}</ul>
          ) : typeof item === 'object' ? (
            <pre>{JSON.stringify(item, null, 2)}</pre>
          ) : (
            <p>{String(item)}</p>
          )}
        </div>
      ))}
    </div>
  )
}

function KnowledgeDetailDrawer({ item, onClose }: { item: EvidenceSummary | null; onClose: () => void }) {
  const { locale } = useLocale()
  const t = (zh: string, en: string) => locale === 'zh' ? zh : en
  const dialog = useRef<HTMLElement>(null)
  const close = useRef(onClose)
  const dirty = useRef(false)
  const [dismiss, setDismiss] = useState(false)
  close.current = onClose
  const requestClose = () => { if (dirty.current) setDismiss(true); else close.current() }
  useEffect(() => {
    if (!item) return
    const previous = document.activeElement as HTMLElement | null
    const bodyOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    dialog.current?.focus()
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') { event.preventDefault(); if (dirty.current) setDismiss(true); else close.current(); return }
      if (event.key !== 'Tab' || !dialog.current) return
      const elements = Array.from(dialog.current.querySelectorAll<HTMLElement>('button:not(:disabled),a[href],textarea:not(:disabled),input:not(:disabled),select:not(:disabled),summary,[tabindex="0"]')).filter(node => node.getClientRects().length > 0)
      const first = elements[0], last = elements[elements.length - 1]
      if (!first) { event.preventDefault(); dialog.current.focus(); return }
      if (event.shiftKey && (document.activeElement === first || document.activeElement === dialog.current)) { event.preventDefault(); last.focus() }
      if (!event.shiftKey && (document.activeElement === last || document.activeElement === dialog.current)) { event.preventDefault(); first.focus() }
    }
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('keydown', onKey); document.body.style.overflow = bodyOverflow; previous?.focus() }
  }, [item])
  if (!item) return null
  const unitId = item.unit_id || item.source_id || ''
  const indexId = item.source_index_id || item.index_id
  return <>
    <button className="drawer-scrim" tabIndex={-1} onClick={requestClose} aria-label={t('关闭知识详情', 'Close knowledge details')} />
    <aside ref={dialog} className="knowledge-drawer" tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby="knowledge-detail-title">
      <header><div><span className="drawer-kicker">{t('候选参考', 'Retrieved material')}</span><h2 id="knowledge-detail-title">{knowledgeLabel(item.label, locale)}</h2></div><button className="icon-button" onClick={requestClose} aria-label={t('关闭知识详情', 'Close knowledge details')}><X size={17} /></button></header>
      <div className="knowledge-drawer-body">
        {dismiss && <div className="ke-dismiss" role="alert"><p>{t('草稿还有未保存的修改。', 'Your draft has unsaved changes.')}</p><button onClick={() => setDismiss(false)}>{t('继续编辑', 'Keep editing')}</button><button onClick={() => close.current()}>{t('放弃修改并关闭', 'Discard changes and close')}</button></div>}
        {unitId ? <KnowledgeEntry key={[unitId,indexId,item.knowledge_sha256].join(':')} id={unitId} indexId={indexId} checksum={item.knowledge_sha256} citation={item} locale={locale} onDirtyChange={value => { dirty.current = value }} /> : <div className="ke-citation"><h3>{t('对话中保存的引用', 'Citation saved with the response')}</h3><blockquote>{knowledgePreview(item.excerpt, item.label) || knowledgeLabel(item.label, locale)}</blockquote><p>{t('该历史条目没有可定位的知识 ID。', 'This historical citation has no knowledge entry ID.')}</p></div>}
      </div>
    </aside>
  </>
}

const feedbackReasons = [
  ['not_understood', '没有理解我的意思'],
  ['not_relevant', '回答不相关'],
  ['not_practical', '建议不实际'],
  ['uncomfortable_expression', '表达让我不舒服'],
  ['possibly_inaccurate', '事实可能有误'],
  ['risk_handling_inappropriate', '风险处理不合适'],
  ['other', '其他'],
] as const

function FeedbackControls({ sessionId, messageId, onError, onSubmitted }: {
  sessionId: string
  messageId: string
  onError: (message: string) => void
  onSubmitted: () => void
}) {
  useTranslationSubscription()

  const [helpful, setHelpful] = useState<boolean | null>(null)
  const [reasons, setReasons] = useState<string[]>([])
  const [comment, setComment] = useState('')
  const [consent, setConsent] = useState<FeedbackConsent>({
    content_review: false,
    research_use: false,
    knowledge_derivation: false,
  })
  const [submitting, setSubmitting] = useState(false)
  const [submitted, setSubmitted] = useState(false)

  const choose = (value: boolean) => {
    setHelpful(value)
    if (value) setReasons([])
  }
  const toggleReason = (reason: string) => {
    setReasons((current) => current.includes(reason) ? current.filter((item) => item !== reason) : [...current, reason])
  }
  const setConsentValue = (key: keyof FeedbackConsent, checked: boolean) => {
    setConsent((current) => ({
      ...current,
      [key]: checked,
      ...(key === 'knowledge_derivation' && checked ? { content_review: true } : {}),
      ...(key === 'content_review' && !checked ? { knowledge_derivation: false } : {}),
    }))
  }
  const submit = async () => {
    if (helpful === null) return
    setSubmitting(true)
    try {
      await submitResponseFeedback(sessionId, messageId, { helpful, reasons, comment, consent })
      setSubmitted(true)
      onSubmitted()
    } catch (reason) {
      onError(reason instanceof Error ? reason.message : String(reason))
    } finally {
      setSubmitting(false)
    }
  }

  if (submitted) return <div className="feedback-recorded"><Check size={13} />{tr("已记录")}</div>
  return (
    <div className="response-feedback">
      <div className="feedback-trigger">
        <button className={helpful === true ? 'selected' : ''} onClick={() => choose(true)} title={tr("有帮助")}><ThumbsUp size={14} /></button>
        <button className={helpful === false ? 'selected' : ''} onClick={() => choose(false)} title={tr("没帮助")}><ThumbsDown size={14} /></button>
      </div>
      {helpful !== null && (
        <div className="feedback-form">
          {!helpful && (
            <div className="reason-grid">
              {feedbackReasons.map(([value, label]) => (
                <label key={value}>
                  <input type="checkbox" checked={reasons.includes(value)} onChange={() => toggleReason(value)} />
                  <span>{tr(label)}</span>
                </label>
              ))}
            </div>
          )}
          <textarea value={comment} onChange={(event) => setComment(event.target.value)} placeholder={tr("补充说明（可选）")} rows={2} maxLength={2000} />
          <div className="consent-options">
            <label><input type="checkbox" checked={consent.content_review} onChange={(event) => setConsentValue('content_review', event.target.checked)} />{tr("允许内容评审")}</label>
            <label><input type="checkbox" checked={consent.research_use} onChange={(event) => setConsentValue('research_use', event.target.checked)} />{tr("允许研究使用")}</label>
            <label><input type="checkbox" checked={consent.knowledge_derivation} onChange={(event) => setConsentValue('knowledge_derivation', event.target.checked)} />{tr("允许形成知识候选")}</label>
          </div>
          <button className="feedback-submit" onClick={submit} disabled={submitting}>
            {submitting ? <LoaderCircle className="spin" size={14} /> : <Check size={14} />}{tr("提交")}</button>
        </div>
      )}
    </div>
  )
}

function Message({ message, sessionId, onError, onFeedbackSubmitted, onOpenEvidence }: {
  message: SupportMessage
  sessionId: string
  onError: (message: string) => void
  onFeedbackSubmitted: () => void
  onOpenEvidence: (item: EvidenceSummary) => void
}) {
  useTranslationSubscription()
  const { locale } = useLocale()
  const t = (zh: string, en: string) => locale === 'zh' ? zh : en

  const isUser = message.role === 'user'
  const skill = message.retrieval_summary?.primary_skill
  const skillLabel: Record<string, string> = {
    'emotional-support': t('情绪支持', 'Emotional support'),
    'risk-triage': t('风险初筛', 'Risk screening'),
    'therapy-response-reviewer': t('治疗回应评阅', 'Response review'),
    'synthetic-dialogue-builder': t('教学对话构建', 'Teaching dialogue'),
    'rebt-belief-work-support': t('REBT 信念探索', 'REBT belief work'),
    'cognitive-reframing-support': t('认知重构', 'Cognitive reframing'),
  }
  return (
    <article
      className={`message ${isUser ? 'user-message' : 'assistant-message'}`}
      data-presentation-mode={message.presentation_mode}
    >
      <div className="message-meta">{isUser ? tr('你') : 'TheraSkill'}
        {!isUser && skill && <span className="message-skill" title={skill} data-skill={skill}> · {skillLabel[skill] || skill}</span>}
      </div>
      <div className="message-body">
        {isUser ? <p>{message.text}</p> : <AnswerText text={message.text} label={t('回复表格', 'Response table')} />}
        {!isUser && Object.keys(message.structured_content || {}).length > 0 && (
          <details className="structured-details">
            <summary>{t('详细记录', 'Detailed notes')}</summary>
            <StructuredContent value={message.structured_content} />
          </details>
        )}
        {!isUser && message.retrieval_summary?.retrieval_skipped && (
          <div className="retrieval-status" role="status">
            <BookOpen size={13} />
            <span>{message.retrieval_summary.skip_reason === 'user_selected_model_only'
              ? t('仅使用模型，未检索知识', 'Model only; knowledge was not retrieved')
              : message.retrieval_summary.skip_reason?.startsWith('user_boundary_')
                ? t('按你的边界，本轮不调用参考知识', 'No reference knowledge was used, following your boundary')
                : message.retrieval_summary.skip_reason === 'stop_requested'
                  ? t('已按你的要求停止本轮处理', 'This turn stopped as requested')
                  : message.retrieval_summary.skip_reason === 'low_risk_lightweight_conversation'
                    ? t('本轮为简单对话，未检索知识', 'Lightweight turn. No knowledge was retrieved.')
                    : t('本轮跳过常规知识检索', 'Standard knowledge retrieval was skipped for this turn.')}</span>
          </div>
        )}
        {!isUser && !message.retrieval_summary?.retrieval_skipped && message.retrieval_summary?.retrieval_mode && message.evidence_summary.length === 0 && (
          <div className="retrieval-status" role="status">
            <BookOpen size={13} />
            <span>{t('本轮未找到可用参考依据', 'No usable reference evidence was returned for this turn')}</span>
          </div>
        )}
        {!isUser && message.evidence_summary.length > 0 && (
          <details className="evidence-details">
            <summary><BookOpen size={15} />{t('检索候选', 'Retrieved material')} <span className="evidence-count">{message.evidence_summary.length}</span></summary>
            <p className="candidate-note">{t('这些材料来自本轮检索。请结合原对话核对相关性，系统未逐条确认回答采纳了哪些内容。', 'These items came from this search. Check them against the conversation. Individual items are not verified citations for the answer.')}</p>
            <div className="evidence-list">
              {message.evidence_summary.map((item, index) => (
                <button className="evidence-row" key={`${item.label}-${index}`} onClick={() => onOpenEvidence(item)} title={tr('查看知识详情')}>
                  <div>
                    <span className="evidence-row-title">{knowledgeLabel(item.label, locale)}</span>
                    {knowledgePreview(item.excerpt, item.label) && <blockquote>{knowledgePreview(item.excerpt, item.label)}</blockquote>}
                    {item.used_for && <small className="evidence-row-detail">{t('适用范围 · ', 'Scope · ')}{item.used_for}</small>}
                  </div>
                  <small className="evidence-row-role">{item.role === 'supervision_principle' ? t('督导原则', 'Supervision principle') : readableRole(item.role)}<ExternalLink size={12} /></small>
                </button>
              ))}
            </div>
          </details>
        )}
        {!isUser && (
          <FeedbackControls
            sessionId={sessionId}
            messageId={message.message_id}
            onError={onError}
            onSubmitted={onFeedbackSubmitted}
          />
        )}
      </div>
    </article>
  )
}

function SafetyAndPlanCard({ session, onSession, onError }: {
  session: SupportSession
  onSession: (session: SupportSession) => void
  onError: (message: string) => void
}) {
  useTranslationSubscription()

  const [goal, setGoal] = useState('')
  const [actionItem, setActionItem] = useState('')
  const [saving, setSaving] = useState(false)
  const { locale } = useLocale()
  const t = (zh: string, en: string) => locale === 'zh' ? zh : en
  const [editingPlan, setEditingPlan] = useState(false)
  const [editedGoals, setEditedGoals] = useState('')
  const [editedActions, setEditedActions] = useState('')
  const safety = session.safety
  const hasSafety = safety.attention_level !== 'none'
  const hasPlan = session.plan.goals.length > 0 || session.plan.action_items.length > 0
  const savePlan = async () => {
    const goals = [...session.plan.goals.map((item) => item.text), ...(goal.trim() ? [goal.trim()] : [])]
    const actionItems = [...session.plan.action_items, ...(actionItem.trim() ? [actionItem.trim()] : [])]
    if (!goal.trim() && !actionItem.trim()) return
    setSaving(true)
    try {
      onSession(await updatePlan(session.session_id, { goals, action_items: actionItems }))
      setGoal('')
      setActionItem('')
    } catch (reason) {
      onError(reason instanceof Error ? reason.message : String(reason))
    } finally {
      setSaving(false)
    }
  }
  const safetyAction = async (action: 'trusted_person' | 'professional' | 'local_emergency' | 'continue_checkin' | 'decline') => {
    setSaving(true)
    try {
      onSession(await recordSafetyAction(session.session_id, action))
    } catch (reason) {
      onError(reason instanceof Error ? reason.message : String(reason))
    } finally {
      setSaving(false)
    }
  }
  const checkIn = async (safeNow: boolean) => {
    setSaving(true)
    try {
      onSession(await recordSafetyCheckIn(session.session_id, safeNow))
    } catch (reason) {
      onError(reason instanceof Error ? reason.message : String(reason))
    } finally {
      setSaving(false)
    }
  }
  if (!hasSafety && !hasPlan) return null
  return (
    <section className={`support-plan-card ${hasSafety ? `safety-${safety.attention_level}` : ''}`}>
      {hasSafety && (
        <div className="safety-action-panel">
          <strong>{safety.attention_level === 'urgent' ? t('发现需要立即核实的安全线索', 'Safety cues need prompt assessment') : t('这段内容包含需要关注的安全线索', 'This content contains safety cues')}</strong>
          <p>{t('如果线索来自来访者材料，请及时直接评估并遵循当地临床处置流程；如果涉及你本人，请联系可信任的人或当地紧急服务。下方按钮只记录本人采取的行动，不会代为联系。', 'If these cues are from client material, assess them directly and follow local clinical procedures. If they concern you personally, contact someone you trust or local emergency services. The buttons below only record your own actions; they do not contact anyone.')}</p>
          {safety.last_action && <p role="status">{t('已记录你的联系选择：', 'Your contact choice is recorded: ')}{safety.last_action}</p>}{safety.check_in_status !== 'not_requested' && <p role="status">{t('安全确认状态：', 'Check-in status: ')}{safety.check_in_status}</p>}
          <span className="safety-personal-label">{t('如果风险涉及你本人：', 'If the risk concerns you personally:')}</span>
          <div className="safety-action-row">
            <button onClick={() => void safetyAction('trusted_person')} disabled={saving}>{tr("联系可信任的人")}</button>
            <button onClick={() => void safetyAction('professional')} disabled={saving}>{tr("联系专业人员")}</button>
            <button onClick={() => void safetyAction('local_emergency')} disabled={saving}>{tr("当地紧急服务")}</button>
            <button onClick={() => void checkIn(true)} disabled={saving}>{tr("我现在安全")}</button>
            <button onClick={() => void checkIn(false)} disabled={saving}>{tr("我现在仍不安全")}</button>
          </div>
        </div>
      )}
      {hasPlan && <details>
        <summary>{t('我的目标与下一步', 'My goals and next steps')}</summary>
        <button onClick={() => { setEditedGoals(session.plan.goals.map(item=>item.text).join('\n')); setEditedActions(session.plan.action_items.join('\n')); setEditingPlan(!editingPlan) }}>{t('编辑已有目标与行动', 'Edit saved goals and actions')}</button>
        {editingPlan && <div className="support-plan-inputs"><label>{t('目标，每行一项', 'Goals, one per line')}<textarea value={editedGoals} onChange={event=>setEditedGoals(event.target.value)} /></label><label>{t('行动，每行一项', 'Actions, one per line')}<textarea value={editedActions} onChange={event=>setEditedActions(event.target.value)} /></label><button disabled={saving} onClick={async()=>{setSaving(true);try{onSession(await updatePlan(session.session_id,{goals:editedGoals.split('\n').filter(x=>x.trim()),action_items:editedActions.split('\n').filter(x=>x.trim())}));setEditingPlan(false)}catch(error){onError(String(error))}finally{setSaving(false)}}}>{t('保存修改', 'Save changes')}</button></div>}
        {session.plan.goals.length > 0 && <ul>{session.plan.goals.map((item) => <li key={item.goal_id}>{item.text}</li>)}</ul>}
        {session.plan.action_items.length > 0 && <ul>{session.plan.action_items.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul>}
        <div className="support-plan-inputs">
          <input value={goal} onChange={(event) => setGoal(event.target.value)} placeholder={tr("添加一个我想关注的目标")} maxLength={500} />
          <input value={actionItem} onChange={(event) => setActionItem(event.target.value)} placeholder={tr("添加一个下一步行动")} maxLength={500} />
          <button onClick={() => void savePlan()} disabled={saving || (!goal.trim() && !actionItem.trim())}>{tr("保存")}</button>
        </div>
      </details>}
    </section>
  )
}

export default function App() {
  useTranslationSubscription()

  const { locale, toggleLocale } = useLocale()
  const t = (zh: string, en: string) => locale === 'zh' ? zh : en
  const [sessions, setSessions] = useState<SupportSession[]>([])
  const [session, setSession] = useState<SupportSession | null>(null)
  const [draft, setDraft] = useState(() => new URLSearchParams(window.location.search).get('draft') || '')
  const [connected, setConnected] = useState(false)
  const [busy, setBusy] = useState(false)
  const [sending, setSending] = useState(false)
  const [responseStartedAt, setResponseStartedAt] = useState(Date.now())
  const [clock, setClock] = useState(Date.now())
  const [error, setError] = useState('')
  const [reconnecting, setReconnecting] = useState(false)
  const [knowledgeMode, setKnowledgeMode] = useState<'auto' | 'model_only'>('auto')
  const [diagnosticsOpen, setDiagnosticsOpen] = useState(false)
  const [diagnostics, setDiagnostics] = useState<SessionDiagnostics | null>(null)
  const [diagnosticsError, setDiagnosticsError] = useState('')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const sidebarButton = useRef<HTMLButtonElement>(null)
  const composer = useRef<HTMLTextAreaElement>(null)
  const drafts = useRef(new Map<string, string>())
  const diagnosticRequest = useRef(0)
  const [contributionOpen, setContributionOpen] = useState(false)
  const [memoryOpen, setMemoryOpen] = useState(false)
  const [contributions, setContributions] = useState<ContributionSummary[]>([])
  const [selectedEvidence, setSelectedEvidence] = useState<EvidenceSummary | null>(null)
  const [workspaceRoute, setWorkspaceRoute] = useState<WorkspaceRoute | null>(null)
  const [contributionLoading, setContributionLoading] = useState(false)
  const conversationRef = useRef<HTMLDivElement>(null)

  const pending = session?.generation.status === 'pending'
  const failed = session?.generation.status === 'failed'
  const active = session?.status === 'active'
  const starterTasks = professionalStarters(locale)
  const lastUserMessage = [...(session?.messages || [])].reverse().find(message => message.role === 'user')
  const savedStart = lastUserMessage ? Date.parse(lastUserMessage.created_at) : NaN
  const elapsedSeconds = Math.max(0, Math.floor((clock - (pending && Number.isFinite(savedStart) ? savedStart : responseStartedAt)) / 1000))
  const diagnosticLabel = (code?: string) => ({
    index_unavailable: t('知识索引不可用', 'Knowledge index unavailable'),
    embedding_mismatch: t('向量模型与索引不匹配', 'Embedding model does not match the index'),
    output_limit: t('模型回复超过输出限制', 'Model response exceeded the output limit'),
    authentication: t('模型服务认证失败', 'Model service authentication failed'),
    rate_limit: t('模型服务达到请求限额', 'Model service rate limit reached'),
    connection: t('模型服务连接或超时', 'Model service connection or timeout'),
    interrupted: t('生成因服务中断而停止。原文已保留，可以重试。', 'Generation was interrupted. Your message is saved. Retry to continue.'),
    invalid_model_output: t('模型回复格式无效', 'Invalid model response format'),
    generation_error: t('回应生成失败', 'Response generation failed'),
  }[code || ''] || t('回应生成失败', 'Response generation failed'))

  const loadDiagnostics = async (sessionId: string) => {
    const request = ++diagnosticRequest.current
    try {
      setDiagnosticsError('')
      const data = await getDiagnostics(sessionId)
      if (request === diagnosticRequest.current) setDiagnostics(data)
    } catch (reason) {
      if (request === diagnosticRequest.current) setDiagnosticsError(reason instanceof Error ? reason.message : String(reason))
    }
  }

  useEffect(() => {
    ++diagnosticRequest.current
    setDiagnosticsError('')
    setDiagnostics(null)
    if (session?.session_id && session.generation.status === 'failed') void loadDiagnostics(session.session_id)
  }, [session?.session_id, session?.generation.status, session?.generation.job_id])

  useEffect(() => {
    if (!pending && !sending) return
    setClock(Date.now())
    const timer = window.setInterval(() => setClock(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [pending, sending])

  useEffect(() => {
    const url = new URL(window.location.href)
    if (!url.searchParams.has('draft')) return
    url.searchParams.delete('draft')
    window.history.replaceState(window.history.state, '', url)
  }, [])

  useEffect(() => {
    const narrow = window.matchMedia('(max-width: 760px)')
    const close = () => setSidebarOpen(false)
    narrow.addEventListener('change', close)
    return () => narrow.removeEventListener('change', close)
  }, [])

  useEffect(() => {
    if (!sidebarOpen) return
    document.querySelector<HTMLButtonElement>('#conversation-sidebar .mobile-only')?.focus()
    const close = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setSidebarOpen(false)
      sidebarButton.current?.focus()
    }
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [sidebarOpen])

  const selectSession = (row: SupportSession, discardCurrent = false) => {
    if (session && session.session_id !== row.session_id) {
      if (draft && !discardCurrent) drafts.current.set(session.session_id, draft)
      else drafts.current.delete(session.session_id)
      setWorkspaceRoute(null)
      setDraft(drafts.current.get(row.session_id) || '')
      setSelectedEvidence(null)
      setError('')
    }
    setSession(row)
    setSidebarOpen(false)
    const url = new URL(location.href)
    if (url.searchParams.has('session_id')) {
      url.searchParams.set('session_id', row.session_id)
      window.history.replaceState(window.history.state, '', url)
    }
  }

  useEffect(() => {
    let cancelled = false
    const requestedSessionId = new URLSearchParams(window.location.search).get('session_id')
    const initialize = async () => {
      try {
        const [online, rows] = await Promise.all([health(), listSessions()])
        if (cancelled) return
        setConnected(online)
        setSessions(rows)
        // A starter may reuse a blank session, never a completed or populated case.
        const blank = (row: SupportSession) => row.status === 'active' && !row.messages.length && row.generation.status === 'idle'
        const target = requestedSessionId ? await getSession(requestedSessionId)
          : draft ? rows.find(blank) : rows[0]
        if (cancelled) return
        const selected = target || await createSession()
        if (cancelled) return
        if (!rows.some(row => row.session_id === selected.session_id)) setSessions([selected, ...rows])
        setSession(selected)
      } catch (reason) {
        if (!cancelled) setError(reason instanceof Error ? reason.message : String(reason))
      }
    }
    void initialize()
    return () => { cancelled = true }
  }, [])

  useEffect(() => {
    setReconnecting(false)
    if (!session || session.generation.status !== 'pending') return
    const sessionId = session.session_id
    let cancelled = false
    let timer: number
    const poll = async () => {
      try {
        const latest = await getSession(sessionId)
        if (cancelled) return
        setReconnecting(false)
        setConnected(true)
        setSession(latest)
        setSessions(current => current.map(row => row.session_id === sessionId ? latest : row))
        if (latest.generation.status !== 'pending') return
      } catch {
        if (cancelled) return
        setReconnecting(true)
        setConnected(false)
        timer = window.setTimeout(poll, 3000)
        return
      }
      timer = window.setTimeout(poll, 1000)
    }
    timer = window.setTimeout(poll, 1000)
    return () => { cancelled = true; window.clearTimeout(timer) }
  }, [session?.session_id, session?.generation.status])

  useEffect(() => {
    const pane = conversationRef.current
    if (pane) pane.scrollTop = session?.messages.length ? pane.scrollHeight : 0
  }, [session?.session_id, session?.messages.length, pending])

  const orderedSessions = useMemo(
    () => [...sessions].sort((a, b) => b.updated_at.localeCompare(a.updated_at)),
    [sessions],
  )

  const startNew = async () => {
    try {
      setBusy(true)
      setError('')
      const created = await createSession()
      selectSession(created)
      setSessions((current) => [created, ...current])
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason))
    } finally {
      setBusy(false)
    }
  }

  const send = async () => {
    if (!session || !draft.trim() || pending || sending || busy || !active) return
    const text = draft.trim()
    try {
      drafts.current.delete(session.session_id)
      setSending(true)
      setResponseStartedAt(Date.now())
      setDraft('')
      setError('')
      const routed = await routeWorkspace(text).catch(() => null)
      setWorkspaceRoute(routed?.handoff_ready ? routed : null)
      const result = await submitMessage(session.session_id, text, knowledgeMode)
      setSession(result.session)
      setSessions((current) => current.map((row) => row.session_id === result.session.session_id ? result.session : row))
    } catch (reason) {
      setDraft(text)
      if (reason instanceof SupportRequestError && reason.status === 409 && reason.message.includes('assistant response')) {
        setError(t('上一条回应仍在生成，请稍候再发送。', 'The previous response is still being generated. Please wait before sending another message.'))
      } else {
        setError(reason instanceof Error ? reason.message : String(reason))
      }
    } finally {
      setSending(false)
    }
  }

  const retry = async () => {
    if (!session || busy) return
    setBusy(true)
    try {
      setError('')
      const result = await retryResponse(session.session_id, knowledgeMode)
      setSession(result.session)
      setSessions(current => current.map(row => row.session_id === session.session_id ? result.session : row))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason))
    } finally { setBusy(false) }
  }

  const finish = async () => {
    if (!session || pending || sending || busy) return
    if (draft.trim() && !window.confirm(t('结束对话会丢弃未发送的草稿。确定结束？', 'End this conversation and discard the unsent draft?'))) return
    try {
      setBusy(true)
      const updated = await completeSession(session.session_id)
      drafts.current.delete(session.session_id)
      setDraft('')
      setSession(updated)
      setSessions(current => current.map(row => row.session_id === updated.session_id ? updated : row))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason))
    } finally {
      setBusy(false)
    }
  }

  const remove = async (target: SupportSession) => {
    if (!window.confirm(tr('删除这段对话？'))) return
    setBusy(true)
    try {
      await deleteSession(target.session_id)
      drafts.current.delete(target.session_id)
      const remaining = sessions.filter(row => row.session_id !== target.session_id)
      setSessions(remaining)
      if (session?.session_id === target.session_id) {
        setSession(null)
        setDraft('')
        const next = remaining[0] || await createSession()
        if (!remaining.length) setSessions([next])
        selectSession(next, true)
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason))
    } finally { setBusy(false) }
  }

  const exportCurrent = async () => {
    if (!session) return
    try {
      downloadJson(`${session.session_id}.json`, await exportSession(session.session_id))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason))
    }
  }

  const openContributions = async () => {
    setContributionOpen(true)
    setContributionLoading(true)
    try {
      setContributions(await listContributions())
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason))
    } finally {
      setContributionLoading(false)
    }
  }

  const withdraw = async (contributionId: string) => {
    try {
      await withdrawContribution(contributionId)
      setContributions((current) => current.map((item) => item.contribution_id === contributionId
        ? { ...item, privacy_status: 'deletion_requested', workflow_status: 'quarantined' }
        : item))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason))
    }
  }

  return (
    <main className="app-shell">
      <aside id="conversation-sidebar" className={`sidebar ${sidebarOpen ? 'open' : ''}`}>
        <div className="brand-row">
          <div className="brand-mark"><Activity size={21} aria-hidden="true" /></div>
          <div><a href="/">{tr("← TheraSkillAgent")}</a><span>{tr("助手")}</span></div>
          <button className="icon-button mobile-only" onClick={() => setSidebarOpen(false)} title={tr("关闭会话列表")}><X size={18} /></button>
        </div>
        <button className="new-session" onClick={startNew} disabled={busy || sending || (!session && !error)}><Plus size={17} />{tr("新对话")}</button>
        <nav className="session-list" aria-label={tr("会话历史")}>
          {orderedSessions.map((row) => (
            <div className={`session-row ${session?.session_id === row.session_id ? 'active' : ''}`} key={row.session_id}>
              <button className="session-select" disabled={busy || sending} aria-current={session?.session_id === row.session_id ? 'true' : undefined} onClick={() => selectSession(row)}>
                <span>{['新对话','New conversation'].includes(row.title)?tr('新对话'):row.title}</span>
                <small>{row.status === 'completed' ? tr('已结束') : row.generation.status === 'pending' ? tr('生成中') : tr('进行中')}</small>
              </button>
              <button className="row-action" onClick={() => remove(row)} title={tr("删除对话")} disabled={busy || sending || row.generation.status === 'pending'}><Trash2 size={15} /></button>
            </div>
          ))}
        </nav>
        <div className="connection-state"><span className={connected ? 'online' : 'offline'} />{connected ? tr('服务已连接') : tr('服务未连接')}</div>
      </aside>

      {sidebarOpen && <button className="sidebar-scrim mobile-only" onClick={() => setSidebarOpen(false)} aria-label={tr("关闭侧栏")} />}

      <section className="workspace" inert={sidebarOpen}>
        <header className="workspace-header">
          <button className="icon-button mobile-only" ref={sidebarButton} aria-expanded={sidebarOpen} aria-controls="conversation-sidebar" onClick={() => setSidebarOpen(true)} title={tr("打开会话列表")}><Menu size={19} /></button>
          <div className="session-heading">
            <h1>{session?.title ? (['新对话','New conversation'].includes(session.title)?tr('新对话'):session.title) : tr('TheraSkill 助手')}</h1>
            <span>{session?.status === 'completed' ? tr('已结束') : pending ? tr('正在回应') : tr('进行中')}</span>
          </div>
          <div className="header-actions">
            <button className="language-toggle" onClick={toggleLocale} title={locale === 'zh' ? tr('切换到英文') : 'Switch to Chinese'} aria-label={locale === 'zh' ? tr('切换到英文') : 'Switch to Chinese'}>{locale === 'zh' ? 'EN' : '中文'}</button>
            <button className="icon-button" onClick={() => setMemoryOpen(true)} title={tr("我的记忆")}><BookMarked size={18} /></button>
            <button className="icon-button" onClick={openContributions} title={tr("我的反馈")}><ListChecks size={18} /></button>
            <button className="icon-button" onClick={exportCurrent} title={tr("导出对话")} disabled={!session}><Download size={18} /></button>
            <button className="icon-button" onClick={() => { setDiagnosticsOpen(true); if (session) void loadDiagnostics(session.session_id) }} title={t('诊断信息', 'Diagnostics')} aria-label={t('诊断信息', 'Diagnostics')} disabled={!session}><Activity size={18} /></button>
            {active && <button className="icon-button stop" onClick={finish} title={tr("结束对话")} disabled={busy || pending || sending}><Square size={17} /></button>}
          </div>
        </header>

        {error && <div className="error-banner" role="alert"><AlertCircle size={17} /><span>{error}</span><button onClick={() => setError('')} title={tr("关闭错误")}><X size={15} /></button></div>}

        {reconnecting && <div className="error-banner" role="status">{t('正在重新连接工作台，恢复后会自动检查本轮状态。', 'Reconnecting to the workbench. This turn will refresh automatically.')}</div>}
        {session && <SafetyAndPlanCard key={session.session_id} session={session} onSession={updated => setSession(current => current?.session_id === updated.session_id ? updated : current)} onError={setError} />}

        <div className="conversation" ref={conversationRef}>
          {!session?.messages.length && (
            <div className="empty-state"><div className="assistant-welcome-mark"><MessageCircle size={30} /></div><p className="empty-kicker">{tr('TheraSkill 助手')}</p><h2>{tr('今天在处理什么工作？')}</h2><p className="empty-description">{tr('可以讨论匿名个案、梳理会谈材料或评阅咨询回应。描述你的目标；如果还缺少背景，我们可以先把问题厘清。')}</p><div className="starter-prompts">{starterTasks.map(task => <button key={task.label} onClick={() => { setDraft(task.draft); composer.current?.focus() }}>{task.label}</button>)}</div><div className="assistant-workspaces"><span className="assistant-workspaces-label">{t('常用工作区', 'Quick links')}</span><nav aria-label={tr('专业工作区')}><a href={workbenchHref('learning')}><BookOpen size={14} /><span>{tr('课程与学习')}</span></a><a href={workbenchHref('transcript')}><FileText size={14} /><span>{tr('对话分析')}</span></a><a href={workbenchHref('extraction')}><Database size={14} /><span>{tr('知识抽取')}</span></a><a href={workbenchHref('knowledge')}><Database size={14} /><span>{tr('知识与索引')}</span></a><a href={workbenchHref('tasks')}><ClipboardList size={14} /><span>{tr('任务与历史')}</span></a></nav></div></div>
          )}
          {session?.messages.map((message) => (
            <Message
              message={message}
              sessionId={session.session_id}
              onError={setError}
              onFeedbackSubmitted={() => { if (contributionOpen) void openContributions() }}
              onOpenEvidence={setSelectedEvidence}
              key={message.message_id}
            />
          ))}
          {(pending || sending) && (
            <article className="message assistant-message pending-message">
              <div className="message-meta">TheraSkillAgent</div>
              <div className="message-body"><span className="thinking-dot" /><span className="thinking-dot" /><span className="thinking-dot" /><p>{sending && !pending ? t('正在提交请求…', 'Sending request…') : elapsedSeconds < 15 ? t('正在处理请求…', 'Processing request…') : t(`已等待 ${elapsedSeconds} 秒。任务仍在后台处理，可以稍后从会话历史查看。`, `Waiting ${elapsedSeconds} seconds. The task continues in the background; you can return through conversation history.`)}{pending && elapsedSeconds >= 30 && <> <a href={workbenchHref('settings')}>{t('检查模型连接', 'Check model connection')}</a></>}</p></div>
            </article>
          )}
          {failed && (
            <div className="generation-failed"><AlertCircle size={18} /><span>{diagnosticLabel(diagnostics?.error_code)}</span><button onClick={() => { setDiagnosticsOpen(true); if (session) void loadDiagnostics(session.session_id) }}>{t('诊断', 'Diagnostics')}</button><button onClick={retry}><RefreshCw size={15} />{tr("重试")}</button></div>
          )}
          {workspaceRoute?.handoff_ready && (
            <div className="workspace-handoff" role="status">
              <div><strong>{locale === 'zh' ? workspaceRoute.label_zh : workspaceRoute.label_en}</strong><p>{locale === 'zh' ? workspaceRoute.reason_zh : workspaceRoute.reason_en}</p></div>
              <a href={workbenchHref(workspaceRoute.workspace)}>{tr('进入工作区')} <ExternalLink size={13} /></a>
            </div>
          )}
        </div>

        <footer className="composer-wrap">
          {session?.status === 'completed' ? (
            <div className="completed-state"><Check size={17} />{tr("这段对话已结束")}<button onClick={startNew}>{tr("开始新对话")}</button></div>
          ) : (
            <div className="composer-section">
              <div className="knowledge-mode" role="group" aria-label={t('回答依据', 'Answer source')}>
                <button type="button" className={knowledgeMode === 'auto' ? 'selected' : ''} aria-pressed={knowledgeMode === 'auto'} onClick={() => setKnowledgeMode('auto')} title={t('检索已安装的知识；需要可用的知识索引', 'Search installed knowledge; requires a ready index')}>{t('使用知识', 'Use knowledge')}</button>
                <button type="button" className={knowledgeMode === 'model_only' ? 'selected' : ''} aria-pressed={knowledgeMode === 'model_only'} onClick={() => setKnowledgeMode('model_only')} title={t('只使用已配置的模型，不检索知识', 'Use the configured model without knowledge retrieval')}>{t('仅模型', 'Model only')}</button>
              </div>
              <div className="composer">
              <textarea
                ref={composer}
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing && event.nativeEvent.keyCode !== 229) {
                    event.preventDefault()
                    void send()
                  }
                }}
                placeholder={tr('描述要处理的工作，或粘贴已去标识化的材料')}
                rows={2}
                disabled={!active || pending || sending || busy}
              />
              <button className="send-button" onClick={send} disabled={!active || !draft.trim() || pending || sending || busy} title={tr("发送")}><Send size={19} /></button>
              </div>
            </div>
          )}
        </footer>
      </section>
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
      {memoryOpen && <MemoryDrawer onClose={() => setMemoryOpen(false)} onError={setError} />}
      {diagnosticsOpen && <>
        <button className="drawer-scrim" onClick={() => setDiagnosticsOpen(false)} aria-label={t('关闭诊断', 'Close diagnostics')} />
        <aside className="diagnostics-drawer" aria-label={t('诊断信息', 'Diagnostics')}>
          <header><h2><Activity size={18} />{t('诊断信息', 'Diagnostics')}</h2><button className="icon-button" onClick={() => setDiagnosticsOpen(false)} title={t('关闭', 'Close')}><X size={17} /></button></header>
          <div className="diagnostics-content">
            {diagnosticsError && <p role="alert">{diagnosticsError}</p>}
            {diagnostics && <><dl>
              <dt>LLM</dt><dd>{diagnostics.llm_model || t('未配置', 'Not configured')}</dd>
              <dt>{t('知识索引', 'Knowledge index')}</dt><dd>{diagnostics.index.status === 'ready' ? `${diagnostics.index.id} · ${diagnostics.index.records?.toLocaleString() || 0} ${t('条', 'records')}` : diagnostics.index.status === 'missing' ? t('未安装或未启用', 'Not installed or active') : diagnostics.index.status === 'embedding_mismatch' ? t('Embedding 配置与索引不匹配', 'Embedding configuration does not match the index') : t('索引状态异常', 'Index is unavailable')}</dd>
              <dt>{t('本轮知识模式', 'Knowledge mode')}</dt><dd>{diagnostics.knowledge_mode === 'model_only' ? t('仅模型', 'Model only') : t('使用知识', 'Use knowledge')}</dd>
              <dt>{t('任务状态', 'Turn status')}</dt><dd>{diagnostics.generation_status}</dd>
              <dt>{t('失败阶段', 'Failure stage')}</dt><dd>{diagnostics.failure_stage || t('无', 'None')}</dd>
              <dt>{t('失败原因', 'Failure reason')}</dt><dd>{diagnostics.error_code === 'none' ? t('无', 'None') : diagnosticLabel(diagnostics.error_code)}</dd>
            </dl>
            {diagnostics.error_code === 'output_limit' && <p>{t('可在模型与连接中增大最大输出 token，保存后重试。', 'Increase max output tokens in Models & connections, then retry.')}</p>}
            {diagnostics.error_code === 'index_unavailable' && <p>{t('可安装并启用知识索引，或在输入框选择“仅模型”重新提问。', 'Install and activate an index, or ask again with Model only selected.')}</p>}
            <div className="diagnostics-links"><a href={workbenchHref('settings')}>{t('模型与连接', 'Models & connections')}</a><a href={workbenchHref('knowledge')}>{t('知识与索引', 'Knowledge & indexes')}</a></div>
            </>}
          </div>
        </aside>
      </>}
      <KnowledgeDetailDrawer key={selectedEvidence ? [selectedEvidence.unit_id || selectedEvidence.source_id,selectedEvidence.source_index_id || selectedEvidence.index_id].join(':') : 'closed'} item={selectedEvidence} onClose={() => setSelectedEvidence(null)} />
    </main>
  )
}
