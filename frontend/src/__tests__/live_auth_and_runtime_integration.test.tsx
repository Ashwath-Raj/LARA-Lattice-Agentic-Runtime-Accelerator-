import { it, expect, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import App from '../App'
import { get, post, bindIdentity } from '../api/runtime'
import { errorResponse, operator, runtime } from '../test/runtime'

it('gates a deep link until login and preserves the requested destination', async () => {
  history.replaceState(null, '', '/app/tasks')
  const calls = runtime(null)
  render(<App />)
  const login = await screen.findByRole('button', { name: 'Continue as Operator' })
  expect(calls.some((c) => c.path === '/tasks')).toBe(false)
  fireEvent.click(login)
  expect(await screen.findByRole('heading', { name: 'Investigations' })).toBeVisible()
  // The heading can render before the app shell's query effect runs.
  await waitFor(() => expect(calls.find((c) => c.path === '/tasks')?.init.credentials).toBe('include'))
})
it('keeps a rejected provisioned login on the credentials form', async () => {
  runtime(null, {
    '/auth/options': () => Response.json({ demo: false, identities: [] }),
    '/auth/login': () => errorResponse('Invalid credentials', 401),
  })
  render(<App />)
  fireEvent.change(await screen.findByLabelText('Account ID'), { target: { value: 'reader' } })
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'invalid' } })
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
  expect(await screen.findByText('Invalid credentials')).toBeVisible()
  expect(screen.queryByRole('navigation')).toBeNull()
})
it('does not clear a restored session if sign-out fails on the server', async () => {
  runtime(operator, { '/auth/logout': () => errorResponse('Sign out unavailable', 503) })
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Account · operator user Operator' }))
  fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))
  expect(await screen.findByText('Sign out unavailable')).toBeVisible()
  expect(screen.getByRole('heading', { name: 'Overview' })).toBeInTheDocument()
})
it('binds the principal and idempotency key, and leaves multipart boundaries to fetch', async () => {
  const calls = runtime(operator, { '/files/upload': () => Response.json({ file_id: 'file_1' }) })
  bindIdentity(operator.principal_id)
  const form = new FormData()
  form.set('file', new Blob(['sample']), 'note.txt')
  await post('/files/upload', form, 'unique-key')
  const headers = new Headers(calls[0].init.headers)
  expect(headers.get('X-Lara-Principal')).toBe(operator.principal_id)
  expect(headers.get('Idempotency-Key')).toBe('unique-key')
  expect(headers.has('Content-Type')).toBe(false)
})
it('rejects a network error without inventing results', async () => {
  vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Offline'))
  await expect(get('/tasks')).rejects.toMatchObject({ code: 'NETWORK_ERROR' })
})
