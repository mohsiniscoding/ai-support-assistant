import { useInfiniteQuery } from "@tanstack/react-query"
import { Plus } from "lucide-react"
import { Link } from "react-router"

import { conversationsApi } from "@/api/chat"
import type { Company, ConversationSummary } from "@/api/types"
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSkeleton,
  useSidebar,
} from "@/components/ui/sidebar"
import { Spinner } from "@/components/ui/spinner"
import { plural, timeAgo } from "@/lib/format"
import { CompanySwitcher } from "./CompanySwitcher"

// The company's chats, newest first, 20 at a time (the API's page size).
export function ChatSidebar({
  companies,
  company,
  conversationId,
  onCompanyChange,
}: {
  companies: Company[]
  company?: Company
  conversationId?: number
  onCompanyChange: (id: number) => void
}) {
  const { setOpenMobile } = useSidebar()
  const chats = useInfiniteQuery({
    queryKey: ["conversations", "sidebar", company?.id],
    queryFn: ({ pageParam }) =>
      conversationsApi.list({ company: company?.id, page: pageParam }),
    initialPageParam: 1,
    getNextPageParam: (last, pages) => (last.next ? pages.length + 1 : null),
    enabled: company !== undefined,
  })
  const all = chats.data?.pages.flatMap((page) => page.results) ?? []
  const close = () => setOpenMobile(false) // on phones the sidebar is a sheet

  return (
    // Sits below the app header, like shadcn's sidebar-16 block.
    <Sidebar className="top-(--header-height) h-[calc(100svh-var(--header-height))]!">
      <SidebarHeader>
        <CompanySwitcher
          companies={companies}
          company={company}
          onChange={(id) => {
            onCompanyChange(id)
            close()
          }}
        />
        {company && (
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton
                asChild
                variant="outline"
                className="justify-center bg-background"
              >
                <Link to={`/chat?company=${company.id}`} onClick={close}>
                  <Plus /> New chat
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        )}
      </SidebarHeader>

      <SidebarContent>
        {chats.isPending && company && (
          <SidebarGroup>
            <SidebarMenu>
              {[1, 2, 3].map((n) => (
                <SidebarMenuItem key={n}>
                  <SidebarMenuSkeleton />
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroup>
        )}

        {chats.isSuccess && all.length === 0 && (
          <SidebarGroup>
            <p className="px-2 text-sm text-muted-foreground">No chats yet.</p>
          </SidebarGroup>
        )}

        {groupByDay(all).map(([label, items]) => (
          <SidebarGroup key={label}>
            <SidebarGroupLabel>{label}</SidebarGroupLabel>
            <SidebarMenu>
              {items.map((chat) => (
                <SidebarMenuItem key={chat.id}>
                  <SidebarMenuButton
                    asChild
                    size="lg"
                    isActive={chat.id === conversationId}
                  >
                    <Link to={`/chat?conversation=${chat.id}`} onClick={close}>
                      <div className="grid min-w-0 flex-1 leading-tight">
                        <span className="truncate">{chat.preview}</span>
                        <span className="truncate text-xs text-muted-foreground">
                          {plural(chat.exchange_count, "message")} ·{" "}
                          {timeAgo(chat.last_activity)}
                        </span>
                      </div>
                    </Link>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroup>
        ))}

        {chats.hasNextPage && (
          <SidebarGroup className="pt-0">
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton
                  className="text-muted-foreground"
                  disabled={chats.isFetchingNextPage}
                  onClick={() => chats.fetchNextPage()}
                >
                  {chats.isFetchingNextPage && <Spinner />}
                  Show more
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarGroup>
        )}
      </SidebarContent>
    </Sidebar>
  )
}

const DAY = 24 * 3600 * 1000

// Today, Yesterday, Previous 7 days, Older — in that order, skipping empty
// groups. The list is already sorted by last activity.
function groupByDay(chats: ConversationSummary[], now = new Date()) {
  const today = new Date(now).setHours(0, 0, 0, 0)
  const groups = new Map<string, ConversationSummary[]>()
  for (const chat of chats) {
    const time = new Date(chat.last_activity).getTime()
    const label =
      time >= today
        ? "Today"
        : time >= today - DAY
          ? "Yesterday"
          : time >= today - 7 * DAY
            ? "Previous 7 days"
            : "Older"
    groups.set(label, [...(groups.get(label) ?? []), chat])
  }
  return [...groups]
}
