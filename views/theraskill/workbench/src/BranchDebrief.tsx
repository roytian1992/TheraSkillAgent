import {useState} from 'react'

type Row = Record<string, any>
type Props = {path:string; locale:'zh'|'en'; call:(path:string,body?:any)=>Promise<any>; scope:string; skills:Record<string,string>; initialSkill:string}

export default function BranchDebrief({path,locale,call,scope,skills,initialSkill}:Props) {
  const t=(zh:string,en:string)=>locale==='zh'?zh:en
  const key=JSON.stringify(['branch-debrief',scope,path])
  const [draft,setDraft]=useState<Row>(()=>{try{return JSON.parse(localStorage.getItem(key) || '{}')}catch{return {}}})
  const [record,setRecord]=useState<Row>()
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [status,setStatus]=useState('')
  const patch=(v:Row)=>{const next={...draft,...v};setDraft(next);try{localStorage.setItem(key,JSON.stringify(next))}catch{setError(t('草稿未保存到浏览器','Browser draft storage unavailable'))}}
  async function act(fn:()=>Promise<void>){
    setBusy(true);setError('')
    try{await fn()}catch(e){setError(e instanceof Error?e.message:String(e))}finally{setBusy(false)}
  }
  const pair=record?.comparison?.value
  const note=record?.reflection?.value
  const intent=record?.intent?.value.action || draft.action || ''
  const skill=record?.intent?.value.skill || draft.skill || initialSkill
  return <details className="branch-debrief" onToggle={e=>{
    if(e.currentTarget.open && !record && !busy)void act(async()=>setRecord(await call(path)))
  }}><summary>{t('双分支复盘','Compare both continuations')}</summary>
    {error && <p role="alert">{error}</p>}
    {record && <><label>{t('这次改动了哪个咨询动作？','What counseling action did you change?')}
      <textarea value={intent} disabled={!!record.intent || busy} onChange={e=>patch({action:e.target.value})}/></label>
      <label>{t('下一例要练的技能','Skill to practise in the next case')}<select value={skill} disabled={!!record.intent || busy} onChange={e=>patch({skill:e.target.value})}>
        {Object.entries(skills).map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>
      {!pair && <button disabled={busy || !intent.trim()} onClick={()=>void act(async()=>setRecord(await call(path,{action:intent,skill})))}>
        {t('查看同一轮次的两种后续','Show both continuations from this turn')}</button>}</>}
    {pair && <><div className="branch-dialogues">{(['original','rewrite'] as const).map(arm=><section key={arm}>
      <h5>{arm==='original'?t('原会谈','Original session'):t('改写后的模拟','Rewritten simulation')}</h5>
      <p><strong>{t('学员','Trainee')}</strong> {pair[arm].trainee.text}</p>
      <p><strong>{t('来访者','Patient')}</strong> {pair[arm].patient.text}</p></section>)}</div>
      {note ? <div><blockquote>{note.quote}</blockquote><p>{note.supported}</p><p>{note.alternative}</p>
        <button disabled={busy} onClick={()=>void act(async()=>{
          const d=await call(path+'/transfer',{})
          if(!d.selected){setStatus(t('此作业暂无同一目标的陌生已审案例。','No unseen approved case matches this skill.'));return}
          const base='/assignments/'+encodeURIComponent(d.assignment_id)
          const choice=await call(base+'/decisions/'+encodeURIComponent(d.id)+'/choice',{scenario_id:d.selected,reason:''})
          const attempt=await call(base+'/practice',{decision_id:d.id,scenario_id:choice.scenario_id,language:locale,request_id:'transfer-'+d.id})
          location.href='/theraskill/simulation/?session_id='+encodeURIComponent(attempt.session_id)
        })}>{t('在陌生案例中独立尝试','Try independently in an unseen case')}</button>
        {status && <p role="status">{status}</p>}</div> :
        <fieldset disabled={busy}><legend>{t('用原话检验反馈','Check the feedback against the dialogue')}</legend>
          <label>{t('引文来自','Quote source')}<select value={draft.source || 'original.trainee'} onChange={e=>patch({source:e.target.value,quote:''})}>
            {['original','rewrite'].flatMap(arm=>['trainee','patient'].map(role=><option key={arm+role} value={arm+'.'+role}>
              {arm==='original'?t('原会谈','Original'):t('改写','Rewrite')} · {role==='trainee'?t('学员','Trainee'):t('来访者','Patient')}</option>))}
          </select></label>
          <label>{t('摘录原句','Exact quotation')}<textarea value={draft.quote || ''} onChange={e=>patch({quote:e.target.value})}/></label>
          <label>{t('这句话支持哪项反馈？','What feedback does this support?')}<textarea value={draft.supported || ''} onChange={e=>patch({supported:e.target.value})}/></label>
          <label>{t('还有什么其他解释？','What other interpretation is possible?')}<textarea value={draft.alternative || ''} onChange={e=>patch({alternative:e.target.value})}/></label>
          <button disabled={![draft.quote,draft.supported,draft.alternative].every(v=>v?.trim())} onClick={()=>void act(async()=>{
            const [arm,role]=(draft.source || 'original.trainee').split('.')
            const reflection=await call(path+'/reflection',{arm,role,quote:draft.quote,supported:draft.supported,alternative:draft.alternative})
            setRecord({...record,reflection});try{localStorage.removeItem(key)}catch{/* the saved review remains on the server */}
          })}>{t('保存复盘','Save comparison')}</button>
        </fieldset>}</>}
  </details>
}
