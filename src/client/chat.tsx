/** Chat page: submit a task to the local Chat Source and follow the timeline of its Thread. */
import { useState, type FormEvent } from 'react'
import { usePoll } from './api.ts'
import { Button, Input, Tag } from './controls.tsx'
import { usePanel } from './provider.tsx'
import { errorText, reasonLabel, valueLabel, when } from './text.ts'
import { Hint, LoadState, MarkdownLite, StatusHead } from './widgets.tsx'

/** The submission form and, once a Thread is chosen, its messages and the agent's replies, newest last. */
export function ChatPage({ threadKey: initial }: { threadKey?: string }) {
  const { t, call, navigate, notify } = usePanel()
  const [conversation, setConversation] = useState('default')
  const [threadKey, setThreadKey] = useState(initial)
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const { data: timeline, error, reload } = usePoll(() => threadKey ? call('GET chat/threads/:key', { key: threadKey }) : Promise.resolve(undefined),
    [threadKey], 2000)
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (!text.trim() || sending) return
    setSending(true)
    try {
      // A message sent while a Thread is shown joins it; New Thread clears the choice first.
      const body = { conversation_id: conversation.trim() || 'default', ...timeline?.root_message_id ? { root_message_id: timeline.root_message_id } : {}, text }
      const response = await call('POST chat/messages', { body })
      setThreadKey(response.thread_key)
      setText('')
      await reload()
      if (response.result === 'filtered') notify(t('chatFiltered'))
    } catch (failure) { notify(errorText(failure)) }
    finally { setSending(false) }
  }
  return <>
    <StatusHead hint={t('chatIntro')} settings="source" />
    <form className="dt-card dt-chat-form" onSubmit={submit}>
      <div className="dt-chat-fields">
        <Input aria-label={t('chatConversation')} value={conversation} onChange={event => setConversation(event.target.value)} placeholder="default" />
        {threadKey && <Button variant="ghost" size="sm" onClick={() => setThreadKey(undefined)}>{t('chatNewThread')}</Button>}
      </div>
      <textarea className="dt-chat-text" aria-label={t('chatMessage')} value={text} rows={3} placeholder={t('chatPlaceholder')}
        onChange={event => setText(event.target.value)} />
      <div className="dt-chat-actions">
        <Button variant="primary" type="submit" disabled={!text.trim() || sending}>{t('chatSend')}</Button>
      </div>
    </form>
    {threadKey && <section className="dt-card" aria-label={t('chatTimeline')}>
      <h3 className="dt-card-title">{t('chatTimeline')}</h3>
      <LoadState error={error} loading={!timeline && !error} />
      {timeline && !timeline.items.length && <Hint>{t('chatEmpty')}</Hint>}
      {timeline && <ul className="dt-list">{timeline.items.map(item => <li key={`${item.direction}:${item.id}`} className="dt-row">
        <div className="dt-row-main">
          <div className="dt-row-title">{item.direction === 'in' ? item.sender : t('chatAgent')}
            {item.at && <span className="dt-hint">{when(item.at, t('lang'))}</span>}
            {item.decision && <Tag tone="quiet">{valueLabel(t, 'decision', item.decision)}</Tag>}
            {item.filtered && <Tag tone="warning">{reasonLabel(t, item.filtered)}</Tag>}
            {item.status === 'pending' && <Tag>{t('chatPending')}</Tag>}
            {item.status === 'dropped' && <Tag tone="danger">{t('chatDropped')}</Tag>}
          </div>
          <MarkdownLite text={item.text} />
        </div>
        {item.ticket_id && <div className="dt-row-actions"><Button variant="ghost" size="sm" onClick={() => navigate({ page: 'execution', id: item.ticket_id! })}>
          {t('chatTicket')}</Button></div>}
      </li>)}</ul>}
    </section>}
  </>
}
