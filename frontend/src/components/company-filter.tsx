import type { Company } from "@/api/types"
import { CompanyAvatar } from "@/components/company-avatar"
import {
  Combobox,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxInput,
  ComboboxItem,
  ComboboxList,
} from "@/components/ui/combobox"

// shadcn's Combobox as a searchable company filter: type to narrow the
// list, pick one, or × to show all companies again.
export function CompanyFilter({
  companies,
  value,
  onChange,
}: {
  companies: Company[]
  value?: number
  onChange: (id: number | undefined) => void
}) {
  const selected = companies.find((c) => c.id === value) ?? null
  return (
    <Combobox
      items={companies}
      value={selected}
      onValueChange={(picked) => onChange(picked?.id)}
      itemToStringLabel={(c) => c.name}
      isItemEqualToValue={(a, b) => a.id === b.id}
    >
      <ComboboxInput
        aria-label="Company"
        placeholder="All companies"
        showClear={selected !== null}
        className="w-full bg-background sm:w-64"
      />
      <ComboboxContent>
        <ComboboxEmpty>No companies match.</ComboboxEmpty>
        <ComboboxList>
          {(c: Company) => (
            <ComboboxItem key={c.id} value={c}>
              <CompanyAvatar name={c.name} />
              {c.name}
            </ComboboxItem>
          )}
        </ComboboxList>
      </ComboboxContent>
    </Combobox>
  )
}
