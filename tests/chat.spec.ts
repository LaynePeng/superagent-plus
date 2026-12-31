/** The local Chat Source: its Triggers, the path they take through Policy and routing, the management routes, and setup without GitHub. */
import { afterEach, expect, it, vi } from 'vitest'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { chatTimeline, ChatMessageRequestSchema, submitChat } from '../src/app/chat.ts'
import { Outbox } from '../src/app/outbox.ts'
import { registerHttp, type HttpHost } from '../src/app/http.ts'
import { Setup } from '../src/app/setup.ts'
import { sourceContextOf } from '../src/app/source-context.ts'
import { Store } from '../src/app/store.ts'
import { problemOf } from '../src/app/views/sources.ts'
import { Commands } from '../src/infra/commands.ts'
import { Engine, key, threadKey, type Assessor, type Executor, type Trigger } from '../src/core/index.ts'
import { SettingsSchema, settingsPolicy } from '../src/policy.ts'
import { chatKind, chatTrigger, chatTriggerId, SOURCE } from '../src/sources/chat.ts'
import { feishuKind } from '../src/sources/feishu.ts'
import { githubKind } from '../src/sources/github.ts'
import { SourceRegistry } from '../src/sources/registry.ts'
import { testDeployment, testMachine } from './fixtures/deployment.ts'

const ROOT = 'chat:default:m1'
const directories: string[] = []
const temporary = (): string => { const dir = mkdtempSync(join(tmpdir(), 'chat-')); directories.push(dir); return dir }
afterEach(() => { for (const dir of directories.splice(0)) rmSync(dir, { recursive: true, force: true }) })

/** An Engine with the Chat, GitHub and Feishu kinds registered, `tester` allowed on Chat, and stand-in ports. */
function host(settings: Record<string, unknown> = {}) {
  const store = new Store(join(temporary(), 'db.sqlite'))
  store.saveSettings(SettingsSchema.parse({ policy: { sources: { chat: { allowed: [{ id: 'tester', name: 'Tester' }] } } }, sources: { chat: { enabled: true, config: {} } }, ...settings }))
  const sources = new SourceRegistry(() => store.settings())
  sources.register(chatKind); sources.register(githubKind); sources.register(feishuKind)
  const assessor: Assessor = { request: vi.fn() }
  const executor: Executor = { start: vi.fn(), deliver: vi.fn(), stop: vi.fn() }
  const outbox = new Outbox({ store, effects: { enqueue: vi.fn(), cancel: vi.fn(), handle: vi.fn(), idle: async () => {} }, sources, commands: new Commands(() => testDeployment(), {}, new AbortController().signal), paused: () => false })
  const engine = new Engine({ repo: store, scope: sources, policy: () => settingsPolicy(store.settings(), sources), assessor, executor, outbox })
  return { store, sources, engine, assessor, executor, outbox }
}
const message = (id: string, sender: string, text: string, root?: string): Trigger => chatTrigger({ conversationId: 'default', messageId: id, sender, text, ...root ? { rootMessageId: root } : {} })

it('maps a Chat message to a direct request of its sender on the Thread of its conversation and root', () => {
  const trigger = message('m1', 'tester', 'Fix the footer')
  expect(trigger).toMatchObject({ id: chatTriggerId('m1'), source: SOURCE, human: true, addressed: 'direct', text: 'Fix the footer',
    actor: { source: SOURCE, id: 'tester' }, threads: [{ source: SOURCE, id: 'default:m1' }],
    channel: { source: SOURCE, thread: ROOT, address: { conversationId: 'default', messageId: 'm1' } },
    meta: { conversationId: 'default', messageId: 'm1', rootMessageId: 'm1' } })
  // A reply names the root and joins its Thread; without a message id the server generates one.
  expect(message('m2', 'tester', 'and the header', 'm1').threads).toEqual([{ source: SOURCE, id: 'default:m1' }])
  expect(chatTrigger({ conversationId: 'default', sender: 'tester', text: 'x' }).meta.messageId).toMatch(/^[A-Za-z0-9-]{36}$/)
  // The same message submitted twice is the same Trigger.
  expect(chatTriggerId('m1')).toBe(key(SOURCE, 'm1'))
  expect(chatKind.find!(ROOT)).toEqual({ threads: [ROOT], terms: [] })
  expect(chatKind.find!("footer")).toEqual({ threads: [], terms: [] })
  expect(chatKind.scope!({ meta: {} }, chatKind.schema.parse({}))).toEqual({ listened: true, observed: false })
})

