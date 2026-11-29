import { SessionManager } from './SessionManager.js'

const ALLOWED = {
  youtube: new Set(['discover_accounts','verify_account','open_account','upload_video','get_my_videos','get_video','search_videos','update_video','delete_video','update_thumbnail','set_visibility','get_comments','create_comment','reply_comment','update_comment','delete_comment','moderate_comment','react_comment','like_video']),
  tiktok: new Set(['discover_accounts','verify_account','open_account','upload_video','get_my_videos','get_video','search_videos','get_comments','reply_comment','delete_comment']),
  instagram: new Set(['discover_accounts','verify_account','open_account','upload_reel','upload_photo','upload_carousel','upload_story','get_my_media','get_media','get_comments','reply_comment','delete_comment','get_account','get_insights']),
  facebook: new Set(['discover_accounts','verify_account','open_account','get_pages','create_post','upload_video','upload_reel','upload_photo','get_posts','get_comments','reply_comment','delete_comment','get_post','update_post','delete_post']),
}

export class JobExecutor {
  constructor(events, bridge) {
    this.events = events; this.bridge = bridge; this.sessions = new SessionManager(events)
  }

  validate(job) {
    if (!job || typeof job.job_id !== 'string' || !ALLOWED[job.provider]?.has(job.operation)) {
      throw new Error('Unsupported or invalid Browser Bridge job')
    }
    if (!job.parameters || typeof job.parameters !== 'object' || Array.isArray(job.parameters)) {
      throw new Error('Invalid Browser Bridge parameters')
    }
    const domains = Array.isArray(job.allowed_domains) ? job.allowed_domains : []
    if (!domains.length || domains.some(domain => typeof domain !== 'string')) {
      throw new Error('Missing platform domain allowlist')
    }
  }

  async execute(job, signal) {
    this.validate(job)
    const progress = (state, value, message) => this.bridge.send({
      type: 'job_progress', job_id: job.job_id, state, progress: value, message,
    })
    const log = (level, message) => this.bridge.send({ type: 'job_log', job_id: job.job_id, level, message })
    try {
      if (job.operation === 'discover_accounts') {
        const accounts = await this.sessions.discover(job.provider)
        this.bridge.send({ type: 'accounts', provider: job.provider, accounts })
        this.bridge.send({ type: 'job_result', job_id: job.job_id, status: 'completed', result: { accounts, count: accounts.length } })
        return { completed: true, result: { accounts, count: accounts.length } }
      }
      progress('verifying_account', 5, 'Verifying requested account')
      const provider = await this.sessions.prepare(job.provider, job.account)
      if (signal.aborted) throw Object.assign(new Error('Cancelled'), { code: 'cancelled' })
      progress('running', 15, 'Account verified')
      const result = await provider.execute(job.operation, job.parameters, {
        signal, progress, log, allowedDomains: job.allowed_domains,
        serverAddress: (await chrome.storage.local.get(['serverAddress'])).serverAddress,
      })
      this.bridge.send({ type: 'job_result', job_id: job.job_id, status: 'completed', result })
      return { completed: true, result }
    } catch (error) {
      const code = error?.code || (signal.aborted ? 'cancelled' : 'failed')
      if (code === 'login_required' || code === 'awaiting_user_action') {
        progress(code, 15, String(error.message || code))
        log('warning', String(error.message || code))
        return { paused: code }
      }
      const failure = {
        type: 'job_result', job_id: job.job_id,
        status: code === 'cancelled' ? 'cancelled' : 'failed',
        error: String(error?.message || error), result: { code },
      }
      this.bridge.send(failure)
      return { failed: true, status: failure.status, error: failure.error, result: failure.result }
    }
  }
}

