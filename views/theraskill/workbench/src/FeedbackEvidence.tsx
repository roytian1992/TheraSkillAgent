import {useState} from 'react'
import BranchDebrief from './BranchDebrief'

type Row = Record<string, any>
type Props = {
  job: Row
  finding: Row
  objectiveId: string
  locale: 'zh' | 'en'
  instructor: boolean
  scope: string
  call: (path: string, body?: any) => Promise<any>
  hint?: string
  example?: string
}

function highlight(text: string, quote: string) {
  const offset = text.indexOf(quote)
  if (offset < 0) return text
  return <>{text.slice(0, offset)}<mark>{quote}</mark>{text.slice(offset + quote.length)}</>
}

export default function FeedbackEvidence({job, finding, objectiveId, locale, instructor, scope, call, hint, example}: Props) {
  const t = (zh: string, en: string) => locale === 'zh' ? zh : en
  const path = '/learning/judge-jobs/' + encodeURIComponent(job.job_id)
  const target = {objective_id: objectiveId, behavior_id: finding.behavior_id || null}
  const draftKey = JSON.stringify(['learning-evidence', scope, job.job_id, target])
  const [context, setContext] = useState<Row>()
  const [selection, select] = useState<Row>()
  const [composing, setComposing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [draft, setDraft] = useState<Row>(() => {
    try {return JSON.parse(localStorage.getItem(draftKey) || '{}')} catch {return {}}
  })
  const save = (next: Row) => {
    setDraft(next)
    try {
      if (Object.keys(next).length) localStorage.setItem(draftKey, JSON.stringify(next))
      else localStorage.removeItem(draftKey)
    } catch {setError(t('草稿无法保存到浏览器。', 'Draft storage is unavailable.'))}
  }
  const act = async (fn: () => Promise<void>) => {
    setBusy(true); setError('')
    try {await fn()} catch (e) {setError(e instanceof Error ? e.message : String(e))} finally {setBusy(false)}
  }
  const inspect = (item: Row) => act(async () => {
    if (!context) setContext(await call(path + '/context'))
    setComposing(false)
    select(item)
  })
  const turns: Row[] = context?.transcript || []
  const index = turns.findIndex(turn => turn.turn_id === selection?.turn_id)
  const turn = turns[index]
  const reference = context?.references?.find((r: Row) => selection?.unit_id && r.unit_id === selection.unit_id)
  const speaker = (role: string) => ({
    exercise_context: t('练习情境', 'Exercise context'),
    trainee: t('学员回应', 'Trainee response'),
    client: t('来访者', 'Client'), patient: t('来访者', 'Client'),
    therapist: t('咨询师', 'Therapist'), counselor: t('咨询师', 'Counselor'),
  } as Record<string, string>)[role] || role
  const turnLabel = (id: string, position: number) => {
    if (id.startsWith('stimulus:')) return speaker('exercise_context')
    if (id.startsWith('submission:')) return speaker('trainee')
    return id.length > 28 ? t('摘录', 'Excerpt') + ' ' + (position + 1) : id
  }
  const sourceTitle = (item: Row) => item?.canonical_label || item?.label
  const referenceLabel = (id: string, position: number) =>
    sourceTitle(job.result?.references?.find((r: Row) => r.unit_id === id)) ||
      (id.length > 28 ? t('条目', 'Entry') + ' ' + (position + 1) : id)
  const actions: Row[] = (context?.actions || []).filter((a: Row) => a.objective_id === objectiveId && a.behavior_id === target.behavior_id)
  const corrections = actions.filter(a => a.kind === 'correction')
  const edits: Row = draft.turns || {}
  const rewrite = turn && edits[turn.turn_id] || {}
  const patchRewrite = (patch: Row) => save({...draft, turns: {...edits, [turn.turn_id]: {...rewrite, request_id: undefined, ...patch}}})
  const viewed: string[] = rewrite.viewed || []
  const remember = (kind: string) => {if (!viewed.includes(kind)) patchRewrite({viewed: [...viewed, kind]})}
  const reviewText = (a: Row) => <p key={a.request_id}>{a.reviewer} · {({agree:t('认可','Agree'),partial:t('部分认可','Partly agree'),revise:t('需修正','Revise')} as Record<string,string>)[a.decision]} · {a.reason}{a.independent_judgment && <> · {t('对学员回应的判断','Judgment of the trainee response')} · {a.independent_judgment}</>} · {new Date(a.created_at).toLocaleString()}</p>
  const post = (kind: 'rewrites' | 'corrections') => act(async () => {
    const isRewrite = kind === 'rewrites'
    const form = isRewrite ? rewrite : draft
    const id = form.request_id || (crypto.randomUUID?.() ?? String(Date.now()) + '-' + Math.random())
    if (isRewrite) patchRewrite({request_id: id})
    else save({...draft, request_id: id})
    const body = isRewrite ? {turn_id: turn.turn_id, response: rewrite.text, viewed} :
      {reviewer: draft.reviewer, reason: draft.reason, decision: draft.decision || 'agree', error_type:draft.error_type || null, near_neighbour:draft.neighbour || null,
       independent_judgment: draft.independent_judgment?.trim() || null}
    const saved = await call(path + '/' + kind, {...target, ...body, request_id: id})
    setContext(current => ({...current, actions: [...(current?.actions || []).filter((a: Row) => a.request_id !== id || a.kind !== saved.kind), saved]}))
    if (isRewrite) {setComposing(false); const next = {...edits}; delete next[turn.turn_id]; save({...draft, turns: next})}
    else save({})
  })
  return <section className="learning-evidence">
    {!composing && <>{(finding.transcript_evidence || []).map((q: Row, i: number) => <blockquote key={'t'+i}><button disabled={busy} onClick={() => void inspect(q)}>{t('对话依据', 'Dialogue evidence')} · {turnLabel(q.turn_id, i)}</button><p>{q.quote}</p></blockquote>)}
    {(finding.knowledge_evidence || []).map((q: Row, i: number) => <blockquote key={'k'+i}><button disabled={busy} onClick={() => void inspect(q)}>{t('知识依据', 'Knowledge evidence')} · {referenceLabel(q.unit_id, i)}</button><p>{q.quote}</p></blockquote>)}
    <button disabled={busy} onClick={() => void inspect({})}>{t('查看逐条复核', 'Review this finding')}</button></>}
    {error && <p role="alert">{error}</p>}
    {selection && context && <div>
      {turn && !composing && <section className="evidence-context">
        <h5>{t('原对话上下文', 'Original context')}</h5>
        {turns.slice(Math.max(index-1, 0), index+2).map(row =>
          <p key={row.turn_id}><strong>{speaker(row.role)}</strong>{row === turn ? highlight(row.text, selection.quote) : row.text}</p>)}
      </section>}
      {selection.unit_id && <blockquote>
        <strong>{sourceTitle(reference) || t('知识原文', 'Knowledge source')}</strong>
        <p>{highlight(reference?.text || selection.quote, selection.quote)}</p>
      </blockquote>}
      {!composing && (turn || selection.unit_id) && <details className="evidence-ids" key={turn?.turn_id || selection.unit_id}>
        <summary>{t('查看来源编号', 'Show source IDs')}</summary>
        {turn ? turns.slice(Math.max(index-1, 0), index+2).map(row => <p key={row.turn_id}>{speaker(row.role)} <code>{row.turn_id}</code></p>)
          : <><code>{selection.unit_id}</code><code>{reference?.source_index_id || job.result?.retrieval?.index_id}</code></>}
      </details>}
      {instructor && <fieldset><legend>{t('教师复核这条判断', 'Instructor review of this finding')}</legend>
        <input aria-label={t('复核人', 'Reviewer')} value={draft.reviewer || ''} onChange={e => save({...draft, reviewer:e.target.value, request_id:undefined})}/>
        <select aria-label={t('判断', 'Decision')} value={draft.decision || 'agree'} onChange={e => save({...draft, decision:e.target.value, request_id:undefined})}>
          <option value="agree">{t('认可','Agree')}</option><option value="partial">{t('部分认可','Partly agree')}</option><option value="revise">{t('需修正','Revise')}</option>
        </select>
        <label>{t('分歧类型','Disagreement type')}<select value={draft.error_type || ''} onChange={e => save({...draft, error_type:e.target.value, request_id:undefined})}>
          <option value="">{t('未标记','Unspecified')}</option>{Object.entries({unsupported:t('缺少依据','Unsupported'),missed_behavior:t('漏评行为','Missed behavior'),wrong_opportunity:t('观察机会错误','Wrong opportunity'),wrong_rating:t('评分错误','Wrong rating'),other:t('其他','Other')}).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
        <label>{t('你对学员原回应的判断（可选）','Your judgment of the trainee response (optional)')}
          <textarea maxLength={2000} value={draft.independent_judgment || ''} onChange={e => save({...draft, independent_judgment:e.target.value, request_id:undefined})}/></label>
        <label>{t('应保留的相似正例','Similar correct example')}<input value={draft.neighbour || ''} onChange={e => save({...draft, neighbour:e.target.value, request_id:undefined})}/></label>
        <textarea aria-label={t('修订理由','Reason')} value={draft.reason || ''} onChange={e => save({...draft, reason:e.target.value, request_id:undefined})}/>
        <button disabled={busy || !draft.reviewer?.trim() || !draft.reason?.trim()} onClick={() => void post('corrections')}>{t('保存逐条复核','Save finding review')}</button></fieldset>}
      {corrections.length > 0 && <details key={'comments-' + (turn?.turn_id || '')}><summary onClick={() => {
        if (instructor) return
        if (turn) remember('comment')
        else save({...draft, seenComment: true})
      }}>{t('教师修订','Instructor revisions')} ({corrections.length})</summary>{corrections.map(reviewText)}</details>}
      {!instructor && turn?.role === 'trainee' && !composing && <button onClick={() => {
        if (draft.seenComment) remember('comment')
        setComposing(true)
      }}>{t('从这里再试', 'Try again from here')}</button>}
      {composing && turn && <fieldset><legend>{t('从这里再试','Try again from here')}</legend>
        {turns.slice(0,index).map(row => <p key={row.turn_id}>{speaker(row.role)} · {row.text}</p>)}
        {hint && <details><summary onClick={() => remember('hint')}>{t('查看提示','Show hint')}</summary>{hint}</details>}
        {example && <details><summary onClick={() => remember('example')}>{t('查看示范','Show example')}</summary>{example}</details>}
        <textarea aria-label={t('重写回应','Rewrite response')} value={rewrite.text || ''} onChange={e => patchRewrite({text:e.target.value})}/>
        <button disabled={busy || !rewrite.text?.trim()} onClick={() => void post('rewrites')}>{t('保存重写','Save rewrite')}</button>
        <button disabled={busy} onClick={() => setComposing(false)}>{t('返回反馈','Return to feedback')}</button>
      </fieldset>}
      {!composing && actions.filter(a => a.kind === 'rewrite' && (!turn || a.turn_id === turn.turn_id)).map(a => <article key={a.request_id} className="learning-rewrite-comparison"><section><strong>{t('原回应','Original')}</strong><p>{a.original}</p></section><section><strong>{t('重写','Rewrite')}</strong><p>{a.response}</p><small>{new Date(a.created_at).toLocaleString()}</small></section>
        {corrections.length > 0 && <details onToggle={e => {if (!instructor && e.currentTarget.open) save({...draft, seenComment:true})}}><summary>{t('对照教师意见','Compare with instructor feedback')}</summary>{corrections.map(reviewText)}</details>}
        {!instructor && context.branchable_turns?.includes(a.turn_id) && <BranchDebrief path={path+'/rewrites/'+encodeURIComponent(a.request_id)+'/debrief'} scope={scope} locale={locale} call={call} skills={job.objective_labels || {[objectiveId]:objectiveId}} initialSkill={objectiveId}/>}
        {!instructor && context.branchable_turns?.includes(a.turn_id) && <button disabled={busy} onClick={() => void act(async () => {
          const branch = await call(path + '/rewrites/' + encodeURIComponent(a.request_id) + '/branch', {})
          location.href = '/theraskill/simulation/?session_id=' + encodeURIComponent(branch.session_id)
        })}>{t('继续一种模拟走向','Continue a simulated branch')}</button>}
      </article>)}
      {!instructor && turn && context.session_id && !context.branchable_turns?.includes(turn.turn_id) && turn.role === 'trainee' && <p>{t('此轮缺少历史模拟状态，可保存单轮重写。','The historical simulation state is unavailable. You can save a single-turn rewrite.')}</p>}
      <button onClick={() => {setComposing(false); select(undefined)}}>{t('收起','Close')}</button>
    </div>}
  </section>
}
