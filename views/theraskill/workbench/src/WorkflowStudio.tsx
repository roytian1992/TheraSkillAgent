import { showResult } from './showResult'
import AnswerText from '../../shared/AnswerText'
import {useEffect,useRef,useState} from 'react'
import {api,statusLabel} from './taskApi'
import SchemaFields from './SchemaFields'

type Props={locale:'zh'|'en';onBack:()=>void}
// Display text only. The loader and the model always receive the original Skill metadata.
const bundledDescriptions: Record<string, [string, string]> = {
  'cognitive-reframing-support': ['识别思维模式，探索替代视角。', 'Identify thought patterns and explore alternative perspectives.'],
  'course-feedback-guidance': ['为课程反馈选择证据，判断何时材料不足。', 'Select evidence for course feedback and flag insufficient information.'],
  'dynamic-knowledge-extraction': ['从获授权的材料中抽取知识，供逐条复核。', 'Extract knowledge from authorized sources for review.'],
  'emotional-support': ['在低风险情境中练习倾听、共情和澄清。', 'Practice listening, empathy and clarification in low-risk situations.'],
  'knowledge-index-manager': ['导入知识包，构建、校验、启用或回滚索引。', 'Import knowledge and build, verify, activate or roll back an index.'],
  'rebt-belief-work-support': ['用 ABC 结构探索事件、信念、后果及替代信念。', 'Use the ABC framework to explore events, beliefs, consequences and alternatives.'],
  'risk-triage': ['识别风险线索和支持边界，提示谨慎分流。', 'Identify risk cues, support boundaries and the need for triage.'],
  'simulated-patient-builder': ['创建、检查和修改多轮会谈练习中的模拟来访者。', 'Create, inspect and revise simulated clients for multi-turn practice.'],
  'synthetic-dialogue-builder': ['根据角色设定和会谈阶段构建合成练习对话。', 'Build labeled practice conversations from roles and session stages.'],
  'therapy-response-reviewer': ['评阅咨询回应与会谈阶段、边界和证据的匹配程度。', 'Review a response against the session stage, boundaries and evidence.'],
  'theraskill-agent-operator': ['管理技能和处理文本。', 'Manage Skills and preprocess text.'],
  'transcript-evaluator': ['从会谈记录中评估风险线索、咨询过程和对话质量。', 'Assess risk cues, process and dialogue quality using transcript evidence.'],
  'transcript-normalizer': ['整理会谈记录格式并保留原始材料。', 'Normalize transcripts while preserving the original text.'],
  'transcript-quality-reviewer': ['检查说话人归属、转写噪声与材料完整性。', 'Check speaker attribution, transcription noise and evidence quality.'],
}

type StructureReport = {
  name: string
  score: number
  issues: {code: string; message: string}[]
}

function StructureCheck({report, locale}: {report: StructureReport; locale: Props['locale']}) {
  const t = (zh: string, en: string) => locale === 'zh' ? zh : en
  const sections: Record<string, string> = {
    missing_purpose: t('用途', 'purpose'), missing_input: t('输入', 'input'),
    missing_output: t('输出', 'output'), missing_workflow: t('步骤', 'workflow'),
    missing_safety: t('安全边界', 'safety'), missing_validation: t('验证', 'validation'),
  }
  const notes: Record<string, string> = {
    duplicate_headings: t('有重复的章节标题', 'Repeated headings'),
    placeholders: t('有尚未填写的占位符', 'Unresolved placeholders'),
    long_lines: t('有行超过 240 个字符', 'Some lines exceed 240 characters'),
    missing_frontmatter: t('未找到 YAML 元数据', 'Missing YAML front matter'),
    missing_name: t('缺少名称', 'Missing name'),
    missing_description: t('缺少描述', 'Missing description'),
  }
  const missing = report.issues.map(i => sections[i.code]).filter(Boolean)
  return <div role="status" className="structure-check">
    <strong>{t('文档结构', 'Document structure')} · {report.score}/100</strong>
    <p>{t('只检查标题和格式，不评估实际回应质量。', 'Checks headings and formatting only. Response quality is untested.')}</p>
    {!!missing.length && <p>{t('未识别到以下章节标题', 'Headings not recognized')} · {missing.join(t('、', ', '))}</p>}
    {report.issues.filter(i => !sections[i.code]).map(i => <p key={i.code}>{notes[i.code] || t(i.message, i.code)}</p>)}
  </div>
}

