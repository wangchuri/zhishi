import { Fragment, useEffect, useMemo, useRef, useState } from "react"
import { NavLink, useLocation, useNavigate } from "react-router-dom"
import { Moon, MoreHorizontal, PanelLeftClose, PanelLeftOpen, Puzzle, Sun, Trash2 } from "lucide-react"
import { useTheme } from "next-themes"
import { navGroups, remainingCrisisPages } from "@/data/nav"
import {
  getCachedPluginNav,
  refreshPluginNav,
} from "@/features/settings/pluginNavCache"
import { PLUGINS_CHANGED_EVENT } from "@/features/settings/pluginEvents"
import type { PluginNavResult } from "@/features/settings/pluginNav"
import { useUI } from "@/context/UIContext"
import { useTinaCrisis } from "@/context/TinaCrisisContext"
import { BRAND_CONFIG } from "@/lib/brand"
import { cn } from "@/lib/utils"
import { AppLogo } from "./AppLogo"
import { CloudSyncPill } from "./CloudSyncPill"
import type { NavItem } from "@/types"

function SidebarNavItem({
  item,
  collapsed,
  onNavigate,
  showTrash,
  onDelete,
}: {
  item: NavItem
  collapsed: boolean
  onNavigate: () => void
  showTrash: boolean
  onDelete: () => void
}) {
  const { escaping, active } = useTinaCrisis()
  const isTina = item.to === "/chat"
  // 新版「对话优先」/tina 也归到 Tina 一项，避免默认页没有选中态
  const { pathname } = useLocation()
  const alsoActive = item.to === "/chat" && pathname.startsWith("/tina")
  const locked = (active || escaping) && !isTina

  return (
    <div className={cn("flex items-center gap-1", collapsed && "md:flex-col")}>
      <NavLink
        to={item.to}
        end={item.end ?? item.to === "/"}
        onClick={(e) => {
          if (locked || escaping) {
            e.preventDefault()
            return
          }
          onNavigate()
        }}
        className={({ isActive }) => {
          const on = isActive || alsoActive
          return cn(
            "group relative flex min-h-11 min-w-11 items-center rounded-[10px] text-sm font-medium transition-fine focus-ring select-none active:scale-[0.97] motion-reduce:active:scale-100",
            collapsed ? "md:w-11 md:justify-center md:px-0 px-3 py-2 flex-1 gap-3 md:flex-none" : "flex-1 gap-3 px-3 py-2",
            locked && "cursor-not-allowed opacity-45",
            isTina && on
              ? "bg-danger-soft text-danger"
              : on
                ? "bg-black/[0.06] dark:bg-white/[0.08] text-ink"
                : "text-ink-soft can-hover:hover:bg-black/[0.04] dark:can-hover:hover:bg-white/[0.05] can-hover:hover:text-ink",
          )
        }}
        title={collapsed ? item.label : undefined}
      >
        {({ isActive }) => {
          const on = isActive || alsoActive
          return (
          <>
            <item.icon
              className={cn(
                "h-5 w-5 shrink-0 transition-colors duration-150",
                isTina && on
                  ? "text-danger"
                  : on
                    ? "text-ink"
                    : "text-ink-soft group-hover:text-ink",
              )}
              strokeWidth={2}
            />
            <span className={cn("truncate-1", collapsed && "md:hidden", isTina && on && "text-danger")}>
              {item.label}
            </span>
          </>
          )
        }}
      </NavLink>
      {showTrash && (
        <button
          type="button"
          onClick={(e) => {
            e.preventDefault()
            e.stopPropagation()
            onDelete()
          }}
          className={cn(
            "shrink-0 rounded-[10px] flex items-center justify-center text-danger can-hover:hover:bg-danger-soft transition-colors",
            collapsed ? "w-8 h-6" : "w-8 h-9",
          )}
          title={`删除${item.label}`}
          aria-label={`删除${item.label}`}
        >
          <Trash2 className="w-3.5 h-3.5" strokeWidth={2} />
        </button>
      )}
    </div>
  )
}

