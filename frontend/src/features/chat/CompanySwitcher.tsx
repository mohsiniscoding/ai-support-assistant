import { Check, ChevronsUpDown, Plus } from "lucide-react"
import { useState } from "react"

import type { Company } from "@/api/types"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar"
import { CompanyFormDialog } from "@/features/companies/CompanyFormDialog"
import { initial } from "@/lib/format"

// The team switcher from shadcn's sidebar-07 block: the company works like
// a workspace, and the chats below belong to it.
export function CompanySwitcher({
  companies,
  company,
  onChange,
}: {
  companies: Company[]
  company?: Company
  onChange: (id: number) => void
}) {
  const { isMobile } = useSidebar()
  const [adding, setAdding] = useState(false)

  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <SidebarMenuButton
              size="lg"
              aria-label="Switch company"
              className="data-[state=open]:bg-sidebar-accent data-[state=open]:text-sidebar-accent-foreground"
            >
              <Avatar className="size-8 rounded-lg after:rounded-lg">
                <AvatarFallback className="rounded-lg bg-sidebar-primary font-medium text-sidebar-primary-foreground">
                  {initial(company?.name)}
                </AvatarFallback>
              </Avatar>
              <div className="grid flex-1 text-left text-sm leading-tight">
                <span className="truncate font-medium">
                  {company?.name ?? "Choose a company"}
                </span>
                {company?.guidelines_version && (
                  <span className="truncate text-xs text-muted-foreground">
                    Guidelines v{company.guidelines_version}
                  </span>
                )}
              </div>
              <ChevronsUpDown className="ml-auto" />
            </SidebarMenuButton>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            className="w-(--radix-dropdown-menu-trigger-width) min-w-56 rounded-lg"
            align="start"
            side={isMobile ? "bottom" : "right"}
            sideOffset={4}
          >
            <DropdownMenuLabel className="text-xs text-muted-foreground">
              Companies
            </DropdownMenuLabel>
            {companies.map((c) => (
              <DropdownMenuItem
                key={c.id}
                onSelect={() => onChange(c.id)}
                className="gap-2 p-2"
              >
                <Avatar className="size-6 rounded-md after:rounded-md">
                  <AvatarFallback className="rounded-md bg-transparent text-xs">
                    {initial(c.name)}
                  </AvatarFallback>
                </Avatar>
                <span className="truncate">{c.name}</span>
                {c.id === company?.id && <Check className="ml-auto" />}
              </DropdownMenuItem>
            ))}
            <DropdownMenuSeparator />
            <DropdownMenuItem
              onSelect={() => setAdding(true)}
              className="gap-2 p-2"
            >
              <span className="flex size-6 items-center justify-center rounded-md border">
                <Plus className="size-4" />
              </span>
              <span className="text-muted-foreground">Add company</span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
      {adding && <CompanyFormDialog onClose={() => setAdding(false)} />}
    </SidebarMenu>
  )
}
