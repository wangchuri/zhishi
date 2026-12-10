import { cn } from "@/lib/utils"
import { MarkdownWithMath, markdownProseDangerClass } from "@/components/blocks/MarkdownWithMath"
import { ThinkingLabel } from "@/components/blocks/ThinkingLabel"
import { InlineHtmlFrame } from "@/components/blocks/InlineHtmlFrame"
import { maskStreamingHtml } from "@/components/blocks/streamingHtmlMask"

/**
 * 流式助手正文：每个 chunk 都直接交给 MarkdownWithMath 渲染。
 *
 * 以前的实现只渲染最后一个换行之前的内容，当前行保持纯文本逐字动画；
 * 结果模型输出标题、粗体、列表、LaTeX 时，最后一行会一直显示原始 md 源码，
 * 要等换行或整段结束才成型。现在流式阶段也实时渲染 Markdown，光标由
 * ChatMessage 统一显示。
 *
 * 「正在绘图…」单独占一行：它是状态条，不是正文的一部分，
 * 之前 `inline-flex` 跟在文字流里，位置看着像乱入的小横条。
 */
export function StreamingInk({
  text,
  crimson = false,
  className,
}: {
  text: string
  crimson?: boolean
  className?: string
}) {
  const { text: visible, drawing, streamingHtml } = maskStreamingHtml(text)

  // 流式阶段也直接把整段交给 Markdown 渲染。以前只渲染最后一个换行之前的内容，
  // 当前行会一直显示 **原始 md 源码**，直到换行才成型；标题、粗体、列表、公式
  // 都要等很久。这里改为实时渲染完整可见文本，ChatMessage 已有的光标负责"正在写"。
  return (
    <div className={cn("leading-relaxed", crimson ? "text-danger" : "text-ink", className)}>
      {visible.trim() ? (
        <MarkdownWithMath proseClass={crimson ? markdownProseDangerClass : undefined}>
          {visible}
        </MarkdownWithMath>
      ) : null}
            {streamingHtml ? (
        <div className="mt-2 overflow-hidden rounded-lg border border-line-light bg-surface">
          <InlineHtmlFrame html={streamingHtml} />
          <div className="flex items-center gap-1 border-t border-line-light/70 px-2.5 py-1.5 text-caption text-ink-tertiary">
            <span className="w-1.5 h-1.5 shrink-0 rounded-full bg-sea animate-pulse" />
            正在绘制
          </div>
        </div>
      ) : drawing ? (
        <div className="mt-2 flex items-center gap-1 text-caption text-ink-tertiary">
          <span className="w-1.5 h-1.5 shrink-0 rounded-full bg-sea animate-pulse" />
          <ThinkingLabel prefix="正在绘图" active />
        </div>
      ) : null}
    </div>
  )
}