export function Sidebar() {
  const [pluginNav, setPluginNav] = useState<PluginNavResult | null>(() => getCachedPluginNav())
  const navRef = useRef<HTMLElement | null>(null)
  const [collapsedVisible, setCollapsedVisible] = useState(12)
  const [moreOpen, setMoreOpen] = useState(false)
  const { sidebarCollapsed, toggleSidebar, setSidebarCollapsed, setMobileMenuOpen } = useUI()
  const { resolvedTheme, setTheme } = useTheme()
  const navigate = useNavigate()
  const { active: crisis, deleted, hideControl, startEscape } = useTinaCrisis()
  const handleNavClick = () => {
    setMobileMenuOpen(false)
    if (typeof window !== "undefined" && window.innerWidth >= 768 && window.innerWidth < 1200) {
      setSidebarCollapsed(true)
    }
  }

  // 手机抽屉始终展示完整文字（不因平板窄轨态被折叠成图标）
  const isDesktopShell = typeof window !== "undefined" && Boolean(window.zhishi?.isElectron)
  const isDark = resolvedTheme === "dark"

  const hideItem = (item: NavItem) => {
    const next = new Set(deleted)
    next.add(item.to)
    hideControl(item.to)
    handleNavClick()
    if (remainingCrisisPages(next).length === 0) {
      startEscape()
      navigate("/chat", { replace: true })
      return
    }
    navigate(`/chat?gone=${encodeURIComponent(item.label)}`)
  }

  const toggleTheme = () => setTheme(isDark ? "light" : "dark")

  // 折叠图标栏：按可用高度计算能放几个 icon，最后一个位置留给「…」。
  const flatNavItems = useMemo(() => {
    const allPluginItems = pluginNav?.items ?? []
    const out: NavItem[] = []
    for (const group of navGroups) {
      for (const item of group.items) {
        if (!deleted.has(item.to)) out.push(item)
      }
      const extras =
        group.title === "主要"
          ? allPluginItems.filter((entry) => entry.group === "main")
          : group.title === "学习"
            ? allPluginItems.filter((entry) => entry.group === "learning")
            : []
      for (const entry of extras) {
        out.push({ label: entry.label, to: entry.to, icon: entry.icon })
      }
      if (group.title === "个人") {
        for (const entry of allPluginItems.filter((entry) => entry.group === "plugins")) {
          out.push({ label: entry.label, to: entry.to, icon: entry.icon })
        }
      }
    }
    return out
  }, [deleted, pluginNav])

  useEffect(() => {
    if (!sidebarCollapsed) {
      setCollapsedVisible(flatNavItems.length)
      return
    }
    const el = navRef.current
    if (!el) return
    const measure = () => {
      // 每个图标约 48px，底部再留 48px 给「…」按钮。
      const available = Math.max(48, (el.clientHeight || 0) - 48)
      setCollapsedVisible(Math.max(1, Math.min(flatNavItems.length, Math.floor(available / 48))))
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [sidebarCollapsed, flatNavItems.length])

  useEffect(() => {
    if (!sidebarCollapsed) setMoreOpen(false)
  }, [sidebarCollapsed])

  useEffect(() => {
    let cancelled = false
    const refresh = () => {
      void refreshPluginNav().then((next) => {
        if (!cancelled && next) setPluginNav(next)
      })
    }
    refresh()
    window.addEventListener("focus", refresh)
    window.addEventListener(PLUGINS_CHANGED_EVENT, refresh)
    return () => {
      cancelled = true
      window.removeEventListener("focus", refresh)
      window.removeEventListener(PLUGINS_CHANGED_EVENT, refresh)
    }
  }, [])

  return (
    <aside
      data-no-tip
      className={cn(
        "relative z-30 flex flex-col shrink-0 h-full max-h-full rounded-none bg-sidebar transition-[width,background-color] duration-200 ease-ease-out-expo select-none",
        "md:max-lg:absolute md:max-lg:left-0 md:max-lg:top-0 md:max-lg:rounded-r-[16px] md:max-lg:shadow-lg",
        "lg:rounded-r-workspace lg:shadow-none",
        "pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]",
        "w-64",
        sidebarCollapsed ? "md:w-[72px]" : "md:w-64",
      )}
    >
      {!isDesktopShell && (
      <div
        className={cn(
          "flex shrink-0",
          sidebarCollapsed
            ? "items-center gap-3 p-5 md:flex-col md:items-center md:gap-3 md:px-3 md:py-5"
            : "items-center gap-3 p-5",
        )}
      >
          <button
            type="button"
            onClick={() => {
              handleNavClick()
              navigate("/")
            }}
            className={cn(
              "flex items-center gap-3 min-w-0 text-left outline-none focus-ring rounded-[10px]",
              sidebarCollapsed && "md:justify-center",
            )}
          >
            <AppLogo size="md" className="h-8 w-8 rounded-[5px] ring-0" />
            <div className={cn("min-w-0", sidebarCollapsed && "md:hidden")}>
              <div className="text-lg font-bold leading-tight text-ink">
                {BRAND_CONFIG.name}
              </div>
              <div className="text-overline leading-tight text-ink-disabled">
                AI知识工作台
              </div>
            </div>
          </button>

        <button
          type="button"
          onClick={toggleSidebar}
          className={cn(
            "hidden md:flex h-11 w-11 shrink-0 items-center justify-center rounded-[10px] border border-line-light bg-paper-2 text-ink-soft transition-fine can-hover:hover:border-primary/30 can-hover:hover:bg-surface can-hover:hover:text-ink focus-ring",
            !sidebarCollapsed && "ml-auto",
          )}
          aria-label={sidebarCollapsed ? "展开侧边栏" : "折叠侧边栏"}
          title={sidebarCollapsed ? "展开侧边栏" : "折叠侧边栏"}
        >
          {sidebarCollapsed ? (
            <PanelLeftOpen className="h-4 w-4" strokeWidth={2} />
          ) : (
            <PanelLeftClose className="h-4 w-4" strokeWidth={2} />
          )}
        </button>
        </div>
      )}

      {/* 导航分组（10px 圆角与无投影灰底激活态） */}
      <nav
        ref={navRef}
        aria-label="主导航"
        className={cn(
          "relative flex-1 min-h-0 py-2",
          sidebarCollapsed
            ? "overflow-visible px-4 md:px-2"
            : "overflow-y-auto scroll-thin px-4",
        )}
      >
        {sidebarCollapsed ? (
          <div className="flex flex-col items-center gap-1">
            {(() => {
              const overflow = flatNavItems.length > collapsedVisible
              const visibleCount = overflow ? Math.max(1, collapsedVisible - 1) : flatNavItems.length
              return (
                <>
                  {flatNavItems.slice(0, visibleCount).map((item) => (
                    <SidebarNavItem
                      key={item.to}
                      item={item}
                      collapsed
                      onNavigate={() => {
                        setMoreOpen(false)
                        handleNavClick()
                      }}
                      showTrash={crisis && item.to !== "/chat"}
                      onDelete={() => hideItem(item)}
                    />
                  ))}
                  {overflow ? (
                    <button
                      type="button"
                      onClick={() => setMoreOpen((open) => !open)}
                      title="更多"
                      aria-label="更多导航"
                      aria-expanded={moreOpen}
                      className="flex h-11 w-11 items-center justify-center rounded-[10px] text-ink-soft transition-fine hover:bg-black/[0.04] hover:text-ink dark:hover:bg-white/[0.05]"
                    >
                      <MoreHorizontal className="h-5 w-5" strokeWidth={2} />
                    </button>
                  ) : null}
                  {overflow && moreOpen ? (
                    <div className="absolute bottom-14 left-[calc(100%+0.5rem)] z-50 max-h-[70vh] w-56 overflow-y-auto rounded-xl border border-line-light bg-paper p-1.5 shadow-xl">
                      {flatNavItems.slice(visibleCount).map((item) => (
                        <SidebarNavItem
                          key={item.to}
                          item={item}
                          collapsed={false}
                          onNavigate={() => {
                            setMoreOpen(false)
                            handleNavClick()
                          }}
                          showTrash={crisis && item.to !== "/chat"}
                          onDelete={() => hideItem(item)}
                        />
                      ))}
                    </div>
                  ) : null}
                </>
              )
            })()}
          </div>
        ) : (
          <div className="space-y-4">
            {navGroups.map((group, gi) => {
              const items = group.items.filter((item) => !deleted.has(item.to))
              const personal = group.title === "个人"
              const allPluginItems = pluginNav?.items ?? []
              const pluginTotal = pluginNav?.total ?? 0
              const pluginItems = allPluginItems.filter((entry) => entry.group === "plugins")
              const extraItems =
                group.title === "主要"
                  ? allPluginItems.filter((entry) => entry.group === "main")
                  : group.title === "学习"
                    ? allPluginItems.filter((entry) => entry.group === "learning")
                    : []
              const pluginGroup =
                personal && pluginItems.length > 0 ? (
                  <div key="plugin-pages" className={cn(sidebarCollapsed && "md:pt-1")}>
                    <div className="mb-2 px-2 text-overline text-ink-disabled">插件页面</div>
                    <div className="space-y-1">
                      {pluginItems.map((entry) => (
                        <SidebarNavItem
                          key={entry.key}
                          item={{ label: entry.label, to: entry.to, icon: entry.icon }}
                          collapsed={false}
                          onNavigate={handleNavClick}
                          showTrash={false}
                          onDelete={() => {}}
                        />
                      ))}
                      {pluginTotal > pluginItems.length ? (
                        <SidebarNavItem
                          item={{ label: "更多", to: "/plugins", icon: Puzzle }}
                          collapsed={false}
                          onNavigate={handleNavClick}
                          showTrash={false}
                          onDelete={() => {}}
                        />
                      ) : null}
                    </div>
                  </div>
                ) : null
              if (items.length === 0) {
                return <Fragment key={gi}>{pluginGroup}</Fragment>
              }
              return (
                <Fragment key={gi}>
                  {pluginGroup}
                  <div>
                    {group.title && (
                      <div className="mb-2 px-2 text-overline text-ink-disabled">
                        {group.title}
                      </div>
                    )}
                    <div className="space-y-1">
                      {items.map((item) => (
                        <SidebarNavItem
                          key={item.to}
                          item={item}
                          collapsed={false}
                          onNavigate={handleNavClick}
                          showTrash={crisis && item.to !== "/chat"}
                          onDelete={() => hideItem(item)}
                        />
                      ))}
                      {extraItems.map((entry) => (
                        <SidebarNavItem
                          key={entry.key}
                          item={{ label: entry.label, to: entry.to, icon: entry.icon }}
                          collapsed={false}
                          onNavigate={handleNavClick}
                          showTrash={false}
                          onDelete={() => {}}
                        />
                      ))}
                    </div>
                  </div>
                </Fragment>
              )
            })}
          </div>
        )}
      </nav>

      <div
        className={cn(
          "shrink-0 flex items-center gap-2",
          sidebarCollapsed ? "p-4 md:flex-col md:p-2" : "p-4",
        )}
      >
        <CloudSyncPill collapsed={sidebarCollapsed} onNavigate={handleNavClick} />

        <button
          type="button"
          onClick={toggleTheme}
          className="h-9 w-9 rounded-[10px] flex items-center justify-center text-ink-disabled can-hover:hover:bg-black/[0.04] dark:can-hover:hover:bg-white/[0.05] can-hover:hover:text-ink transition-fine focus-ring shrink-0"
          aria-label={isDark ? "切换到浅色模式" : "切换到深色模式"}
          title={isDark ? "切换到浅色模式" : "切换到深色模式"}
        >
          {isDark ? <Sun className="w-4 h-4" strokeWidth={2} /> : <Moon className="w-4 h-4" strokeWidth={2} />}
        </button>
      </div>
    </aside>
  )
}
