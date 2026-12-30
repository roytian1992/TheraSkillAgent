import { useEffect, useRef, useState } from 'react'
import { SupervisionFilters, SupervisionHit, emptySelection, restoreSelection, selectedFilters, selectedTags, searchWarning } from './SupervisionSearch'
import type { SupervisionFields } from './SupervisionSearch'
import { CheckCircle2, Database, ExternalLink, Layers3, Plus, Search } from 'lucide-react'
import { KnowledgeJobView } from '../../shared/KnowledgeEntry'
import type { KnowledgeJob } from '../../shared/knowledge'
import { knowledgeLabel, knowledgePreview } from '../../shared/knowledgePresentation'

type BuildProgress = { stage?: string; key_vectors?: number; total_keys?: number; counts?: Record<string, number>; bytes?: number; total_bytes?: number; completed?: number; total?: number }
type Job = { id: string; operation: string; status: string; parameters: Record<string, unknown>; progress?: BuildProgress; result?: unknown; error?: string; error_code?: string }
type Resource = { id: string; path?: string; manifest: { index_id?: string; knowledge_sha256?: string; provenance?: { profile?: string }; counts?: Record<string, number>; files?: Record<string, { size: number }>; supervision?: { tags: number; situation_count: number; total_vectors: number }; input?: { mode: string; profile?: string; knowledge_sha256?: string } } }
type Catalog = { indexes: Resource[]; knowledge: Resource[]; simulation: Resource[]; active?: { index: string; index_id: string; mode: string }; previous?: unknown; jobs: Job[] }
type Hit = SupervisionFields & { canonical_label?: string; retrieval_text: string; release_unit_id: string; primary_language?: string; primary_evidence_tier?: string; dedup_family?: string }
type Result = { total?: number; offset?: number; limit?: number; retrieval_mode?: string; diagnostics?: { context?: { enabled: boolean } }; supervision?: { total_vectors: number; tags: number; situation_count: number }; counts?: Record<string, number>; hits?: Hit[]; matches?: Hit[]; query_understanding?: { normalized_query: string; concepts: string[]; route: { preferred_families: string[] } }; count?: number; warnings?: string[]; embedding_requests_estimate?: number; source_bytes?: number; disk_estimate_bytes?: number }
type Tab = 'browse' | 'add' | 'manage'

function newIndexId() {
  const date = new Date()
  return `knowledge-${date.toISOString().slice(0, 10).replaceAll('-', '')}-${date.getTime().toString(36)}`
}

function formatBytes(bytes: number) {
  return bytes >= 1024 ** 3 ? `${(bytes / 1024 ** 3).toFixed(1)} GiB` : `${(bytes / 1024 ** 2).toFixed(1)} MiB`
}

function BuildProgressView({ progress, status, locale }: { progress?: BuildProgress; status: string; locale: 'zh' | 'en' }) {
  const zh = locale === 'zh'
  const counts = progress?.counts || {}
  const embedding = progress?.stage === 'embedding'
  const auxiliary = progress?.stage === 'embedding_keys'
  const current = auxiliary ? progress.key_vectors : embedding ? counts.vectors : progress?.stage === 'checking_databases' ? progress?.completed : progress?.bytes
  const total = auxiliary ? progress.total_keys : embedding ? counts.embedding_eligible : progress?.stage === 'checking_databases' ? progress?.total : progress?.total_bytes
  const percent = typeof current === 'number' && typeof total === 'number' && total > 0
    && ['lexical', 'embedding', 'embedding_keys', 'lexical_complete', 'finalizing', 'verifying', 'checking_databases'].includes(progress?.stage || '')
    ? Math.min(100, Math.round(current / total * 100)) : null
  const phase = auxiliary ? (zh ? '生成英文、场景和 Skill 向量' : 'Encoding English, scenario and Skill keys')
    : embedding ? (zh ? '生成语义向量' : 'Generating semantic vectors')
    : progress?.stage === 'optimizing' ? (zh ? '优化关键词索引' : 'Optimizing keyword index')
      : progress?.stage === 'finalizing' ? (zh ? '整理索引文件' : 'Finalizing index files')
        : progress?.stage === 'verifying' ? (zh ? '核对索引完整性' : 'Verifying index integrity')
        : progress?.stage === 'checking_databases' ? (zh ? '检查索引数据库' : 'Checking index databases')
        : progress?.stage === 'checking_vectors' ? (zh ? '检查语义向量' : 'Checking semantic vectors')
        : progress?.stage === 'checking_knowledge' ? (zh ? '核对知识文件' : 'Checking knowledge source')
        : progress?.stage === 'activating' ? (zh ? '启用知识版本' : 'Activating knowledge version')
    : progress?.stage === 'lexical_complete' ? (zh ? '关键词索引已完成' : 'Keyword index complete')
      : progress?.stage === 'lexical' ? (zh ? '构建关键词索引' : 'Building keyword index')
        : status === 'queued' ? (zh ? '等待开始' : 'Waiting to start')
          : (zh ? '准备索引' : 'Preparing index')
  return <div className="knowledge-build-progress"><div><strong>{phase}</strong><span>{percent !== null && (zh ? '当前阶段 ' : 'This step ')}{percent === null ? (zh ? '处理中' : 'In progress') : `${percent}%`}</span></div><progress aria-label={phase} value={percent === null ? undefined : percent} max={100} />
    {auxiliary && <small>{current} / {total} {zh ? '个辅助向量' : 'auxiliary vectors'}</small>}
    {embedding && <small>{(counts.vectors || 0).toLocaleString()} / {(counts.embedding_eligible || 0).toLocaleString()} {zh ? '条向量' : 'vectors'}</small>}
    {progress?.stage === 'checking_databases' && <small>{progress.completed || 0} / {progress.total || 3} {zh ? '个数据库' : 'databases'}</small>}
    {!embedding && !auxiliary && progress?.stage !== 'checking_databases' && typeof counts.total === 'number' && <small>{counts.total.toLocaleString()} {zh ? '条知识已处理' : 'records processed'}</small>}
  </div>
}

