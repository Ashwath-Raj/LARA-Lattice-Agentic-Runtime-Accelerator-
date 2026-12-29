import { ChartNoAxesCombined, Search, ShieldCheck, type LucideIcon } from 'lucide-react'

// The overview, route map and agent fleet use one visual identity per specialist.
const specialists = new Map<string, LucideIcon>([
  ['agent:research', Search],
  ['agent:analysis', ChartNoAxesCombined],
  ['agent:verification', ShieldCheck],
])

export const specialistIcon = (id: string) => specialists.get(id)
