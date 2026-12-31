/** Chat management operations over the local Chat Source: message submission and the timeline of one Thread. */
import { z } from 'zod'
import { liveTicket, threadKey, type DecisionKind, type Trigger } from '../core/index.ts'
import { ChatIdSchema, chatTrigger, SOURCE } from '../sources/chat.ts'
import type { Receipt, Store } from './store.ts'

/** The body of a message submission; `at` is optional and mainly for tests and imports. */
export const ChatMessageRequestSchema = z.object({
  conversation_id: ChatIdSchema.describe('The conversation the message belongs to; any stable name, such as "default".'),
  message_id: ChatIdSchema.optional().describe('A stable id of the message. A repeated submission with the same id is stored once.'),
  root_message_id: ChatIdSchema.optional().describe('The root message of the Thread this message replies to. Without it the message starts a new Thread.'),
  sender: ChatIdSchema.default('operator').describe('The declared identity of the sender, which the Policy\'s allowed list checks.'),
  text: z.string().min(1).describe('The request, as plain text.'),
  at: z.string().optional(),
}).strict()
/** What a client sends: `sender` is optional and defaults to the local operator. */
export type ChatMessageRequest = z.input<typeof ChatMessageRequestSchema>
/** How Intake recorded a submission: stored, already stored before, or filtered by its Source. */
export type ChatReceiveResult = 'stored' | 'duplicate' | 'filtered'
export interface ChatMessageResponse { trigger_id: string; thread_key: string; result: ChatReceiveResult; ticket_id?: string }

/** Host dependencies of the Chat operations. */
export interface ChatHost {
  readonly store: Pick<Store, 'threads' | 'tickets' | 'decisions' | 'triggers' | 'read' | 'receipts'>
  /** Hands a Trigger to the Engine and schedules the pass that assesses it. */
  receive(trigger: Trigger): ChatReceiveResult
}

/** Submits one Chat message: builds its Trigger, hands it to the Engine and names the live Ticket of its Thread, if any. */
export function submitChat(host: ChatHost, request: ChatMessageRequest): ChatMessageResponse {
  const trigger = chatTrigger({ conversationId: request.conversation_id, messageId: request.message_id, rootMessageId: request.root_message_id,
    sender: request.sender ?? 'operator', text: request.text, ...request.at ? { at: request.at } : {} })
  const result = host.receive(trigger)
  const thread_key = threadKey(trigger.threads[0]!)
  const thread = host.store.threads.get(thread_key)
  const ticket = thread?.subscriptions.map(id => host.store.tickets.get(id)).find(ticket => ticket && liveTicket(ticket))
  return { trigger_id: trigger.id, thread_key, result, ...ticket ? { ticket_id: ticket.id } : {} }
}

/** One line of a Chat Thread's timeline: a submitted message or an outgoing message of the agent. */
export interface ChatTimelineItem {
  id: string
  direction: 'in' | 'out'
  at: string
  text: string
  /** The declared sender of a submitted message. */
  sender?: string
  /** Delivery state of an outgoing message. */
  status?: Receipt['status']
  kind?: Receipt['kind']
  ticket_id?: string
  /** Why the Source filtered a submitted message. */
  filtered?: string
  /** How the Decision that settled a submitted message ended. */
  decision?: DecisionKind
}
export interface ChatTimeline {
  thread_key: string
  conversation_id: string
  /** The root message a reply must name to join this Thread. */
  root_message_id: string
  items: ChatTimelineItem[]
  tickets: { id: string; title: string }[]
}

/** The timeline of one Chat Thread, merging its submitted messages with the agent's outgoing messages by time; undefined for a Thread of another Source. */
export function chatTimeline(store: ChatHost['store'], threadKeyValue: string): ChatTimeline | undefined {
  const thread = store.threads.get(threadKeyValue)
  if (!thread || thread.ref.source !== SOURCE) return undefined
  const triggers = store.read.threadTriggers(threadKeyValue, 200)
  const receipts = store.receipts.ofThread(threadKeyValue)
  const items: ChatTimelineItem[] = [
    ...triggers.flatMap((trigger): ChatTimelineItem[] => {
      const disposition = store.triggers.disposition(trigger.id)
      const decision = disposition?.decisionId ? store.decisions.get(disposition.decisionId) : undefined
      return [{ id: trigger.id, direction: 'in', at: trigger.at, text: trigger.text, sender: trigger.actor.id,
        ...disposition?.filtered ? { filtered: disposition.filtered.code } : {}, ...decision ? { decision: decision.kind } : {} }]
    }),
    ...receipts.map((receipt): ChatTimelineItem => ({ id: receipt.id, direction: 'out', at: receipt.queuedAt ?? '', text: receipt.text, status: receipt.status,
      kind: receipt.kind, ...receipt.ticketId ? { ticket_id: receipt.ticketId } : {} })),
  ].sort((a, b) => a.at.localeCompare(b.at) || a.id.localeCompare(b.id))
  const tickets = thread.subscriptions.flatMap(id => { const ticket = store.tickets.get(id); return ticket ? [{ id: ticket.id, title: ticket.title }] : [] })
  return { thread_key: threadKeyValue, conversation_id: String(triggers[0]?.meta.conversationId ?? ''), root_message_id: String(triggers[0]?.meta.rootMessageId ?? ''), items, tickets }
}
