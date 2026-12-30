import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Activity, ArrowRight, BookOpen, ChevronRight, ClipboardCheck, ClipboardList, Database,
  FileSearch, Languages, LayoutGrid, MessageCircle, MessagesSquare, Plus, RefreshCw,
  Server, Settings2, SquareStack, Users, Workflow } from 'lucide-react'
import './styles.css'
import './dashboard.css'
import { useLocale } from '../../shared/i18n'
import '../../shared/interface.css'
import TranscriptStudio from './TranscriptStudio'
import ExtractionStudio from './ExtractionStudio'
import KnowledgeStudio from './KnowledgeStudio'
import KnowledgeUnitEditor from './KnowledgeUnitEditor'
import TaskCenter from './TaskCenter'
import WorkflowStudio from './WorkflowStudio'
import EvaluationStudio from './EvaluationStudio'
import LearningStudio from './LearningStudio'
import SetupChecklist from './SetupChecklist'
import ProviderSettings from './ProviderSettings'
import { professionalStarters } from '../../shared/professionalTasks'

const pages = ['home', 'tasks', 'settings', 'transcript', 'extraction', 'knowledge', 'workflow', 'evaluation', 'learning'] as const
type Workspace = typeof pages[number]
const currentWorkspace = (): Workspace => {
  const value = new URLSearchParams(location.search).get('workspace')
  return pages.find(page => page === value) ?? 'home'
}
const services = ['support', 'simulation', 'expert', 'contribution', 'extraction', 'transcript']
type Health = 'checking' | 'online' | 'offline'

