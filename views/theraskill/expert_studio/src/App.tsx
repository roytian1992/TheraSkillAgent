import { tr, useTranslationSubscription } from '../../shared/i18n'
import { useEffect, useState } from 'react'
import { Activity, BookPlus, ClipboardCheck, Download, FilePenLine, FlaskConical, FolderInput, ListChecks, LoaderCircle, RefreshCw, Save, ShieldCheck } from 'lucide-react'
import { createJob, downloadExport, getJob, governanceIdentity, health, importCase, listCases, listJobs, retryJob, regenerate, saveVersion, getExpertRole, setExpertRole, getReviewProfile, createExpertProfile, verifyExpertProfile } from './api'
import ReviewQueue from './ReviewQueue'
import KnowledgeProposal from './KnowledgeProposal'
import CandidateGovernance from './CandidateGovernance'
import { useLocale } from './i18n'

type Tab = 'queue' | 'knowledge' | 'governance' | 'review' | 'content' | 'cases'

function QuoteLinks({ segment, ids, index, zh }: { segment: any; ids?: (string | number)[]; index: number; zh: boolean }) {
  if (!Array.isArray(ids) || !ids.length) return null
  return <span className="quote-links">{ids.map((id, i) => {
    const n = (segment.observations || []).findIndex((item: any) => String(item.evidence_id) === String(id))
    if (n < 0) return <small key={i}>{zh ? '引文待核对' : 'Unverified quote'}</small>
    const target = `quote-${index}-${n}`
    return <button type="button" key={i} aria-controls={target} onClick={() => {
      const quote = document.getElementById(target)
      const section = quote?.closest('details')
      if (section) section.open = true
      quote?.focus({preventScroll: true})
      quote?.scrollIntoView({block: 'center'})
    }}>{zh ? `原话 ${n + 1}` : `Quote ${n + 1}`}</button>
  })}</span>
}

// Evidence IDs are local to a segment. Never link an ID in a combined report
// to a different segment or substitute links into the editable original.
function QuoteText({ text, segment, index, zh }: { text: string; segment: any; index: number; zh: boolean }) {
  if (!text || !segment?.observations?.length) return text
  const ids = new Set(segment.observations.map((item: any) => String(item.evidence_id)))
  return <>{text.split(/(\b(?:evidence[_-]?\d+|e\d+)\b)/gi).map((part, i) =>
    i % 2 && ids.has(part)
      ? <QuoteLinks key={i} segment={segment} index={index} ids={[part]} zh={zh} />
      : part
  )}</>
}

function stageLabel(stage: string, t: (zh: string, en: string) => string) {
  const labels: Record<string, string> = {
    evidence: t('核对原文依据', 'Verify transcript evidence'),
    dimensions: t('逐项评阅六个维度', 'Assess six dimensions'),
    recommendations: t('整理改进建议', 'Draft recommendations'),
    recommendations_repair: t('修订改进建议', 'Revise recommendations'),
    review_check: t('检查评阅报告', 'Check the report'),
    review_recheck: t('复核修订内容', 'Recheck the revision'),
    teaching_plan: t('规划教学目标', 'Plan the exercise'),
    teaching_draft: t('撰写示例对话', 'Draft the dialogue'),
    teaching_review: t('检查教学对话', 'Review the dialogue'),
    teaching_repair: t('修订教学对话', 'Revise the dialogue'),
    teaching_recheck: t('复核教学对话', 'Recheck the dialogue'),
  }
  const part = stage.match(/_(\d+)$/)
  const key = part ? stage.slice(0, -part[0].length) : stage
  const text = labels[key] || stage.replaceAll('_', ' ')
  return part ? text + ' · ' + t('第 ' + part[1] + ' 段', 'Segment ' + part[1]) : text
}

