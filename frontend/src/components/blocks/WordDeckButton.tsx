import { useState } from "react"
import { BookPlus, Loader2 } from "lucide-react"

import {
  addWordToDeck,
  listCustomDecks,
  type WordDeckChoice,
} from "@/lib/englishWordbook"
import { cn } from "@/lib/utils"

type Props = {
  word: string
  phonetic?: string | null
  meanings: string[]
  className?: string
}

/**
 * 词卡里的「加入词表」：有多个自定义词表时先让用户选，只有一个时直接加入，
 * 没有时自动创建「我的词表」。加入后显示实际目标词表名。
 */
export function WordDeckButton({ word, phonetic, meanings, className }: Props) {
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState("")
  const [error, setError] = useState("")
  const [choices, setChoices] = useState<WordDeckChoice[] | null>(null)

  const save = async (choice?: WordDeckChoice) => {
    if (busy) return
    setBusy(true)
    setError("")
    setChoices(null)
    const result = await addWordToDeck({ word, phonetic, meanings }, choice?.id, choice?.title)
    setBusy(false)
    if (!result.ok) {
      setError(result.error || "保存失败")
      return
    }
    setSaved(result.deckTitle || "我的词表")
  }

  const onClick = async () => {
    if (saved || busy || !meanings.length) return
    setBusy(true)
    setError("")
    const decks = await listCustomDecks()
    setBusy(false)
    if (decks.length === 0) {
      await save()
      return
    }
    if (decks.length === 1) {
      await save(decks[0])
      return
    }
    setChoices(decks)
  }

  return (
    <div className={cn("mt-1.5", className)}>
      <button
        type="button"
        onClick={(event) => {
          event.stopPropagation()
          void onClick()
        }}
        disabled={busy || Boolean(saved)}
        className="inline-flex items-center gap-1 rounded-md border border-line-light px-2 py-1 text-[11px] text-ink-soft transition-colors hover:border-sea/40 hover:text-sea disabled:opacity-70"
      >
        {busy ? <Loader2 className="h-3 w-3 animate-spin" /> : <BookPlus className="h-3 w-3" />}
        {saved ? `已加入「${saved}」` : busy ? "保存中…" : "加入词表"}
      </button>
      {choices ? (
        <div className="mt-1 space-y-1 rounded-md border border-line-light bg-paper-2/80 p-1.5">
          <div className="px-1 text-[10px] text-ink-tertiary">选择词表</div>
          {choices.map((choice) => (
            <button
              key={choice.id}
              type="button"
              onClick={(event) => {
                event.stopPropagation()
                void save(choice)
              }}
              className="block w-full truncate rounded px-1.5 py-1 text-left text-[11px] text-ink-soft hover:bg-paper hover:text-sea"
            >
              {choice.title}
            </button>
          ))}
        </div>
      ) : null}
      {error ? <div className="mt-0.5 text-[10px] text-danger">{error}</div> : null}
    </div>
  )
}
