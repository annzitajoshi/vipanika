import React, { useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Card, Icon } from '../../components/ui'
import { api } from '../../services/api'

interface CopilotResponse {
  answer: string
  period_cited: string | null
  data_sources: string[]
  dashboard_links: string[]
  tool_calls: Array<{ tool_name: string; status: string }>
  suggested_next_step: string | null
  refused: boolean
}

interface ChatMsg {
  role: 'user' | 'assistant'
  text: string
  meta?: CopilotResponse
}

const SUGGESTED_QUESTIONS = [
  'Which products are frequently bought together?',
  'What products should I promote together for Onam?',
  'Suggest a profitable product combination using my sales data.',
  'Which products may run out in the next 10 days?',
  'How much money is overdue, and which ageing bucket is largest?',
  'Why did gross margin fall this month?',
]

export function CopilotPage() {
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState<ChatMsg[]>([
    {
      role: 'assistant',
      text: 'Ask me any question about your sales, stock risks, overdue credit, demand forecasts, or what-if scenarios. I answer strictly from your business tools — never guessed numbers or raw SQL.',
    },
  ])
  const [busy, setBusy] = useState(false)

  const ask = async (q: string) => {
    const trimmed = q.trim()
    if (!trimmed || busy) return
    setMessages((prev) => [...prev, { role: 'user', text: trimmed }])
    setQuestion('')
    setBusy(true)
    try {
      const res = await api.post<CopilotResponse>('/copilot/chat', { question: trimmed })
      setMessages((prev) => [...prev, { role: 'assistant', text: res.answer, meta: res }])
    } catch (err: unknown) {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: err instanceof Error ? err.message : 'Unable to process request.' },
      ])
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5 flex flex-col min-h-[calc(100vh-140px)]">
      <div>
        <h1 className="text-2xl font-bold text-ink-main tracking-tight">AI Copilot</h1>
        <p className="text-sm text-ink-secondary mt-0.5">
          Ask plain questions about your store sales, inventory, and cash flow. Read-only typed tools with cited periods.
        </p>
      </div>

      {/* Suggested Question Pills */}
      <div className="flex flex-wrap gap-2">
        {SUGGESTED_QUESTIONS.map((sq) => (
          <button
            key={sq}
            type="button"
            onClick={() => ask(sq)}
            className="px-3.5 py-1.5 rounded-full bg-surface border border-hairline text-xs font-medium text-ink-main hover:bg-cream-tint hover:border-roast/40 transition-colors"
          >
            {sq}
          </button>
        ))}
      </div>

      {/* Chat Area */}
      <Card className="flex-1 p-5 flex flex-col gap-4">
        <div className="flex-1 space-y-4 overflow-y-auto max-h-[520px] pr-1">
          {messages.map((m, idx) => (
            <div key={idx} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start gap-3'}`}>
              {m.role === 'assistant' && (
                <div className="w-8 h-8 rounded-lg bg-roast text-white flex items-center justify-center shrink-0 mt-0.5">
                  <Icon name="auto_awesome" className="text-base" />
                </div>
              )}
              <div
                className={`max-w-2xl rounded-xl px-4 py-3 text-sm leading-relaxed ${
                  m.role === 'user'
                    ? 'bg-espresso text-white'
                    : m.meta?.refused
                    ? 'bg-red-bg border border-red-200 text-red-ink'
                    : 'bg-surface-subtle border border-hairline text-ink-main'
                }`}
              >
                <p>{m.text}</p>
                {m.meta && !m.meta.refused && (
                  <div className="mt-3 pt-2.5 border-t border-hairline flex flex-wrap items-center gap-2 text-[11px] text-ink-secondary">
                    {m.meta.period_cited && <Badge>{m.meta.period_cited}</Badge>}
                    {m.meta.tool_calls.map((t, i) => (
                      <Badge key={i} variant="accent">
                        tool: {t.tool_name}
                      </Badge>
                    ))}
                    {m.meta.dashboard_links.map((lnk) => (
                      <Link key={lnk} to={lnk === '/credit' ? '/customers' : lnk === '/festival-planner' ? '/festivals' : lnk === '/dashboard' ? '/' : lnk} className="text-roast font-medium hover:underline">
                        Open screen →
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}
          {busy && <div className="text-xs text-ink-secondary pl-11">Calling approved analytics tools...</div>}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault()
            ask(question)
          }}
          className="flex gap-2 pt-3 border-t border-hairline"
        >
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a question about sales, inventory, or customers..."
            className="flex-1 px-4 py-2.5 rounded-lg border border-hairline bg-surface text-sm focus:outline-none focus:border-roast"
          />
          <button
            type="submit"
            disabled={busy || !question.trim()}
            className="px-5 py-2.5 rounded-lg bg-roast hover:bg-roast-hover text-white text-sm font-semibold disabled:opacity-50"
          >
            Ask →
          </button>
        </form>
      </Card>
    </div>
  )
}
