import { Link, useNavigate } from "react-router-dom"
import { ArrowLeft, ShieldCheck } from "lucide-react"

import { AppLogo } from "@/components/layout/AppLogo"
import { BRAND_CONFIG } from "@/lib/brand"

type LegalDoc = "terms" | "privacy"

const UPDATED_AT = "2026年12月9日"

const terms: Array<{ title: string; body: string[] }> = [
  {
    title: "1. 服务说明",
    body: [
      `${BRAND_CONFIG.name} 是一款面向个人学习者的 AI 知识工作台，提供资料整理、知识图谱、学习规划、刷题与 AI 对话等功能。`,
      "AI 生成内容仅用于辅助学习和信息整理，不构成法律、医疗、投资等专业建议；涉及重要判断时请自行核实。",
    ],
  },
  {
    title: "2. 账号与注册",
    body: [
      "你需使用真实、有效的邮箱注册账号，并确认已年满 18 周岁。账号仅限本人使用。",
      "请妥善保管账号、密码及验证码。因你主动泄露或设备被他人使用造成的损失，由你自行承担。",
    ],
  },
  {
    title: "3. 使用规范",
    body: [
      "你不得利用本服务上传、生成或传播违法违规、侵犯他人权益、危害网络安全的内容。",
      "不得对服务进行反向工程、恶意爬取、批量注册、攻击或干扰其他用户正常使用。",
      "你上传的资料应为你合法拥有或有权使用的资料；因资料权属产生的争议由你自行负责。",
    ],
  },
  {
    title: "4. 内容与知识产权",
    body: [
      "你上传的文档、笔记等内容归你或原权利人所有；你授予我们在提供服务所必需范围内处理这些内容。",
      "产品界面、代码、品牌及相关素材的知识产权归我们或授权方所有。",
    ],
  },
  {
    title: "5. 服务变更与终止",
    body: [
      "我们可能根据产品发展调整功能、限制或停止部分服务，并尽可能提前通知。",
      "若你违反本协议或法律法规，我们有权限制、暂停或终止你的账号使用。",
    ],
  },
  {
    title: "6. 免责声明",
    body: [
      "我们会尽力保障服务稳定，但不承诺服务完全无中断、无错误。",
      "因网络、第三方模型服务、设备故障或不可抗力导致的服务中断，我们在法律允许范围内不承担责任。",
    ],
  },
  {
    title: "7. 联系我们",
    body: [
      "如对本协议有疑问，可通过应用内反馈或官方支持渠道联系我们。",
    ],
  },
]

const privacy: Array<{ title: string; body: string[] }> = [
  {
    title: "1. 我们收集哪些信息",
    body: [
      "账号信息：邮箱地址、账号标识、登录状态及必要的时间信息。",
      "学习数据：你上传的资料、笔记、对话、学习记录、刷题记录等。",
      "设备与日志：为保障安全和排查问题，可能记录设备类型、浏览器/系统版本、IP、错误日志等必要信息。",
    ],
  },
  {
    title: "2. 我们如何使用信息",
    body: [
      "用于提供登录、同步、资料解析、知识图谱、学习规划、刷题和 AI 对话等核心功能。",
      "用于保障账号安全、防止滥用、排查故障和改善产品体验。",
      "未经你同意，我们不会将你的学习内容用于与本服务无关的用途。",
    ],
  },
  {
    title: "3. 存储与安全",
    body: [
      "登录账号后，学习数据与账号绑定，并在你的设备和服务端之间同步。",
      "我们采取访问控制、传输加密等合理措施保护数据；但请理解互联网环境不存在绝对安全。",
    ],
  },
  {
    title: "4. 第三方服务",
    body: [
      "为实现 AI 对话、文档解析等功能，可能在必要范围内调用第三方模型或解析服务。",
      "我们仅提供完成对应功能所需的内容，并要求服务方按约定保护数据。",
    ],
  },
  {
    title: "5. 你的权利",
    body: [
      "你可以查看、修改账号信息，删除自己上传的资料和对话记录。",
      "你可以申请注销账号；注销后相关数据将按法律要求和我们公布的规则处理。",
    ],
  },
  {
    title: "6. 未成年人保护",
    body: [
      "本服务面向年满 18 周岁的用户。若你未满 18 周岁，请在监护人陪同下阅读并决定是否使用。",
    ],
  },
  {
    title: "7. 政策更新与联系",
    body: [
      "我们可能根据功能或法律要求更新本政策，更新后会在应用内展示。",
      "如对隐私保护有疑问或需要行使权利，可通过应用内反馈或官方支持渠道联系我们。",
    ],
  },
]

export function LegalPage({ doc }: { doc: LegalDoc }) {
  const navigate = useNavigate()
  const isTerms = doc === "terms"
  const title = isTerms ? "用户协议" : "隐私政策"
  const sections = isTerms ? terms : privacy

  return (
    <div className="h-full overflow-y-auto scroll-thin bg-paper">
      <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col px-5 pb-16 pt-6 md:px-8 md:pt-10">
        <div className="mb-8 flex items-center justify-between gap-4">
          <Link
            to="/login"
            onClick={(event) => {
              event.preventDefault()
              navigate(-1)
            }}
            className="inline-flex items-center gap-1.5 text-small text-ink-soft transition-colors hover:text-sea"
          >
            <ArrowLeft className="h-4 w-4" strokeWidth={2} />
            返回
          </Link>
          <div className="flex items-center gap-2 text-ink-tertiary">
            <AppLogo className="h-6 w-6" />
            <span className="text-caption font-medium">{BRAND_CONFIG.name}</span>
          </div>
        </div>

        <div className="flex items-start gap-3">
          <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-sea-subtle text-sea">
            <ShieldCheck className="h-5 w-5" strokeWidth={2} />
          </span>
          <div>
            <h1 className="font-display text-display-m text-ink">{title}</h1>
            <p className="mt-1 text-caption text-ink-tertiary">更新日期：{UPDATED_AT}</p>
          </div>
        </div>

        <div className="mt-8 space-y-7">
          {sections.map((section) => (
            <section key={section.title}>
              <h2 className="text-body font-semibold text-ink">{section.title}</h2>
              <div className="mt-2 space-y-2">
                {section.body.map((paragraph) => (
                  <p key={paragraph} className="text-small leading-relaxed text-ink-soft">
                    {paragraph}
                  </p>
                ))}
              </div>
            </section>
          ))}
        </div>

        <div className="mt-10 rounded-xl border border-line-soft bg-surface/60 px-4 py-3 text-caption leading-relaxed text-ink-tertiary">
          本页面为 {BRAND_CONFIG.name} 产品内协议文本。正式发布前，运营主体可根据法律法规和产品实际情况进行更新。
        </div>
      </div>
    </div>
  )
}
