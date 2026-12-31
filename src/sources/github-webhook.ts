/**
 * GitHub webhook receiver: turns signed GitHub events into the same Triggers the polling loop produces, without waiting for a poll.
 * Polling stays as the fallback: both paths derive the same Trigger ids from the same comment, Issue and pull request ids, so the
 * Engine stores a repeated delivery once. The receiver listens on its own port because GitHub cannot reach the loopback-only
 * management API, and it accepts an event only when its `X-Hub-Signature-256` header matches the configured secret.
 */
import { createHmac, timingSafeEqual } from 'node:crypto'
import { createServer, type IncomingMessage, type Server, type ServerResponse } from 'node:http'
import { z } from 'zod'
import type { Trigger } from '../core/index.ts'
import { sameName } from '../infra/text.ts'
import { CommentSchema, IssueSchema, commentTrigger, issueTrigger, pullTrigger } from './github-trigger.ts'
import type { SourceContext } from './host.ts'

const Envelope = z.looseObject({ repository: z.looseObject({ full_name: z.string() }) })
const Sender = z.looseObject({ login: z.string() })
const Pull = z.looseObject({ number: z.number(), html_url: z.string().nullish(), merged: z.boolean().optional(), closed_at: z.string().optional(),
  user: z.looseObject({ login: z.string() }) })
/** The largest event body accepted; GitHub events are a few kilobytes. */
const MAX_BODY = 1024 * 1024

/** What the receiver needs to know of the deployment and the Source configuration. */
export interface WebhookOptions {
  /** The repository the Source watches, as `owner/name`; events of any other repository are ignored. */
  repository: string
  /** The agent's GitHub login; its own events produce no Trigger. */
  agent: string
  /** Whether new Issues without a mention are received at all. */
  observeIssues: boolean
  /** Whether new pull requests without a mention are received at all. */
  observePulls: boolean
}

/** What one event means to the Source. */
export interface WebhookResult {
  /** The Triggers to hand to the Engine. */
  triggers: Trigger[]
  /** A pull request Thread that closed; the Tickets following it end by the usual rule. */
  closed?: { number: number; outcome: 'merged' | 'closed'; at: string }
  /** The event changed check or head state that the polling loop reads; one polling round runs at once. */
  poll?: boolean
  /** Why an event produced nothing. */
  ignored?: string
}

const nothing = (ignored: string): WebhookResult => ({ triggers: [], ignored })

/**
 * Maps one GitHub event, named by its `X-GitHub-Event` header and carrying its `action` in the body, to the Triggers the polling loop would produce for the same comment, Issue or pull request, to a closed
 * Thread, or to a request for one polling round. Events of another repository, the agent's own events and unsupported actions
 * are ignored and name why.
 */
