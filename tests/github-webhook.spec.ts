/** The GitHub webhook receiver: event mapping, signature verification, and the HTTP entry that feeds the Engine. */
import { createHmac } from 'node:crypto'
import { afterEach, expect, it, vi } from 'vitest'
import type { Trigger } from '../src/core/index.ts'
import { commentTrigger, issueTrigger, pullTrigger } from '../src/sources/github-trigger.ts'
import { githubWebhook, serveGithubWebhook, verifySignature, type WebhookOptions } from '../src/sources/github-webhook.ts'

const options: WebhookOptions = { repository: 'acme/widgets', agent: 'agent-bot', observeIssues: true, observePulls: false }
const repository = { full_name: 'acme/widgets' }
const comment = { id: 5, body: 'The footer is off', user: { login: 'carol' }, html_url: 'https://github.com/acme/widgets/issues/7#issuecomment-5',
  created_at: '2026-09-09T00:00:00Z', updated_at: '2026-09-09T00:00:00Z' }
const issue = { id: 99, number: 7, title: 'Fix the footer', body: '', state: 'open', user: { login: 'carol' }, html_url: 'https://github.com/acme/widgets/issues/7', created_at: '2026-09-09T00:00:00Z' }
const pull = { id: 99, number: 7, title: 'Fix the footer', body: '', state: 'open', user: { login: 'carol' }, html_url: 'https://github.com/acme/widgets/pull/7', created_at: '2026-09-09T00:00:00Z' }
const pullRequest = { number: 7, html_url: 'https://github.com/acme/widgets/pull/7', user: { login: 'carol' } }
const servers: { close(): void }[] = []
afterEach(() => { for (const server of servers.splice(0)) server.close() })

it('turns a comment event into the same Trigger the polling loop produces, and ignores what it should', () => {
  const payload = { repository, sender: { login: 'carol' }, action: 'created', comment, issue }
  const result = githubWebhook('issue_comment', payload, options)
  expect(result.triggers).toHaveLength(1)
  const expected = commentTrigger(comment, { number: 7, isPr: false, url: comment.html_url }, 'conversation', 'agent-bot')
  expect(result.triggers[0]!.id).toBe(expected.id)
  // A comment the poller already stored produces the same id, so the Engine stores the webhook copy once more as a duplicate.
  expect(githubWebhook('issue_comment', { ...payload, action: 'edited' }, options)).toMatchObject({ triggers: [], ignored: 'issue_comment edited' })
  expect(githubWebhook('issue_comment', { ...payload, repository: { full_name: 'other/widgets' } }, options)).toMatchObject({ triggers: [], ignored: 'another repository' })
  expect(githubWebhook('issue_comment', { ...payload, sender: { login: 'agent-bot' }, comment: { ...comment, user: { login: 'agent-bot' } } }, options))
    .toMatchObject({ triggers: [], ignored: "the agent's own event" })
  expect(githubWebhook('issue_comment', { repository: 'acme/widgets' }, options)).toMatchObject({ triggers: [], ignored: 'malformed payload' })
  expect(githubWebhook('ping', { repository, zen: 'Keep it simple.' }, options)).toMatchObject({ triggers: [], ignored: 'ping' })
  expect(githubWebhook('star', { action: 'created', repository }, options)).toMatchObject({ triggers: [], ignored: 'unsupported event star' })
})

it('maps reviews, inline comments, opened Issues and pull requests, closed pull requests and check results', () => {
  const review = { id: 11, body: '', user: { login: 'dave' }, state: 'approved', submitted_at: '2026-09-10T00:00:00Z', html_url: 'https://github.com/acme/widgets/pull/7#pullrequestreview-11' }
  const reviewed = githubWebhook('pull_request_review', { action: 'submitted', repository, sender: { login: 'dave' }, review, pull_request: pullRequest }, options)
  expect(reviewed.triggers[0]!.id).toBe(commentTrigger(review, { number: 7, isPr: true, url: review.html_url, prAuthor: 'carol' }, 'review', 'agent-bot').id)
  const inline = { id: 12, body: 'Here', user: { login: 'dave' }, path: 'src/a.ts', line: 3, html_url: 'https://github.com/acme/widgets/pull/7#discussion_r12', created_at: '2026-09-10T00:00:00Z' }
  expect(githubWebhook('pull_request_review_comment', { action: 'created', repository, sender: { login: 'dave' }, comment: inline, pull_request: pullRequest }, options).triggers[0]!.id)
    .toBe(commentTrigger(inline, { number: 7, isPr: true, url: inline.html_url, prAuthor: 'carol' }, 'inline', 'agent-bot').id)
  expect(githubWebhook('issues', { action: 'opened', repository, sender: { login: 'carol' }, issue }, options).triggers[0]!.id).toBe(issueTrigger(issue, 'agent-bot').id)
  // The observe switches apply as in the polling loop: an Issue stream that is off receives nothing.
  expect(githubWebhook('issues', { action: 'opened', repository, issue }, { ...options, observeIssues: false }).triggers).toEqual([])
  expect(githubWebhook('pull_request', { action: 'opened', repository, sender: { login: 'carol' }, pull_request: pull }, { ...options, observePulls: true }).triggers[0]!.id)
    .toBe(pullTrigger(pull, 'agent-bot').id)
  expect(githubWebhook('pull_request', { action: 'closed', repository, pull_request: { ...pullRequest, merged: true, closed_at: '2026-09-11T00:00:00Z' } }, options))
    .toEqual({ triggers: [], closed: { number: 7, outcome: 'merged', at: '2026-09-11T00:00:00Z' } })
  expect(githubWebhook('pull_request', { action: 'closed', repository, pull_request: { ...pullRequest, merged: false } }, options).closed).toMatchObject({ outcome: 'closed' })
  expect(githubWebhook('pull_request', { action: 'synchronize', repository, pull_request: pullRequest }, options)).toEqual({ triggers: [], poll: true })
  expect(githubWebhook('check_suite', { action: 'completed', repository }, options)).toEqual({ triggers: [], poll: true })
  expect(githubWebhook('check_suite', { action: 'started', repository }, options)).not.toHaveProperty('poll')
})