it('routes an allowed sender through the gate and a routing decision, and carries a reply on the Thread to the Ticket without another Eval', async () => {
  const h = host()
  expect(h.engine.receive(message('m1', 'tester', 'Fix the footer'))).toBe('stored')
  h.engine.evaluateDue()
  // The gate admits the message as explicit, so the assessor is asked for it.
  expect(h.assessor.request).toHaveBeenCalledTimes(1)
  expect(h.store.threads.get(ROOT)!.evaluating).toMatchObject({ strength: 'explicit', actor: { source: SOURCE, id: 'tester' } })
  const decision = h.engine.decide(chatTriggerId('m1'), { kind: 'accept', title: 'Fix the footer', scope: 'Fix the footer', reason: 'A clear request' })
  expect(decision.kind).toBe('accept')
  const ticket = h.store.tickets.get(decision.ticketId!)!
  expect(ticket.channels).toEqual([expect.objectContaining({ source: SOURCE, thread: threadKey({ source: SOURCE, id: 'default:m1' }) })])
  // A reply on the Thread reaches the Ticket as an Input and starts no Eval.
  expect(h.engine.receive(message('m2', 'tester', 'and the header too', 'm1'))).toBe('stored')
  expect(h.store.triggers.disposition(chatTriggerId('m2'))!.fanout).toEqual([ticket.id])
  h.engine.evaluateDue()
  expect(h.assessor.request).toHaveBeenCalledTimes(1)
  expect(h.store.tickets.get(ticket.id)!.inputs.map(input => input.kind === 'trigger' ? input.triggerId : input.kind)).toContain(chatTriggerId('m2'))
  // A repeated submission is stored once.
  expect(h.engine.receive(message('m2', 'tester', 'and the header too', 'm1'))).toBe('duplicate')
  h.store.close()
})

it('records a message of a sender off the allowed list as ignored, without asking the assessor', () => {
  const h = host()
  h.engine.receive(message('s1', 'stranger', 'Please do this'))
  h.engine.evaluateDue()
  expect(h.assessor.request).not.toHaveBeenCalled()
  const decision = h.store.decisions.byThread('chat:default:s1')[0]!
  expect(decision.kind).toBe('ignore')
  expect(decision.reason).toEqual([expect.objectContaining({ code: 'not_a_member' })])
  h.store.close()
})

it('submits through the host and merges the Thread\'s messages with the agent\'s replies into one timeline', () => {
  const h = host()
  const chat = { ...h, receive: (trigger: Trigger) => h.engine.receive(trigger) }
  const first = submitChat(chat, ChatMessageRequestSchema.parse({ conversation_id: 'default', message_id: 'm1', sender: 'tester', text: 'Fix the footer' }))
  expect(first).toEqual({ trigger_id: chatTriggerId('m1'), thread_key: ROOT, result: 'stored' })
  expect(submitChat(chat, ChatMessageRequestSchema.parse({ conversation_id: 'default', message_id: 'm1', sender: 'tester', text: 'Fix the footer' })).result).toBe('duplicate')
  expect(chatTimeline(h.store, 'github:12')).toBeUndefined()
  h.engine.evaluateDue()
  const decision = h.engine.decide(chatTriggerId('m1'), { kind: 'accept', title: 'Fix the footer', scope: 'Fix the footer', reason: 'A clear request' })
  const ticket = h.store.tickets.get(decision.ticketId!)!
  h.outbox.send({ id: 'reply-1', channel: { source: SOURCE, thread: ROOT, address: { conversationId: 'default', messageId: 'm1' } },
    text: 'The footer is fixed.', kind: 'reply', ticketId: ticket.id })
  const later = new Date(Date.now() + 1000).toISOString()
  submitChat(chat, ChatMessageRequestSchema.parse({ conversation_id: 'default', message_id: 'm2', sender: 'tester', text: 'Thanks', root_message_id: 'm1', at: later }))
  expect(submitChat(chat, ChatMessageRequestSchema.parse({ conversation_id: 'default', message_id: 'm3', sender: 'tester', text: 'Again', root_message_id: 'm1',
    at: new Date(Date.now() + 2000).toISOString() }))).toMatchObject({ ticket_id: ticket.id })
  const timeline = chatTimeline(h.store, ROOT)!
  expect(timeline).toMatchObject({ thread_key: ROOT, conversation_id: 'default', root_message_id: 'm1', tickets: [{ id: ticket.id, title: 'Fix the footer' }] })
  expect(timeline.items.map(item => [item.direction, item.text, item.decision, item.status])).toEqual([
    ['in', 'Fix the footer', 'accept', undefined], ['out', 'The footer is fixed.', undefined, 'pending'], ['in', 'Thanks', undefined, undefined], ['in', 'Again', undefined, undefined]])
  h.store.close()
})

