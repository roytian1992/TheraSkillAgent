import { useEffect, useMemo, useRef, useState } from 'react'

type Tag = { zh: string; en: string; count: number; aliases: string[] }

function normalized(text: string) {
  return text.normalize('NFKC').toLowerCase().replace(/['’‘“”]/g, '').replace(/[^a-z0-9\u3400-\u9fff]+/g, ' ').trim()
}
type Option = { id: string; zh: string; count: number; steps?: Array<{ step: number; move: string; count: number }> }
type Facets = { tags: Tag[]; areas: Option[]; skills: Option[] }
type Text = (cn: string, en: string) => string
export type Selection = { tag: string; pinned: string[]; area: string; skill_id: string; skill_step: string }
export const emptySelection: Selection = { tag: '', pinned: [], area: '', skill_id: '', skill_step: '' }

export function restoreSelection(raw: Record<string, unknown> | undefined): Selection {
  const all = Array.isArray(raw?.tags_all)
    ? raw.tags_all.filter((v): v is string => typeof v === 'string')
    : typeof raw?.tags_all === 'string' ? [raw.tags_all] : []
  return { tag: String(raw?.tag || all.at(-1) || ''), pinned: all.slice(0, -1),
    area: String(raw?.area || ''), skill_id: String(raw?.skill_id || ''), skill_step: String(raw?.skill_step || '') }
}

export function selectedTags(s: Selection) {
  return Array.from(new Set([...s.pinned, s.tag.trim()].filter(Boolean)))
}

export function selectedFilters(s: Selection): Record<string, string | string[]> {
  const terms = selectedTags(s)
  const result: Record<string, string | string[]> = {}
  if (terms.length === 1) result.tag = terms[0]
  if (terms.length > 1) result.tags_all = terms
  if (s.area) result.area = s.area
  if (s.skill_id) result.skill_id = s.skill_id
  if (s.skill_step && s.skill_id) result.skill_step = s.skill_step
  return result
}

export type SupervisionFields = {
  code?: string
  area?: string
  area_zh?: string
  search_en?: string
  tags_zh?: string[]
  tags_en?: string[]
  matched_tags?: Array<{ zh: string; en: string; via: string; matched: string }>
  score_parts?: Record<string, number>
  matched_view?: string
  matched_key_id?: string
  skill_links?: Array<{ id: string; step: number; move: string }>
}

export function SupervisionFilters({ index, value, update, submit, t }: {
  index: string; value: Selection; update: (s: Selection) => void; submit: () => void; t: Text
}) {
  const tagRef = useRef<HTMLInputElement>(null)
  const [data, setData] = useState<Facets | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    setData(null)
    setFailed(false)
    fetch('/api/resources/indexes/' + encodeURIComponent(index) + '/facets', { signal: controller.signal })
      .then(r => r.ok ? r.json() : Promise.reject())
      .then(f => { if (!controller.signal.aborted) setData(f) })
      .catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => controller.abort()
  }, [index])

  const tags = useMemo(() => data?.tags.flatMap(item => [
    <option key={item.en} value={item.en}>{item.zh} ({item.count})</option>,
    <option key={item.zh} value={item.zh}>{item.en} ({item.count})</option>,
  ]), [data])
  const names = useMemo(() => data?.tags.flatMap(item => (item.aliases || []).map(alias =>
    ({ alias, item, term: normalized(alias) }))) ?? [], [data])
  const input = normalized(value.tag)
  const identify = (term: string) => data?.tags.find(x => normalized(x.zh) === term || normalized(x.en) === term)
    ?? names.find(x => x.term === term)?.item
  const resolved = input ? identify(input) : undefined
  const steps = data?.skills.find(x => x.id === value.skill_id)?.steps ?? []
  const pinned = value.pinned.map(v => identify(normalized(v)))
  const canPin = resolved && !pinned.some(x => x?.zh === resolved.zh) && value.pinned.length < 63
  const pin = () => {
    if (!canPin) return
    update({ ...value, tag: '', pinned: [...value.pinned, value.tag.trim()] })
    tagRef.current?.focus()
  }
  const suggestions = input ? names.filter(x => x.term.includes(input)).slice(0, 12) : []
  const picker = (key: 'area' | 'skill_id', options: Option[], label: string) => <label>{label}
    <select value={value[key]} onChange={e => update({ ...value, [key]: e.target.value,
      skill_step: key === 'skill_id' ? '' : value.skill_step })}>
      <option value="">{t('不限', 'Any')}</option>
      {options.map(x => <option key={x.id} value={x.id}>{t(x.zh, x.id.replaceAll('-', ' '))} ({x.count})</option>)}
    </select>
  </label>
  return <section className="supervision-selectors">
    <div className="supervision-legend">
      <span>{t('可直接按标签、主题或关联步骤浏览。输入问题后，在筛选范围内检索。', 'Browse by tag, topic or linked step. A question searches within those filters.')}</span>
      {(value.tag || value.area || value.skill_id || value.pinned.length > 0) && <button type="button" onClick={() => update(emptySelection)}>{t('清除筛选', 'Clear filters')}</button>}
    </div>
    <div className="supervision-fields">
      <label>{t('中英文标签', 'Bilingual tag')}
        <input ref={tagRef} type="text" list="supervision-tag-values" value={value.tag}
          onKeyDown={e => { if (e.key === 'Enter' && !e.nativeEvent.isComposing && e.nativeEvent.keyCode !== 229) submit() }}
          onChange={e => update({ ...value, tag: e.target.value })} placeholder={t('如 同伴压力 或 peer pressure', 'Example: peer pressure')} />
        <datalist id="supervision-tag-values">
          {tags}
          {suggestions.map(({ alias, item }) =>
            <option key={alias} value={alias}>{item.zh} · {item.en} ({item.count})</option>)}
        </datalist>
      </label>
      {picker('area', data?.areas ?? [], t('主题', 'Topic'))}
      {picker('skill_id', data?.skills ?? [], t('关联 Skill', 'Linked Skill'))}
    </div>
    {steps.length > 0 && <label className="supervision-step">{t('关联步骤', 'Linked step')}
      <select value={value.skill_step} onChange={e => update({ ...value, skill_step: e.target.value })}>
        <option value="">{t('全部关联步骤', 'Any linked step')}</option>
        {steps.map(s => <option key={s.step} value={value.skill_id + '.' + s.step}>
          {t('第 ', 'Step ')}{s.step}{t(' 步', '')} · {s.move} ({s.count})
        </option>)}
      </select>
    </label>}
    {value.pinned.length > 0 && <div className="supervision-pinned">
      <span>{t('同时匹配', 'Match all')}</span>
      {value.pinned.map((term, i) => {
        const tag = pinned[i]
        return <button key={term} type="button" aria-label={t('移除 ', 'Remove ') + term}
          onClick={() => update({ ...value, pinned: value.pinned.filter(v => v !== term) })}>
          {tag ? tag.zh + ' · ' + tag.en : term} ×
        </button>
      })}
    </div>}
    {resolved && <div className="supervision-resolution" role="status">
      <span>{value.tag} → {resolved.zh} · {resolved.en} ({resolved.count})</span>
      {canPin && <button type="button" onClick={pin}>{t('再加一个标签', 'Add another tag')}</button>}
    </div>}
    {failed && <p role="alert">{t('无法读取标签清单，请核对所选索引。', 'Tag inventory unavailable. Check the selected index.')}</p>}
  </section>
}