export function githubWebhook(event: string, payload: unknown, options: WebhookOptions): WebhookResult {
  const envelope = Envelope.safeParse(payload)
  if (!envelope.success) return nothing('malformed payload')
  if (!sameName(envelope.data.repository.full_name, options.repository)) return nothing('another repository')
  const data = envelope.data as Record<string, unknown>
  const action = typeof data.action === 'string' ? data.action : undefined
  const sender = Sender.safeParse(data.sender)
  if (sender.success && sameName(sender.data.login, options.agent)) return nothing("the agent's own event")
  const pull = Pull.safeParse(data.pull_request)
  const pr = pull.success ? pull.data : undefined
  const comment = CommentSchema.safeParse(data.comment)
  switch (event) {
    case 'ping': return nothing('ping')
    case 'issue_comment': {
      if (action !== 'created') return nothing(`issue_comment ${action ?? ''}`.trim())
      const issue = IssueSchema.safeParse(data.issue)
      if (!comment.success || !issue.success) return nothing('malformed payload')
      const isPr = !!issue.data.pull_request
      const trigger = commentTrigger(comment.data, { number: issue.data.number, isPr, url: comment.data.html_url ?? issue.data.html_url ?? undefined },
        'conversation', options.agent)
      return trigger.text ? { triggers: [trigger] } : nothing('empty comment')
    }
    case 'pull_request_review_comment': {
      if (action !== 'created' || !pr || !comment.success) return nothing(`pull_request_review_comment ${action ?? ''}`.trim())
      const trigger = commentTrigger(comment.data, { number: pr.number, isPr: true, url: comment.data.html_url ?? pr.html_url ?? undefined, prAuthor: pr.user.login },
        'inline', options.agent)
      return trigger.text ? { triggers: [trigger] } : nothing('empty comment')
    }
    case 'pull_request_review': {
      // A review lives under `review`; it has the API's comment shape plus `state` and `commit_id`.
      const review = CommentSchema.safeParse(data.review)
      if ((action !== 'submitted' && action !== 'edited') || !pr || !review.success) return nothing(`pull_request_review ${action ?? ''}`.trim())
      const trigger = commentTrigger(review.data, { number: pr.number, isPr: true, url: review.data.html_url ?? pr.html_url ?? undefined, prAuthor: pr.user.login },
        'review', options.agent)
      // A review decision without a body still reaches a worker that waits for that approval, as in the polling loop.
      return { triggers: [trigger] }
    }
    case 'issues': {
      if (action !== 'opened' || !options.observeIssues) return nothing(`issues ${action ?? ''}`.trim())
      // A webhook's Issue object has the API's shape, so the poller's schema reads it.
      const issue = IssueSchema.safeParse(data.issue)
      return issue.success ? { triggers: [issueTrigger(issue.data, options.agent)] } : nothing('malformed payload')
    }
    case 'pull_request': {
      if (!pr) return nothing('malformed payload')
      if (action === 'closed') return { triggers: [], closed: { number: pr.number, outcome: pr.merged ? 'merged' : 'closed', at: pr.closed_at ?? new Date().toISOString() } }
      if (action === 'opened' && options.observePulls) {
        // A pull request object carries the Issue fields the poller's schema requires.
        const opened = IssueSchema.safeParse(data.pull_request)
        return opened.success ? { triggers: [pullTrigger(opened.data, options.agent)] } : nothing('malformed payload')
      }
      // A new head, a reopened or a ready-for-review pull request changes the checks the polling loop reads.
      return action === 'synchronize' || action === 'reopened' || action === 'ready_for_review' ? { triggers: [], poll: true } : nothing(`pull_request ${action ?? ''}`.trim())
    }
    case 'check_run': case 'check_suite': case 'status':
      // Check results reach Tickets through the polling loop, which compares their fingerprint and reports a change once.
      return action === 'completed' ? { triggers: [], poll: true } : nothing(`${event} ${action ?? ''}`.trim())
    default: return nothing(`unsupported event ${event}`)
  }
}

/** True when `header` is the `X-Hub-Signature-256` value of `body` under `secret`, compared in constant time. */
export function verifySignature(secret: string, body: Buffer, header: string | undefined): boolean {
  const expected = `sha256=${createHmac('sha256', secret).update(body).digest('hex')}`
  if (!header || header.length !== expected.length) return false
  return timingSafeEqual(Buffer.from(header), Buffer.from(expected))
}

/** Where the receiver listens and how it authenticates. */
export interface WebhookListener { host: string; port: number; path: string; secret: string }

