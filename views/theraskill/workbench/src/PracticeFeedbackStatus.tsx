import {statusLabel} from './taskApi'

type Locale = 'zh' | 'en'
type FeedbackJob = {
  status?: string
  job_id?: string
  error?: string
  created_at?: string
  source_current?: boolean
  retry_allowed?: boolean
  started_at?: string
  progress?: {stage?: string}
  completed_stages?: {evidence?: number; objective?: number}
}

export const feedbackFailed = (job?: FeedbackJob) =>
  !!job && ['failed', 'interrupted', 'partial'].includes(job.status || '')

export function feedbackVersion(job: FeedbackJob, index: number, locale: Locale) {
  const date = Date.parse(job.created_at || '')
  const stamp = Number.isFinite(date)
    ? new Intl.DateTimeFormat(locale === 'zh' ? 'zh-CN' : 'en-US', {
        month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
      }).format(date)
    : ''
  const state = feedbackFailed(job)
    ? (locale === 'zh' ? '未完成' : 'Incomplete')
    : statusLabel(job.status || 'pending', locale)
  return ['V' + (index + 1), stamp, state].filter(Boolean).join(' · ')
}

function failureMessage(job: FeedbackJob, locale: Locale) {
  const zh = locale === 'zh'
  const reason = typeof job.error === 'string' ? job.error : ''
  if (reason.endsWith('Invalid observation status.')) {
    return zh
      ? '模型没有按要求标明是否观察到目标行为，未生成评分。练习记录和教师评价已保留。'
      : 'The model did not specify whether the target behaviour was observed in the required format. No score was issued. Your work and instructor reviews are saved.'
  }
  if (reason.includes('could not verify complete feedback')) {
    return zh
      ? '系统未能核实这份反馈，未生成评分。你的练习记录和教师评价已保留。'
      : 'The feedback could not be verified. No score was issued. Your practice record and instructor reviews are saved.'
  }
  if (reason.includes('interrupted') || job.status === 'interrupted') {
    return zh
      ? '评阅中断，练习记录已保留。重试可能会再次调用模型。'
      : 'The review was interrupted. Your practice record is saved. Retrying may call the model again.'
  }
  if (/environment unavailable|check model settings/i.test(reason)) {
    return zh
      ? '评阅服务暂时不可用。请先检查模型连接和知识索引。练习记录已保留。'
      : 'The reviewer is unavailable. Check the model connection and knowledge index. Your practice record is saved.'
  }
  return zh
    ? '暂时无法生成反馈。练习记录已保留，可先请教师查看。'
    : 'Feedback could not be generated. Your practice record is saved and an instructor can still review it.'
}

export default function PracticeFeedbackStatus({job, locale, busy, onRetry}: {
  job: FeedbackJob; locale: Locale; busy: boolean; onRetry: () => void
}) {
  const t = (zh: string, en: string) => locale === 'zh' ? zh : en
  const failed = feedbackFailed(job)
  const stale = job.source_current === false
  const pending = ['running', 'pending', 'queued'].includes(job.status || '')
  const minutes = job.started_at && job.status === 'running'
    ? Math.floor((Date.now() - Date.parse(job.started_at)) / 60000) : 0
  const evidence = job.completed_stages?.evidence || 0
  const objectives = job.completed_stages?.objective || 0
  const canRetry = failed && !stale && job.retry_allowed !== false

  return <>
    <div className="learning-heading">
      <h4>{t('AI 练习反馈', 'AI practice feedback')}</h4>
      <span className={failed ? 'job-status feedback-warning' : 'job-status'}>
        {failed ? t('反馈未完成', 'Incomplete') : statusLabel(job.status || 'pending', locale)}
      </span>
    </div>
    {pending && <p>
      {job.status === 'queued'
        ? t('已排队，可以离开页面，稍后回到课程查看。', 'Queued. You can leave and return to the course later.')
        : t('正在核对行为和引文，刷新页面后仍可继续查看。', 'Checking behaviours and citations. You can return after refreshing.')}
      {job.progress?.stage && ' · ' + statusLabel(job.progress.stage, locale)}
      {minutes > 0 && <span aria-live="off"> · {t('本次已用约 ' + minutes + ' 分钟', 'About ' + minutes + ' min elapsed')}</span>}
    </p>}
    {(evidence > 0 || objectives > 0) && pending &&
      <p>{t('已完成证据段', 'Evidence windows complete')} · {evidence} · {t('已完成目标', 'Objectives complete')} · {objectives}</p>}
    {failed && !stale && <div className="feedback-incomplete">
      <p role="alert">{failureMessage(job, locale)}</p>
      {canRetry
        ? <button disabled={busy} onClick={onRetry}>{t('重试未完成的反馈', 'Retry feedback')}</button>
        : <p>{t('本次任务已达到重试上限，请联系教师或管理员。', 'This task has reached the retry limit. Contact your instructor or administrator.')}</p>}
    </div>}
    {stale && <p className="warning-note">{t('这是一份旧记录。练习内容或评阅配置已经变化。', 'This is a previous record. The exercise or review settings have changed.')}</p>}
    {failed && job.job_id && <details className="feedback-job-id">
      <summary>{t('查看反馈任务编号', 'Show feedback task ID')}</summary>
      <code>{job.job_id}</code>
    </details>}
    {!failed && !pending && <p>{t('请对照原话核实 AI 对感受和动机的推测。教师评价独立保留。', 'Check inferences about feelings or motives against the original words. Instructor reviews are recorded separately.')}</p>}
  </>
}