export default function WorkflowStudio({locale,onBack}:Props) {
  const t=(zh:string,en:string)=>locale==='zh'?zh:en
  const [options,setOptions]=useState<any>({resources:{knowledge:[],indexes:[]},reports:[],releases:[]})
  const [tasks,setTasks]=useState<any[]>([]),[skills,setSkills]=useState<any[]>([])
  const [kind,setKind]=useState('skill'),[goal,setGoal]=useState(''),[text,setText]=useState(''),[source,setSource]=useState(''),[skill,setSkill]=useState('')
  const [task,setTask]=useState<any>(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[values,setValues]=useState<any>({}),[plan,setPlan]=useState('')
  const [installPath,setInstallPath]=useState(''),[overwrite,setOverwrite]=useState(false),[reportId,setReportId]=useState(''),[quality,setQuality]=useState<any>(null)
  const [structure, setStructure] = useState<StructureReport | null>(null)
  const [installResult,setInstallResult]=useState<any>(null)
  const action=async(fn:()=>Promise<any>)=>{setBusy(true);setError('');try{await fn()}catch(e){setError(String(e))}finally{setBusy(false)}}
  const refresh=async()=>{const [a,b,c]=await Promise.all([api('/api/tasks'),api('/api/skills'),api('/api/workflow-options')]);setTasks(a.tasks);setSkills(b.skills);setOptions(c)}
  const selection = useRef(0)
  const resultPanel = useRef<HTMLElement>(null)
  const [pollError, setPollError] = useState(false)
  const select = async (id: string) => {
    const revision = ++selection.current
    const next = await api('/api/tasks/' + id)
    if (selection.current !== revision) return
    setTask(next)
    setPollError(false)
    const u = new URL(location.href)
    u.searchParams.set('task_id', id)
    u.hash = ''
    history.replaceState({}, '', u)
    requestAnimationFrame(() => {
      if (selection.current !== revision) return
      showResult(resultPanel.current)
    })
  }
  useEffect(()=>{void action(async()=>{await refresh();const id=new URLSearchParams(location.search).get('task_id');if(id)await select(id)})},[])
  // The initial empty registry can be shorter than the viewport.
  // Position its heading once the list has its full height.
  useEffect(() => {
    if (location.hash === '#skills' && skills.length) document.getElementById('skills')?.scrollIntoView()
  }, [skills.length])
  const running = ['queued','running','pending','cancel_requested'].includes(task?.status)
  useEffect(() => {
    if (busy || !running || !task?.id) return
    let active = true
    let timer: ReturnType<typeof setTimeout>
    const id = task.id
    const refreshTask = async () => {
      try {
        const next = await api('/api/tasks/' + id)
        if (!active) return
        setPollError(false)
        setTask((current: any) => current?.id === id && (current.revision ?? 0) <= (next.revision ?? 0) ? next : current)
        setTasks(current => current.map(row => row.id === id
          ? { ...row, updated_at: next.updated_at, status: next.status } : row))
      } catch {
        if (active) setPollError(true)
      }
      if (active) timer = setTimeout(refreshTask, 2500)
    }
    timer = setTimeout(refreshTask, 2500)
    return () => { active = false; clearTimeout(timer) }
  }, [task?.id, busy, running])
  useEffect(()=>{setValues({});if(task?.stage==='plan')setPlan(JSON.stringify(task.checkpoints.plan,null,2))},[task?.id,task?.stage])
  useEffect(()=>{const key='theraskill-workflow-draft';try{const d=JSON.parse(sessionStorage.getItem(key)||'{}');setGoal(d.goal||'');setText(d.text||'');setSource(d.source||'');setKind(d.kind||'skill');setSkill(d.skill||'')}catch{}},[])
  useEffect(()=>{sessionStorage.setItem('theraskill-workflow-draft',JSON.stringify({goal,text,source,kind,skill}))},[goal,text,source,kind,skill])
  const submit=()=>action(async()=>{const result=await api('/api/tasks',{kind,goal,language:locale,inputs:{skill:skill||undefined,text,source_path:source,trial_limit:3}});await select(result.id);await refresh()})
  const respond=(body:any)=>action(async()=>{setTask(await api('/api/tasks/'+task.id+'/actions',{action:'respond',values:body,revision:task.revision}));await refresh()})
  const control=(name:string)=>action(async()=>{setTask(await api('/api/tasks/'+task.id+'/actions',{action:name,revision:task.revision}));await refresh()})
  const upload=(file?:File)=>{if(file)void action(async()=>{const text=await file.text();if(text.includes('\ufffd'))throw new Error(t('文件含无法解码的字符，请先转换为 UTF-8，或使用服务器文件路径保留原件。','Undecodable characters detected. Convert to UTF-8 or use the server path to preserve the original file.'));const r=await api('/api/extraction/v1/extraction/sources',{filename:file.name,text},{'X-Extraction-Role':'researcher','X-Extraction-User':'workbench'});setSource(r.path)})}
  const stageNames:any={evolution_diagnosis:t('诊断技能问题','Diagnose skill issues'),evolution_revision:t('定向修改技能','Apply focused skill changes'),evolution_validation:t('验证技能草稿','Validate skill draft'),evolution_repair:t('修复修改建议','Repair proposed changes'),evolution_complete:t('草稿完成，待效果对比','Draft ready for behavior comparison'),tool_approval:t('确认工具操作','Confirm tool use'),start:t('检查输入','Inspect input'),propose_plan:t('模型规划','Model planning'),plan:t('确认抽取计划','Confirm extraction plan'),trial:t('试抽执行','Sample extraction'),sample_review:t('验收试抽','Review sample'),full:t('完整抽取','Full extraction'),extraction_review:t('验收抽取结果','Review extraction results'),handoff:t('交接治理','Handoff'),governance:t('审核与发布','Governance and release'),build_index:t('构建索引','Build index'),activation:t('效果回归与启用确认','Evaluate and confirm activation'),activate:t('启用索引','Activate index'),skill:t('执行技能','Execute skill'),skill_question:t('等待你的回答','Waiting for your answer')}
  const cp=task?.checkpoints||{},waiting=['needs_input','needs_approval'].includes(task?.status)
  let parsedPlan:any=null;try{parsedPlan=JSON.parse(plan)}catch{}
  const schema=parsedPlan?.target_schema
  const tools = (cp.skill_history || []).filter((item: any) => item.tool)
  const taskStage = task?.status === 'completed' ? t('任务完成', 'Task complete')
    : task?.status === 'cancelled' ? t('任务已取消', 'Task cancelled')
    : task?.kind === 'skill' && task.stage === 'start'
      ? task.inputs.skill ? t('执行技能', 'Execute skill') : t('选择技能', 'Select skill')
      : stageNames[task?.stage] || task?.stage
  const eventNames: Record<string, string> = {
    created: t('创建任务', 'Task created'), started: t('开始执行', 'Started'),
    skill_decision: t('模型选择操作', 'Model action'), tool_result: t('工具返回结果', 'Tool result'),
    checkpoint: t('保存检查点', 'Checkpoint saved'), error: t('执行出错', 'Execution error'),
    tool_approval: t('确认工具操作', 'Confirm tool use'), responded: t('已回复', 'Response received'),
  }
  const dateLabel = (value: string) => {
    const date = new Date(value)
    return Number.isNaN(date.valueOf()) ? value : date.toLocaleString(locale === 'zh' ? 'zh-CN' : 'en-US')
  }
  return <div className="workspace-page workflow-studio"><button onClick={onBack}>← {t('返回工作台','Back to workbench')}</button><div className="workspace-title"><p className="eyebrow">{t('自动化工作','AUTOMATED WORK')}</p><h1>{t('让 Agent 完成一项工作','Let the Agent complete a job')}</h1><p>{t('用一句话说明想要的结果。Agent 会制定计划，在需要你决定时暂停，并保留可以恢复的执行记录。','Describe the result in one sentence. The Agent makes a plan, pauses when you need to decide, and keeps a resumable execution record.')}</p></div>
    <details className="workflow-guide"><summary>{t('技能、任务与工作区有何区别','How skills, tasks, and workspaces fit together')}</summary>
    <div className="runtime-concepts" aria-label={t('核心概念','Core concepts')}><article className="runtime-concept"><span className="runtime-concept-tag">SKILL</span><h2>{t('可复用的方法','Reusable method')}</h2><p>{t('定义目标、输入输出、工具、知识范围和检查要求。','Defines the goal, inputs and outputs, tools, knowledge scope, and checks.')}</p></article><article className="runtime-concept"><span className="runtime-concept-tag">TASK</span><h2>{t('一次执行记录','One execution')}</h2><p>{t('保存本次输入、计划、工具轨迹、确认、检查点和结果，可以暂停、恢复或重试。','Stores this run’s inputs, plan, tool trace, approvals, checkpoints, and result so it can pause, resume, or retry.')}</p></article><article className="runtime-concept"><span className="runtime-concept-tag">WORKSPACE</span><h2>{t('面向人的业务入口','Human-facing workspace')}</h2><p>{t('对话分析、知识抽取、模拟和评估等业务页面；它们负责表达业务目标，运行层负责执行。','Business pages for transcript analysis, extraction, simulation, and evaluation; they express the goal while the runtime executes it.')}</p></article></div></details>
    {error&&<p className="message-output" role="alert">{error}</p>}
    <div className="studio-grid"><section className="panel studio-editor"><h2>{t('创建一次 Agent 任务','Create an agent task')}</h2><p className="panel-intro">{t('从一个业务目标开始。你可以指定 Skill，也可以让 Agent 根据目标选择；需要决定时，任务会在这里暂停。','Start with a business goal. Choose a Skill or let the Agent select one; when a decision is needed, the task pauses here.')}</p>
      <label>{t('工作流','Workflow')}<select value={kind} onChange={e=>setKind(e.target.value)}><option value="skill">{t('通用 skill 任务','General skill task')}</option><option value="extraction">{t('知识构建完整流程','Knowledge lifecycle')}</option><option value="skill_evolution">{t('生成技能改进草稿','Propose skill improvement')}</option></select></label>
      <label>{t('目标','Goal')}<textarea value={goal} onChange={e=>setGoal(e.target.value)} placeholder={t('描述希望产出什么、证据要求和需要确认的事项','Describe the output, evidence requirements and decisions to confirm')} /></label>
      {kind==='skill_evolution'&&<p className="hint-note">{t('选择要改进的 Skill，在输入文本中提供失败案例、期望行为和评审意见。Agent 会先诊断，再定向修改；安装替换前仍需效果对比。','Select a Skill and provide failure cases, expected behavior and review feedback below. The Agent diagnoses issues before making focused edits; replacing the installed Skill still requires a behavioral comparison.')}</p>}{['skill','skill_evolution'].includes(kind)&&<><label>{t('技能','Skill')}<select value={skill} onChange={e=>setSkill(e.target.value)}><option value="">{t('由 Agent 选择','Let agent choose')}</option>{skills.map(s=><option key={s.name} value={s.name}>{s.name}</option>)}</select></label><label>{t('输入文本','Input text')}<textarea value={text} onChange={e=>setText(e.target.value)} /></label></>}
      <details><summary>{t('或使用服务器文件路径','Or use a server file path')}</summary><label>{t('来源文件路径','Source file path')}<input value={source} onChange={e=>setSource(e.target.value)} /></label></details>{source&&<p role="status">{t('来源已选定','Source selected')}: {source.split('/').pop()}</p>}<label>{t('或上传文件','Or upload file')}<input type="file" accept=".txt,.md,.csv,.tsv,.json,.jsonl,.srt,.vtt" onChange={e=>upload(e.target.files?.[0])} /></label>
      <p className="hint-note">{t('模型任务会使用当前配置的 LLM。长文本按配置分段，规划参考覆盖文件前后的最多 5 条样本；试抽默认处理 3 段或记录。','Model tasks use your configured LLM. Long text is segmented explicitly. Planning uses up to 5 samples spread across the file; trial extraction processes 3 segments or records.')}</p>
      <button className="primary" disabled={busy||!goal.trim()||(kind==='extraction'&&!source)||(kind==='skill_evolution'&&!skill)||(['skill','skill_evolution'].includes(kind)&&!!skill&&skills.find(s=>s.name===skill)?.readiness?.ready===false)} onClick={()=>void submit()}>{t('创建并运行','Create and run')}</button>
      <h2>{t('任务历史','Task history')}</h2><button onClick={()=>void action(refresh)}>{t('刷新','Refresh')}</button><div className="job-history">{tasks.map(row=><button disabled={busy} key={row.id} onClick={()=>void action(()=>select(row.id))}><strong>{row.goal}</strong><span>{statusLabel(row.status,locale)} · {dateLabel(row.updated_at)}</span></button>)}</div>
    </section><section className="panel studio-result output-target" ref={resultPanel} tabIndex={-1} aria-labelledby="workflow-progress">
      <h2 id="workflow-progress">{t('进度与交互','Progress and interaction')}</h2>
      {task ? <>
        <div className="result-heading"><strong>{task.goal}</strong>
          <span role="status">{statusLabel(task.status,locale)}</span>
        </div>
        <div className="workflow-phase">
          <strong>{taskStage}</strong>
          <span>{task.inputs.skill || task.kind} · {dateLabel(task.updated_at)}</span>
          {!!tools.length && <span>{t('工具已执行','Tool calls completed')} · {tools.length} · {tools[tools.length - 1].tool}</span>}
          {running && <p>{pollError
            ? t('暂时无法获取进度，正在重新连接。','Unable to load progress. Reconnecting…')
            : t('任务已保存。可以离开此页，稍后从「任务与历史」继续查看。','Task saved. You can leave and reopen it from Tasks & history.')}</p>}
        </div>
        {task.error && <p role="alert">{task.error}</p>}
      <div className="button-row">{task.kind==='extraction'&&['failed','needs_approval','needs_input'].includes(task.status)&&['propose_plan','plan','trial','sample_review','full','extraction_review'].includes(task.stage)&&<button disabled={busy} onClick={()=>void control('replan')}>{t('重新规划','Replan')}</button>}{['failed','interrupted'].includes(task.status)&&<button disabled={busy} onClick={()=>void control('retry')}>{t('从检查点恢复','Resume from checkpoint')}</button>}{!['completed','cancelled'].includes(task.status)&&<button disabled={busy} onClick={()=>void control('cancel')}>{t('取消任务','Cancel task')}</button>}</div>
      {waiting&&task.stage==='plan'&&<section className="interaction-card"><h3>{t('检查并确认字段','Review and confirm fields')}</h3>{schema?.properties&&<SchemaFields schema={schema} locale={locale} onChange={next=>setPlan(JSON.stringify({...parsedPlan,target_schema:next},null,2))}/>}<p>{t('分段和样本位置可在下方来源记录中核对。','Inspect source records below for segment boundaries and sample positions.')}</p><details><summary>{t('来源与规划样本','Source and planning samples')}</summary><pre>{JSON.stringify(cp.source,null,2)}</pre></details><details><summary>{t('编辑完整计划与 schema','Edit full plan and schema')}</summary><textarea aria-label="Extraction plan JSON" value={plan} onChange={e=>setPlan(e.target.value)} /></details>{!parsedPlan&&<p role="alert">{t('计划 JSON 格式有误','Invalid plan JSON')}</p>}<button disabled={busy||!parsedPlan} onClick={()=>void respond({plan:parsedPlan,confirmed:true})}>{t('确认计划并试抽','Confirm plan and run sample')}</button></section>}
      {waiting&&['sample_review','extraction_review'].includes(task.stage)&&<section className="interaction-card"><h3>{t('检查实际输出及证据','Inspect actual output and evidence')}</h3><pre>{JSON.stringify(task.interaction.value.preview,null,2)}</pre><label>{t('验收说明','Review notes')}<textarea value={values.comment||''} onChange={e=>setValues({...values,comment:e.target.value})} /></label><div className="button-row"><button disabled={busy} onClick={()=>void respond({...values,accepted:true})}>{task.stage==='sample_review'?t('认可试抽，开始完整抽取','Accept sample and run full extraction'):t('认可结果，交接治理','Accept results and hand off')}</button>{task.stage==='sample_review'&&<button disabled={busy} onClick={()=>void respond({...values,accepted:false})}>{t('返回修改计划','Return to plan')}</button>}</div></section>}
      {waiting&&task.stage==='tool_approval'&&<section className="interaction-card"><h3>{t('确认工具操作','Confirm tool operation')}</h3><p>{task.interaction.value.decision.reason}</p><pre>{JSON.stringify(task.interaction.value.decision,null,2)}</pre><button disabled={busy} onClick={()=>void respond({approved:true})}>{t('批准本次操作','Approve this operation')}</button><button disabled={busy} onClick={()=>void respond({approved:false})}>{t('退回并继续讨论','Decline and continue discussion')}</button></section>}
      {waiting&&task.stage==='skill_question'&&<section className="interaction-card"><h3>{task.interaction.value.question}</h3>{(task.interaction.value.fields?.length?task.interaction.value.fields:[{name:'answer',label:t('你的回答','Your answer')}]).map((f:any)=><label key={f.name}>{f.label}<textarea value={values[f.name]||''} onChange={e=>setValues({...values,[f.name]:e.target.value})} /></label>)}<button disabled={busy||!Object.values(values).some(Boolean)} onClick={()=>void respond(values)}>{t('提交并继续','Submit and continue')}</button></section>}
      {waiting&&task.stage==='governance'&&<section className="interaction-card"><h3>{t('完成知识审核与发布','Complete knowledge governance and release')}</h3><a href={task.interaction.value.href}>{t('打开对应候选审核','Review these candidates')}</a><p>{t('审核和发布仍使用治理工作区。系统会核对版本已发布且包含本任务全部候选。','Use the governance workspace for review and release. The workflow checks the release is promoted and includes all candidates from this task.')}</p><label>{t('已发布的 release ID','Promoted release ID')}<select value={values.release_id||''} onChange={e=>setValues({...values,release_id:e.target.value})}><option value="">{t('选择审核发布版本','Select a promoted release')}</option>{options.releases.filter((r:any)=>r.status==='promoted'&&(cp.handoff?.candidate_ids||[]).every((id:string)=>r.candidate_ids?.includes(id))).map((r:any)=><option key={r.release_id} value={r.release_id}>{r.release_id} · {r.candidate_ids?.length}</option>)}</select></label><label>{t('当前索引对应的基础知识 JSONL','Base knowledge JSONL for current index')}<select value={values.base_knowledge||''} onChange={e=>setValues({...values,base_knowledge:e.target.value})}><option value="">{t('选择与当前索引对应的知识','Choose knowledge matching the active index')}</option>{options.resources.knowledge.map((r:any)=><option key={r.id} value={r.path}>{r.id} · {r.manifest.counts?.total||''}</option>)}</select></label><label>{t('索引模式','Index mode')}<select value={values.index_mode||'lexical'} onChange={e=>setValues({...values,index_mode:e.target.value})}><option value="lexical">Lexical</option><option value="hybrid">Hybrid</option></select></label><button disabled={busy||!values.release_id} onClick={()=>void respond(values)}>{t('核对发布并构建索引','Verify release and build index')}</button></section>}
      {waiting&&task.stage==='activation'&&<section className="interaction-card"><h3>{t('效果回归后启用','Activate after behavioral evaluation')}</h3><p>{t('新索引已构建，尚未切换。请为该索引执行基线对比并完成人工复核。','The new index is built. Run a baseline comparison for this index and complete human review before activation.')}</p><code>{cp.index?.directory_id}</code><p><a href={'/?workspace=evaluation&index='+encodeURIComponent(cp.index?.directory_id||'')}>{t('进入效果回归','Open behavioral evaluations')}</a></p><label>{t('通过门禁的报告 ID','Passing report ID')}<select value={values.report_id||''} onChange={e=>setValues({...values,report_id:e.target.value})}><option value="">{t('选择通过人工复核的报告','Select a reviewed passing report')}</option>{options.reports.filter((r:any)=>r.gate?.status==='passed'&&r.target?.index_id===cp.index?.index_id).map((r:any)=><option key={r.id} value={r.id}>{r.created_at} · {r.id}</option>)}</select></label><button disabled={busy||!values.report_id} onClick={()=>void respond({...values,confirmed:true})}>{t('确认启用该索引','Confirm index activation')}</button></section>}
      {cp.result&&<section className="interaction-card"><h3>{t('任务结果','Task result')}</h3>{cp.result.draft_path&&<div><p>{t('技能改进草稿已保存，尚未替换当前版本。','Skill proposal saved; the current version has not been replaced.')}</p><code>{cp.result.draft_path}</code><p><a href={'/?workspace=evaluation&skill_scope='+encodeURIComponent(cp.result.original.name)}>{t('先为当前技能建立基线','First establish a baseline for the current Skill')}</a></p><p><a href={'/?workspace=evaluation&skill_override='+encodeURIComponent(cp.result.draft_path)+'&skill_scope='+encodeURIComponent(cp.result.original.name)}>{t('对候选技能执行效果对比','Compare the candidate Skill')}</a></p><button onClick={()=>setInstallPath(cp.result.draft_path)}>{t('填入技能安装路径','Use as skill installation source')}</button></div>}{cp.result.answer&&<div className="readable-output">
        <AnswerText text={String(cp.result.answer)} label={t('任务结果表格','Task result table')} />
      </div>}<details open={!cp.result.answer}><summary>{t('完整结果','Full result')}</summary><pre>{JSON.stringify(cp.result,null,2)}</pre></details></section>}
      <button disabled={busy} onClick={() => void action(async () => { await select(task.id); await refresh() })}>{t('刷新任务与资源','Refresh task and resources')}</button>
      <details className="workflow-trace"><summary>{t('任务编号与执行记录','Task ID and execution records')}</summary>
        <code>{task.id}</code><h3>{t('执行时间线','Execution timeline')}</h3><ol className="event-timeline">{task.events?.map((e:any,i:number)=><li key={i}><strong>{eventNames[e.kind] || statusLabel(e.kind,locale)}</strong> <small>{dateLabel(e.at)}</small><details><summary>{e.data?.name||e.data?.stage||e.data?.tool||t('查看记录','Inspect record')}</summary><pre>{JSON.stringify(e.data,null,2)}</pre></details></li>)}</ol></details>
    </>:<p>{t('创建任务或选择历史记录。','Create a task or select one from history.')}</p>}</section></div>
    <section id="skills" className="panel skill-registry">
      <h2>{t('Skill 注册表与运行依赖','Skill registry and runtime requirements')}</h2>
      <p>{t('选择结构检查，查看对应 Skill 的文档建议。运行依赖就绪后，可在上方创建任务。','Check the structure of a Skill to see documentation suggestions. When its dependencies are ready, create a task above.')}</p>
      <div className="resource-grid">{skills.map(s => <article className="resource-item" key={s.name}>
        <strong>{s.name}</strong>
        <p>{s.source === 'bundled' && bundledDescriptions[s.name] ? t(...bundledDescriptions[s.name]) : s.description}</p>
        <span className={s.readiness?.ready ? 'skill-ready' : 'skill-incomplete'}>
          {s.readiness?.ready ? t('依赖已就绪','Dependencies ready') : t('缺少运行依赖','Missing runtime requirements')}
        </span>
        {s.readiness && !s.readiness.ready && <p role="alert">{[...s.readiness.missing_tools,...s.readiness.missing_dependencies].join(', ')}</p>}
        <small>{s.source === 'bundled' ? t('内置', 'Bundled') : s.source} · {s.version} · {s.checksum.slice(0,12)}</small>
        <div className="button-row">
          <button disabled={busy} onClick={() => void action(async() =>
            setStructure(await api('/api/skills/'+encodeURIComponent(s.name)+'/quality')))}>
            {t('结构检查','Structural check')}
          </button>
          {s.source === 'user' && <button disabled={busy} onClick={() => void action(async() => {
            setInstallResult(await api('/api/skills/'+encodeURIComponent(s.name)+'/rollback',{}))
            setStructure(null)
            await refresh()
          })}>{t('回滚版本','Rollback')}</button>}
        </div>
        {structure?.name === s.name && structure && <StructureCheck report={structure} locale={locale} />}
      </article>)}</div>
      <label>{t('上传技能 ZIP','Upload skill ZIP')}<input type="file" accept=".zip" onChange={e=>{const file=e.target.files?.[0];if(file)void action(async()=>{const response=await fetch('/api/skills/upload',{method:'POST',body:file});const r=await response.json();if(!response.ok)throw new Error(r.detail);setInstallPath(r.source);setQuality(r.readiness)})}}/></label><label>{t('本地技能目录','Local skill directory')}<input value={installPath} onChange={e=>setInstallPath(e.target.value)} /></label><label><input type="checkbox" checked={overwrite} onChange={e=>setOverwrite(e.target.checked)} />{t('替换已有版本（需要效果回归通过）','Replace existing version (requires passing behavioral review)')}</label>{overwrite&&<label>{t('效果回归报告 ID','Behavior report ID')}<select value={reportId} onChange={e=>setReportId(e.target.value)}><option value="">{t('选择技能改进评估报告','Select a skill behavior report')}</option>{options.reports.filter((r:any)=>r.gate?.status==='passed').map((r:any)=><option key={r.id}>{r.id}</option>)}</select></label>}<button disabled={busy||!installPath} onClick={()=>void action(async()=>{setInstallResult(await api('/api/skills/install',{source:installPath,overwrite,report_id:reportId||undefined}));setStructure(null);await refresh()})}>{t('安装技能','Install skill')}</button>{installResult&&<p role="status">{t('技能操作成功','Skill operation succeeded')}: {installResult.name} · {installResult.checksum}</p>}{quality && <details><summary>{t('上传检查详情', 'Upload check details')}</summary>
        <pre className="resource-detail">{JSON.stringify(quality,null,2)}</pre></details>}</section>
  </div>
}
