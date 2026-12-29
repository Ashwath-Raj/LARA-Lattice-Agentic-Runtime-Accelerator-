import { vi } from 'vitest'
import type { Identity, Highway } from '../api/domain'

export function member(role = 'operator'): Identity {
  return {
    principal_id: 'user_' + role,
    tenant_id: 'workshop',
    roles: [role],
    display_name: role + ' user',
    synthetic: true,
    attributes: {
      department: 'operations',
      project: 'workshop',
      clearance: 'internal',
      employment_status: 'active',
    },
  }
}
export const operator = member()
export const supervisor = member('supervisor')
export const admin = member('runtime_admin')
export const auditor = member('auditor')
export function route(identity: Identity = operator): Highway {
  const node = {
    classification: 'INTERNAL',
    selected: true,
    capabilities: ['research'],
    revision: null,
    effective_date: null,
    trust_score: 0.9,
    decision_id: 'decision',
    policy_id: 'policy',
  }
  return {
    route_id: 'route_1',
    task_id: 'preview',
    principal_id: identity.principal_id,
    graph_version: 3,
    resolved_at: '2026-01-01T00:00:00Z',
    purpose: 'incident_investigation',
    intent: 'Review report',
    required_capabilities: ['research'],
    missing_capabilities: [],
    status: 'RESOLVED',
    selected_path: ['workflow:inspect', 'agent:research'],
    selected_paths: [
      {
        capability: 'research',
        path: ['workflow:inspect', 'agent:research'],
        edge_ids: ['edge:1'],
        score_components: { trust: 0.9 },
        score: 0.9,
      },
    ],
    alternatives: [],
    excluded_candidates: [],
    permitted_tools: [],
    permitted_agents: ['agent:research'],
    permitted_sources: [],
    score_components: { trust: 0.9 },
    weights: { trust: 1 },
    score: 0.9,
    nodes: [
      { ...node, node_id: 'workflow:inspect', type: 'workflow', label: 'Inspect record' },
      { ...node, node_id: 'agent:research', type: 'agent', label: 'Research specialist' },
    ],
    edges: [
      {
        edge_id: 'edge:1',
        source: 'workflow:inspect',
        target: 'agent:research',
        edge_type: 'can_delegate_to',
        selected: true,
        weight: 0.9,
      },
    ],
  }
}
export const errorResponse = (message: string, status = 403) =>
  Response.json({ error: { message, code: 'ACCESS_DENIED', request_id: 'request_1' } }, { status })
type Handler = (request: RequestInit) => Response | Promise<Response>
export function runtime(user: Identity | null = operator, handlers: Record<string, Handler> = {}) {
  const calls: { path: string; init: RequestInit }[] = []
  const defaults: Record<string, Handler> = {
    '/auth/me': () => (user ? Response.json(user) : errorResponse('Sign in required', 401)),
    '/auth/options': () =>
      Response.json({ demo: true, identities: [operator, supervisor, admin, auditor] }),
    '/auth/demo-login': (req) => {
      const selected = [operator, supervisor, admin, auditor].find(
        (m) => m.principal_id === JSON.parse(String(req.body)).principal_id,
      )
      if (!selected) return errorResponse('Unknown account')
      user = selected
      return Response.json({ principal: user })
    },
    '/auth/logout': () => {
      user = null
      return new Response(null, { status: 204 })
    },
    '/tasks': () => Response.json([]),
    '/approvals': () => Response.json([]),
    '/health/runtime': () =>
      Response.json({
        status: 'ready',
        demo: true,
        repository: 'sqlite',
        version: '2.1.0',
        storage: 'local',
        graph_version: 3,
        sandbox: 'disabled',
        maintenance: 'simulated',
        model: {
          provider: 'ollama',
          model: 'local',
          status: 'available',
          max_classification: 'INTERNAL',
        },
      }),
    '/graph/routes/preview': () => Response.json(route(user || operator)),
    '/evolution/signals': () => Response.json({ signals: [], options: {} }),
    '/evolution/proposals': () => Response.json([]),
  }
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init = {}) => {
    const path = new URL(
      input instanceof Request ? input.url : String(input),
      location.origin,
    ).pathname.replace(/^\/api\/v1/, '')
    calls.push({ path, init })
    const handler = handlers[path] || defaults[path]
    return handler ? handler(init) : errorResponse('No fixture for ' + path, 404)
  })
  return calls
}
