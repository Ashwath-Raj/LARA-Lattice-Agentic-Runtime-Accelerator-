import { it, expect } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import App from '../App'
import { runtime, operator, supervisor, admin } from '../test/runtime'
import type { Approval } from '../api/domain'

function review(canDecide: boolean, blocker?: string) {
  history.replaceState(null, '', '/app/approvals?id=approval_1')
  const row: Approval = {
    approval_id: 'approval_1',
    task_id: 'tsk_0000000000000000',
    trace_id: 'trace_1',
    title: 'Inspection review',
    asset_id: 'FAN-31',
    owner_name: operator.display_name,
    requested_by: operator.principal_id,
    action: 'maintenance_request.request',
    risk: 'HIGH',
    status: 'PENDING',
    can_decide: canDecide,
    approval_blocker: blocker,
    created_at: '2026-01-01T00:00:00Z',
    expires_at: '2036-01-01T00:00:00Z',
    policy_id: 'review-policy',
    reason_code: 'SUPERVISOR_REQUIRED',
    decision_id: 'decision-1',
    package_hash: 'digest',
    redacted: false,
  }
  return runtime(canDecide ? supervisor : operator, {
    '/approvals': () => Response.json([row]),
    '/approvals/approval_1': () => Response.json(row),
  })
}
it('does not offer the requester a decision', async () => {
  review(false)
  render(<App />)
  expect(await screen.findByText(/different supervisor must decide/)).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Approve simulation' })).toBeNull()
})
it('offers rejection without approval when a verified draft is stale', async () => {
  review(true, 'Routing changed after this draft.')
  render(<App />)
  expect(await screen.findByText('Routing changed after this draft.')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Approve simulation' })).toBeNull()
  expect(screen.getByRole('button', { name: 'Reject' })).toBeDisabled()
})
it('requires a reason and confirmation before sending a supervisor decision', async () => {
  const calls = review(true)
  render(<App />)
  const approve = await screen.findByRole('button', { name: 'Approve simulation' })
  expect(approve).toBeDisabled()
  fireEvent.change(screen.getByRole('textbox', { name: /Reason for your decision/ }), {
    target: { value: 'Reviewed the current record.' },
  })
  fireEvent.click(approve)
  expect(screen.getByRole('button', { name: 'Confirm approval' })).toBeVisible()
  expect(calls.some((c) => c.path.endsWith('/decision'))).toBe(false)
})
it('blocks direct navigation to evolution controls by an operator', async () => {
  history.replaceState(null, '', '/app/evolution')
  const calls = runtime()
  render(<App />)
  expect(await screen.findByText('Page unavailable')).toBeVisible()
  expect(calls.some((c) => c.path.startsWith('/evolution/'))).toBe(false)
})
it('displays real signal state for administrators without automatically evaluating a candidate', async () => {
  history.replaceState(null, '', '/app/evolution')
  const calls = runtime(admin)
  render(<App />)
  expect(await screen.findByText('No signals recorded')).toBeVisible()
  expect(calls.some((c) => c.path.endsWith('/evaluate'))).toBe(false)
})
