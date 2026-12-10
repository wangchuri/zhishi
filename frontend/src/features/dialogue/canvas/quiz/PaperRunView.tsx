import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { ArrowLeft, CheckCircle2, Clock, FileText, Loader2 } from "lucide-react"

import { Button } from "@/components/ui/button"
import { examPaperApi, type ExamPaperDetail, type ExamPaperSection } from "@/features/exam-papers/examPaperApi"
import { cn } from "@/lib/utils"
import { formatPaperText } from "@/features/exam-papers/paperText"

type SubmitResult = {
  total: number
  correct: number
  wrong: number
  unknown: number
  unanswered: number
  score: number
}

function formatClock(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds))
  const m = Math.floor(s / 60)
  const sec = s % 60
  return `${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}`
}

/**
 * 试卷模式作答。
 *
 * - 侧边栏模式：一列，材料 + 题目跟着卷面顺序滚动。
 * - 无 Tina / 全屏模式：左栏材料，右栏题目各自独立滚动。
 *
 * 整张卷子一次铺开，不在题目之间跳来跳去；计时结束自动交卷。
 */
function parseInlineOptions(stem: string): {
  stem: string
  options: { key: string; text: string }[]
} {
  const raw = String(stem || "")
  const matches = [...raw.matchAll(/\[([A-D])\]\s*([^\[]*)/g)]
  if (matches.length < 2) return { stem: raw, options: [] }
  const first = matches[0].index ?? 0
  return {
    stem: raw.slice(0, first).trim(),
    options: matches.map((match) => ({ key: match[1], text: String(match[2] || "").trim() })),
  }
}


export function PaperRunView({
  documentId,
  timeLimitMin,
  withTina,
  onExit,
}: {
  documentId: string
  timeLimitMin: number
  withTina: boolean
  onExit: () => void
}) {
  const [paper, setPaper] = useState<ExamPaperDetail | null>(null)
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [result, setResult] = useState<SubmitResult | null>(null)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [remaining, setRemaining] = useState(timeLimitMin > 0 ? timeLimitMin * 60 : 0)
  const submittedRef = useRef(false)
  const leftScrollRef = useRef<HTMLDivElement | null>(null)
  const rightScrollRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    examPaperApi
      .get(documentId)
      .then((value) => {
        if (!cancelled) setPaper(value)
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "试卷加载失败")
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [documentId])

  const submit = useCallback(async (auto = false) => {
    if (submitting || submittedRef.current) return
    submittedRef.current = true
    setSubmitting(true)
    setError(null)
    try {
      const res = await examPaperApi.submit(documentId, answers)
      setResult(res)
      if (auto) setRemaining(0)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "交卷失败")
      submittedRef.current = false
    } finally {
      setSubmitting(false)
    }
  }, [answers, documentId, submitting])

  useEffect(() => {
    if (timeLimitMin <= 0 || result) return
    const timer = window.setInterval(() => {
      setRemaining((value) => {
        if (value <= 1) {
          window.clearInterval(timer)
          void submit(true)
          return 0
        }
        return value - 1
      })
    }, 1000)
    return () => window.clearInterval(timer)
  }, [result, submit, timeLimitMin])

  useEffect(() => {
    leftScrollRef.current?.scrollTo({ top: 0 })
    rightScrollRef.current?.scrollTo({ top: 0 })
  }, [paper])

  const sections = useMemo(() => paper?.sections ?? [], [paper])
  const totalQuestions = useMemo(
    () => sections.reduce((sum, section) => sum + section.questions.length, 0),
    [sections],
  )
  const answered = Object.values(answers).filter((value) => String(value).trim()).length
  const splitLayout = !withTina

  const setAnswer = (questionId: string, value: string) => {
    setAnswers((prev) => ({ ...prev, [questionId]: value }))
  }

  const renderQuestion = (question: ExamPaperSection["questions"][number]) => {
    const inline = parseInlineOptions(question.stem)
    const options = question.options?.length ? question.options : inline.options
    const stem = question.options?.length ? question.stem : inline.stem
    return (
    <div key={question.id} className="border-t border-line-light pt-3 first:border-t-0 first:pt-0">
      <p className="whitespace-pre-wrap text-body text-ink">
        {question.sub_index ? `${question.sub_index}. ` : ""}
        {/^第\d+题$/.test(String(question.stem || "").trim()) ? "" : formatPaperText(stem)}
      </p>
      {options.length ? (
        <div className="mt-2 grid gap-1.5 sm:grid-cols-2">
          {options.map((option) => {
            const checked = answers[question.id] === option.key
            return (
              <label
                key={option.key}
                className={cn(
                  "flex cursor-pointer items-start gap-2 rounded-lg border px-2.5 py-1.5 text-small",
                  checked
                    ? "border-sea/45 bg-sea-subtle text-ink"
                    : "border-line-soft bg-surface text-ink-secondary hover:border-sea/35",
                )}
              >
                <input
                  type="radio"
                  name={`paper-${question.id}`}
                  checked={checked}
                  onChange={() => setAnswer(question.id, option.key)}
                  className="mt-1"
                />
                <span>{option.key}. {option.text}</span>
              </label>
            )
          })}
        </div>
      ) : (
        <input
          value={answers[question.id] || ""}
          onChange={(event) => setAnswer(question.id, event.target.value)}
          placeholder="输入答案"
          className="mt-2 w-full rounded-md border border-line bg-paper px-2.5 py-1.5 text-small"
        />
      )}
    </div>
    )
  }

  const renderSectionQuestions = (section: ExamPaperSection) => (
    <section
      key={`${section.part_index}-${section.title}`}
      data-question-section={section.part_index}
      className="rounded-xl border border-line-soft bg-paper px-4 py-3.5"
    >
      <h3 className="font-display text-card-title text-ink">
        {section.title || `Section ${section.part_index + 1}`}
      </h3>
      <div className="mt-3 space-y-4">{section.questions.map(renderQuestion)}</div>
    </section>
  )

  const renderSectionMaterial = (section: ExamPaperSection) => {
    if (!section.material?.content) return null
    return (
      <section
        key={`material-${section.part_index}-${section.title}`}
        data-material-section={section.part_index}
        className="rounded-xl border border-line-soft bg-paper px-4 py-3.5"
      >
        <h3 className="font-display text-card-title text-ink">
          {section.title || `Section ${section.part_index + 1}`}
        </h3>
        <div className="mt-2.5 whitespace-pre-wrap text-small leading-7 text-ink">
          {formatPaperText(section.material.content)}
        </div>
      </section>
    )
  }

  const renderSingleColumn = () =>
    sections.map((section) => (
      <section
        key={`${section.part_index}-${section.title}`}
        className="rounded-xl border border-line-soft bg-paper px-4 py-3.5"
      >
        <h3 className="font-display text-card-title text-ink">
          {section.title || `Section ${section.part_index + 1}`}
        </h3>
        {section.material?.content ? (
          <div className="mt-2.5 whitespace-pre-wrap rounded-lg bg-paper-2/60 px-3 py-2.5 text-small leading-7 text-ink">
            {formatPaperText(section.material.content)}
          </div>
        ) : null}
        {section.questions.length > 0 ? (
          <div className="mt-3 space-y-4">{section.questions.map(renderQuestion)}</div>
        ) : null}
      </section>
    ))

  const submitButton = (
    <Button size="md" onClick={() => void submit(false)} disabled={submitting || Boolean(result)}>
      {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />}
      {result ? "已交卷" : "交卷"}
    </Button>
  )

  if (loading) {
    return (
      <div className="flex min-h-[220px] items-center justify-center gap-2 text-small text-ink-tertiary">
        <Loader2 className="h-4 w-4 animate-spin text-sea" />
        正在打开试卷…
      </div>
    )
  }

  if (error && !paper) {
    return (
      <div className="rounded-xl border border-danger/25 bg-danger-soft px-4 py-3 text-caption text-danger">
        {error}
      </div>
    )
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="mb-3 flex shrink-0 items-start gap-2">
        <button
          type="button"
          onClick={onExit}
          className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-ink-tertiary transition-colors hover:bg-surface-soft hover:text-ink-primary"
          title="退出试卷作答"
        >
          <ArrowLeft className="h-4 w-4" />
        </button>
        <div className="min-w-0 flex-1">
          <div className="font-display text-display-m text-ink-primary">{paper?.title || "试卷作答"}</div>
          <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-caption text-ink-tertiary">
            <span>{sections.length} 个部分 · {totalQuestions} 道题</span>
            <span>·</span>
            <span>已答 {answered} / {totalQuestions}</span>
            <span>·</span>
            <span>{withTina ? "Tina 可辅导" : "专注作答（无 Tina）"}</span>
          </div>
        </div>
        {timeLimitMin > 0 ? (
          <div className="shrink-0 rounded-full border border-line-soft bg-surface px-2.5 py-1 text-caption tabular-nums text-ink-secondary">
            <Clock className="mr-1 inline h-3 w-3" />
            {formatClock(remaining)}
          </div>
        ) : (
          <div className="shrink-0 rounded-full border border-line-soft bg-surface px-2.5 py-1 text-caption text-ink-tertiary">
            不限时
          </div>
        )}
        <div className="hidden shrink-0 sm:block">{submitButton}</div>
      </div>

      {result ? (
        <div className="mb-3 flex shrink-0 items-center gap-2 rounded-xl border border-success/25 bg-success-soft px-3.5 py-2.5 text-caption text-success">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          已交卷：{result.correct} / {result.total} 题正确，得分 {result.score}
          {result.unanswered ? `，未答 ${result.unanswered} 题` : ""}
        </div>
      ) : null}

      {error ? <p className="mb-2 shrink-0 text-caption text-danger">{error}</p> : null}

      {splitLayout ? (
        <div className="flex min-h-0 flex-1 gap-4">
          <div ref={leftScrollRef} className="scroll-thin min-h-0 w-1/2 overflow-y-auto pr-1">
            <div className="space-y-4">{sections.map(renderSectionMaterial)}</div>
          </div>
          <div
            ref={rightScrollRef}
            onScroll={() => {
              const right = rightScrollRef.current
              const left = leftScrollRef.current
              if (!right || !left) return
              const nodes = [...right.querySelectorAll<HTMLElement>("[data-question-section]")]
              let active = 0
              for (const node of nodes) {
                if (node.offsetTop - right.offsetTop <= right.scrollTop + 16) active = Number(node.dataset.questionSection || 0)
              }
              const target = left.querySelector<HTMLElement>(`[data-material-section="${active}"]`)
              if (target) left.scrollTo({ top: target.offsetTop - left.offsetTop })
            }}
            className="scroll-thin min-h-0 w-1/2 overflow-y-auto pl-1"
          >
            <div className="space-y-4">{sections.map(renderSectionQuestions)}</div>
            <div className="mt-4 flex justify-end gap-2 pb-2">
              <Button variant="secondary" size="sm" onClick={onExit}>退出</Button>
              {submitButton}
            </div>
          </div>
        </div>
      ) : (
        <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
          <div className="space-y-5">{renderSingleColumn()}</div>
          <div className="mt-4 flex justify-end gap-2 pb-2">
            <Button variant="secondary" size="sm" onClick={onExit}>退出</Button>
            {submitButton}
          </div>
        </div>
      )}
    </div>
  )
}