export default function KnowledgeStudio({ locale, onBack }: { locale: 'zh' | 'en'; onBack: () => void }) {
  const zh = locale === 'zh'
  const t = (cn: string, en: string) => zh ? cn : en
  const initialJob = new URLSearchParams(location.search).get('job_id') || ''
  const requestedTab = new URLSearchParams(location.search).get('tab')
  const [tab, chooseTab] = useState<Tab>(requestedTab === 'add' || requestedTab === 'manage' || requestedTab === 'browse'
    ? requestedTab : initialJob ? 'manage' : 'browse')
  const setTab = (value: Tab) => {
    chooseTab(value)
    const url = new URL(location.href)
    url.searchParams.set('tab', value)
    history.replaceState({}, '', url)
  }
  const [catalog, setCatalog] = useState<Catalog>({ indexes: [], knowledge: [], simulation: [], jobs: [] })
  const [source, setSource] = useState('')
  const [indexId, setIndexId] = useState(newIndexId)
  const [mode, setMode] = useState('lexical')
  const [reuseLexical, setReuseLexical] = useState('')
  const [browseIndex, setBrowseIndex] = useState('')
  const [skill, setSkill] = useState('emotional-support')
  const [facets, setFacets] = useState(emptySelection)
  const [languageFilter, setLanguageFilter] = useState('')
  const [archive, setArchive] = useState('')
  const [simulationArchive, setSimulationArchive] = useState('')
  const [catalogUrl, setCatalogUrl] = useState('')
  const [packageId, setPackageId] = useState('')
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [detail, setDetail] = useState<unknown>(null)
  const [selectedJob, setSelectedJob] = useState(initialJob)
  const [linkedJob, setLinkedJob] = useState<Job | null>(null)
  const [reports, setReports] = useState<Array<{ id: string; created_at: string; gate?: { status: string }; target?: { index_id?: string } }>>([])
  const [behaviorReport, setBehaviorReport] = useState('')
  const restoredSearchJob = useRef('')

  const activeName = catalog.active?.index.split('/').pop() || ''
  const selectedIndex = browseIndex || activeName || catalog.indexes[0]?.id || ''
  const profile = catalog.indexes.find(item => item.id === selectedIndex)?.manifest.supervision
  const activeResource = catalog.indexes.find(item => item.id === activeName)
  const result = detail as Result | null
  const selectedKnowledge = catalog.knowledge.find(item => item.id === source || item.path === source)
  const sourceBytes = selectedKnowledge?.manifest.files?.['knowledge.jsonl']?.size ?? result?.source_bytes ?? 0
  const resultMatches = result?.matches ?? result?.hits ?? []
  const linkedCandidate = linkedJob?.operation === 'reindex'
    ? (linkedJob.result as { index_directory_id?: string } | undefined)?.index_directory_id || String(linkedJob.parameters?.index_id || '')
    : ''
  const currentJob = linkedJob?.id === selectedJob ? linkedJob : catalog.jobs.find(job => job.id === selectedJob)
  const installing = currentJob?.operation === 'install' && ['queued', 'running'].includes(currentJob.status)
  const packages = [
    {kind: 'knowledge', title: t('知识源', 'Knowledge source'), action: t('选择知识 ZIP', 'Choose knowledge ZIP'),
      name: t('知识 ZIP', 'Knowledge ZIP'), items: catalog.knowledge, file: 'tsa-supervision-zh-en.zip',
      hint: t('先安装双语督导正文和标签。', 'Install supervision principles and tags first.')},
    {kind: 'index', title: t('配套索引', 'Matching index'), action: t('选择索引 ZIP', 'Choose index ZIP'),
      name: t('索引 ZIP', 'Index ZIP'), items: catalog.indexes, file: 'tsa-supervision-bge-m3.zip',
      hint: t('复用已构建的向量。安装后验证并启用。', 'Reuse the prebuilt vectors. Verify and activate after installation.')},
    {kind: 'simulation', title: t('模拟场景', 'Simulation'), action: t('选择场景 ZIP', 'Choose simulation ZIP'),
      name: t('场景 ZIP', 'Simulation ZIP'), items: catalog.simulation, file: 'tsa-simulation-demo-v2.zip',
      hint: t('可选。含同一虚构案例的中英文版本。', 'Optional. One fictional case in Chinese and English.')},
  ] as const
  const searchedFacets = restoreSelection(currentJob?.parameters?.filters as Record<string, string> | undefined)
  const hasFilters = (values: typeof facets) => !!(values.area || values.skill_id || selectedTags(values).length)
  const offerLookup = !!(currentJob?.operation === 'search' && profile && hasFilters(searchedFacets)
    && !resultMatches.length && currentJob.parameters.query && result?.warnings?.includes('insufficient_match'))
  const browsing = result?.retrieval_mode === 'supervision_metadata'
  const offset = result?.offset ?? 0
  const pageSize = result?.limit ?? 20
  const total = result?.total ?? 0
  const browse = (start = 0) => {
    if (!currentJob || busy) return
    void submit('search', { ...currentJob.parameters, query: '', browse_filters: true, offset: start })
  }
  const resultIndex = currentJob?.operation === 'search' ? String(currentJob.parameters?.index || selectedIndex) : selectedIndex
  const hasRunningJobs = catalog.jobs.some(job => ['queued', 'running'].includes(job.status))
  const indexExists = catalog.indexes.some(item => item.id === indexId)
  const operationName = (name: string) => zh ? ({ plan: '准备构建', build: '构建索引', verify: '检查索引', search: '查找知识', activate: '启用索引', rollback: '恢复上一版', install: '安装资源', reindex: '更新知识索引', catalog: '准备知识目录' }[name] ?? name) : name.replaceAll('_', ' ')
  const statusName = (name: string) => zh ? ({ queued: '等待中', running: '进行中', succeeded: '已完成', failed: '失败', cancelled: '已取消', interrupted: '已中断' }[name] ?? name) : name
  const familyName = (name: string) => zh ? ({ style_response: '回应风格', therapy_process: '咨询过程', qa_psychoeducation: '心理教育', clinical_risk_assessment: '风险评估', method_rubric: '方法与量规', synthetic_construction: '合成对话方法' }[name] ?? name) : name.replaceAll('_', ' ')
  const hitText = (hit: Hit) => knowledgePreview(hit.retrieval_text, hit.canonical_label)
  const hitTitle = (hit: Hit) => hit.canonical_label ? knowledgeLabel(hit.canonical_label, locale) : familyName(hit.dedup_family || '') || t('知识条目', 'Knowledge entry')
  const count = (value?: number) => typeof value === 'number' ? value.toLocaleString(zh ? 'zh-CN' : 'en-US') : '—'
  const jobError = (job: Job) => job.error_code === 'storage_full'
    ? t('存储空间或当前用户配额已满。请在索引所在目录释放空间或提高配额，然后从已保存进度继续。', 'Disk space or your storage quota is full. Free space or increase the quota for the index directory, then resume the saved job.')
    : job.error_code === 'storage_write_failed'
      ? t('索引写入失败。请检查索引所在目录的用户配额、可用空间和磁盘状态；修复后从已保存进度继续。', 'Index write failed. Check the directory’s user quota, free space and disk health, then resume the saved job.')
      : job.error || ''

  async function request(url: string, init?: RequestInit) {
    const response = await fetch('/api/resources' + url, init)
    const data = await response.json()
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail || data))
    return data
  }
  async function refresh() { setCatalog(await request('')) }
  const selectJob = (id: string) => {
    restoredSearchJob.current = ''
    setSelectedJob(id)
    const url = new URL(location.href)
    url.searchParams.set('job_id', id)
    history.replaceState({}, '', url)
  }
  async function submit(operation: string, parameters: Record<string, unknown>) {
    setBusy(true); setError('')
    try {
      const typedParameters = operation === 'install' && !parameters.expected_kind
        ? { ...parameters, expected_kind: 'knowledge' }
        : parameters
      const job = await request('/jobs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ operation, parameters: typedParameters }) })
      selectJob(job.id)
      if (operation === 'search') setTab('browse')
      setDetail(null)
      await refresh()
    } catch (reason) { setError(String(reason)) } finally { setBusy(false) }
  }
  useEffect(() => { void refresh().catch(reason => setError(String(reason))) }, [])
  useEffect(() => {
    if (!hasRunningJobs) return
    const timer = window.setInterval(() => void refresh().catch(reason => setError(String(reason))), 3000)
    return () => window.clearInterval(timer)
  }, [hasRunningJobs])
  useEffect(() => {
    if (tab !== 'manage') return
    void fetch('/api/evaluations').then(response => response.ok ? response.json() : { reports: [] })
      .then(data => setReports(data.reports || [])).catch(() => setReports([]))
  }, [tab])
  useEffect(() => {
    const job = catalog.jobs.find(item => item.id === selectedJob)
    if (job) setDetail(job.result ?? null)
  }, [catalog, selectedJob])
  useEffect(() => {
    const job = linkedJob || catalog.jobs.find(item => item.id === selectedJob)
    if (!job || job.id !== selectedJob || job.operation !== 'search' || restoredSearchJob.current === job.id) return
    restoredSearchJob.current = job.id
    setQuery(String(job.parameters?.query || ''))
    setSkill(String(job.parameters?.skill || 'emotional-support'))
    setBrowseIndex(String(job.parameters?.index || ''))
    const filters = job.parameters?.filters as Record<string, string> | undefined
    setLanguageFilter(String(filters?.language || ''))
    setFacets(restoreSelection(filters))
  }, [catalog.jobs, linkedJob, selectedJob])
  useEffect(() => {
    setLinkedJob(null)
    if (!selectedJob) return
    let cancelled = false, timer: number | undefined
    const controller = new AbortController()
    const poll = async () => {
      try {
        const response = await fetch('/api/resources/jobs/' + encodeURIComponent(selectedJob), { signal: controller.signal })
        const value = await response.json()
        if (!response.ok) throw new Error(typeof value.detail === 'string' ? value.detail : 'Unable to load resource job')
        if (cancelled) return
        setLinkedJob(value); setDetail(value.result ?? null)
        if (['queued', 'running'].includes(value.status)) timer = window.setTimeout(poll, value.operation === 'search' ? 350 : 1500)
        else void refresh().catch(reason => setError(String(reason)))
      } catch (reason) { if (!cancelled) setError(String(reason)) }
    }
    void poll()
    return () => { cancelled = true; controller.abort(); if (timer) window.clearTimeout(timer) }
  }, [selectedJob])

  const search = (values = facets) => {
    const text = query.trim()
    if (busy || !selectedIndex || (!text && !(profile && hasFilters(values)))) return
    const filters = profile
      ? selectedFilters(values)
      : languageFilter ? { language: languageFilter } : {}
    void submit('search', { index: selectedIndex, query: text, skill, production: true, filters, ...(!text && { browse_filters: true }) })
  }
  const uploadKnowledge = async (file?: File) => {
    if (!file) return
    setBusy(true); setError('')
    try { const value = await request('/upload', { method: 'POST', body: file }); setSource(value.knowledge); if (value.plan?.supervision) setMode('hybrid'); setDetail(value.plan); await refresh() }
    catch (reason) { setError(String(reason)) } finally { setBusy(false) }
  }
  const uploadPackage = async (file: File | undefined, kind: 'knowledge' | 'index' | 'simulation' = 'knowledge') => {
    if (!file) return
    setBusy(true); setError('')
    try {
      const endpoint = `/upload-${kind}-package`
      const value = await request(endpoint, { method: 'POST', body: file }); selectJob(value.id); setTab('add'); await refresh()
    }
    catch (reason) { setError(String(reason)) } finally { setBusy(false) }
  }
  const matchingSource = (item: Resource) => {
    const input = item.manifest.input
    if (!input?.profile || !input.knowledge_sha256) return undefined
    return catalog.knowledge.find(k => k.manifest.knowledge_sha256 === input.knowledge_sha256)?.id
  }
  const reportsFor = (item: Resource) => reports.filter(report => report.gate?.status === 'passed' && report.target?.index_id === item.manifest.index_id)
  const evidenceHref = (hit: Hit) => {
    const resource = catalog.indexes.find(item => item.id === resultIndex)
    const params = new URLSearchParams({ workspace: 'knowledge', knowledge_id: hit.release_unit_id })
    if (resource?.manifest.index_id) params.set('index_id', resource.manifest.index_id)
    if (resource?.manifest.input?.knowledge_sha256) params.set('knowledge_sha256', resource.manifest.input.knowledge_sha256)
    return '/?' + params.toString()
  }

  return <section className="knowledge-studio knowledge-simple">
    <button className="back-button" onClick={onBack}>← {t('返回工作台', 'Back to workbench')}</button>
    <div className="workspace-title"><h1>{t('知识与索引', 'Knowledge & indexes')}</h1><p>{t('先查找已有知识。需要添加内容或切换知识版本时，再进入对应页面。', 'Search existing knowledge first. Add content or switch versions when needed.')}</p></div>
    {error && <p role="alert" className="resource-error">{error}</p>}
    <div className="knowledge-current" role="status"><Database size={18} /><div><strong>{activeName ? t('当前可用的知识', 'Knowledge in use') : t('尚未启用知识索引', 'No active knowledge index')}</strong><span>{activeName ? `${activeName} · ${count(activeResource?.manifest.counts?.indexed)} ${t('条可检索记录', 'searchable records')}` : t('可以先安装知识包，或构建一个索引。', 'Install a knowledge package or build an index to get started.')}</span></div>{activeName && <CheckCircle2 size={17} />}</div>
    <nav className="knowledge-tabs" aria-label={t('知识操作', 'Knowledge actions')}>
      {([['browse', Search, t('查找知识', 'Find knowledge')], ['add', Plus, t('添加知识', 'Add knowledge')], ['manage', Layers3, t('管理版本', 'Manage versions')]] as const).map(([name, Icon, label]) =>
        <button key={name} className={tab === name ? 'active' : ''} aria-current={tab === name ? 'page' : undefined} onClick={() => setTab(name)}><Icon size={16} />{label}</button>)}
    </nav>

    {tab === 'browse' && <div className="knowledge-flow"><div className="knowledge-flow-heading"><h2>{t('想找什么知识？', 'What knowledge are you looking for?')}</h2><p>{t('描述一个去标识化的情境，例如“首次会谈如何回应焦虑”。也可以只选择下方的筛选条件。', 'Describe a de-identified situation, such as “How should I respond to anxiety in a first session?” Or use the filters below.')}</p></div>
      {catalog.indexes.length === 0 ? <div className="knowledge-empty">{t('还没有可检索的知识。', 'No searchable knowledge is installed.')} <button onClick={() => setTab('add')}>{t('添加知识', 'Add knowledge')}</button></div> : <>
        <div className="knowledge-search-row"><input aria-label={t('查找知识', 'Find knowledge')} value={query} onChange={event => setQuery(event.target.value)} onKeyDown={event => { if (event.key === 'Enter' && !event.nativeEvent.isComposing && event.nativeEvent.keyCode !== 229 && !busy) search() }} placeholder={t('描述你想解决的问题', 'Describe the question you want to answer')} /><button className="primary" disabled={busy || (!query.trim() && !(profile && hasFilters(facets)))} onClick={() => search()}><Search size={16} />{!query.trim() && profile && hasFilters(facets) ? t('浏览条目', 'Browse records') : t('查找', 'Search')}</button></div>
        <div className="knowledge-search-options"><label>{t('用于哪个功能', 'Used for')}<select value={skill} onChange={event => setSkill(event.target.value)}><option value="emotional-support">{t('支持对话', 'Support conversation')}</option><option value="risk-triage">{t('风险沟通', 'Risk communication')}</option><option value="cognitive-reframing-support">{t('认知重构', 'Cognitive reframing')}</option><option value="rebt-belief-work-support">REBT</option><option value="synthetic-dialogue-builder">{t('情景生成', 'Scenario creation')}</option><option value="therapy-response-reviewer">{t('回应评阅', 'Response review')}</option></select></label><details><summary>{profile ? t('更换知识版本', 'Change knowledge version') : t('更换知识版本或筛选语言', 'Choose another version or filter language')}</summary><div className="knowledge-search-filters"><label>{t('知识版本', 'Knowledge version')}<select value={selectedIndex} onChange={event => { setBrowseIndex(event.target.value); setFacets(emptySelection); setDetail(null) }}>{catalog.indexes.map(item => <option key={item.id} value={item.id}>{item.id}{item.id === activeName ? t('（当前使用）', ' (active)') : ''}</option>)}</select></label>{!profile && <label>{t('正文语言', 'Text language')}<select value={languageFilter} onChange={event => setLanguageFilter(event.target.value)}><option value="">{t('全部语言', 'All languages')}</option><option value="zh">中文</option><option value="en">English</option></select></label>}</div></details></div>
        {profile && <SupervisionFilters index={selectedIndex} value={facets} update={setFacets} submit={() => search()} t={t} />}
        {currentJob?.operation === 'search' && <p className="knowledge-job-status" role="status">{t('查找知识', 'Search')} · {statusName(currentJob.status)}{currentJob.error && ' · ' + currentJob.error}</p>}
        {currentJob?.operation === 'search' && result && <section className="knowledge-search-results"><h3>{t('找到的知识', 'Knowledge found')} · {count(browsing ? total : result.count ?? resultMatches.length)}</h3>
          {browsing ? <div className="metadata-view">
            <p>{t('按筛选条件列出条目，按编号排列。', 'Filtered records in ID order.')}</p>
            {total > pageSize && <div className="button-row">
              <button disabled={busy || !offset} onClick={() => browse(Math.max(0, offset - pageSize))}>{t('上一页', 'Previous')}</button>
              <span>{offset + 1}–{offset + resultMatches.length} / {total}</span>
              <button disabled={busy || offset + resultMatches.length >= total} onClick={() => browse(offset + pageSize)}>{t('下一页', 'Next')}</button>
            </div>}
          </div> : result.retrieval_mode?.startsWith('supervision_') && <p>{result.retrieval_mode === 'supervision_reranked' ? t('双语混合检索与本地重排', 'Bilingual hybrid search with local reranking') : result.retrieval_mode === 'supervision_full' ? t('双语混合检索', 'Bilingual hybrid search') : t('词面与标签检索', 'Lexical and tag search')}</p>}{result.diagnostics?.context?.enabled && <p>{t('严格情境筛选已启用', 'Strict context check enabled')}</p>}{result.warnings?.map(warning => <p key={warning} role="status">{searchWarning(warning, t)}</p>)}{offerLookup && <div className="tag-alternative">
          <p>{t('筛选项旁的数字是全库条目数。输入问题后，只显示与问题相关的条目。', 'Filter counts cover the full knowledge base. With a question, results also need to match the question.')}</p>
          <button disabled={busy} onClick={() => browse()}>
            {t('去掉问题，保留筛选查找', 'Search filters without the question')}
          </button>
        </div>}
        {resultMatches.length === 0 && !result.warnings?.length && <p>{t('没有找到匹配内容。可以换一种问法，或检查所选知识版本。', 'No matches found. Try rephrasing or checking the selected knowledge version.')}</p>}{resultMatches.map(hit => <article className="knowledge-hit" key={hit.release_unit_id}><div><strong>{hitTitle(hit)}</strong><span>{[hit.dedup_family ? familyName(hit.dedup_family) : '', hit.primary_language?.toUpperCase()].filter(Boolean).join(' · ')}</span></div>{hitText(hit) && <p>{hitText(hit)}</p>}<SupervisionHit hit={hit} t={t} onTag={tag => { const next = { ...facets, tag }; setFacets(next); search(next) }} /><a href={evidenceHref(hit)}>{t('查看完整知识与编辑', 'View full knowledge and edit')} <ExternalLink size={14} /></a></article>)}{result.query_understanding && <details><summary>{t('查看系统如何理解问题', 'How the question was interpreted')}</summary><p>{result.query_understanding.normalized_query}</p><p>{result.query_understanding.route.preferred_families.map(familyName).join(' · ')}</p><p>{result.query_understanding.concepts.join(', ')}</p></details>}</section>}
      </>}</div>}

    {tab === 'add' && <div className="knowledge-flow">
      <div className="knowledge-flow-heading">
        <h2>{t('安装资源包', 'Install resource packages')}</h2>
        <p>{t('在交付目录的 resources 文件夹中选择对应的 ZIP。安装不会替换当前版本。', 'Choose each ZIP in the resources folder. Installing a package preserves the active version.')}</p>
      </div>
      <div className="package-grid">
        {packages.map(item => <section className="package-card" key={item.kind}>
          <h3>{item.title}</h3><p>{item.hint}</p>
          <code>{item.file}</code>
          <label className="knowledge-file-picker">{item.action}
            <input aria-label={item.name} type="file" accept=".zip,.tar.gz" disabled={busy || installing}
              onChange={event => {
                const file = event.currentTarget.files?.[0]
                event.currentTarget.value = ''
                void uploadPackage(file, item.kind)
              }} />
          </label>
          {item.items.length ? <div className="package-installed">
            <CheckCircle2 size={16} /> <span>{t('已安装', 'Installed')} · {item.items.map(r => r.id).join(', ')}</span>
          </div> : <small>{t('尚未安装', 'Not installed')}</small>}
        </section>)}
      </div>
      {currentJob?.operation === 'install' && <div role="status" className="knowledge-job-status">
        {t('安装资源', 'Install package')} · {statusName(currentJob.status)}
        {currentJob.error && <p role="alert">{currentJob.error.includes('already exists')
          ? t('该版本已经安装。请使用现有版本，或选择不同版本的包。', 'This version is already installed. Use the installed version or choose a different package.')
          : jobError(currentJob)}</p>}
      </div>}
      <div className="package-links">
        {!!catalog.indexes.length && <button className="primary" onClick={() => setTab('manage')}>{t('前往验证与启用', 'Verify and activate')} →</button>}
        {!!catalog.simulation.length && <a href="/theraskill/simulation/">{t('打开情景训练', 'Open simulation')} →</a>}
      </div>
      <div className="knowledge-add-grid custom-build"><section><h3>{t('使用自己的结构化知识', 'Use structured knowledge')}</h3><p>{t('上传 JSONL 文件，或选择已安装的知识。构建完成后需检查并启用。', 'Upload a JSONL file or choose installed knowledge. Check and activate the built index afterwards.')}</p><label>{t('选择已安装知识', 'Select installed knowledge')}<select value={source && catalog.knowledge.some(item => item.id === source) ? source : ''} onChange={event => {
          setSource(event.target.value)
          if (catalog.knowledge.find(k => k.id === event.target.value)?.manifest.provenance?.profile === 'supervision-bilingual-v1') setMode('hybrid')
        }}><option value="">{t('请选择', 'Choose knowledge')}</option>{catalog.knowledge.map(item => <option key={item.id} value={item.id}>{item.id} · {count(item.manifest.counts?.total)} {t('条', 'records')}</option>)}</select></label><label className="knowledge-file-picker">{t('上传 JSONL', 'Upload JSONL')}<input type="file" accept=".jsonl" disabled={busy} onChange={event => void uploadKnowledge(event.target.files?.[0])} /></label>{source && <p className="knowledge-selected-source">{t('已选择：', 'Selected: ')}{source}</p>}
          <label>{t('检索方式', 'Retrieval method')}<select value={mode} onChange={event => setMode(event.target.value)}><option value="lexical">{t('关键词检索', 'Keyword search')}</option><option value="hybrid">{t('语义与关键词检索', 'Semantic and keyword search')}</option></select></label><p className="knowledge-cost-note">{mode === 'hybrid' ? t('同时匹配关键词和相近表达，需要已配置的 Embedding 服务；构建时间与费用会随知识量增加。', 'Matches keywords and related wording. Requires a configured embedding service; build time and cost grow with the collection.') : t('按问题中的词语查找知识，无需 Embedding 服务。适合先建立可用的知识版本。', 'Finds knowledge by words in the question. No embedding service is needed.')}</p>
          <details><summary>{t('高级构建选项', 'Advanced build options')}</summary><label>{t('新版本 ID', 'New version ID')}<input value={indexId} onChange={event => setIndexId(event.target.value)} /></label><label>{t('知识文件路径或 ID', 'Knowledge file path or ID')}<input value={source} onChange={event => setSource(event.target.value)} placeholder="examples/knowledge/demo.jsonl" /></label>{mode === 'hybrid' && <label>{t('复用已有关键词数据', 'Reuse keyword data')}<select value={reuseLexical} onChange={event => setReuseLexical(event.target.value)}><option value="">{t('重新构建', 'Build from scratch')}</option>{catalog.indexes.map(item => <option key={item.id} value={item.id}>{item.id}</option>)}</select></label>}<button disabled={busy || !source} onClick={() => { setTab('manage'); void submit('plan', { knowledge: source, index_id: indexId, mode }) }}>{t('预览工作量', 'Preview workload')}</button></details>
          {sourceBytes > 0 && <p className="knowledge-cost-note" role="note">{t(`知识文件占 ${formatBytes(sourceBytes)}；关键词索引粗略预估还需 ${formatBytes(sourceBytes * 6)}。请确认安装目录的可用空间及当前用户配额。`, `Knowledge uses ${formatBytes(sourceBytes)}; the keyword index may need about ${formatBytes(sourceBytes * 6)} more. Check free space and your user quota for the installation directory.`)}</p>}
          {indexExists && <p role="alert">{t('该版本 ID 已存在，请修改高级选项中的 ID。', 'That version ID already exists. Change it in Advanced options.')}</p>}
          <button className="primary" disabled={busy || !source || !indexId || indexExists} onClick={() => { setTab('manage'); void submit('build', { knowledge: source, index_id: indexId, mode, ...(mode === 'hybrid' && reuseLexical ? { reuse_lexical: reuseLexical } : {}) }) }}>{t('构建可检索版本', 'Build searchable version')}</button></section></div>
      <p><a href="/?workspace=extraction">{t('只有原始文本？前往知识抽取', 'Have raw text? Open Knowledge extraction')} <ExternalLink size={14} /></a></p>
      <details className="knowledge-remote-install">
        <summary>{t('从服务器路径安装场景', 'Install a simulation from the server')}</summary>
        <label>{t('服务器上的场景包路径', 'Server path to simulation package')}<input value={simulationArchive}
          onChange={event => setSimulationArchive(event.target.value)} placeholder="/path/to/simulation.zip" /></label>
        <button disabled={busy || !simulationArchive.trim()} onClick={() => void submit('install', {archive: simulationArchive.trim(), expected_kind: 'simulation'})}>
          {t('安装路径中的场景包', 'Install simulation from path')}</button>
      </details>
      <details className="knowledge-remote-install"><summary>{t('高级：从服务器路径或下载目录安装', 'Advanced: install from a server path or catalog')}</summary><label>{t('服务器压缩包路径', 'Server archive path')}<input value={archive} onChange={event => setArchive(event.target.value)} /></label><button disabled={busy || !archive} onClick={() => { setTab('manage'); void submit('install', { archive }) }}>{t('安装本地包', 'Install local package')}</button><label>{t('下载目录 URL 或本地路径', 'Catalog URL or local path')}<input value={catalogUrl} onChange={event => setCatalogUrl(event.target.value)} /></label><label>{t('资源包 ID', 'Package ID')}<input value={packageId} onChange={event => setPackageId(event.target.value)} /></label><button disabled={busy || !catalogUrl || !packageId} onClick={() => { setTab('manage'); void submit('install', { catalog: catalogUrl, package: packageId }) }}>{t('下载并安装', 'Download and install')}</button></details>
    </div>}

    {tab === 'manage' && <div className="knowledge-flow"><div className="knowledge-flow-heading"><h2>{t('管理知识版本', 'Manage knowledge versions')}</h2><p>{t('构建或安装新版本后，先检查，再比较效果，最后启用。当前使用的版本不会被自动替换。', 'After building or installing a version, check it, compare its behavior, then activate it. The current version is never replaced automatically.')}</p>{activeName && <a href="/?workspace=evaluation">{t('为当前版本建立效果基线', 'Establish a behavior baseline for the current version')} <ExternalLink size={13} /></a>}</div>
      {linkedJob?.operation === 'reindex' && <div className="knowledge-entry"><KnowledgeJobView job={{ ...linkedJob, result: linkedJob.result as KnowledgeJob['result'], progress: linkedJob.progress as KnowledgeJob['progress'], resources_url: undefined }} locale={locale} />{linkedCandidate && <p className="ke-notice">{catalog.indexes.some(item => item.id === linkedCandidate) ? <>{t('这个候选版本已准备好，可以检查后启用。', 'This candidate is ready to check before activation.')} <a href={'#resource-index-' + encodeURIComponent(linkedCandidate)}>{linkedCandidate}</a></> : t('候选版本准备就绪后，会出现在下方列表。', 'The candidate will appear below when ready.')}</p>}</div>}
      {currentJob && <section className="knowledge-job-status" role="status"><strong>{operationName(currentJob.operation)} · {statusName(currentJob.status)}</strong>{currentJob.error && <p role="alert">{jobError(currentJob)}</p>}{['queued', 'running'].includes(currentJob.status) && <p>{t('任务在后台进行，关闭页面后仍可回来查看。', 'The task continues in the background; you can return later.')}</p>}{['build', 'verify', 'activate'].includes(currentJob.operation) && ['queued', 'running'].includes(currentJob.status) && <BuildProgressView progress={currentJob.progress} status={currentJob.status} locale={locale} />}{['failed', 'cancelled', 'interrupted'].includes(currentJob.status) && currentJob.operation === 'build' && <button disabled={busy} onClick={() => void submit('build', { ...currentJob.parameters, resume: true })}>{t('从已保存进度继续', 'Resume saved progress')}</button>}{['queued', 'running'].includes(currentJob.status) && <button onClick={() => void request(`/jobs/${currentJob.id}/cancel`, { method: 'POST' }).then(refresh).catch(reason => setError(String(reason)))}>{t('取消', 'Cancel')}</button>}</section>}
      {currentJob?.operation === 'plan' && result?.counts && <div className="knowledge-plan-summary" role="status"><strong>{t('预计处理', 'Estimated workload')}: {count(result.counts.total)} {t('条知识，其中', 'records, with')} {count(result.counts.eligible)} {t('条可用于查找', 'searchable')}</strong><p>{t('预计模型请求', 'Estimated model requests')}: {count(result.embedding_requests_estimate)}</p>{typeof result.disk_estimate_bytes === 'number' && <p>{t('预计新增索引空间（粗略）', 'Estimated additional index space (rough)')}: {formatBytes(result.disk_estimate_bytes)}</p>}<button onClick={() => setTab('add')}>{t('返回并生成版本', 'Return to build a version')}</button></div>}
      {catalog.indexes.length === 0 && <div className="knowledge-empty">{t('还没有知识版本。', 'No knowledge versions yet.')} <button onClick={() => setTab('add')}>{t('添加知识', 'Add knowledge')}</button></div>}
      <div className="knowledge-version-list">{catalog.indexes.map(item => { const current = item.id === activeName; const availableReports = reportsFor(item); const canActivate = !catalog.active || current || !!behaviorReport && availableReports.some(report => report.id === behaviorReport); return <article className={'knowledge-version' + (linkedCandidate === item.id ? ' selected-candidate' : '')} id={'resource-index-' + encodeURIComponent(item.id)} key={item.id}><div className="knowledge-version-heading"><div><strong>{item.id}</strong><span>{count(item.manifest.counts?.indexed)} {t('条可检索记录', 'searchable records')} · {item.manifest.input?.mode === 'hybrid' ? t('语义与关键词检索', 'Semantic and keyword search') : t('关键词检索', 'Keyword search')}</span></div>{current && <em>{t('当前使用', 'Active')}</em>}</div><div className="resource-actions"><button disabled={busy} onClick={() => void submit('verify', { index: item.id })}>{t('验证', 'Verify')}</button><button disabled={busy || current || !canActivate} onClick={() => void submit('activate', { index: item.id, knowledge: matchingSource(item), report_id: behaviorReport || undefined })}>{t('启用', 'Activate')}</button><button onClick={() => { setBrowseIndex(item.id); setTab('browse') }}>{t('查找测试', 'Try searching')}</button></div>{!current && catalog.active && <div className="knowledge-version-review"><span>{t('更换当前版本需要通过效果比较和人工复核。', 'Changing the active version requires a passing comparison and human review.')}</span><a href={'/?workspace=evaluation&index=' + encodeURIComponent(item.id)}>{t('检查这个版本', 'Check this version')} <ExternalLink size={13} /></a>{availableReports.length > 0 && <label>{t('通过检查的报告', 'Passing report')}<select value={availableReports.some(report => report.id === behaviorReport) ? behaviorReport : ''} onChange={event => setBehaviorReport(event.target.value)}><option value="">{t('选择报告', 'Choose a report')}</option>{availableReports.map(report => <option key={report.id} value={report.id}>{report.created_at} · {report.id}</option>)}</select></label>}</div>}</article> })}</div>
      {Boolean(catalog.previous) && <details className="knowledge-rollback"><summary>{t('恢复上一个版本', 'Restore previous version')}</summary><p>{t('将之前使用的知识版本重新设为当前版本。', 'Make the previously active knowledge version current again.')}</p><button disabled={busy} onClick={() => void submit('rollback', {})}>{t('确认恢复', 'Confirm restore')}</button></details>}
      <details className="knowledge-history"><summary>{t('查看近期任务', 'View recent jobs')}</summary>{catalog.jobs.map(job => <div className="resource-item" key={job.id}><strong>{operationName(job.operation)} · {statusName(job.status)}</strong><button onClick={() => { selectJob(job.id); setDetail(job.result ?? null) }}>{t('查看', 'View')}</button></div>)}{result && <div className="resource-result">{result.counts && <p>{t('记录总数', 'Total records')}: {count(result.counts.total)} · {t('可检索', 'Searchable')}: {count(result.counts.eligible)} · {t('向量', 'Vectors')}: {count(result.supervision?.total_vectors ?? result.counts.vectors)}</p>}{result.embedding_requests_estimate !== undefined && <p>{t('预计 Embedding 请求', 'Estimated embedding requests')}: {count(result.embedding_requests_estimate)}</p>}</div>}</details>
    </div>}
  </section>
}