export function SupervisionHit({ hit, t, onTag }: { hit: SupervisionFields; t: Text; onTag: (term: string) => void }) {
  if (!hit.tags_en || !hit.tags_zh) return null
  const names: Record<string, string> = { dense: t('语义', 'Semantic'), lexical: t('词面', 'Lexical'),
    tags: t('标签', 'Tags'), skill_step: t('步骤', 'Step'), reranker: t('重排', 'Reranking') }
  const views: Record<string, string> = { metadata: t('筛选匹配', 'Filter match'), principle: t('中文原则', 'Chinese principle'), english: t('英文描述', 'English description'),
    situation: t('场景入口', 'Scenario key'), tags: t('标签', 'Tags') }
  return <>
    <p lang="en" className="supervision-en">{hit.search_en}</p>
    <div className="supervision-chips">
      {hit.tags_zh.map((tag, i) => {
        const en = hit.tags_en![i]
        const found = hit.matched_tags?.find(m => m.zh === tag)
        return <button className={found ? 'tag-match' : ''} key={tag} type="button"
          title={found ? t('命中表达 ', 'Matched phrase ') + found.matched : t('按此标签筛选', 'Filter by this tag')}
          onClick={() => onTag(t(tag, en))}>{found ? '✓ ' : ''}{tag} · {en}</button>
      })}
    </div>
    <details>
      <summary>{t('命中依据与关联步骤', 'Match details and linked steps')}</summary>
      <p>{hit.code} · {t(hit.area_zh || '', hit.area || '')} · {views[hit.matched_view || '']} {hit.matched_key_id && ' · ' + hit.matched_key_id}</p>
      {hit.matched_tags?.map(m => <small key={m.zh}>{m.matched} → {m.zh} · {m.en}</small>)}
      {hit.score_parts && <p>{Object.entries(hit.score_parts).filter(([, n]) => n !== 0).map(([k, v]) => names[k] + ' ' + v.toFixed(3)).join(' + ')}</p>}
      {hit.skill_links?.length ? hit.skill_links.map(l => <small key={l.id + l.step}>
        {l.id} · {t('第 ', 'Step ')}{l.step}{t(' 步', '')} · {l.move}
      </small>) : <small>{t('无直接关联步骤', 'No direct step reference')}</small>}
      <small>{hit.matched_view === 'metadata' ? t('关联步骤仅供查阅，使用前需判断是否适合当前情境。', 'Check whether the linked step applies to your situation.') : t('分数只用于本次排序。场景辅助查找，关联步骤需另行判断是否适用。', 'Scores order this query only. Scenarios are search aids. Check that a linked step applies before using it.')}</small>
    </details>
  </>
}

export function searchWarning(code: string, t: Text) {
  const messages: Record<string, string> = {
    outside_routine_scope: t('超出常规督导知识范围，已暂停普通检索。', 'Outside routine supervision scope. Ordinary retrieval was skipped.'),
    empty_filter_scope: t('筛选条件没有共同匹配项，请核对标签拼写或清除筛选。', 'No principles match all filters. Check the tag or clear filters.'),
    context_mismatch: t('严格筛选未找到明确的督导情境。请补充会谈背景，或只搜索标签。', 'Strict search could not identify a supervision context. Add context or look up a tag.'),
    insufficient_match: t('没有足够相关的材料。', 'No sufficiently relevant material.'),
    needs_clarification: t('请补充想要查找的情境。', 'Please describe the situation you want to look up.'),
    skill_outside_scope: t('所选功能没有适用的知识类型。', 'This task does not use this type of knowledge.'),
  }
  return messages[code] ?? code
}