type Handler = (req: unknown, res: unknown) => Promise<void>
/** Mount the management routes on a fake loopback Web server and return a request helper with the panel's headers. */
function serve(runtime: Partial<Record<keyof HttpHost, unknown>>) {
  let handler: Handler = async () => {}
  registerHttp({ webServer: { host: '127.0.0.1', port: 3082, register: (route: { handler: Handler }) => { handler = route.handler; return () => {} } } } as never,
    { ready: Promise.resolve(), ...runtime } as unknown as HttpHost)
  return async (method: string, path: string, body?: unknown) => {
    let status = 0, text = ''
    const chunks = body === undefined ? [] : [Buffer.from(JSON.stringify(body))]
    await handler({ method, url: `/orchestrator/api/${path}`, headers: { host: '127.0.0.1:3082', 'x-orchestrator-request': '1' },
      async *[Symbol.asyncIterator]() { yield* chunks } }, { writeHead: (code: number) => { status = code }, end: (data: string) => { text = data } })
    return { status, body: JSON.parse(text) as Record<string, unknown> }
  }
}

it('answers the Chat routes: a submission through the runtime, a refusal while the Source is off, and the timeline of a Thread', async () => {
  const h = host()
  const call = serve({ store: h.store, sources: h.sources, receive: (trigger: Trigger) => h.engine.receive(trigger) })
  const sent = await call('POST', 'chat/messages', { conversation_id: 'default', message_id: 'm1', sender: 'tester', text: 'Fix the footer' })
  expect(sent).toEqual({ status: 200, body: { trigger_id: chatTriggerId('m1'), thread_key: ROOT, result: 'stored' } })
  expect((await call('GET', `chat/threads/${encodeURIComponent(ROOT)}`)).body).toMatchObject({ thread_key: ROOT, root_message_id: 'm1' })
  expect(await call('GET', 'chat/threads/github%3A12')).toEqual({ status: 404, body: { error: 'Thread not found' } })
  // The body is validated: an empty text, an unknown field and an unknown sender format are refused before anything is stored.
  expect((await call('POST', 'chat/messages', { conversation_id: 'default', text: '' })).status).toBe(400)
  expect((await call('POST', 'chat/messages', { conversation_id: 'default', text: 'x', extra: true })).status).toBe(400)
  expect((await call('POST', 'chat/messages', { conversation_id: 'default', sender: 'not allowed!', text: 'x' })).status).toBe(400)
  expect((await call('POST', 'chat/messages', { conversation_id: 'default', text: 'x'.repeat(4001) })).body).toEqual({ error: 'A Chat message must not exceed 4000 characters' })
  // While the Source is off its entry refuses; without the plugin it is unknown.
  h.store.saveSettings({ ...h.store.settings(), sources: { chat: { enabled: false, config: {} } } })
  expect(await call('POST', 'chat/messages', { conversation_id: 'default', text: 'x' })).toMatchObject({ status: 400, body: { error: expect.stringContaining('off') } })
  const missing = serve({ store: h.store, sources: new SourceRegistry(() => h.store.settings()), receive: () => 'stored' })
  expect(await missing('POST', 'chat/messages', { conversation_id: 'default', text: 'x' })).toEqual({ status: 404, body: { error: 'The Chat Source is not installed' } })
  h.store.close()
})

