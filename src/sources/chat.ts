/** Local Chat source: a first-class Source for operators and automated tests that needs no external service, CLI or bot. */
import type { Context } from '@deepseek-ai/cordis'
import { randomUUID } from 'node:crypto'
import { z } from 'zod'
import { key, threadKey, type Trigger } from '../core/index.ts'
import { health, sourceContext } from './host.ts'
import type { ChannelLink, ChannelLinks, SourceKind } from './kind.ts'

export const SOURCE = 'chat'
/** A Chat identifier: a conversation, a message or a sender. Letters and digits first, then letters, digits, `_ . : -`. */
export const ChatIdSchema = z.string().regex(/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,119}$/)
export const ChatConfigSchema = z.object({ maxMessageChars: z.number().int().min(1).max(20000).default(4000) }).strict()
export type ChatConfig = z.infer<typeof ChatConfigSchema>
/** One message submitted from the Chat page or the local management API. */
export interface ChatMessage {
  conversationId: string
  /** A stable id makes a repeated submission idempotent; without one the server generates it. */
  messageId?: string
  /** The root message of the Thread this message belongs to; a message without it starts a new Thread. */
  rootMessageId?: string
  /** The declared identity of the sender; trusted only because the entry is local. */
  sender: string
  text: string
  at?: string
}

/** Trigger id of a Chat message, derived from its message id. */
export const chatTriggerId = (messageId: string): string => key(SOURCE, messageId)
/** Thread id of a Chat conversation's root message; its full key is `chat:<conversation>:<root>`. */
export const chatThreadId = (conversationId: string, rootMessageId: string): string => `${conversationId}:${rootMessageId}`
/** The Trigger of one Chat message: a person's direct request to the agent on the Thread of its conversation and root. */
export function chatTrigger(message: ChatMessage): Trigger {
  const messageId = message.messageId ?? randomUUID()
  const root = message.rootMessageId ?? messageId
  const id = chatThreadId(message.conversationId, root)
  const ref = { source: SOURCE, id }
  return {
    id: chatTriggerId(messageId), source: SOURCE, threads: [ref],
    actor: { source: SOURCE, id: message.sender }, human: true, addressed: 'direct',
    at: message.at ?? new Date().toISOString(), text: message.text,
    channel: { source: SOURCE, thread: threadKey(ref), address: { conversationId: message.conversationId, messageId } },
    meta: { conversationId: message.conversationId, messageId, rootMessageId: root },
  }
}

export const chatKind: SourceKind<ChatConfig> = {
  kind: SOURCE,
  title: { zh: '本地 Chat', en: 'Local Chat' },
  description: { zh: '接收从管理面板和本地 API 直接提交的任务，并把回复放回同一线程。不依赖 GitHub、飞书或任何外部服务，适合试用和自动化测试。', en: 'Receives tasks submitted directly from the management panel and the local API, and places replies in the same Thread. It needs no GitHub, Feishu or external service, which makes it fit for trying the agent and for automated tests.' },
  schema: ChatConfigSchema,
  fields: [
    { key: 'maxMessageChars', type: 'number', advanced: true, min: 1, max: 20000, label: { zh: '单条消息上限 / 字符', en: 'Message limit / characters' } },
  ],
  // Every message is addressed to the agent, so the Source listens to all of them and observes none.
  scope: () => ({ listened: true, observed: false }),
  health: [SOURCE],
  channel: {
    // A local conversation always accepts replies; the receipt itself is the delivered message.
    send: async () => 'sent',
    link: (address: Record<string, string>, _links: ChannelLinks): ChannelLink => ({ url: '', label: { zh: '聊天消息', en: 'Chat message' },
      ...address.messageId ? { triggerId: chatTriggerId(address.messageId) } : {} }),
  },
  // A Thread key of the Chat Source names that Thread.
  find: query => ({ threads: /^chat:[A-Za-z0-9_.:-]+:[A-Za-z0-9_.:-]+$/.test(query.trim()) ? [query.trim()] : [], terms: [] }),
  policy: {
    schema: z.object({ allowed: z.array(z.object({ id: ChatIdSchema, name: z.string().trim().max(100).optional() }).strict()).default([]) }).strict(),
    fields: [
      { key: 'allowed', type: 'rows', label: { zh: '能发起工作的 Chat 身份', en: 'Chat identities that may originate work' },
        hint: { zh: 'Chat 的身份由提交消息的一方声明，只在本机可信。测试配置预置 tester；生产环境请保持 Chat 关闭，或只列出本机操作者。', en: 'A Chat identity is declared by whoever submits the message and is trusted only because the entry is local. The test setup lists tester; in production keep Chat off, or list local operators only.' },
        columns: [{ key: 'id', type: 'text', label: { zh: '身份', en: 'Identity' }, pattern: '[A-Za-z0-9][A-Za-z0-9_.:-]*' },
          { key: 'name', type: 'text', label: { zh: '名字', en: 'Name' }, optional: true }] },
    ],
    explicit: { zh: '名单内的身份提交的每条消息都是明确的请求，不需要 @。', en: 'Every message submitted by an identity on this list is an explicit request; no mention is needed.' },
  },
}

/** Health of the Chat Source: ready while it is enabled, off otherwise. */
const chatHealth = (enabled: boolean) => enabled ? { state: 'ready' as const, detail: 'Receiving messages from the Chat page and the local API' } : health('paused', 'sourceOff')
/** Reports the Chat Source's health from its current configuration. */
export const reportChat = (ctx: Context): void => {
  const source = sourceContext(ctx.orchestrator, chatKind)
  source.report(SOURCE, chatHealth(!!source.config<ChatConfig>(SOURCE)))
}

export const name = 'dsh-superagent-chat'
export const inject = ['orchestrator']
export function apply(ctx: Context): void {
  ctx.effect(() => ctx.orchestrator.sources.register(chatKind), 'chat: source kind')
  // The Source has no polling loop: messages arrive through the management API, which reports its health again on each submission.
  ctx.effect(() => { reportChat(ctx); return () => {} }, 'chat: health')
}
