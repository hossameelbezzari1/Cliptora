import { JobExecutor } from './JobExecutor.js'

export class JobQueue {
  constructor(events) {
    this.events = events; this.bridge = null; this.running = new Map(); this.paused = false
  }
  setBridge(bridge) { this.bridge = bridge; this.executor = new JobExecutor(this.events, bridge); this.restore() }
  async jobs() { const value = await chrome.storage.local.get(['bridgeJobs']); return Array.isArray(value.bridgeJobs) ? value.bridgeJobs : [] }
  async save(jobs) { await chrome.storage.local.set({ bridgeJobs: jobs.slice(-200), pendingJobs: jobs.filter(item => item.state === 'queued').length }) }
  async restore() {
    const value = await chrome.storage.local.get(['paused'])
    this.paused = value.paused === true
    const jobs = await this.jobs()
    let changed = false
    for (const job of jobs) {
      if (['running', 'switching_account', 'verifying_account', 'uploading', 'processing'].includes(job.state)) {
        job.state = 'queued'
        job.recovered_at = new Date().toISOString()
        changed = true
      }
    }
    if (changed) await this.save(jobs)
    if (!this.paused) await this.pump()
  }
  async enqueue(job) {
    const jobs = await this.jobs()
    const index = jobs.findIndex(item => item.job_id === job.job_id)
    if (index >= 0 && ['queued', 'running', 'switching_account', 'verifying_account', 'uploading', 'processing', 'login_required', 'awaiting_user_action', 'completed', 'failed', 'cancelled'].includes(jobs[index].state)) {
      if (['completed', 'failed', 'cancelled'].includes(jobs[index].state)) await this.replayResults()
      return
    }
    const record = { ...job, state: 'queued', received_at: new Date().toISOString() }
    if (index >= 0) jobs[index] = record; else jobs.push(record)
    await this.save(jobs); await this.events.emit('job_queued', { job_id: job.job_id, provider: job.provider })
    await this.pump()
  }
  async pump() {
    if (this.paused || !this.executor) return
    const jobs = await this.jobs()
    for (const job of jobs) {
      if (job.state !== 'queued' || this.running.has(job.provider)) continue
      const controller = new AbortController()
      this.running.set(job.provider, { job, controller })
      job.state = 'running'; await this.save(jobs); await chrome.storage.local.set({ runningJob: job })
      this.executor.execute(job, controller.signal).then(async outcome => {
        const latest = await this.jobs(); const row = latest.find(item => item.job_id === job.job_id)
        if (row) {
          row.state = controller.signal.aborted ? 'cancelled' : outcome?.paused || (outcome?.failed ? (outcome.status || 'failed') : 'completed')
          row.result = outcome?.result || null
          row.error = outcome?.error || null
          if (['completed', 'failed', 'cancelled'].includes(row.state)) row.result_acknowledged = false
        }
        this.running.delete(job.provider); await this.save(latest); await chrome.storage.local.remove(['runningJob']); await this.pump()
      }).catch(async error => {
        await this.events.emit('queue_error', { job_id: job.job_id, error: String(error?.message || error) })
        this.running.delete(job.provider); await this.pump()
      })
    }
  }
  async cancel(jobId) {
    for (const entry of this.running.values()) if (entry.job.job_id === jobId) entry.controller.abort()
    const jobs = await this.jobs(); const item = jobs.find(job => job.job_id === jobId)
    if (item) item.state = 'cancelled'; await this.save(jobs)
  }
  async cancelCurrent() { for (const entry of this.running.values()) entry.controller.abort() }
  async acknowledge(jobId) {
    const jobs = await this.jobs()
    const job = jobs.find(item => item.job_id === jobId)
    if (job) {
      job.result_acknowledged = true
      await this.save(jobs)
    }
  }
  async replayResults() {
    const jobs = await this.jobs()
    for (const job of jobs) {
      if (!['completed', 'failed', 'cancelled'].includes(job.state) || job.result_acknowledged) continue
      this.bridge?.send({
        type: 'job_result', job_id: job.job_id, status: job.state,
        result: job.result || {}, error: job.error || '',
      })
    }
  }
  async pause() { this.paused = true; await chrome.storage.local.set({ paused: true }) }
  async resume() {
    this.paused = false
    const jobs = await this.jobs()
    for (const job of jobs) {
      if (['login_required', 'awaiting_user_action'].includes(job.state)) job.state = 'queued'
    }
    await chrome.storage.local.set({ paused: false })
    await this.save(jobs)
    await this.pump()
  }
}