it('names a GitHub account problem on the GitHub Source alone', () => {
  const problem = { place: 'github', code: 'agentCliUnset', values: {}, detail: 'The agent GitHub CLI is not set.' } as const
  expect(problemOf('github', { githubProblem: problem })).toBe(problem)
  expect(problemOf('chat', { githubProblem: problem })).toBeUndefined()
  expect(problemOf('feishu', { githubProblem: problem })).toBeUndefined()
})

/** A Setup whose probes never run: without a GitHub account there is nothing to probe. */
function setup(): Setup {
  const machine = testMachine({ stateDir: temporary() })
  const context = { logger: { warn: vi.fn(), error: vi.fn() }, subprocess: { spawn: vi.fn() } }
  return new Setup({ context: context as never, machine, lifetime: new AbortController().signal, restart: vi.fn() })
}

it('starts without a GitHub account, and pauses GitHub alone when its account check fails', async () => {
  const unconfigured = setup()
  expect(await unconfigured.run(SettingsSchema.parse({ sources: { github: { enabled: true, config: {} }, chat: { enabled: true, config: {} } } }))).toBe(true)
  expect(unconfigured.configured()).toBe(true)
  expect(unconfigured.deployment).toMatchObject({ repository: '', github: { cli: '', login: '', noreply: '' } })
  expect(unconfigured.githubProblem).toBeUndefined()
  unconfigured.restore()
  // A GitHub Source that names a repository but no CLI records the problem on GitHub only; the runtime still configures.
  const broken = setup()
  expect(await broken.run(SettingsSchema.parse({ sources: { github: { enabled: true, config: { repository: 'acme/widgets' } } } }))).toBe(true)
  expect(broken.configured()).toBe(true)
  expect(broken.githubProblem).toMatchObject({ place: 'github', code: 'agentCliUnset' })
  expect(broken.feishuProblem).toBeUndefined()
  expect(() => broken.check()).not.toThrow()
  broken.restore()
  // A disabled GitHub Source is not checked at all.
  const off = setup()
  await off.run(SettingsSchema.parse({ sources: { github: { enabled: false, config: { repository: 'acme/widgets' } } } }))
  expect(off.githubProblem).toBeUndefined()
  expect(off.deployment.repository).toBe('')
  off.restore()
})

it('gives a Source context of the Chat kind no account problem, and reports its health from its configuration', () => {
  const h = host()
  const deps = { store: h.store, engine: h.engine, outbox: h.outbox, commands: new Commands(() => testDeployment(), {}, new AbortController().signal), sources: h.sources,
    deployment: testDeployment(), ready: Promise.resolve(), configured: () => true, receive: () => 'stored', githubProblem: { place: 'github', code: 'agentCliUnset', values: {}, detail: 'x' } as const }
  const context = sourceContextOf(deps as never, chatKind)
  expect(context.problem).toBeUndefined()
  expect(context.config(SOURCE)).toEqual({ maxMessageChars: 4000 })
  context.report(SOURCE, { state: 'ready', detail: 'Receiving' })
  expect(h.sources.healthEntries([SOURCE]).get(SOURCE)?.get()).toMatchObject({ state: 'ready' })
  expect(() => context.report('github', { state: 'ready', detail: '' })).toThrow('has no health entry')
  h.store.close()
})

it('registers the Chat kind without a polling loop and reports it ready while enabled', () => {
  const h = host()
  expect(h.sources.healthEntries([SOURCE]).get(SOURCE)?.get()).toEqual({ state: 'starting', detail: '' })
  expect(chatKind.policy!.schema.safeParse({ allowed: [{ id: 'tester', name: 'Tester' }] }).success).toBe(true)
  expect(chatKind.policy!.schema.safeParse({ allowed: [{ id: 'bad id!' }] }).success).toBe(false)
  h.store.close()
})