it('verifies the signature of a raw body in constant time', () => {
  const body = Buffer.from('{"repository":{"full_name":"acme/widgets"}}')
  const signature = `sha256=${createHmac('sha256', 's3cret').update(body).digest('hex')}`
  expect(verifySignature('s3cret', body, signature)).toBe(true)
  expect(verifySignature('other', body, signature)).toBe(false)
  expect(verifySignature('s3cret', Buffer.from('{"a":1}'), signature)).toBe(false)
  expect(verifySignature('s3cret', body, undefined)).toBe(false)
  expect(verifySignature('s3cret', body, 'sha1=abc')).toBe(false)
})

/** Start a receiver on an ephemeral port with a recording sink, and return a request helper that signs the body. */
async function listen(secret = 's3cret', current: () => WebhookOptions | undefined = () => options) {
  const sink = { receive: vi.fn(async (_trigger: Trigger) => 'stored'), threadClosed: vi.fn(async () => {}), poll: vi.fn(async () => {}), pullAuthor: vi.fn(async () => 'carol') }
  const report = vi.fn()
  const server = await serveGithubWebhook({ host: '127.0.0.1', port: 0, path: '/hook', secret }, current, sink, report, new AbortController().signal)
  servers.push(server)
  const post = async (path: string, body: unknown, headers: Record<string, string> = {}) => {
    const raw = Buffer.from(JSON.stringify(body))
    const signature = `sha256=${createHmac('sha256', secret).update(raw).digest('hex')}`
    const response = await fetch(`http://127.0.0.1:${(server.address() as { port: number }).port}${path}`, { method: 'POST', body: raw,
      // Every request names its event; a test that needs another one passes its own header.
      headers: { 'content-type': 'application/json', 'x-hub-signature-256': signature, 'x-github-event': 'issue_comment', ...headers } })
    return { status: response.status, body: await response.json() as Record<string, unknown> }
  }
  return { post, sink, report }
}

it('accepts a signed event, hands its Trigger to the Engine and answers before the work is done', async () => {
  const { post, sink, report } = await listen()
  const response = await post('/hook', { repository, sender: { login: 'carol' }, action: 'created', comment, issue })
  expect(response).toEqual({ status: 202, body: { accepted: true } })
  await vi.waitFor(() => expect(sink.receive).toHaveBeenCalledTimes(1))
  expect(sink.receive.mock.calls[0]![0]).toMatchObject({ id: commentTrigger(comment, { number: 7, isPr: false, url: comment.html_url }, 'conversation', 'agent-bot').id, source: 'github' })
  await vi.waitFor(() => expect(report).toHaveBeenCalledWith({ state: 'ready', detail: expect.stringContaining('1 Trigger') }))
  // A closed pull request ends the Threads' Tickets; a check result runs one polling round.
  expect((await post('/hook', { action: 'closed', repository, pull_request: { ...pullRequest, merged: true, closed_at: '2026-09-11T00:00:00Z' } }, { 'x-github-event': 'pull_request' })).status).toBe(202)
  await vi.waitFor(() => expect(sink.threadClosed).toHaveBeenCalledWith(7, 'merged', '2026-09-11T00:00:00Z'))
  expect((await post('/hook', { action: 'completed', repository }, { 'x-github-event': 'check_suite' })).status).toBe(202)
  await vi.waitFor(() => expect(sink.poll).toHaveBeenCalledTimes(1))
})

it('refuses an unsigned event, an unknown path, and every event while no secret is configured', async () => {
  const { post, sink } = await listen()
  const body = { repository, comment, issue }
  const signature = `sha256=${createHmac('sha256', 'wrong').update(JSON.stringify(body)).digest('hex')}`
  expect(await post('/hook', body, { 'x-hub-signature-256': signature })).toMatchObject({ status: 401 })
  expect(await post('/hook', body, { 'x-hub-signature-256': undefined } as never)).toMatchObject({ status: 401 })
  expect(await post('/other', body)).toMatchObject({ status: 404 })
  expect(sink.receive).not.toHaveBeenCalled()
  const open = await listen('')
  expect(await open.post('/hook', body)).toMatchObject({ status: 503 })
  expect(open.sink.receive).not.toHaveBeenCalled()
})

it('processes nothing while the Source is disabled, and reports a processing failure without changing the answer', async () => {
  const { post, sink } = await listen('s3cret', () => undefined)
  expect((await post('/hook', { action: 'created', repository, comment, issue })).status).toBe(202)
  await new Promise(resolve => setTimeout(resolve, 20))
  expect(sink.receive).not.toHaveBeenCalled()
  const failing = await listen()
  failing.sink.receive.mockRejectedValueOnce(new Error('disk full'))
  expect((await failing.post('/hook', { action: 'created', repository, comment, issue })).status).toBe(202)
  await vi.waitFor(() => expect(failing.report).toHaveBeenCalledWith({ state: 'error', detail: expect.stringContaining('disk full') }))
})
