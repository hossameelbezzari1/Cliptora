type ClassValue =
  | string
  | number
  | boolean
  | null
  | undefined
  | ClassValue[]
  | Record<string, boolean | null | undefined>

function flatten(value: ClassValue, out: string[]): void {
  if (!value) return
  if (typeof value === 'string' || typeof value === 'number') {
    const trimmed = String(value).trim()
    if (trimmed) out.push(trimmed)
    return
  }
  if (Array.isArray(value)) {
    for (const item of value) flatten(item, out)
    return
  }
  if (typeof value === 'object') {
    for (const [key, enabled] of Object.entries(value)) {
      if (enabled) out.push(key)
    }
  }
}

export function cn(...inputs: ClassValue[]): string {
  const classes: string[] = []
  for (const input of inputs) flatten(input, classes)
  return classes.join(' ')
}
