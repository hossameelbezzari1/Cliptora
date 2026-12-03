/* Legacy provider jobs are intentionally not executed by Browser Agent 2.2.
 * The backend migrates current workflows to native browser_command messages.
 * Keeping this bounded responder lets an older queued job fail explicitly
 * without reintroducing website-specific URLs, selectors, or operations. */
export class JobExecutor {
  constructor(events, bridge) { this.events = events; this.bridge = bridge }
  async execute(job) {
    if (!job || typeof job.job_id !== 'string') throw new Error('Invalid legacy Browser Bridge job')
    const error = 'Legacy platform jobs require migration to native CLIPTORA browser commands'
    this.bridge.send({ type: 'job_result', job_id: job.job_id, status: 'failed', error, result: { code: 'unsupported_operation' } })
    await this.events.emit('legacy_job_rejected', { job_id: job.job_id })
    return { failed: true, status: 'failed', error, result: { code: 'unsupported_operation' } }
  }
}