function App() {
  const { locale: language, toggleLocale } = useLocale()
  const t = (zh: string, en: string) => language === 'zh' ? zh : en
  const [workspace, updateWorkspace] = useState(currentWorkspace)
  const [, refreshRoute] = useState(0)
  const [knowledgeDirty, setKnowledgeDirty] = useState(false)
  function setWorkspace(value: Workspace) {
    if (knowledgeDirty && !window.confirm(language === 'zh' ? '知识草稿还有未保存的修改。放弃修改并离开？' : 'This knowledge draft has unsaved changes. Discard them and leave?')) return
    const url = new URL(location.href)
    url.hash = ''
    if (value === 'home') url.searchParams.delete('workspace'); else url.searchParams.set('workspace', value)
    for (const key of ['tab', 'job_id', 'task_id', 'report_id', 'knowledge_id', 'index_id', 'knowledge_sha256', 'index', 'transcript_job']) url.searchParams.delete(key)
    window.history.pushState({}, '', url); updateWorkspace(value); setKnowledgeDirty(false); refreshRoute(version => version + 1)
  }
  useEffect(() => {
    const restore = () => { refreshRoute(version => version + 1); updateWorkspace(currentWorkspace()) }
    window.addEventListener('popstate', restore)
    return () => window.removeEventListener('popstate', restore)
  }, [])
  useEffect(() => {
    const skills = workspace === 'workflow' && location.hash === '#skills' ? document.getElementById('skills') : null
    if (skills) skills.scrollIntoView()
    else window.scrollTo(0, 0)
  }, [workspace])
  useEffect(() => {
    const heading = document.querySelector('main h1')?.textContent
    document.title = heading ? heading + ' · TheraSkillAgent' : 'TheraSkillAgent'
  }, [language, workspace])

  const focusedUrl = (path: string, port: number) => import.meta.env.DEV ? `${window.location.protocol}//${window.location.hostname}:${port}/` : path
  const assistantHref = focusedUrl('/theraskill/support/', 5174)
  const navButton = (id: Workspace, label: string, short: string, Icon: typeof Activity) =>
    <button className={workspace === id ? 'active' : ''} aria-current={workspace === id ? 'page' : undefined}
            aria-label={label} onClick={() => setWorkspace(id)}>
      <Icon size={17} /><span className="wide-label">{label}</span><span className="short-label">{short}</span>
    </button>
  const topbar = <header className="topbar">
    <a className="brand" href="/"><div className="mark"><Activity size={21} /></div><strong>TheraSkillAgent</strong></a>
    <nav className="main-nav" aria-label={t('主导航', 'Main navigation')}>
      {navButton('home', t('工作台', 'Workspace'), t('工作台', 'Home'), LayoutGrid)}
      <a className="assistant-nav-link" href={assistantHref}><MessageCircle size={17} /> {t('助手', 'Assistant')}</a>
      {navButton('tasks', t('任务与历史', 'Tasks & history'), t('任务', 'Tasks'), ClipboardList)}
      {navButton('settings', t('模型与连接', 'Models & connections'), t('设置', 'Settings'), Settings2)}
    </nav>
    <button className="language" onClick={toggleLocale}><Languages size={16} /> {t('EN', '中文')}</button>
  </header>
  if (workspace === 'workflow' || workspace === 'evaluation' || workspace === 'learning') return <div className="shell">{topbar}<main>{workspace === 'workflow' ? <WorkflowStudio locale={language} onBack={() => setWorkspace('home')} /> : workspace === 'evaluation' ? <EvaluationStudio locale={language} onBack={() => setWorkspace('home')} /> : <LearningStudio locale={language} onBack={() => setWorkspace('home')} />}</main></div>
  if (workspace === 'tasks') return <div className="shell">{topbar}<main><section className="workspace-page"><div className="workspace-title"><p className="eyebrow">{language === 'zh' ? '执行进度与记录' : 'PROGRESS & RECORDS'}</p><h1>{language === 'zh' ? '任务与历史' : 'Tasks & history'}</h1><p>{language === 'zh' ? '在工作区开始工作，在这里跟进进度、补充信息和重新打开结果。已结束的执行保存在历史中。' : 'Start work in a workspace, then track progress, provide input, and reopen results here. Finished runs are saved in History.'}</p></div><article className="panel task-center-page"><TaskCenter locale={language} compact={false} /></article></section></main></div>
  if (workspace === 'settings') return <div className="shell">{topbar}<main><ProviderSettings locale={language} onBack={() => setWorkspace('home')} /></main></div>
  if (workspace === 'transcript') return <div className="shell">{topbar}<main><TranscriptStudio locale={language} onBack={() => setWorkspace('home')} /></main></div>
  if (workspace === 'extraction') return <div className="shell">{topbar}<main><ExtractionStudio locale={language} onBack={() => setWorkspace('home')} /></main></div>
  if (workspace === 'knowledge') { const params = new URLSearchParams(location.search); const knowledgeId = params.get('knowledge_id'); const knowledgeIndexId = params.get('index_id'); return <div className="shell">{topbar}<main>{knowledgeId ? <KnowledgeUnitEditor id={knowledgeId} indexId={knowledgeIndexId || undefined} checksum={params.get('knowledge_sha256') || undefined} locale={language} onDirtyChange={setKnowledgeDirty} onBack={() => setWorkspace('knowledge')} /> : <KnowledgeStudio locale={language} onBack={() => setWorkspace('home')} />}</main></div> }

  const tools = [
    { href: focusedUrl('/theraskill/simulation/', 5173), icon: MessagesSquare, title: t('情景训练', 'Simulation'), hint: t('选择案例，练习咨询对话', 'Practice a session with a simulated client') },
    { page: 'learning', icon: BookOpen, title: t('课程与学习进展', 'Courses & progress'), hint: t('学习课程，查看练习反馈', 'Study a course and revisit feedback') },
    { page: 'transcript', icon: FileSearch, title: t('对话分析', 'Transcript analysis'), hint: t('导入会谈记录，逐段分析', 'Import and analyze a transcript') },
    { href: focusedUrl('/theraskill/expert/', 5175), icon: Users, title: t('专家工作台', 'Expert studio'), hint: t('评阅回应，编写教学材料', 'Review responses and prepare lessons') },
    { page: 'knowledge', icon: Database, title: t('知识与索引', 'Knowledge & indexes'), hint: t('检索知识、查看标签与技能', 'Find knowledge, tags, and skills') },
    { page: 'extraction', icon: SquareStack, title: t('知识抽取', 'Knowledge extraction'), hint: t('从材料中提取候选知识', 'Extract candidates from source material') },
    { page: 'workflow', icon: Workflow, title: t('自动化任务', 'Automated tasks'), hint: t('配置任务，查看可用技能', 'Configure a task and explore skills') },
    { page: 'evaluation', icon: ClipboardCheck, title: t('发布前效果检查', 'Pre-release checks'), hint: t('用同一批案例对比两个版本', 'Compare two versions on the same cases') },
  ] as const
  return <div className="shell">
    {topbar}
    <main className="home-main">
      <section className="assistant-launch" aria-label={t('心理专业工作助手', 'Mental health work assistant')}>
        <div>
          <h1>{t('心理咨询训练工作台', 'Counseling training workspace')}</h1>
          <p>{t('从一段练习对话开始，或将去标识化的材料交给助手一起分析。', 'Start a practice session or review de-identified material with the assistant.')}</p>
          <a className="assistant-launch-action" href={assistantHref}><MessageCircle size={18} /> {t('打开助手', 'Open assistant')} <ArrowRight size={17} /></a>
          <div className="assistant-examples">
            {professionalStarters(language).map(task => <a className="assistant-example" key={task.label}
                href={assistantHref + '?draft=' + encodeURIComponent(task.draft)}>{task.label} <ChevronRight size={14} /></a>)}
          </div>
        </div>
        <svg className="dialogue-art" viewBox="0 0 380 240" fill="none" aria-hidden="true">
          {[80, 105, 130, 155, 180].map(r => <circle key={r} cx="205" cy="129" r={r} stroke="#b3e6cd" opacity=".16" />)}
          <path d="M120 55h88a31 31 0 0 1 31 31v39a31 31 0 0 1-31 31h-63l-36 25 5-26a31 31 0 0 1-25-30V86a31 31 0 0 1 31-31Z" fill="#c3efd8" />
          <path d="M120 91h76m-76 22h39" stroke="#2a7269" strokeWidth="7" strokeLinecap="round" />
          <path d="M198 104h83a31 31 0 0 1 31 31v24a31 31 0 0 1-25 30l5 22-33-21h-61a31 31 0 0 1-31-31v-24a31 31 0 0 1 31-31Z" fill="#397e76" stroke="#a6ded4" strokeWidth="2" />
          {[215,239,263].map(x => <circle key={x} cx={x} cy="147" r="6" fill="#f9e4ae" />)}
          <path d="M268 76l16-20m2 34 25-6M74 145l-22 8m20-27-20-7" stroke="#f9e4ae" strokeWidth="4" strokeLinecap="round" />
        </svg>
      </section>
      <section className="workspace-section">
        <div className="tools-heading"><h2>{t('专业工作区', 'Workspaces')}</h2>
          <button onClick={() => setWorkspace('workflow')}><Plus size={16} /> {t('开始一次任务', 'Start a task')}</button>
        </div>
        <div className="tool-grid">
          {tools.map(tool => {
            const content = <><span className="tool-icon"><tool.icon size={21} /></span>
              <span className="tool-copy"><strong>{tool.title}</strong><span>{tool.hint}</span></span><ChevronRight className="tool-arrow" size={16} /></>
            return 'href' in tool ? <a key={tool.title} href={tool.href} aria-label={tool.title}>{content}</a>
              : <button key={tool.page} onClick={() => setWorkspace(tool.page)} aria-label={tool.title}>{content}</button>
          })}
        </div>
      </section>
      <section className="panel home-tasks">
        <h2><ClipboardList size={19} />{t('进行中与待处理', 'Active tasks and requests')}</h2>
        <TaskCenter locale={language} />
      </section>
      <SetupChecklist locale={language} />
      <ServiceStatus zh={language === 'zh'} />
    </main>
  </div>
}

