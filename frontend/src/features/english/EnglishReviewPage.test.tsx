import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { expect, it, vi } from "vitest"
import { request } from "@/lib/api"
import { EnglishReviewPage } from "./EnglishReviewPage"

vi.mock("@/lib/api", () => ({ request: vi.fn() }))
vi.mock("@/lib/speech", () => ({ speakText: vi.fn() }))

it("恢复上次词书，断网仍能查看本地进度并切换词书", async () => {
  vi.mocked(request).mockImplementation(async (_method, url) => {
    if (url.endsWith("/data/sync")) throw new Error("offline")
    if (url.endsWith("/decks")) return {
      selected_deck: "cet6",
      decks: ["cet4", "cet6"].map((id) => ({ id, title: id, short: id, total: 10, new_total: 6 })),
    }
    if (url.includes("review/next")) return {
      total: 10, new_total: 6, due: 0, reviewed_today: 2, card: null,
    }
    return {}
  })
  render(<EnglishReviewPage />)
  expect(await screen.findByText(/已学 4\/10/)).toBeInTheDocument()
  expect(await screen.findByText(/云端同步未完成/)).toBeInTheDocument()
  expect(request).toHaveBeenCalledWith("GET", "/api/v1/plugins/english/review/next?deck=cet6")
  fireEvent.click(screen.getAllByText("cet4")[0])
  await waitFor(() => expect(request).toHaveBeenCalledWith(
    "POST", "/api/v1/plugins/english/review/select", { deck_id: "cet4" },
  ))
})
