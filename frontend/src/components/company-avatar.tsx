import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { initial } from "@/lib/format"
import { cn } from "@/lib/utils"

// A company's initial in a small rounded square, so a company looks the
// same in the sidebar switcher, the filters and the tables. The avatar's own
// outline (its after: layer) is made square too, so there's one shape.
// Decorative: the name is always next to it.
export function CompanyAvatar({
  name,
  className,
}: {
  name: string
  className?: string
}) {
  return (
    <Avatar
      className={cn("size-5 rounded-md after:rounded-md", className)}
      aria-hidden="true"
    >
      <AvatarFallback className="rounded-md bg-transparent text-[11px] font-medium">
        {initial(name)}
      </AvatarFallback>
    </Avatar>
  )
}
