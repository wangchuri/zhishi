/** 跨页面「上传/解析中」占位资料：上传页写入，资料页即时显示灰色卡片。 */

export type PendingUpload = {
  id: string
  name: string
  createdAt: number
}

const KEY = "zhishi.pending-uploads"
const EVENT = "zhishi:pending-uploads-changed"
const TTL_MS = 30 * 60 * 1000

function readAll(): PendingUpload[] {
  if (typeof window === "undefined") return []
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed.filter(
      (item): item is PendingUpload =>
        Boolean(item) &&
        typeof item.id === "string" &&
        typeof item.name === "string" &&
        typeof item.createdAt === "number" &&
        Date.now() - item.createdAt < TTL_MS,
    )
  } catch {
    return []
  }
}

function writeAll(items: PendingUpload[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(items))
  } catch {
    /* localStorage 不可用时只影响占位，不影响上传 */
  }
  if (typeof window !== "undefined") window.dispatchEvent(new Event(EVENT))
}

export function addPendingUpload(name: string): string {
  const id = `pending-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
  writeAll([...readAll(), { id, name, createdAt: Date.now() }])
  return id
}

export function removePendingUpload(id: string): void {
  writeAll(readAll().filter((item) => item.id !== id))
}

export function removePendingUploadsByName(names: string[]): void {
  const wanted = new Set(names.map((name) => name.trim()))
  writeAll(readAll().filter((item) => !wanted.has(item.name.trim())))
}

export function listPendingUploads(): PendingUpload[] {
  return readAll()
}

export function subscribePendingUploads(listener: () => void): () => void {
  if (typeof window === "undefined") return () => {}
  const onStorage = (event: StorageEvent) => {
    if (event.key === KEY) listener()
  }
  window.addEventListener(EVENT, listener)
  window.addEventListener("storage", onStorage)
  return () => {
    window.removeEventListener(EVENT, listener)
    window.removeEventListener("storage", onStorage)
  }
}

export const PENDING_UPLOADS_EVENT = EVENT
