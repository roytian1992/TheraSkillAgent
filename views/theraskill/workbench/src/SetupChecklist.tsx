import { useEffect, useState } from 'react'
import { api } from './taskApi'

type Check = { status?: string; error?: string }
type Readiness = {
  llm: { model?: string; status?: string }
  embedding: { model?: string; status?: string }
  index: { ready: boolean; id?: string }
  support_supervision?: { ready: boolean; release_id?: string; model?: string; reranking?: boolean; context_check?: boolean; cards?: number; principles?: number; scenarios?: number; tags?: number; error?: string }
  simulation: { ready: boolean }
  skills: Array<{ ready: boolean }>
  text_policy: { max_chars: number; overlap: number }
}

export default function SetupChecklist({ locale }: { locale: 'zh' | 'en' }) {
  const t = (zh: string, en: string) => locale === 'zh' ? zh : en
  const simulationHref = import.meta.env.DEV
    ? `${window.location.protocol}//${window.location.hostname}:5173/`
    : '/theraskill/simulation/'
  const [data, setData] = useState<Readiness | null>(null)
  const [error, setError] = useState('')
  const [live, setLive] = useState<Record<string, Check>>({})
  const [busy, setBusy] = useState('')

  const refresh = async () => {
    setBusy('refresh')
    setError('')
    setLive({})
    try { setData(await api('/api/resources/readiness')) }
    catch (reason) { setError(String(reason)); setData(null) }
    finally { setBusy('') }
  }
  useEffect(() => { void refresh() }, [])

  async function test(kind: string) {
    setBusy(kind)
    setError('')
    setLive(previous => ({ ...previous, [kind]: { status: 'checking' } }))
    try {
      const result = await api('/api/resources/providers/check', { kind })
      setLive(previous => ({ ...previous, [kind]: result }))
    } catch (reason) {
      setLive(previous => ({ ...previous, [kind]: { status: 'error', error: String(reason) } }))
    } finally { setBusy('') }
  }

  const readySkills = data?.skills.filter(skill => skill.ready).length ?? 0
  const modelStatus = (kind: 'llm' | 'embedding') => {
    if (!data?.[kind]?.model) return t('尚未配置', 'Not configured')
    if (live[kind]?.status === 'checking') return t('连接检测中', 'Checking connection')
    if (live[kind]?.status === 'ok') return t('连接正常', 'Connection works')
    if (live[kind]?.status === 'error') return t('连接失败', 'Connection failed')
    return t('已保存配置，尚未检测连接', 'Saved, connection not tested')
  }

  return <section className="panel setup-checklist">
    <h2>{t('使用准备', 'Getting ready')}</h2>
    <p>{t('查看模型与素材是否可用。测试连接会向模型服务发送一次请求。', 'Check whether models and resources are available. A connection test sends one request to the model service.')}</p>
    {error && <p role="alert">{error}</p>}
    {!data && (busy ? <p role="status">{t('正在核对资源…', 'Checking resources…')}</p> : <button onClick={refresh}>{t('重试', 'Retry')}</button>)}
    {data && <>
      <div className="resource-grid">
        {(['llm', 'embedding'] as const).map(kind => <article key={kind}>
          <h3>{kind === 'llm' ? t('对话模型', 'Conversation model') : t('语义检索模型', 'Semantic search model')}</h3>
          <p>{data[kind].model || t('尚未配置', 'Not configured')}</p>
          <p role="status">{modelStatus(kind)}{live[kind]?.error && ` · ${live[kind].error}`}</p>
          <button disabled={!!busy || !data[kind].model} onClick={() => void test(kind)}>{t('测试连接', 'Test connection')}</button>
        </article>)}
        <article>
          <h3>{t('检索索引', 'Search index')}</h3>
          <p>{data.index.ready ? t('已启用', 'Active') : t('尚未启用索引', 'No active index')}</p>
          <a href="/?workspace=knowledge">{t('查找或添加知识', 'Find or add knowledge')}</a>
        </article>
        <article>
          <h3>{t('助手的督导知识', 'Supervision knowledge')}</h3>
          <p>{data.support_supervision?.ready ? t('可供助手检索', 'Ready for the assistant') : data.support_supervision?.principles ? t('请核对混合索引和 BGE-M3 配置', 'Check the hybrid index and BGE-M3 settings') : t('尚未安装督导知识', 'Supervision knowledge is missing')}</p>
          {data.support_supervision?.ready && <small>
            {t(`${data.support_supervision.principles} 条原则 · ${data.support_supervision.tags} 对双语标签`, `${data.support_supervision.principles} principles · ${data.support_supervision.tags} bilingual tags`)}
            {' · '}{data.support_supervision.cards || 0} {t('张 Skill 卡片', 'Skill cards')}
            {' · '}{data.support_supervision.reranking ? t('本地重排', 'Local reranking') : t('快速检索', 'Fast search')}
            {data.support_supervision.context_check && t(' · 严格情境筛选', ' · Strict context check')}
          </small>}
          {!data.support_supervision?.ready && <a href="/?workspace=knowledge&tab=add">{t('安装督导知识', 'Install supervision knowledge')}</a>}
        </article>
        <article>
          <h3>{t('模拟情景', 'Simulation scenarios')}</h3>
          <p>{data.simulation.ready ? t('素材已就绪', 'Resources are ready') : t('尚未安装情景素材', 'Scenario resources are missing')}</p>
          {!data.simulation.ready && <div className="setup-links"><a href="/?workspace=knowledge&tab=add">{t('安装场景资源', 'Install scenario resources')}</a><a href={simulationHref}>{t('打开场景控制台', 'Open simulation console')}</a></div>}
          {data.simulation.ready && <a href={simulationHref}>{t('选择练习场景', 'Choose a scenario')}</a>}
        </article>
        <article>
          <h3>{t('任务技能', 'Task skills')}</h3>
          <p>{data.skills.length ? t(`${readySkills}/${data.skills.length} 项技能已就绪`, `${readySkills}/${data.skills.length} ready to run`) : t('未找到已安装的技能', 'No installed skills found')}</p>
          <a href="/?workspace=workflow#skills">{t('查看技能与依赖', 'View skills and requirements')}</a>
        </article>
      </div>
      <div className="setup-checklist-footer"><a href="/?workspace=settings">{t('管理模型配置', 'Manage model settings')}</a><button disabled={!!busy} onClick={refresh}>{t('重新检查', 'Refresh checks')}</button></div>
      <details className="setup-technical"><summary>{t('查看技术配置', 'Technical details')}</summary>
        <p>{t('知识版本', 'Knowledge version')}: {data.index.id || t('无', 'None')}</p>
        <p>{t('文本分段', 'Text segments')}: {data.text_policy.max_chars} {t('字符，重叠', 'characters, overlap')} {data.text_policy.overlap}</p>
      </details>
    </>}
  </section>
}
