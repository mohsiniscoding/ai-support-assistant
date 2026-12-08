import { useQuery } from "@tanstack/react-query"
import { Building2, FileText, Pencil, Plus, Upload } from "lucide-react"
import { useState } from "react"
import { Link } from "react-router"

import { companiesApi } from "@/api/companies"
import type { Company } from "@/api/types"
import { CompanyAvatar } from "@/components/company-avatar"
import { CompanyFilter } from "@/components/company-filter"
import { ListPagination } from "@/components/list-pagination"
import { Alert, AlertAction, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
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
import { CompanyFormDialog } from "./CompanyFormDialog"
import { UploadGuidelinesDialog } from "./UploadGuidelinesDialog"

type OpenDialog =
  | { kind: "add" }
  | { kind: "edit"; company: Company }
  | { kind: "upload"; company: Company }
  | null

// The companies and the guidelines the assistant answers from, A to Z.
// The API returns them all, so filtering and paging happen here.
export function CompaniesPage() {
  const { companyId, page, size, update, hrefFor } = useListParams()
  const companies = useQuery({
    queryKey: ["companies"],
    queryFn: companiesApi.list,
  })
  const [dialog, setDialog] = useState<OpenDialog>(null)
  const close = () => setDialog(null)

  const all = companies.data ?? []
  const shown = companyId ? all.filter((c) => c.id === companyId) : all
  const rows = shown.slice((page - 1) * size, page * size)

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-heading text-2xl font-semibold tracking-tight">
            Companies
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Companies and the guidelines the assistant answers from.
          </p>
        </div>
        {all.length > 0 && (
          <Button onClick={() => setDialog({ kind: "add" })}>
            <Plus /> Add company
          </Button>
        )}
      </div>

      {companies.isError && (
        <Alert variant="destructive">
          <AlertDescription>{companies.error.message}</AlertDescription>
          <AlertAction>
            <Button
              size="sm"
              variant="outline"
              onClick={() => companies.refetch()}
            >
              Try again
            </Button>
          </AlertAction>
        </Alert>
      )}

      {companies.data?.length === 0 && (
        <Empty className="border bg-background">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <Building2 />
            </EmptyMedia>
            <EmptyTitle>Add your first company</EmptyTitle>
            <EmptyDescription>
              Upload a company's support guidelines and the assistant will
              answer its customers from them.
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button onClick={() => setDialog({ kind: "add" })}>
              <Plus /> Add company
            </Button>
          </EmptyContent>
        </Empty>
      )}

      {(companies.isPending || all.length > 0) && (
        <>
          <div className="flex items-center justify-between gap-4">
            <CompanyFilter
              companies={all}
              value={companyId}
              onChange={(id) => update({ company: id, page: 1 })}
            />
            {companies.data && (
              <span className="shrink-0 text-sm text-muted-foreground">
                {plural(all.length, "company", "companies")}
              </span>
            )}
          </div>

          <Card className="gap-0 py-0">
            <Table className="table-fixed">
              <TableHeader>
                <TableRow>
                  <TableHead className="pl-4">Company ↑</TableHead>
                  <TableHead className="hidden w-64 md:table-cell">
                    Guidelines
                  </TableHead>
                  <TableHead className="hidden w-32 lg:table-cell">
                    Updated
                  </TableHead>
                  <TableHead className="hidden w-24 text-right sm:table-cell">
                    Chats
                  </TableHead>
                  <TableHead className="w-14 lg:w-44">
                    <span className="sr-only">Update guidelines</span>
                  </TableHead>
                  <TableHead className="w-14 pr-4 lg:w-24">
                    <span className="sr-only">Edit</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {companies.isPending &&
                  Array.from({ length: size }, (_, n) => (
                    <TableRow key={n}>
                      <TableCell colSpan={6} className="px-4">
                        <Skeleton className="h-9 w-full" />
                      </TableCell>
                    </TableRow>
                  ))}
                {rows.map((company) => (
                  <TableRow key={company.id}>
                    <TableCell className="pl-4">
                      <div className="flex min-w-0 items-center gap-3">
                        <CompanyAvatar
                          name={company.name}
                          className="size-8 [&>span]:text-sm"
                        />
                        <div className="min-w-0">
                          <div className="truncate font-medium">
                            {company.name}
                          </div>
                          <div className="truncate text-xs text-muted-foreground">
                            {company.description || "No description"}
                          </div>
                        </div>
                      </div>
                    </TableCell>
                    <TableCell className="hidden md:table-cell">
                      {company.guidelines_filename ? (
                        <span className="flex min-w-0 items-center gap-2">
                          <FileText className="size-4 shrink-0 text-muted-foreground" />
                          <span className="truncate">
                            {company.guidelines_filename}
                          </span>
                          <Badge variant="secondary">
                            v{company.guidelines_version}
                          </Badge>
                        </span>
                      ) : (
                        <span className="text-muted-foreground">
                          No guidelines
                        </span>
                      )}
                    </TableCell>
                    <TableCell
                      className="hidden text-muted-foreground lg:table-cell"
                      title={
                        company.guidelines_updated_at
                          ? new Date(
                              company.guidelines_updated_at
                            ).toLocaleString()
                          : undefined
                      }
                    >
                      {company.guidelines_updated_at
                        ? timeAgo(company.guidelines_updated_at)
                        : "—"}
                    </TableCell>
                    <TableCell className="hidden text-right tabular-nums sm:table-cell">
                      <Link
                        to={`/history?company=${company.id}`}
                        className="underline-offset-4 hover:underline"
                        aria-label={`${plural(company.conversation_count, "chat")} with ${company.name} in History`}
                      >
                        {company.conversation_count}
                      </Link>
                    </TableCell>
                    <TableCell>
                      <Button
                        size="sm"
                        variant="outline"
                        aria-label={`Update guidelines for ${company.name}`}
                        onClick={() => setDialog({ kind: "upload", company })}
                      >
                        <Upload />
                        <span className="hidden lg:inline">
                          Update guidelines
                        </span>
                      </Button>
                    </TableCell>
                    <TableCell className="pr-4">
                      <Button
                        size="sm"
                        variant="outline"
                        aria-label={`Edit ${company.name}`}
                        onClick={() => setDialog({ kind: "edit", company })}
                      >
                        <Pencil />
                        <span className="hidden lg:inline">Edit</span>
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Card>

          <ListPagination
            total={shown.length}
            page={page}
            size={size}
            hrefFor={hrefFor}
            onChange={update}
          />
        </>
      )}

      {dialog?.kind === "add" && <CompanyFormDialog onClose={close} />}
      {dialog?.kind === "edit" && (
        <CompanyFormDialog company={dialog.company} onClose={close} />
      )}
      {dialog?.kind === "upload" && (
        <UploadGuidelinesDialog company={dialog.company} onClose={close} />
      )}
    </div>
  )
}