function ServiceStatus({ zh }: { zh: boolean }) {
  const [states, setStates] = useState<Health[]>(services.map(() => 'checking'))
  const [busy, setBusy] = useState(false)
  const refresh = async () => {
    setBusy(true)
    const next = await Promise.all(services.map(async id => {
      try {
        const response = await fetch('/api/' + id + '/health', {signal: AbortSignal.timeout(8000)})
        return response.ok ? 'online' as const : 'offline' as const
      } catch { return 'offline' as const }
    }))
    setStates(next)
    setBusy(false)
  }
  useEffect(() => { void refresh() }, [])
  const labels = zh ? ['助手', '情景训练', '专家工作台', '知识贡献', '知识抽取', '对话分析']
    : ['Assistant', 'Simulation', 'Expert studio', 'Contributions', 'Extraction', 'Transcripts']
  const status = zh ? { online: '在线', offline: '离线', checking: '检查中' }
    : { online: 'Online', offline: 'Offline', checking: 'Checking' }
  return <details className="service-status">
    <summary><Server size={16} /> {zh ? '服务状态' : 'Service status'} · {busy ? status.checking :
      states.filter(s => s === 'online').length + '/' + states.length + ' ' + status.online}</summary>
    <div>{states.map((state,i) => <span key={services[i]}><i className={'dot ' + state} />{labels[i]} · {status[state]}</span>)}
      <button onClick={refresh} disabled={busy}><RefreshCw size={15} className={busy ? 'spin' : ''} />{zh ? '刷新服务' : 'Refresh services'}</button>
    </div>
  </details>
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
