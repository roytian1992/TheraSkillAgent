import { useEffect, useState } from 'react'
import { CheckCircle2, Eye, EyeOff, FlaskConical, KeyRound, Save, Server, ShieldCheck } from 'lucide-react'
import { api } from './taskApi'

type ProviderBlock = {
  model: string
  base_url: string
  endpoint: string
  api_key: string
  api_key_configured?: boolean
  timeout_seconds?: number
  assistant_timeout_seconds?: number
  max_output_tokens?: number
  temperature?: number
  reasoning_effort?: string
  ssl_verify?: boolean
  workers?: number
  batch_size?: number
}

type ProviderSnapshot = {
  llm: ProviderBlock
  embedding: ProviderBlock
  active?: Record<string, string>
  files?: string[]
}

const emptyBlock = (): ProviderBlock => ({ model: '', base_url: '', endpoint: '', api_key: '' })

function editableBlock(block?: ProviderBlock): ProviderBlock {
  return {
    ...emptyBlock(),
    ...block,
    api_key: '',
    endpoint: block?.endpoint || '',
    base_url: block?.base_url || '',
    model: block?.model || '',
  }
}

type ProviderKind = 'llm' | 'embedding'
type TestItem = {
  status: string
  error?: string
  response_preview?: string
  vector_dimensions?: number
  elapsed_ms?: number
}

function automaticEndpoint(base: string) {
  const value = base.trim().replace(/\/+$/, '')
  return value ? value + '/embeddings' : ''
}

function origin(address: string) {
  try { return new URL(address).origin } catch { return '' }
}

