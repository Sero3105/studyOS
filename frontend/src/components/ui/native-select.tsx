import * as React from "react"
import { cn } from "cn"
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "./select"

/*
 * Stessa interfaccia di un <select> (value, onChange, <option>), ma con il menu
 * disegnato da Radix: quello nativo del sistema non si può stilizzare.
 */

// Radix non accetta voci con value "": le voci "Nessuna"/"Tutte" usano questo segnaposto.
const EMPTY = "__empty"

type OptionProps = { value: string | number; disabled?: boolean; children: React.ReactNode }

type NativeSelectProps = {
  value: string | number
  onChange: (event: React.ChangeEvent<HTMLSelectElement>) => void
  children: React.ReactNode
  className?: string
  id?: string
  name?: string
  required?: boolean
  disabled?: boolean
  "aria-label"?: string
}

function NativeSelect({ value, onChange, children, className, name, required, disabled, ...props }: NativeSelectProps) {
  // Un campo obbligatorio vuoto deve restare vuoto, o il form lo darebbe per compilato.
  const current = String(value) || (required ? "" : EMPTY)
  const emptyOption = React.Children.toArray(children).find((child) => React.isValidElement<OptionProps>(child) && child.props.value === "")
  return (
    <Select
      value={current}
      // "" arriva solo dal <select> nascosto di Radix mentre le voci si caricano: va ignorato.
      onValueChange={(next) => { if (next) onChange({ target: { value: next === EMPTY ? "" : next, name: name ?? "" } } as React.ChangeEvent<HTMLSelectElement>) }}
      name={name}
      required={required}
      disabled={disabled}
    >
      <SelectTrigger
        className={cn("min-w-0 data-[size=default]:h-10 md:data-[size=default]:h-9 dark:bg-input/30", className)}
        {...props}
      >
        <SelectValue placeholder={React.isValidElement<OptionProps>(emptyOption) ? emptyOption.props.children : "—"} />
      </SelectTrigger>
      <SelectContent position="popper" align="start">{children}</SelectContent>
    </Select>
  )
}

function NativeSelectOption({ value, ...props }: OptionProps) {
  return <SelectItem value={String(value) || EMPTY} {...props} />
}

function NativeSelectOptGroup({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <SelectGroup>
      <SelectLabel>{label}</SelectLabel>
      {children}
    </SelectGroup>
  )
}

export { NativeSelect, NativeSelectOptGroup, NativeSelectOption }
