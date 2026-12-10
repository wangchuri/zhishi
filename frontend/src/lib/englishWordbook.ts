import { getApiBase } from "@/lib/api"

export type AddWordResult = {
  ok: boolean
  existed?: boolean
  error?: string
}

/** 把词条浮窗里的单词加进英语插件生词本。插件关闭/未登录时返回可读错误。 */
export async function addWordToWordbook(entry: {
  word: string
  phonetic?: string | null
  meanings?: string[]
}): Promise<AddWordResult> {
  const word = (entry.word || "").trim()
  const meaning = (entry.meanings || []).filter(Boolean).join("；")
  if (!word || !meaning) return { ok: false, error: "没有可保存的释义" }
  try {
    const res = await fetch(`${getApiBase()}/api/v1/plugins/english/words/add`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        word,
        meaning,
        phonetic: entry.phonetic || "",
      }),
    })
    const data = (await res.json().catch(() => null)) as {
      ok?: boolean
      existed?: boolean
      error?: string
    } | null
    if (!res.ok || !data?.ok) {
      return { ok: false, error: data?.error || `保存失败（HTTP ${res.status}）` }
    }
    return { ok: true, existed: Boolean(data.existed) }
  } catch {
    return { ok: false, error: "保存失败，请稍后再试" }
  }
}


export type WordDeckChoice = { id: string; title: string }

/** 读取用户的自定义词表（内置词表只读，不参与选择）。 */
export async function listCustomDecks(): Promise<WordDeckChoice[]> {
  try {
    const res = await fetch(`${getApiBase()}/api/v1/plugins/english/decks`, { credentials: "include" })
    const data = (await res.json().catch(() => null)) as
      | { decks?: { id: string; title: string; builtin?: boolean }[] }
      | null
    return (data?.decks ?? [])
      .filter((deck) => deck.builtin === false)
      .map((deck) => ({ id: deck.id, title: deck.title }))
  } catch {
    return []
  }
}

/** 把词条加入指定词表；不传 deckId 时自动选第一个自定义词表或创建「我的词表」。 */
export async function addWordToDeck(
  entry: {
    word: string
    phonetic?: string | null
    meanings?: string[]
  },
  deckId?: string,
  deckTitle?: string,
): Promise<AddWordResult & { deckTitle?: string }> {
  const word = (entry.word || "").trim()
  const meaning = (entry.meanings || []).filter(Boolean).join("；")
  if (!word || !meaning) return { ok: false, error: "没有可保存的释义" }
  try {
    let deck: { id: string; title: string } | undefined =
      deckId && deckTitle ? { id: deckId, title: deckTitle } : undefined
    const listRes = await fetch(`${getApiBase()}/api/v1/plugins/english/decks`, {
      credentials: "include",
    })
    const list = deck
      ? null
      : ((await listRes.json().catch(() => null)) as
          | { decks?: { id: string; title: string; builtin?: boolean }[] }
          | null)
    if (!deck) deck = list?.decks?.find((item) => item.builtin === false)
    if (!deck) {
      const createRes = await fetch(`${getApiBase()}/api/v1/plugins/english/decks`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: "我的词表" }),
      })
      const created = (await createRes.json().catch(() => null)) as
        | { ok?: boolean; deck_id?: string; title?: string; detail?: string }
        | null
      if (!createRes.ok || !created?.deck_id) {
        return { ok: false, error: created?.detail || "创建词表失败" }
      }
      deck = { id: created.deck_id, title: created.title || "我的词表" }
    }
    const res = await fetch(`${getApiBase()}/api/v1/plugins/english/review/add`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        deck_id: deck.id,
        word,
        meaning,
        phonetic: entry.phonetic || "",
      }),
    })
    const data = (await res.json().catch(() => null)) as { ok?: boolean; detail?: string } | null
    if (!res.ok || !data?.ok) {
      return { ok: false, error: data?.detail || `保存失败（HTTP ${res.status}）` }
    }
    return { ok: true, deckTitle: deck.title }
  } catch {
    return { ok: false, error: "保存失败，请稍后再试" }
  }
}
