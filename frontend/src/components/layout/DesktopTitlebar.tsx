import { useEffect, useState } from "react"
import { Minus, Square, X, Copy, PanelLeftClose, PanelLeftOpen, PanelRight } from "lucide-react"
import { useUI } from "@/context/UIContext"

type ElectronBridge = {
  isElectron?: boolean
  minimizeWindow?: () => Promise<void>
  toggleMaximizeWindow?: () => Promise<boolean>
  closeWindow?: () => Promise<void>
  isWindowMaximized?: () => Promise<boolean>
  onWindowMaximizedChange?: (handler: (maximized: boolean) => void) => () => void
}

function bridge(): ElectronBridge | undefined {
  return (window as unknown as { zhishi?: ElectronBridge }).zhishi
}

/**
 * 桌面端自定义标题栏：与应用同一套纸色/青绿配色，不再使用系统原生灰条。
 * 仅 Electron 中渲染，Web/移动端完全不受影响。
 */
export function DesktopTitlebar() {
  const api = bridge()
  const { sidebarCollapsed, toggleSidebar, rightPanelOpen, toggleRightPanel } = useUI()
  const [maximized, setMaximized] = useState(false)

  useEffect(() => {
    if (!api?.isElectron) return
    void api.isWindowMaximized?.().then((value) => setMaximized(Boolean(value)))
    const off = api.onWindowMaximizedChange?.((value) => setMaximized(value))
    return () => off?.()
  }, [api])

  if (!api?.isElectron) return null

  return (
    <div
      data-no-tip
      className="electron-titlebar relative z-[60] flex h-9 shrink-0 select-none items-center gap-2 border-b border-line-light bg-paper/95 px-3 text-ink backdrop-blur-md"
    >
      <div className="electron-drag-region absolute inset-0" aria-hidden="true" />
      <img src="/logo.png" alt="" className="relative h-5 w-5 rounded-[5px] object-contain" draggable={false} />
      <span className="relative text-caption font-semibold tracking-[0.02em] text-ink">竹渐</span>
      <span className="relative hidden text-[10px] font-medium tracking-[0.18em] text-ink-tertiary sm:inline">
        ZHUJIAN
      </span>
      <span className="relative ml-1 rounded-full border border-line-light bg-paper-2/70 px-2 py-[2px] text-[10px] font-medium text-ink-tertiary">
        桌面端
      </span>
      <button
        type="button"
        onClick={toggleSidebar}
        className="electron-no-drag relative ml-1 inline-flex h-7 w-8 items-center justify-center rounded-[5px] text-ink-tertiary transition-colors hover:bg-sea-subtle hover:text-sea"
        aria-label={sidebarCollapsed ? "展开侧边栏" : "折叠侧边栏"}
        title={sidebarCollapsed ? "展开侧边栏" : "折叠侧边栏"}
      >
        {sidebarCollapsed ? (
          <PanelLeftOpen className="h-3.5 w-3.5" strokeWidth={2} />
        ) : (
          <PanelLeftClose className="h-3.5 w-3.5" strokeWidth={2} />
        )}
      </button>
      <div className="flex-1" />
      <div className="electron-no-drag relative flex items-center gap-0.5">
        <button
          type="button"
          onClick={toggleRightPanel}
          className={
            rightPanelOpen
              ? "mr-1 inline-flex h-7 items-center gap-1 rounded-[5px] bg-sea-subtle px-2 text-[11px] font-medium text-sea"
              : "mr-1 inline-flex h-7 items-center gap-1 rounded-[5px] px-2 text-[11px] font-medium text-ink-tertiary transition-colors hover:bg-sea-subtle hover:text-sea"
          }
          aria-label="今日状态"
          aria-expanded={rightPanelOpen}
          title={rightPanelOpen ? "关闭今日状态" : "打开今日状态"}
        >
          <PanelRight className="h-3.5 w-3.5" strokeWidth={2} />
          今日状态
        </button>
        <span className="mx-1 h-4 w-px bg-line-light" aria-hidden="true" />
        <button
          type="button"
          onClick={() => void api.minimizeWindow?.()}
          className="inline-flex h-7 w-8 items-center justify-center rounded-[5px] text-ink-tertiary transition-colors hover:bg-ink/[0.06] hover:text-ink"
          aria-label="最小化"
          title="最小化"
        >
          <Minus className="h-3.5 w-3.5" strokeWidth={2} />
        </button>
        <button
          type="button"
          onClick={() => void api.toggleMaximizeWindow?.().then((value) => setMaximized(Boolean(value)))}
          className="inline-flex h-7 w-8 items-center justify-center rounded-[5px] text-ink-tertiary transition-colors hover:bg-ink/[0.06] hover:text-ink"
          aria-label={maximized ? "还原" : "最大化"}
          title={maximized ? "还原" : "最大化"}
        >
          {maximized ? <Copy className="h-3 w-3" strokeWidth={2} /> : <Square className="h-3 w-3" strokeWidth={2} />}
        </button>
        <button
          type="button"
          onClick={() => void api.closeWindow?.()}
          className="inline-flex h-7 w-8 items-center justify-center rounded-[5px] text-ink-tertiary transition-colors hover:bg-danger hover:text-white"
          aria-label="关闭"
          title="关闭"
        >
          <X className="h-3.5 w-3.5" strokeWidth={2} />
        </button>
      </div>
    </div>
  )
}
