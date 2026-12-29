import { it, expect } from 'vitest'
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react'
import App from '../App'
import { operator, runtime, supervisor } from '../test/runtime'

it('switches demo sessions and resolves a fresh route for the new principal', async () => {
  history.replaceState(null, '', '/app/highways')
  const calls = runtime()
  render(<App />)
  const requestedBy = () =>
    calls
      .filter((c) => c.path === '/graph/routes/preview')
      .map((c) => new Headers(c.init.headers).get('X-Lara-Principal'))
  await waitFor(() => expect(requestedBy()).toContain(operator.principal_id))
  fireEvent.click(screen.getByRole('button', { name: 'Account · operator user Operator' }))
  const account = await screen.findByRole('dialog', { name: 'Your account' })
  fireEvent.click(within(account).getByRole('button', { name: 'Switch identity' }))
  const picker = await screen.findByRole('dialog', { name: 'Switch identity' })
  fireEvent.click(await within(picker).findByRole('button', { name: 'Switch to Supervisor' }))
  await screen.findByRole('button', { name: 'Account · supervisor user Supervisor' })
  await waitFor(() => expect(requestedBy().at(-1)).toBe(supervisor.principal_id))
  const sent = calls.find((c) => c.path === '/auth/demo-login')
  expect(JSON.parse(String(sent?.init.body))).toEqual({ principal_id: supervisor.principal_id })
})
