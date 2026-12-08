import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { History, MessageSquare } from "lucide-react"
import { Link, useNavigate } from "react-router"

import { conversationsApi } from "@/api/chat"
import { companiesApi } from "@/api/companies"
import { CompanyAvatar } from "@/components/company-avatar"
import { CompanyFilter } from "@/components/company-filter"
import { ListPagination } from "@/components/list-pagination"
import { Alert, AlertAction, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { plural, timeAgo } from "@/lib/format"
import { useListParams } from "@/lib/use-list-params"
import { cn } from "@/lib/utils"

// A finder for past chats. Opening one goes to the Chat page, where it can
// be read in full and continued.
export function HistoryPage() {
  const navigate = useNavigate()
  const { companyId, page, size, update, hrefFor } = useListParams()

  const companies = useQuery({
    queryKey: ["companies"],
    queryFn: companiesApi.list,
  })
  const chats = useQuery({
    queryKey: ["conversations", { company: companyId, page, size }],
    queryFn: () =>
      conversationsApi.list({ company: companyId, page, pageSize: size }),
    placeholderData: keepPreviousData, // keep rows visible while paging
  })

  const total = chats.data?.count ?? 0
  const companyName = companies.data?.find((c) => c.id === companyId)?.name
  // Filtered to one company, its column would repeat on every row.
  const showCompany = companyId === undefined

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-heading text-2xl font-semibold tracking-tight">
          History
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Your past chats with customers.
        </p>
      </div>

      <div className="flex items-center justify-between gap-4">
        <CompanyFilter
          companies={companies.data ?? []}
          value={companyId}
          onChange={(id) => update({ company: id, page: 1 })}
        />
        {chats.data && (
          <span className="shrink-0 text-sm text-muted-foreground">
            {plural(total, "chat")}
          </span>
        )}
      </div>

      {chats.isError && (
        <Alert variant="destructive">
          <AlertDescription>{chats.error.message}</AlertDescription>
          <AlertAction>
            <Button size="sm" variant="outline" onClick={() => chats.refetch()}>
              Try again
            </Button>
          </AlertAction>
        </Alert>
      )}

      {chats.data?.count === 0 && (
        <Empty className="border bg-background">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <History />
            </EmptyMedia>
            <EmptyTitle>
              {companyName
                ? `No chats for ${companyName} yet`
                : "Start your first chat"}
            </EmptyTitle>
            <EmptyDescription>
              Every message you send and the reply you get are kept here.
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button asChild>
              <Link to={companyId ? `/chat?company=${companyId}` : "/chat"}>
                <MessageSquare /> Start a chat
              </Link>
            </Button>
          </EmptyContent>
        </Empty>
      )}

      {(chats.isPending || (chats.data && chats.data.count > 0)) && (
        <Card className="gap-0 py-0">
          <Table
            className={cn(
              "table-fixed",
              chats.isPlaceholderData && "opacity-60"
            )}
          >
            <TableHeader>
              <TableRow>
                <TableHead className="hidden w-16 pl-4 sm:table-cell">
                  #
                </TableHead>
                <TableHead className="pl-4 sm:pl-2">First message</TableHead>
                {showCompany && (
                  <TableHead className="hidden w-52 md:table-cell">
                    Company
                  </TableHead>
                )}
                <TableHead className="hidden w-20 text-right md:table-cell">
                  Replies
                </TableHead>
                <TableHead className="w-32 text-right">
                  Last activity ↓
                </TableHead>
                <TableHead className="hidden w-20 pr-4 sm:table-cell">
                  <span className="sr-only">Open</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {chats.isPending &&
                Array.from({ length: size }, (_, n) => (
                  <TableRow key={n}>
                    <TableCell colSpan={6} className="px-4">
                      <Skeleton className="h-5 w-full" />
                    </TableCell>
                  </TableRow>
                ))}
              {chats.data?.results.map((chat) => {
                const href = `/chat?conversation=${chat.id}`
                return (
                  <TableRow
                    key={chat.id}
                    className="cursor-pointer"
                    onClick={() => navigate(href)}
                  >
                    <TableCell className="hidden pl-4 text-muted-foreground tabular-nums sm:table-cell">
                      {chat.id}
                    </TableCell>
                    <TableCell className="pl-4 sm:pl-2">
                      <span className="block truncate">{chat.preview}</span>
                      {/* On phones the company moves under the message. */}
                      <span className="block truncate text-xs text-muted-foreground md:hidden">
                        {chat.company.name}
                      </span>
                    </TableCell>
                    {showCompany && (
                      <TableCell className="hidden md:table-cell">
                        <span className="flex min-w-0 items-center gap-2">
                          <CompanyAvatar name={chat.company.name} />
                          <span className="truncate">{chat.company.name}</span>
                        </span>
                      </TableCell>
                    )}
                    <TableCell className="hidden text-right tabular-nums md:table-cell">
                      {chat.exchange_count}
                    </TableCell>
                    <TableCell
                      className="text-right text-muted-foreground"
                      title={new Date(chat.last_activity).toLocaleString()}
                    >
                      {timeAgo(chat.last_activity)}
                    </TableCell>
                    <TableCell className="hidden pr-4 text-right sm:table-cell">
                      <Button
                        asChild
                        size="sm"
                        variant="outline"
                        onClick={(event) => event.stopPropagation()}
                      >
                        <Link
                          to={href}
                          aria-label={`Open chat ${chat.id}: ${chat.preview}`}
                        >
                          Open
                        </Link>
                      </Button>
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </Card>
      )}

      <ListPagination
        total={total}
        page={page}
        size={size}
        hrefFor={hrefFor}
        onChange={update}
      />
    </div>
  )
}