export default function ProviderSettings({ locale, onBack }: { locale: 'zh' | 'en'; onBack: () => void }) {
  const zh = locale === 'zh'
  const [form, setForm] = useState<{ llm: ProviderBlock; embedding: ProviderBlock }>({ llm: emptyBlock(), embedding: emptyBlock() })
  const [snapshot, setSnapshot] = useState<ProviderSnapshot | null>(null)
  const [busy, setBusy] = useState<'load' | 'test' | 'save' | 'save-test' | ProviderKind | null>('load')
  const [notice, setNotice] = useState<{ kind: 'ok' | 'error' | 'info'; text: string } | null>(null)
  const [results, setResults] = useState<Partial<Record<ProviderKind, TestItem>>>({})
  const [showKey, setShowKey] = useState({ llm: false, embedding: false })

  const disabled = busy !== null
  const t = (cn: string, en: string) => zh ? cn : en

  function showSettings(value: ProviderSnapshot) {
    setSnapshot(value)
    setForm({ llm: editableBlock(value.llm), embedding: editableBlock(value.embedding) })
    setShowKey({ llm: false, embedding: false })
  }

  async function load() {
    setBusy('load')
    setResults({})
    try {
      showSettings(await api('/api/resources/providers/config'))
      setNotice(null)
    } catch (error) {
      setNotice({ kind: 'error', text: String(error) })
    } finally { setBusy(null) }
  }
  useEffect(() => { void load() }, [])

  function update(kind: ProviderKind, key: keyof ProviderBlock, value: string) {
    setForm(current => {
      const block = { ...current[kind], [key]: value }
      if (kind === 'embedding' && key === 'base_url' &&
          (!block.endpoint || block.endpoint === automaticEndpoint(current.embedding.base_url))) {
        block.endpoint = automaticEndpoint(value)
      }
      return { ...current, [kind]: block }
    })
    setResults(current => ({ ...current, [kind]: undefined }))
    setNotice(null)
  }

  function requestBlock(kind: ProviderKind) {
    const block = form[kind]
    const cleaned = Object.fromEntries(Object.entries(block).filter(([key, value]) =>
      key === 'api_key' || key === 'reasoning_effort' || value !== ''))
    return kind === 'embedding'
      ? { ...cleaned, endpoint: block.endpoint || automaticEndpoint(block.base_url) }
      : { ...cleaned, assistant_timeout_seconds: block.assistant_timeout_seconds || null }
  }

  async function apply(action: 'test' | 'save' | 'save-test' | ProviderKind) {
    const single = action === 'llm' || action === 'embedding'
    const kind = single ? action : 'all'
    const payload = single ? { [action]: requestBlock(action) }
      : { llm: requestBlock('llm'), embedding: requestBlock('embedding') }
    setBusy(action)
    setNotice(null)
    setResults(current => single ? { ...current, [action]: undefined } : {})
    try {
      if (action !== 'save') {
        const result = await api('/api/resources/providers/test', { kind, ...payload })
        setResults(current => ({ ...current, ...result.results }))
        if (result.status !== 'ok') {
          if (!single) setNotice({ kind: 'error', text: action === 'save-test'
            ? t('连接测试未通过，配置没有保存。请查看各服务的测试结果。', 'Connection test failed. Settings were not saved. See each service for details.')
            : t('部分连接未通过，请查看服务卡片。', 'A connection failed. Check the service cards.') })
          return
        }
        if (single) return
        if (action === 'test') {
          setNotice({ kind: 'ok', text: t('两个服务均已响应。', 'Both services responded.') })
          return
        }
      }
      const saved = await api('/api/resources/providers/config', payload)
      showSettings(saved.config)
      setNotice({ kind: 'ok', text: action === 'save-test'
        ? t('两个服务均已响应，配置已保存。', 'Both services responded. Settings saved.')
        : t('已保存本机配置。', 'Local settings saved.') })
    } catch (error) {
      setNotice({ kind: 'error', text: String(error) })
    } finally { setBusy(null) }
  }

  const field = (kind: 'llm' | 'embedding', key: keyof ProviderBlock, label: string, placeholder?: string, type = 'text') => (
    <label className="provider-field" key={String(key)}><span>{label}</span><input type={type} disabled={disabled} readOnly={kind === 'embedding' && key === 'model'} value={String(form[kind][key] ?? '')} placeholder={placeholder} onChange={event => update(kind, key, event.target.value)} /></label>
  )
  const card = (kind: 'llm' | 'embedding') => {
    const isLlm = kind === 'llm'
    const block = form[kind]
    const service = isLlm ? 'LLM' : 'BGE-M3'
    const configured = Boolean(snapshot?.[kind]?.api_key_configured)
    const target = (x?: ProviderBlock) => origin((!isLlm && x?.endpoint) || x?.base_url || '')
    const changed = configured && target(snapshot?.[kind]) !== target(block)
    const result = results[kind]
    const title = t('测试 ' + service, 'Test ' + service)
    return <article className="provider-card" key={kind}>
      <div className="provider-card-title">
        <div>
          <h2>{isLlm ? t('对话模型', 'Chat model') : t('向量模型', 'Embedding model')}</h2>
          <p>{isLlm ? t('助手、模拟会谈与评阅', 'Assistant, simulation and review')
            : t('知识索引与语义检索', 'Index building and semantic search')}</p>
        </div>
        <button className="provider-test-one" disabled={disabled} onClick={() => void apply(kind)}>
          <FlaskConical size={15} />{busy === kind ? t('测试中…', 'Testing…') : title}
        </button>
      </div>
      {result && <div role="status" className={'provider-test-item ' + result.status}>
        <strong>{result.status === 'ok' ? t('连接成功', 'Connected') : t('连接失败', 'Connection failed')}
          {result.elapsed_ms != null && ' · ' + (result.elapsed_ms / 1000).toFixed(2) + ' s'}
          {result.vector_dimensions && ' · ' + result.vector_dimensions + t(' 维', ' dimensions')}</strong>
        {result.error && <span>{result.error}</span>}
        {result.response_preview && <span>{result.response_preview}</span>}
      </div>}
      {field(kind, 'model', zh ? '模型名' : 'Model name', isLlm ? 'Qwen3.8-27B' : 'bge-m3')}
      {field(kind, 'base_url', 'Base URL', 'https://provider.example/v1')}
      {!isLlm && field(kind, 'endpoint', zh ? 'Embedding endpoint（可选）' : 'Embedding endpoint (optional)', 'https://provider.example/v1/embeddings')}
      <div className="provider-field">
        <label htmlFor={kind + '-key'}><KeyRound size={13} /> API key {configured && !changed &&
          <em>{t('已配置，同一服务留空保持不变', 'Configured. Leave blank to keep for this service.')}</em>}</label>
        <div className="secret-input">
          <input disabled={disabled} id={kind + '-key'} type={showKey[kind] ? 'text' : 'password'}
            value={block.api_key} placeholder={configured && !changed ? '••••••••' : t('按服务需要填写', 'If required by the service')}
            onChange={event => update(kind, 'api_key', event.target.value)} autoComplete="new-password" />
          <button type="button" aria-label={service + ' · ' + (showKey[kind] ? t('隐藏密钥','Hide API key') : t('显示密钥','Show API key'))}
            onClick={() => setShowKey(value => ({ ...value, [kind]: !value[kind] }))}>
            {showKey[kind] ? <EyeOff size={15} /> : <Eye size={15} />}
          </button>
        </div>
        {changed && <em>{t('已更换服务地址。请按需重新填写密钥，留空保存会清除旧密钥。',
          'Service address changed. Enter a new key if needed. Saving a blank field removes the old key.')}</em>}
      </div>
      <div className="provider-optional-grid">{field(kind, 'timeout_seconds', zh ? '请求超时（秒）' : 'Request timeout (seconds)', isLlm ? '600' : '120', 'number')}
        {isLlm && field(kind, 'assistant_timeout_seconds', zh ? '助手单次请求超时（秒）' : 'Assistant request timeout (seconds)', String(Math.min(Number(form.llm.timeout_seconds) || 60, 60)), 'number')}
        {isLlm && field(kind, 'max_output_tokens', zh ? '最大输出 token' : 'Max output tokens', '4096', 'number')}{isLlm && field(kind, 'reasoning_effort', zh ? '推理强度（可选）' : 'Reasoning effort (optional)', zh ? '留空使用服务默认' : 'Use server default')}{!isLlm && field(kind, 'workers', zh ? '并发请求数' : 'Concurrent requests', '4', 'number')}{!isLlm && field(kind, 'batch_size', zh ? '每次请求条数' : 'Records per request', '32', 'number')}</div>
      {isLlm && <p className="provider-hint">{zh
        ? '助手默认每次请求最多等待 60 秒，常规超时更短时以较短时间为准。慢速模型可单独设置 1 至 3,600 秒，留空恢复默认。'
        : 'The assistant defaults to 60 seconds per request or the shorter general timeout. For slower models, set 1 to 3,600 seconds. Clear the field to reset.'}</p>}
      {!isLlm && <p className="provider-hint">{t(
        '端点默认跟随 Base URL。自定义端点优先，清空后恢复默认。已建索引需要匹配的服务地址和模型版本。',
        'The endpoint follows the base URL. A custom endpoint takes priority. Clear it to reset. Check the address and model revision against your index.'
      )}</p>}
    </article>
  }

  return <div className="workspace-page provider-settings">
    <div className="workspace-toolbar">
      <button className="back-button" onClick={onBack}>← {t('返回工作区','Back to workspace')}</button>
      <span className="workspace-status"><ShieldCheck size={15} /> {t('密钥保存在本机配置文件', 'Keys are stored in the local configuration')}</span>
    </div>
    <div className="workspace-title">
      <p className="eyebrow">{t('连接设置', 'CONNECTION SETTINGS')}</p>
      <h1>{t('模型与连接','Models & connections')}</h1>
      <p>{t('可以单独测试一个服务。测试使用当前填写的值，保存后配置才会生效。',
        'Test either service separately using the values on this page. Save to apply changes.')}</p>
    </div>
    <div className="provider-actions">
      <button onClick={() => void load()} disabled={disabled}><Server size={15} /> {t('重新读取','Reload')}</button>
      <button onClick={() => void apply('test')} disabled={disabled}><FlaskConical size={15} />
        {busy === 'test' ? t('测试中…', 'Testing…') : t('测试当前配置', 'Test current values')}</button>
      <button onClick={() => void apply('save')} disabled={disabled}><Save size={15} />
        {busy === 'save' ? t('保存中…', 'Saving…') : t('保存配置', 'Save configuration')}</button>
      <button className="primary" onClick={() => void apply('save-test')} disabled={disabled}><CheckCircle2 size={15} />
        {busy === 'save-test' ? t('测试并保存中…', 'Testing and saving…') : t('测试通过后保存', 'Test then save')}</button>
    </div>
    {notice && <div role={notice.kind === 'error' ? 'alert' : 'status'} className={'provider-notice ' + notice.kind}>{notice.text}</div>}
    <div className="provider-grid">{card('llm')}{card('embedding')}</div>
    <details className="provider-footnote">
      <summary>{t('查看本机配置文件位置', 'Local configuration files')}</summary>
      {snapshot?.files?.map(file => <p key={file}>{file}</p>)}
    </details>
  </div>
}
