import {useEffect, useState} from 'react'

type Row = Record<string, any>
type Props = {assignment: Row; course?: Row; scenarios: Row[]; instructor: boolean; locale:'zh'|'en';
  call:(path:string,body?:any)=>Promise<any>; start:(decisionId:string,scenarioId:string)=>void}

export default function CourseDecision({assignment, course, scenarios, instructor, locale, call, start}:Props) {
  const t=(zh:string,en:string)=>locale==='zh'?zh:en
  const base='/assignments/'+encodeURIComponent(assignment.assignment_id)
  const [state,setState]=useState<Row>({})
  const [decision,setDecision]=useState<Row>()
  const [alternative,setAlternative]=useState('')
  const [reason,setReason]=useState('')
  const [reviewer,setReviewer]=useState('')
  const [config,setConfig]=useState<Row>()
  const [gapSkill,setGapSkill]=useState('')
  const [gapCue,setGapCue]=useState('implicit')
  const [batch,setBatch]=useState('')
  const [batchState,setBatchState]=useState<Row>()
  useEffect(()=>{setBatch(localStorage.getItem(base+'/variant-batch') || '');setBatchState(undefined)},[base])
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  const [open,setOpen]=useState(false)
  const label=(id:string)=>scenarios.find(s=>s.scenario_id===id)?.scenario_brief || id
  useEffect(()=>{
    let active=true
    if (open) call(base+'/mechanisms').then(data=>{
      if(active){setState(data.policies || {});setDecision(data.latest);setConfig(data.policies?.curriculum?.config)}
    }).catch(e=>{if(active)setError(String(e))})
    return ()=>{active=false}
  },[open,base,call])
  async function act(fn:()=>Promise<void>){
    setBusy(true);setError('')
    try{await fn()}catch(e){setError(String(e))}finally{setBusy(false)}
  }
  const names:Record<string,string>={fixed:t('教师顺序','Teacher order'),lowest_score:t('最低预测得分','Lowest predicted score'),
    information_gain:t('预期信息增益','Expected information gain'),learning_gain:t('预期迁移收益','Expected transfer gain'),
    teacher_order:t('教师指定顺序','Teacher-specified order'),missing_opportunity_or_difficulty:t('缺少目标机会或难度标注，沿用教师顺序。','Missing opportunity or difficulty labels. Using teacher order.'),
    insufficient_delayed_overlap:t('缺少可比较的延迟后测，使用信息增益。','Insufficient comparable delayed outcomes. Using information gain.'),
    empty_approved_pool:t('当前范围内没有已审核的案例。','No approved cases match the constraints.')}
  const goals:Row[]=course?.learning_objectives || (assignment.skill_tags || []).map((id:string)=>({id,description:id}))
  return <details onToggle={e=>setOpen(e.currentTarget.open)}><summary>{t('下一例与选题依据','Next case and selection evidence')}</summary>
    {error && <p role="alert">{error}</p>}
    {instructor && config && <details><summary>{t('教师选题设置','Instructor selection settings')}</summary>
      <label>{t('选题策略','Selection policy')}<select value={config.strategy} onChange={e=>setConfig({...config,strategy:e.target.value})}>{['fixed','lowest_score','information_gain','learning_gain'].map(k=><option key={k} value={k}>{names[k]}</option>)}</select></label>
      {(assignment.scenario_ids || []).map((id:string)=>{
        const meta=config.opportunities[id] || {}
        function change(patch:Row){setConfig({...config,opportunities:{...config?.opportunities,[id]:{skill:goals[0]?.id,cue:'implicit',minutes:10,source_group:id,...meta,...patch}}})}
        return <fieldset key={id}><legend>{label(id)}</legend>
          <label>{t('观察目标','Skill opportunity')}<select value={meta.skill || ''} onChange={e=>change({skill:e.target.value})}><option value="" disabled>{t('未标注','Unlabelled')}</option>{goals.map(g=><option key={g.id} value={g.id}>{g.description}</option>)}</select></label>
          <label>{t('线索','Cue')}<select value={meta.cue || ''} onChange={e=>change({cue:e.target.value})}><option value="" disabled>—</option><option value="implicit">{t('隐性','Implicit')}</option><option value="explicit">{t('显性','Explicit')}</option></select></label>
          <label>{t('原病例组','Source case group')}<input value={meta.source_group || ''} placeholder={id} onChange={e=>change({source_group:e.target.value})}/></label></fieldset>
      })}
      <label>{t('策略复核人','Policy reviewer')}<input value={reviewer} onChange={e=>setReviewer(e.target.value)}/></label>
      <label>{t('调整原因','Change reason')}<input value={reason} onChange={e=>setReason(e.target.value)}/></label>
      <button disabled={busy || !reason.trim() || !reviewer.trim()} onClick={()=>void act(async()=>{
        const next=await call(base+'/mechanisms/curriculum',{config,reviewer,reason,expected_revision:state.curriculum.revision})
        setState({...state,curriculum:next});setReason('')
      })}>{t('应用选题设置','Apply selection settings')}</button></details>}
    {instructor && config && <details><summary>{t('为缺少的观察机会生成练习','Generate missing practice opportunities')}</summary>
      <label>{t('练习目标','Practice target')}<select value={gapSkill || goals[0]?.id || ''} onChange={e=>setGapSkill(e.target.value)}>{goals.map(g=><option key={g.id} value={g.id}>{g.description}</option>)}</select></label>
      <label>{t('目标线索','Target cue')}<select value={gapCue} onChange={e=>setGapCue(e.target.value)}><option value="implicit">{t('隐性','Implicit')}</option><option value="explicit">{t('显性','Explicit')}</option></select></label>
      <button disabled={busy || !goals.length} onClick={()=>void act(async()=>{
        const job=await call(base+'/variants',{skill:gapSkill || goals[0].id,cue:gapCue,language:locale})
        setBatch(job.job_id);localStorage.setItem(base+'/variant-batch',job.job_id);setBatchState(job)
      })}>{t('生成候选案例','Generate candidate cases')}</button>
      {batch && <><p>{batch} · {batchState?.status}</p><button disabled={busy} onClick={()=>void act(async()=>{setBatchState(await call('/scenarios/generate-batch/jobs/'+batch))})}>{t('检查覆盖审阅与批准状态','Check coverage and approvals')}</button>
        <label>{t('入池复核人','Admission reviewer')}<input value={reviewer} onChange={e=>setReviewer(e.target.value)}/></label>
        <label>{t('入池依据','Admission rationale')}<input value={reason} onChange={e=>setReason(e.target.value)}/></label>
        <button disabled={busy || batchState?.status!=='completed' || !reason.trim() || !reviewer.trim()} onClick={()=>void act(async()=>{
          const release=await call(base+'/variants/'+batch+'/admit',{scenario_ids:batchState?.result.course_draft.scenario_ids,reviewer,reason,expected_revision:state.curriculum.revision})
          setConfig(release.config);setState({...state,curriculum:release});setBatch('');localStorage.removeItem(base+'/variant-batch')
        })}>{t('将已审案例加入本次作业','Add approved cases to assignment')}</button></>}
    </details>}
    <button disabled={busy} onClick={()=>void act(async()=>{
      const key='theraskill-selection:'+assignment.assignment_id
      let id=sessionStorage.getItem(key)
      if(!id){id=crypto.randomUUID?.() || String(Date.now());sessionStorage.setItem(key,id)}
      const next=await call(base+'/decisions',{request_id:id});sessionStorage.removeItem(key)
      setDecision(next);setAlternative('');setReason('')
    })}>{t('推荐下一例','Recommend next case')}</button>
    {decision && <section><p>{names[decision.reason] || decision.reason}</p>
      {decision.selected && <strong>{label(decision.choice?.scenario_id || decision.selected)}</strong>}
      <ul>{decision.candidates.map((c:Row)=><li key={c.id}>{label(c.id)} · {c.skill || t('尚未标注','Unlabelled')}
        {c.probability!=null && <> · {t('预计独立成功率','Predicted independent success')} {Math.round(100*c.probability)}% · {t('信息增益','Information gain')} {c.information_gain.toFixed(3)} · {t('评分观察数','Scored observations')} {c.observations}</>}</li>)}</ul>
      {instructor && decision.selected && !decision.choice && <><label>{t('最终选择','Final choice')}<select value={alternative || decision.selected} onChange={e=>setAlternative(e.target.value)}>{decision.candidates.map((c:Row)=><option value={c.id} key={c.id}>{label(c.id)}</option>)}</select></label>
        <label>{t('改选理由','Override reason')}<input value={reason} onChange={e=>setReason(e.target.value)}/></label></>}
      {decision.selected && <button disabled={busy || Boolean(instructor && alternative && alternative!==decision.selected && !reason.trim())} onClick={()=>void act(async()=>{
        const choice=decision.choice || await call(base+'/decisions/'+decision.id+'/choice',{scenario_id:alternative || decision.selected,reason})
        setDecision({...decision,choice});if(!instructor)start(decision.id,choice.scenario_id)
      })}>{instructor?t('保存最终选择','Save final choice'):t('开始推荐案例','Start selected case')}</button>}
    </section>}</details>
}