export default function App() {
  useTranslationSubscription()

  const { locale, toggleLocale } = useLocale()
  const [tab, setTab] = useState<Tab>(() => {
    const view = new URLSearchParams(window.location.search).get('view')
    return ['queue','knowledge','governance','review','content','cases'].includes(view || '') ? view as Tab : view === 'case' ? 'cases' : 'review'
  })
  const [expertRole, changeExpertRole] = useState(getExpertRole)
  const [jobs, setJobs] = useState<any[]>([])
  const [profile, setProfile] = useState<any>(null)
  const [profileName, setProfileName] = useState('')
  const [profileDomains, setProfileDomains] = useState('')
  const [profileError, setProfileError] = useState('')
  const [profileMessage, setProfileMessage] = useState('')
  const t = (zh: string, en: string) => locale === 'zh' ? zh : en
  const [online, setOnline] = useState(false)
  const [reviewDraft, setReviewDraft] = useState(() => sessionStorage.getItem('theraskill_review_draft') || '')
  const [contentDraft, setContentDraft] = useState(() => sessionStorage.getItem('theraskill_content_draft') || '')
  const [input, setInput] = tab === 'content' ? [contentDraft, setContentDraft] as const : [reviewDraft, setReviewDraft] as const
  const [job, setJob] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [framework, setFramework] = useState('CBT')
  const [turns, setTurns] = useState(6)
  const [instruction, setInstruction] = useState('')
  const [edited, setEdited] = useState('')
  const [savedRevision, setSavedRevision] = useState<number | null>(null)
  const [seconds, setSeconds] = useState(0)
  const [pollError, setPollError] = useState(false)
  const [sessionId, setSessionId] = useState(() => new URLSearchParams(location.search).get('session_id') || '')
  const [imported, setImported] = useState('')
  const [caseTitle, setCaseTitle] = useState('')
  const [cases, setCases] = useState<any[]>([])
  const [governance, setGovernance] = useState<any>(null)

  useEffect(() => {
    let stale = false
    setProfileError('')
    setProfile(null)
    health().then((value) => setOnline(value.status === 'ok' && value.support === 'ok')).catch(() => setOnline(false))
    listJobs().then(value => setJobs(value.jobs)).catch(err => setError(String(err)))
    getReviewProfile().then(value => { if (!stale) setProfile(value) }).catch(err => {
      if (!stale) setProfileError(err instanceof Error ? err.message : String(err))
    })
    listCases().then((value) => setCases(value.cases)).catch(() => {})
    governanceIdentity().then(value => { if (!stale) setGovernance(value) }).catch(() => { if (!stale) setGovernance(null) })
    return () => { stale = true }
  }, [expertRole])
  useEffect(() => {
    let stale = false
    const jobId = new URLSearchParams(window.location.search).get('job_id')
    if (jobId) getJob(jobId).then(value => { if (stale) return; setJob(value); restoreInput(value); const view = new URLSearchParams(location.search).get('view'); if (!view || ['review','content'].includes(view)) setTab(value.workflow === 'content_lab' ? 'content' : 'review') }).catch((err) => setError(err instanceof Error ? err.message : String(err)))
    return () => { stale = true }
  }, [])
  useEffect(() => {
    setPollError(false)
    setSeconds(0)
    if (!job || job.status !== 'pending') return
    const jobId = job.job_id
    let stale = false
    let timer: number
    let errors = 0
    const start = Date.now()
    const clock = window.setInterval(() => setSeconds(Math.floor((Date.now() - start) / 1000)), 1000)
    const poll = async () => {
      try {
        const next = await getJob(jobId)
        if (stale) return
        errors = 0
        setPollError(false)
        setJob((prev: any) => prev?.job_id === jobId ? next : prev)
        if (next.status !== 'pending') {
          setJobs(items => items.map(item => item.job_id === jobId ? {...item, status: next.status} : item))
          return
        }
      } catch {
        if (stale) return
        if (++errors > 1) setPollError(true)
      }
      timer = window.setTimeout(poll, Math.min(10000, (errors + 1) * 1500))
    }
    timer = window.setTimeout(poll, 700)
    return () => { stale = true; window.clearTimeout(timer); window.clearInterval(clock) }
  }, [job?.job_id, job?.status])
  useEffect(() => {
    setSavedRevision(null)
    setInstruction('')
    if (!job?.result) { setEdited(''); return }
    const previous = job.versions?.at(-1)?.content
    const sameDraft = previous?.source_message_id && previous.source_message_id === job.result.message_id
    setEdited((sameDraft && previous?.text) || job.result.text || '')
  }, [job?.job_id, job?.result?.message_id])

  useEffect(() => { sessionStorage.setItem('theraskill_review_draft', reviewDraft) }, [reviewDraft])
  useEffect(() => { sessionStorage.setItem('theraskill_content_draft', contentDraft) }, [contentDraft])
  function restoreInput(value: any) {
    if (value.workflow === 'content_lab') {
      setContentDraft(value.input?.goal || '')
      if (value.input?.framework) setFramework(value.input.framework)
      if (value.input?.turn_count) setTurns(value.input.turn_count)
    } else setReviewDraft(value.input?.transcript_or_response || '')
  }
  function changeTab(value: Tab) {
    setTab(value)
    setError('')
    const url = new URL(location.href)
    url.searchParams.set('view', value)
    if (value !== (job?.workflow === 'content_lab' ? 'content' : 'review')) url.searchParams.delete('job_id')
    else if (job?.job_id) url.searchParams.set('job_id', job.job_id)
    window.history.replaceState({}, '', url)
  }
  useEffect(() => {
    if (!job?.job_id || tab !== (job.workflow === 'content_lab' ? 'content' : 'review')) return
    const url = new URL(location.href)
    url.searchParams.set('job_id', job.job_id)
    window.history.replaceState({}, '', url)
  }, [job?.job_id, tab])
  async function openJob(id: string) {
    try { const value = await getJob(id); setJob(value); restoreInput(value); setTab(value.workflow === 'content_lab' ? 'content' : 'review'); const url = new URL(location.href); url.searchParams.set('job_id', id); url.searchParams.set('view', value.workflow === 'content_lab' ? 'content' : 'review'); window.history.replaceState({}, '', url); setError('') }
    catch (err) { setError(err instanceof Error ? err.message : String(err)) }
  }
  async function retry() {
    if (!job) return
    try { await retryJob(job.job_id); setJob(await getJob(job.job_id)) } catch (err) { setError(String(err)) }
  }
  async function setupProfile() {
    try { const value = await createExpertProfile({subject_id:'expert-local',display_name:profileName,expertise_domains:profileDomains.split(/[,，]/).map(x=>x.trim()).filter(Boolean)}); setProfile(value); setProfileMessage(t('档案已创建，需管理员确认资质后验证。','Profile created. An administrator must verify credentials.')) } catch (err) { setError(String(err)) }
  }
  async function run() {
    if (!input.trim()) return
    setBusy(true); setError('')
    try {
      const payload = tab === 'review' ? { transcript_or_response: input, output_language: locale } : { framework, turn_count: turns, goal: input, source_type: 'synthetic', output_language: locale }
      setJob(await createJob(tab === 'review' ? 'response_review' : 'content_lab', payload)); setJobs((await listJobs()).jobs)
    } catch (err) { setError(err instanceof Error ? err.message : String(err)) } finally { setBusy(false) }
  }
  async function save() {
    if (busy || !job?.result || !edited.trim()) return
    setBusy(true)
    setError('')
    const id = job.job_id
    try {
      const snapshot = await saveVersion(id, {text: edited, source_message_id: job.result.message_id}, 'expert edit snapshot')
      setJob((previous: any) => previous?.job_id === id
        ? {...previous, versions: [...(previous.versions || []), snapshot]} : previous)
      setSavedRevision(snapshot.version_index)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally { setBusy(false) }
  }
  async function download(format: 'json' | 'markdown') {
    setError('')
    try { await downloadExport(job.job_id, format) }
    catch { setError(t('导出失败，请重新打开任务后再试。', 'Export failed. Reopen the job and try again.')) }
  }
  async function runRegenerate() {
    if (busy || !job || !instruction.trim()) return
    setBusy(true); setError('')
    try { await regenerate(job.job_id, instruction); setJob({ ...job, status: 'pending' }); setInstruction('') } catch (err) { setError(String(err)) } finally { setBusy(false) }
  }
  async function addCase() {
    if (busy || !sessionId.trim() || !caseTitle.trim()) return
    setBusy(true)
    setError('')
    setImported('')
    try {
      const value = await importCase(sessionId.trim(), caseTitle.trim())
      setCases(current => [value, ...current.filter(item => item.case_draft_id !== value.case_draft_id)])
      setImported(value.title)
      setSessionId('')
      setCaseTitle('')
      const url = new URL(location.href)
      url.searchParams.delete('session_id')
      window.history.replaceState({}, '', url)
    } catch (err) {
      const reason = err instanceof Error ? err.message : String(err)
      setError(reason.includes('only terminal sessions') ? t('请先结束训练，再导入案例。', 'End the practice session before importing it.')
        : reason.includes('Simulation session not found') ? t('未找到训练记录，请核对会话编号。', 'Session not found. Check the session ID.') : reason)
    } finally {
      setBusy(false)
    }
  }
  const displayedJob = job && ((tab === 'content' && job.workflow === 'content_lab') || (tab === 'review' && job.workflow === 'response_review')) ? job : null
  const result = displayedJob?.status === 'pending' ? null : displayedJob?.result
  const segments = result?.structured_content?.review_segments || []
  const scopedText = segments.length > 0 && segments.map((s: any) => s.response_text).join('\n\n') === result?.text
  const progress = displayedJob?.progress
  const labels: Record<string, string> = {
    stage_fit: t('阶段适配', 'Stage fit'), strategy: t('回应策略', 'Strategy'),
    boundary: t('边界', 'Boundaries'), risk_attention: t('风险关注', 'Attention to risk'),
    evidence_use: t('证据使用', 'Use of evidence'), limitations: t('局限', 'Limitations'),
    supported: t('有依据', 'Supported'), concern: t('需关注', 'Concern'),
    insufficient_evidence: t('依据不足', 'Insufficient evidence'),
    completed: t('完成', 'Completed'), idle: t('完成', 'Complete'), failed: t('失败', 'Failed'),
    pending: t('进行中', 'In progress'), unavailable: t('状态未知', 'Unavailable'),
  }
  const roles = {
    expert: t('专家', 'Expert'), knowledge_curator: t('知识编辑', 'Knowledge curator'),
    adjudicator: t('裁决员', 'Adjudicator'), release_manager: t('发布管理员', 'Release manager'),
    admin: t('管理员', 'Administrator'),
  }
  return <div className="shell">
    <header><div className="expert-brand"><Activity size={21} aria-hidden="true" /><div><a href="/">{tr("← TheraSkillAgent")}</a><span>{tr("Expert & Content Studio")}</span></div></div><div className="header-tools"><label>{t('本地工作角色', 'Local workspace role')}<select aria-label={t('本地工作角色', 'Local workspace role')} value={expertRole} onChange={event => { setExpertRole(event.target.value); changeExpertRole(event.target.value) }}>{Object.entries(roles).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label><small className={online ? 'online' : ''}>{online ? tr('服务已连接') : tr('服务未连接')}</small><button className="language-toggle" onClick={toggleLocale} title={locale === 'zh' ? tr('切换到英文') : 'Switch to Chinese'} aria-label={locale === 'zh' ? tr('切换到英文') : 'Switch to Chinese'}>{locale === 'zh' ? 'EN' : '中文'}</button></div></header>
    <nav aria-label={t('专家工具', 'Expert tools')}>
      <button className={tab === 'queue' ? 'active' : ''} onClick={() => changeTab('queue')}><ListChecks />{t('反馈审阅', 'Feedback review')}</button>
      <button className={tab === 'knowledge' ? 'active' : ''} onClick={() => changeTab('knowledge')}><BookPlus />{t('知识贡献', 'Knowledge contribution')}</button>
      {['knowledge_curator','adjudicator','release_manager','admin'].includes(governance?.contribution_role) && <button className={tab === 'governance' ? 'active' : ''} onClick={() => changeTab('governance')}><ShieldCheck />{t('候选治理', 'Candidate governance')}</button>}
      <button className={tab === 'review' ? 'active' : ''} onClick={() => changeTab('review')}><ClipboardCheck />{t('回应审核', 'Response review')}</button>
      <button className={tab === 'content' ? 'active' : ''} onClick={() => changeTab('content')}><FlaskConical />{t('内容实验室', 'Content lab')}</button>
      <button className={tab === 'cases' ? 'active' : ''} onClick={() => changeTab('cases')}><FolderInput />{t('案例工作区', 'Case workspace')}</button>
    </nav>
    <main>{profileError && <p className="error" role="alert">{t('无法读取专家档案', 'Unable to load expert profile')} · {profileError}</p>}
    <details className="profile-setup"><summary>{t('专家档案与工作角色', 'Expert profile and workspace role')} · {profileError ? t('读取失败', 'Unavailable') : profile?.status || t('未配置', 'Not configured')}</summary><p>{t('当前身份 expert-local。待验证档案不能提交正式专家贡献；角色操作仍由服务端校验。', 'Current subject: expert-local. Unverified profiles cannot submit formal expert contributions. Role operations are checked by the server.')}</p>{profileError ? null : profile ? <><strong>{profile.display_name} · {profile.status}</strong>{expertRole === 'admin' && profile.status !== 'verified' && <button onClick={() => { if (window.confirm(t('已人工核验此专家资质，确认验证档案？', 'Have you verified this expert’s credentials and wish to approve the profile?'))) verifyExpertProfile(profile.expert_profile_id).then(setProfile).catch(err=>setError(String(err))) }}>{t('核验后批准档案', 'Approve verified credentials')}</button>}</> : expertRole === 'admin' ? <div><input placeholder={t('专家显示名', 'Expert display name')} value={profileName} onChange={event=>setProfileName(event.target.value)} /><input placeholder={t('专业领域，逗号分隔', 'Expertise domains, comma separated')} value={profileDomains} onChange={event=>setProfileDomains(event.target.value)} /><button disabled={!profileName.trim() || !profileDomains.trim()} onClick={() => void setupProfile()}>{t('创建待验证档案', 'Create pending profile')}</button></div> : <p>{t('请让本地管理员创建并验证专家档案，再进入贡献或反馈审阅。', 'Ask the local administrator to create and verify your expert profile before contributing or reviewing feedback.')}</p>}{profileMessage && <p>{profileMessage}</p>}</details>
    <details className="job-history"><summary>{t('已保存任务', 'Saved jobs')} ({jobs.length})</summary>{jobs.map(value=><button key={value.job_id} onClick={()=>void openJob(value.job_id)}>{value.workflow === 'content_lab' ? t('教学对话', 'Teaching dialogue') : t('回应评阅', 'Response review')} · {labels[value.status] || value.status} · {new Date(value.created_at).toLocaleString(locale === 'zh' ? 'zh-CN' : 'en-US')} · {value.job_id.slice(-8)}</button>)}</details>{error && <div className="error" role="alert">{error}</div>}{tab === 'queue' ? <ReviewQueue /> : tab === 'knowledge' ? <KnowledgeProposal /> : tab === 'governance' ? <CandidateGovernance identity={governance} /> : tab !== 'cases' ? <div className="workspace">
      <section className="editor"><h1>{tab === 'review' ? tr('治疗回应审核') : tr('合成对话构建')}</h1><p>{tab === 'review' ? t('粘贴已去标识化的回应或会谈记录，查看逐段评阅和修改建议。', 'Paste a de-identified response or transcript to review the exchange and explore alternatives.') : t('指定教学目标，生成带有合成标记、设计理由和构建记录的示范对话。', 'Set a teaching goal to generate a labeled synthetic dialogue with a rationale and design notes.')}</p>
        {tab === 'content' && <div className="row"><label>{tr("框架")}<select value={framework} onChange={(event) => setFramework(event.target.value)}><option>CBT</option><option>REBT</option><option value="\u652f\u6301\u6027\u54a8\u8be2">{tr("\u652f\u6301\u6027\u54a8\u8be2")}</option><option value="\u6574\u5408\u53d6\u5411">{tr("\u6574\u5408\u53d6\u5411")}</option></select></label><label>{tr("发言条数")}<input type="number" min="2" max="20" value={turns} onChange={(event) => setTurns(Number(event.target.value))} /></label></div>}
        <textarea aria-label={tab === 'review' ? t('会谈材料', 'Session material') : t('教学要求', 'Teaching brief')} value={input} onChange={(event) => setInput(event.target.value)} placeholder={tab === 'review' ? t('粘贴治疗师回应或会谈记录', 'Paste a therapist response or transcript') : tr('填写角色、阶段、教学目标与约束')} />
        <button className="primary" onClick={run} disabled={busy || displayedJob?.status === 'pending' || !input.trim()}>{busy ? <LoaderCircle className="spin" /> : <FilePenLine />}{tab === 'review' ? t('开始审核', 'Review response') : t('生成教学对话', 'Generate dialogue')}</button>
      </section>
      <section className="result"><div className="result-head"><h2>{tr("结果")}</h2>{result && <div><button onClick={() => void download('json')}><Download />{tr("JSON")}</button><button onClick={() => void download('markdown')}><Download />{tr("Markdown")}</button></div>}</div>
        {displayedJob?.status === 'failed' ? <div className="error" role="alert"><strong>{t('任务生成失败，输入和任务记录已保存。', 'Generation failed. Your input and job are saved.')}</strong><p>{displayedJob.provenance?.error || t('请检查模型配置后重试。','Check the model configuration and retry.')}</p><button onClick={() => void retry()}>{t('重试任务','Retry job')}</button></div> : displayedJob?.status === 'pending' ? <div className="pending">
            <LoaderCircle className="spin" />
            <strong role="status">{progress?.stage ? stageLabel(progress.stage, t) : t('正在准备材料与检索依据', 'Preparing material and retrieving evidence')}</strong>
            <span>{t('已等待', 'Waiting')} {Math.floor(seconds/60)}:{String(seconds%60).padStart(2, '0')}</span>
            <small>{t('可从「已保存任务」返回查看。', 'Return to this review from Saved jobs.')}</small>
            {pollError && <small role="alert">{t('连接暂时中断，正在重试。', 'Connection interrupted. Retrying.')}</small>}
          </div> : result ? <>
          <div className="source">{tab === 'review' ? t('模型评阅草稿', 'Model review draft') : t('合成教学对话', 'Synthetic teaching dialogue')}</div>
          <p className="response">{scopedText ? segments.map((segment: any, index: number) =>
            <span key={index}>{index > 0 && '\n\n'}<QuoteText text={segment.response_text} segment={segment}
              index={index} zh={locale === 'zh'} /></span>) : result.text}</p>
          {!!result.evidence_summary?.length && <details className="review-candidates">
            <summary>{t('检索候选 · 需核对适用性', 'Retrieved candidates · Check relevance')} · {result.evidence_summary.length}</summary>
            <p>{t('逐条核对情境是否适用。检索命中本身不能证明对话中的判断。', 'Check the context of each match. Retrieval alone cannot establish a fact about this dialogue.')}</p>
            {result.evidence_summary.map((item: any, n: number) => <article key={n}>
              <strong>{item.label || item.source_id}</strong> <small>{item.source_id}</small>
              <p>{item.excerpt}</p>
            </article>)}
          </details>}
          {segments.map((segment: any, index: number) =>
            <details className="review-segment" key={index} open={index === 0}>
              <summary>{tr('原文依据与评审')} · {index + 1}</summary>
              {segment.observations?.map((item: any, i: number) => <blockquote key={i} id={`quote-${index}-${i}`} tabIndex={-1}>
                <strong>{t('原话', 'Quote')} {i + 1}</strong> {item.quote}
                <p>{item.observation}</p></blockquote>)}
              {segment.dimensions?.map((item: any, i: number) => <p key={i}>
                <strong>{labels[item.dimension] || item.dimension}</strong>
                <span className={'judgement ' + item.judgement}>{labels[item.judgement] || item.judgement}</span>
                <QuoteLinks segment={segment} index={index} ids={item.evidence_ids} zh={locale === 'zh'} /><br />
                <QuoteText text={item.reason} segment={segment} index={index} zh={locale === 'zh'} /></p>)}
              {segment.recommendations?.map((item: any, i: number) => <p className="recommendation" key={i}>
                <strong>{t('建议', 'Suggestion')} · {labels[item.dimension] || item.dimension}</strong> {item.action}
                <QuoteLinks segment={segment} index={index} ids={item.evidence_ids} zh={locale === 'zh'} /></p>)}
            </details>)}
          <div className="revision">
            <label>{t('编辑专家版本', 'Edit an expert revision')}
              <textarea className="output-editor" value={edited} disabled={busy}
                onChange={e => { setEdited(e.target.value); setSavedRevision(null) }} />
            </label>
            <button onClick={save} disabled={busy || !edited.trim() || !!savedRevision}><Save />{tr('保存专家版本')}</button>
            {savedRevision && <span role="status">{t('已保存版本', 'Revision saved')} · {savedRevision}</span>}
            <p>{t('导出保留原稿、已保存的修订和引文。JSON 还包含输入材料与任务记录。', 'Both formats include the draft, saved revisions and quotes. JSON also includes the input and task record.')}</p>
          </div>
          <div className="actions"><input value={instruction} onChange={event => setInstruction(event.target.value)}
            aria-label={tr('局部重生成要求')} placeholder={tr('局部重生成要求')} />
            <button onClick={runRegenerate} disabled={busy || !instruction.trim()}><RefreshCw />{tr('重生成')}</button></div>
          {job.versions?.length > 0 && <details><summary>{t('专家版本', 'Expert revisions')} · {job.versions.length}</summary>
            {job.versions.map((v: any) => <article key={v.version_index}><strong>#{v.version_index}</strong>
              {v.content?.text ? <p className="response">{v.content.text}</p> : <pre>{JSON.stringify(v.content, null, 2)}</pre>}</article>)}</details>}
          {result.structured_content?.generation_workflow && <details><summary>{tr('生成步骤与检查')}</summary>
            <ol>{result.structured_content.generation_workflow.stages?.map((stage: any, index: number) => <li key={index}>
              {stageLabel(stage.stage, t)} · {labels[stage.status] || stage.status}{stage.checkpoint_reused ? ' · ' + tr('复用已完成结果') : ''}</li>)}</ol></details>}
          <details><summary>{tr('Provenance')}</summary><pre>{JSON.stringify(job.provenance, null, 2)}</pre></details>
        </> : <div className="empty"><ClipboardCheck size={33} />
        <strong>{tab === 'review' ? t('评阅报告', 'Review report') : t('教学示例', 'Teaching example')}</strong>
        <p>{t('任务完成后可在这里查看、编辑和导出。', 'When the task finishes, review, edit, and export the result here.')}</p></div>}
      </section>
    </div> : <section className="cases">
      <h1>{tr('案例与策略工作区')}</h1>
      <p>{t('在已结束的情景训练中点击案例入口，即可带入会话编号。确认后，将会谈公开视图保存为本地案例草稿。', 'Open a finished simulation here to fill in the session ID. Import its public view as a local case draft.')}</p>
      <a href="/theraskill/simulation/?view=history">{t('查看训练记录', 'View session history')} →</a>
      <form className="case-import" onSubmit={e => { e.preventDefault(); void addCase() }}>
        <label>{t('会话编号', 'Session ID')}<input value={sessionId} disabled={busy}
          onChange={e => { setSessionId(e.target.value); setImported('') }} placeholder="sim_…" /></label>
        <label>{tr('案例标题')}<input value={caseTitle} disabled={busy} onChange={e => { setCaseTitle(e.target.value); setImported('') }}
          placeholder={t('如 初次会谈中的担忧', 'Example: First-session worry')} /></label>
        <button className="primary" disabled={busy || !sessionId.trim() || !caseTitle.trim()}><FolderInput />{tr('导入案例草稿')}</button>
      </form>
      {imported && <p className="import-status" role="status">{t('已导入', 'Imported')} · {imported}</p>}
      {cases.map(value => <article key={value.case_draft_id}><strong>{value.title}</strong>
        <span>{t('模拟训练记录', 'Simulation record')} · {value.source_session_id}</span>
        <p>{value.public_view?.scenario?.scenario_brief}</p>
        {!!value.public_view?.transcript?.length && <details><summary>{t('查看会谈', 'View dialogue')} · {value.public_view.transcript.length}</summary>
          {value.public_view.transcript.map((turn: any) => <p key={turn.turn_id}><strong>
            {turn.role === 'patient' ? t('来访者', 'Client') : turn.role === 'therapist' ? t('治疗师', 'Therapist') : turn.role}
          </strong>{turn.text}</p>)}
        </details>}
      </article>)}
    </section>}</main>
  </div>
}
