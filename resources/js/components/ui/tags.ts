export const tagSeparator = /[,،\r\n]+/

export function parseTags(value: string): string[] {
  const seen = new Set<string>()
  return value.split(tagSeparator).map(part => part.trim()).filter(tag => {
    const key = tag.toLowerCase()
    if (!key || seen.has(key)) return false
    seen.add(key)
    return true
  })
}
