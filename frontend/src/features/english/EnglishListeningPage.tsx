import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { Clock3, Headphones, Languages, Loader2, Pause, Play, RefreshCw } from "lucide-react"

import { Button } from "@/components/ui/button"
import { request } from "@/lib/api"
import { cn } from "@/lib/utils"

type ListeningUnit = {
  paper_id: string
  section_id: string
  media_url: string
  title?: string | null
  transcript?: string | null
  duration?: number | null
  created_at?: string | null
}

type AsrSegment = {
  start: number
  end: number
  text: string
  translation?: string
}

type TranscriptState = {
  status: "idle" | "queued" | "running" | "done" | "error"
  progress?: number
  message?: string
  duration?: number
  segments: AsrSegment[]
  text?: string
}

function formatAddedAt(value?: string | null): string {
  if (!value) return "加入时间未知"
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return "加入时间未知"
  return date.toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  })
}

function formatTime(seconds: number): string {
  const value = Math.max(0, Math.floor(Number(seconds) || 0))
  const mm = Math.floor(value / 60)
  const ss = value % 60
  return `${String(mm).padStart(2, "0")}:${String(ss).padStart(2, "0")}`
}

/** 英语听力托管：左侧目录、右侧可点击逐段文字、底部时间轴。 */
export function EnglishListeningPage() {
  const [units, setUnits] = useState<ListeningUnit[]>([])
  const [selected, setSelected] = useState<ListeningUnit | null>(null)
  const [transcript, setTranscript] = useState<TranscriptState>({
    status: "idle",
    segments: [],
  })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [currentTime, setCurrentTime] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [showTranslation, setShowTranslation] = useState(false)
  const [translationOverrides, setTranslationOverrides] = useState<Record<number, boolean>>({})
  const [translating, setTranslating] = useState(false)
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const pollRef = useRef<number | null>(null)
  const segmentsRef = useRef<HTMLDivElement | null>(null)
  const lastInteractionRef = useRef(0)

  const loadUnits = useCallback(async () => {
    setLoading(true)
    setError("")
    try {
      const res = await request<{ units: ListeningUnit[] }>(
        "GET",
        "/api/v1/plugins/english/listening",
      )
      const next = (res.units ?? []).filter((unit) => Boolean(unit.media_url))
      setUnits(next)
      setSelected((current) => {
        if (current) {
          const same = next.find(
            (unit) =>
              unit.paper_id === current.paper_id && unit.section_id === current.section_id,
          )
          if (same) return same
        }
        return next[0] ?? null
      })
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "加载听力目录失败")
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadUnits()
  }, [loadUnits])

  const stopPolling = useCallback(() => {
    if (pollRef.current !== null) {
      window.clearInterval(pollRef.current)
      pollRef.current = null
    }
  }, [])

  const loadTranscript = useCallback(async (unit: ListeningUnit) => {
    try {
      const res = await request<TranscriptState>(
        "GET",
        `/api/v1/plugins/english/listening/${encodeURIComponent(unit.paper_id)}/transcript?section_id=${encodeURIComponent(unit.section_id)}`,
      )
      setTranscript({
        status: res.status === "idle" ? "idle" : res.status,
        progress: res.progress,
        message: res.message,
        duration: res.duration,
        segments: res.segments ?? [],
        text: res.text,
      })
      return res
    } catch {
      setTranscript({ status: "idle", segments: [] })
      return null
    }
  }, [])

  useEffect(() => {
    stopPolling()
    if (!selected) {
      setTranscript({ status: "idle", segments: [] })
      return
    }
    setTranscript({ status: "idle", segments: [] })
    setTranslationOverrides({})
    setCurrentTime(0)
    const audio = audioRef.current
    if (audio) {
      audio.pause()
      audio.currentTime = 0
    }
    void loadTranscript(selected)
    return stopPolling
  }, [selected, loadTranscript, stopPolling])

  const startAsr = async () => {
    if (!selected) return
    setTranscript((prev) => ({ ...prev, status: "queued", message: "开始识别…" }))
    try {
      await request(
        "POST",
        `/api/v1/plugins/english/listening/${encodeURIComponent(selected.paper_id)}/transcript?section_id=${encodeURIComponent(selected.section_id)}`,
      )
      stopPolling()
      pollRef.current = window.setInterval(() => {
        void loadTranscript(selected).then((res) => {
          if (res && (res.status === "done" || res.status === "error")) stopPolling()
        })
      }, 2000)
    } catch (err: unknown) {
      setTranscript({
        status: "error",
        segments: [],
        message: err instanceof Error ? err.message : "文字稿生成失败",
      })
    }
  }

  useEffect(() => {
    if (transcript.status === "queued" || transcript.status === "running") {
      // 页面刷新后如果任务已在跑，继续轮询。
      if (pollRef.current === null && selected) {
        pollRef.current = window.setInterval(() => {
          void loadTranscript(selected).then((res) => {
            if (res && (res.status === "done" || res.status === "error")) stopPolling()
          })
        }, 2000)
      }
    }
    return stopPolling
  }, [transcript.status, selected, loadTranscript, stopPolling])

  const duration =
    transcript.duration ||
    Number(selected?.duration) ||
    (audioRef.current?.duration && Number.isFinite(audioRef.current.duration)
      ? audioRef.current.duration
      : 0)

  const activeIndex = useMemo(() => {
    if (!transcript.segments.length) return -1
    return transcript.segments.findIndex(
      (segment) => currentTime >= segment.start && currentTime < segment.end + 0.15,
    )
  }, [currentTime, transcript.segments])

  const ensureTranslations = async (): Promise<boolean> => {
    if (!selected || translating) return false
    if (transcript.segments.some((segment) => segment.translation)) return true
    setTranslating(true)
    try {
      await request(
        "POST",
        `/api/v1/plugins/english/listening/${encodeURIComponent(selected.paper_id)}/transcript/translate`,
      )
      await loadTranscript(selected)
      return true
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "译文生成失败")
      return false
    } finally {
      setTranslating(false)
    }
  }

  const translationVisible = (index: number) =>
    translationOverrides[index] ?? showTranslation

  const toggleTranslation = async () => {
    const next = !showTranslation
    setShowTranslation(next)
    setTranslationOverrides({})
    if (next) await ensureTranslations()
  }

  const toggleSentenceTranslation = async (index: number) => {
    const segment = transcript.segments[index]
    if (!segment) return
    if (!segment.translation) await ensureTranslations()
    const currentlyVisible = translationOverrides[index] ?? showTranslation
    setTranslationOverrides((prev) => ({ ...prev, [index]: !currentlyVisible }))
  }

  const markManualInteraction = () => {
    lastInteractionRef.current = Date.now()
  }

  // 播放时如果用户一段时间没动，自动把当前句滚到中间；用户一操作就暂停自动跟随。
  useEffect(() => {
    if (!playing || activeIndex < 0) return
    if (Date.now() - lastInteractionRef.current < 5000) return
    const el = segmentsRef.current?.querySelector<HTMLElement>(
      `[data-seg-index="${activeIndex}"]`,
    )
    el?.scrollIntoView({ block: "center", behavior: "smooth" })
  }, [activeIndex, playing])

  const playSegment = (segment: AsrSegment) => {
    const audio = audioRef.current
    if (!audio) return
    audio.currentTime = segment.start
    setCurrentTime(segment.start)
    void audio.play().catch(() => {})
  }

  return (
    <div className="grid min-h-[560px] gap-4 lg:h-[calc(100vh-250px)] lg:grid-cols-[250px_minmax(0,1fr)]">
      {/* 左：听力目录 */}
      <aside className="flex min-h-0 flex-col rounded-2xl border border-line-soft bg-paper">
        <div className="flex items-center gap-2 border-b border-line-light px-4 py-3">
          <Headphones className="h-4 w-4 text-sea" strokeWidth={2} />
          <div className="min-w-0">
            <p className="text-small font-semibold text-ink">听力目录</p>
            <p className="text-caption text-ink-tertiary">{units.length} 份听力</p>
          </div>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto p-2">
          {loading ? (
            <div className="flex items-center gap-2 px-2 py-4 text-caption text-ink-tertiary">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              加载中…
            </div>
          ) : error ? (
            <div className="px-2 py-4 text-caption text-danger">{error}</div>
          ) : units.length === 0 ? (
            <div className="px-2 py-4 text-caption text-ink-tertiary">
              还没有听力。先在试卷页上传。
            </div>
          ) : (
            <div className="space-y-1">
              {units.map((unit) => {
                const active =
                  selected?.paper_id === unit.paper_id &&
                  selected?.section_id === unit.section_id
                return (
                  <button
                    key={`${unit.paper_id}-${unit.section_id}`}
                    type="button"
                    onClick={() => setSelected(unit)}
                    className={cn(
                      "w-full rounded-xl px-3 py-2.5 text-left transition-colors",
                      active
                        ? "bg-sea-subtle text-sea"
                        : "text-ink-soft hover:bg-paper-2 hover:text-ink",
                    )}
                  >
                    <span className="flex items-center gap-2">
                      <Headphones className="h-3.5 w-3.5 shrink-0" strokeWidth={2} />
                      <span className="min-w-0 flex-1 truncate text-small font-medium">
                        {unit.title || "未命名听力"}
                      </span>
                    </span>
                    <span className="mt-1 flex items-center gap-1 pl-5 text-caption text-ink-tertiary">
                      <Clock3 className="h-3 w-3 shrink-0" />
                      {formatAddedAt(unit.created_at)}
                    </span>
                  </button>
                )
              })}
            </div>
          )}
        </div>
      </aside>

      {/* 右：文本 + 时间轴 */}
      <section className="flex min-h-0 flex-col overflow-hidden rounded-2xl border border-line-soft bg-paper">
        {!selected ? (
          <div className="flex flex-1 flex-col items-center justify-center gap-2 p-8 text-center text-ink-tertiary">
            <Headphones className="h-8 w-8" strokeWidth={1.5} />
            <p className="text-small">选择左侧一份听力开始</p>
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line-light px-4 py-3">
              <div className="min-w-0">
                <p className="truncate text-small font-semibold text-ink">
                  {selected.title || "听力"}
                </p>
                <p className="mt-0.5 text-caption text-ink-tertiary">
                  {formatTime(currentTime)} / {duration ? formatTime(duration) : "--:--"}
                  {transcript.segments.length > 0
                    ? ` · ${transcript.segments.length} 段`
                    : ""}
                </p>
              </div>
              <div className="flex items-center gap-2">
                {transcript.status === "idle" || transcript.status === "error" ? (
                  <Button size="sm" onClick={() => void startAsr()}>
                    <RefreshCw className="h-3.5 w-3.5" strokeWidth={2} />
                    {transcript.status === "error" ? "重新识别" : "生成文字稿"}
                  </Button>
                ) : transcript.status === "queued" || transcript.status === "running" ? (
                  <span className="flex items-center gap-2 text-caption text-ink-tertiary">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    {transcript.message || "识别中…"} {transcript.progress ?? 0}%
                  </span>
                ) : null}
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    const audio = audioRef.current
                    if (!audio) return
                    if (audio.paused) void audio.play().catch(() => {})
                    else audio.pause()
                  }}
                >
                  {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                  {playing ? "暂停" : "播放"}
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => void toggleTranslation()}
                  disabled={translating}
                  title="显示/隐藏中文译文"
                >
                  {translating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Languages className="h-3.5 w-3.5" />}
                  {translating ? "翻译中" : showTranslation ? "隐藏译文" : "译文"}
                </Button>
              </div>
            </div>

            <audio
              ref={audioRef}
              src={selected.media_url}
              preload="metadata"
              className="hidden"
              onTimeUpdate={(event) => setCurrentTime(event.currentTarget.currentTime)}
              onPlay={() => setPlaying(true)}
              onPause={() => setPlaying(false)}
              onLoadedMetadata={(event) => {
                setCurrentTime(event.currentTarget.currentTime)
              }}
            />

            {transcript.status === "error" ? (
              <p className="mx-4 mt-3 rounded-lg bg-danger/10 px-3 py-2 text-caption text-danger">
                {transcript.message || "文字稿生成失败"}
              </p>
            ) : null}

            <div
              ref={segmentsRef}
              className="min-h-0 flex-1 overflow-y-auto px-4 py-3"
              onWheel={markManualInteraction}
              onTouchStart={markManualInteraction}
              onPointerDown={markManualInteraction}
            >
              {transcript.segments.length === 0 ? (
                <div className="flex h-full flex-col items-center justify-center gap-2 text-center text-ink-tertiary">
                  <Headphones className="h-8 w-8" strokeWidth={1.5} />
                  <p className="text-small">
                    {transcript.status === "running" || transcript.status === "queued"
                      ? "正在识别音频，请稍候…"
                      : "还没有文字稿，点右上角「生成文字稿」"}
                  </p>
                </div>
              ) : (
                <div className="space-y-1">
                  {transcript.segments.map((segment, index) => (
                    <div
                      key={`${segment.start}-${index}`}
                      data-seg-index={index}
                      className={cn(
                        "flex w-full items-start gap-2 rounded-xl border-l-4 px-3 py-2 transition-colors",
                        index === activeIndex
                          ? "border-sea bg-sea-subtle/90 text-ink shadow-sm"
                          : "border-transparent hover:bg-paper-2",
                      )}
                    >
                      <button
                        type="button"
                        onClick={() => {
                          markManualInteraction()
                          void toggleSentenceTranslation(index)
                        }}
                        className="min-w-0 flex-1 text-left"
                        title="点击句子显示/隐藏译文"
                      >
                        <span className="flex items-start gap-3">
                          <span className="mt-0.5 w-12 shrink-0 text-caption tabular-nums text-ink-tertiary">
                            {formatTime(segment.start)}
                          </span>
                          <span className="min-w-0 flex-1">
                            <span
                              className={cn(
                                "block text-small leading-7 transition-colors",
                                translationVisible(index) && segment.translation
                                  ? "text-sea"
                                  : "text-ink-soft",
                              )}
                            >
                              {segment.text}
                            </span>
                            {translationVisible(index) && segment.translation ? (
                              <span className="mt-0.5 block text-caption leading-6 text-sea/80">
                                {segment.translation}
                              </span>
                            ) : null}
                          </span>
                        </span>
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          markManualInteraction()
                          playSegment(segment)
                        }}
                        className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-ink-disabled transition-colors hover:bg-paper hover:text-sea"
                        title="播放这句"
                        aria-label="播放这句"
                      >
                        <Play className="h-3.5 w-3.5" strokeWidth={2} />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* 底部时间轴 */}
            <div className="border-t border-line-light px-4 py-3">
              <div className="mb-2 flex items-center justify-between text-caption text-ink-tertiary">
                <span className="flex items-center gap-1">
                  <Clock3 className="h-3 w-3" />
                  {formatTime(currentTime)}
                </span>
                <span>{duration ? formatTime(duration) : "--:--"}</span>
              </div>
              <div className="relative h-12 overflow-hidden rounded-lg bg-paper-2">
                {transcript.segments.map((segment, index) => {
                  const total = duration || transcript.segments[transcript.segments.length - 1]?.end || 1
                  const left = (segment.start / total) * 100
                  const width = Math.max(0.35, ((segment.end - segment.start) / total) * 100)
                  return (
                    <button
                      key={`timeline-${index}`}
                      type="button"
                      title={`${formatTime(segment.start)} ${segment.text}${translationVisible(index) && segment.translation ? ` / ${segment.translation}` : ""}`}
                      onClick={() => playSegment(segment)}
                      className={cn(
                        "absolute inset-y-1 rounded-sm transition-colors",
                        index === activeIndex
                          ? "bg-sea"
                          : "bg-sea/25 hover:bg-sea/45",
                      )}
                      style={{ left: `${left}%`, width: `${width}%` }}
                    />
                  )
                })}
                <div
                  className="pointer-events-none absolute inset-y-0 w-px bg-ink"
                  style={{
                    left: `${duration > 0 ? Math.min(100, (currentTime / duration) * 100) : 0}%`,
                  }}
                />
              </div>
            </div>
          </>
        )}
      </section>
    </div>
  )
}