function reply(res: ServerResponse, status: number, value: unknown): void {
  res.writeHead(status, { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' })
  res.end(JSON.stringify(value))
}

async function readBody(req: IncomingMessage): Promise<Buffer | undefined> {
  const chunks: Buffer[] = []
  let size = 0
  for await (const chunk of req) {
    size += chunk.length
    if (size > MAX_BODY) return undefined
    chunks.push(chunk)
  }
  return Buffer.concat(chunks)
}

/** What the receiver does with a mapped event: hands Triggers to the Engine, closes Threads and runs a polling round. */
export interface WebhookSink {
  receive(trigger: Trigger): unknown
  threadClosed(number: number, outcome: 'merged' | 'closed', at: string): Promise<void> | void
  poll(): Promise<unknown>
  /** Reads the author of a pull request for the metadata of a conversation comment; best effort. */
  pullAuthor(number: number): Promise<string | undefined>
}

/**
 * Starts the receiver. It answers 200 as soon as an event is verified and parsed, then processes it; a processing failure is
 * reported to the `github-webhook` health entry and never changes the answer GitHub already received. Without a secret the
 * receiver refuses every event, so an unintended open port accepts nothing.
 */
export async function serveGithubWebhook(listener: WebhookListener, options: () => WebhookOptions | undefined, sink: WebhookSink,
  report: (health: { state: 'ready' | 'error'; detail: string }) => void, signal: AbortSignal): Promise<Server> {
  const server = createServer((req, res) => {
    void (async () => {
      const path = new URL(req.url ?? '/', 'http://localhost').pathname
      if (path !== listener.path) return reply(res, 404, { error: 'Unknown webhook path' })
      if (req.method !== 'POST') return reply(res, 405, { error: 'POST only' })
      if (!listener.secret) return reply(res, 503, { error: 'The GitHub webhook secret is not configured' })
      const body = await readBody(req)
      if (!body) return reply(res, 413, { error: 'Event body too large' })
      if (!verifySignature(listener.secret, body, req.headers['x-hub-signature-256'] as string | undefined)) return reply(res, 401, { error: 'Bad signature' })
      let payload: unknown
      try { payload = JSON.parse(body.toString('utf8')) } catch { return reply(res, 400, { error: 'The event body is not JSON' }) }
      reply(res, 202, { accepted: true })
      const current = options()
      if (!current) return
      const result = githubWebhook(String(req.headers['x-github-event'] ?? ''), payload, current)
      try {
        for (const trigger of result.triggers) {
          // A conversation comment on a pull request carries its author's login, as the polling loop records it.
          if (trigger.meta.isPr === true && trigger.meta.prAuthor === undefined) {
            const author = await sink.pullAuthor(Number(trigger.meta.number))
            if (author) trigger.meta = { ...trigger.meta, prAuthor: author }
          }
          await sink.receive(trigger)
        }
        if (result.closed) await sink.threadClosed(result.closed.number, result.closed.outcome, result.closed.at)
        if (result.poll) await sink.poll()
        report({ state: 'ready', detail: `Last event: ${result.triggers.length} Trigger(s)${result.ignored ? `, ignored (${result.ignored})` : ''}` })
      } catch (error) {
        report({ state: 'error', detail: `Processing a webhook event failed: ${error instanceof Error ? error.message : String(error)}` })
      }
    })().catch((error: unknown) => reply(res, 500, { error: error instanceof Error ? error.message : String(error) }))
  })
  await new Promise<void>((resolve, reject) => {
    server.once('error', reject)
    server.listen(listener.port, listener.host, () => { server.off('error', reject); resolve() })
  })
  signal.addEventListener('abort', () => { server.close() }, { once: true })
  return server
}

/** Starts the receiver for the GitHub Source plugin from its configuration, or reports it off. */
export async function startGithubWebhook(ctx: SourceContext, config: { webhookHost: string; webhookPort: number; webhookPath: string; webhookSecret: string },
  poll: () => Promise<unknown>, signal: AbortSignal): Promise<Server | undefined> {
  if (!(config.webhookPort > 0)) {
    ctx.report('github-webhook', { state: 'paused', detail: 'Off: no webhook port is set' })
    return undefined
  }
  const server = await serveGithubWebhook({ host: config.webhookHost, port: config.webhookPort, path: config.webhookPath, secret: config.webhookSecret },
    () => {
      const current = ctx.config<{ observeIssues: boolean; observePulls: boolean }>('github')
      return current ? { repository: ctx.deployment.repository, agent: ctx.deployment.github.login, observeIssues: current.observeIssues, observePulls: current.observePulls } : undefined
    },
    { receive: trigger => ctx.receive(trigger), threadClosed: async (number, outcome, at) => ctx.tickets.threadClosed({ source: 'github', id: String(number) }, outcome, at), poll,
      pullAuthor: async number => {
        const pull = await ctx.commands.api(z.looseObject({ user: z.looseObject({ login: z.string() }) }), `pulls/${number}`).catch(() => undefined)
        return pull?.user.login
      } },
    (health) => ctx.report('github-webhook', health), signal)
  ctx.report('github-webhook', { state: 'ready', detail: `Listening on ${config.webhookHost}:${config.webhookPort}${config.webhookPath}` + (config.webhookSecret ? '' : ' (no secret: every event is refused)') })
  return server
}
