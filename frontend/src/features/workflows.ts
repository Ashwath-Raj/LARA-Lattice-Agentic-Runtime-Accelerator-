import { FileSearch, HardHat } from 'lucide-react'
import type { Purpose } from '../api/domain'

export function workflowType(value: string | null) {
  return value === 'incident_investigation' || value === 'inspection_maintenance' ? value : undefined
}

export const purposes: { id: Purpose; name: string; description: string; Icon: typeof FileSearch }[] = [
  {
    id: 'incident_investigation',
    name: 'Incident investigation',
    description: 'Trace an incident to readings and procedure records.',
    Icon: FileSearch,
  },
  {
    id: 'inspection_maintenance',
    name: 'Inspection review',
    description: 'Turn an inspection report into a maintenance draft.',
    Icon: HardHat,
  },
]
