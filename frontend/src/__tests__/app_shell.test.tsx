import { describe, it, expect } from 'vitest'
import { render, screen, fireEvent, within } from '@testing-library/react'
import App from '../App'
import { auditor, runtime } from '../test/runtime'

describe('Workbench shell', () => {
  it('uses the server profile and navigates without a full reload', async () => {
    runtime()
    render(<App />)
    await screen.findByRole('heading', { name: 'Overview' })
    const navigation = screen.getByRole('navigation', { name: 'Main' })
    expect(screen.getByRole('link', { name: 'LARA overview' })).toBeInTheDocument()
    expect(await screen.findByText('Synthetic demo')).toBeVisible()
    fireEvent.click(within(navigation).getByRole('link', { name: 'Investigations' }))
    expect(await screen.findByRole('heading', { name: 'Investigations' })).toBeVisible()
    expect(location.pathname).toBe('/app/tasks')
  })
  it('keeps the search results and navigation scoped to a read-only role', async () => {
    runtime(auditor)
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: /Search workspace (Ctrl|⌘) K/ }))
    expect(screen.getByLabelText('Search pages and investigations')).toHaveFocus()
    expect(screen.queryByText('Evolution Lab')).not.toBeInTheDocument()
    expect(screen.queryByText('Start investigation')).not.toBeInTheDocument()
  })
})

it('remembers compact navigation without removing named links or affecting the mobile menu', async () => {
  runtime()
  const app = render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Collapse navigation' }))
  expect(screen.getByRole('button', { name: 'Expand navigation' })).toHaveAttribute(
    'aria-expanded',
    'false',
  )
  expect(screen.getByRole('link', { name: 'Information Highways' })).toBeInTheDocument()
  app.unmount()
  render(<App />)
  const expand = await screen.findByRole('button', { name: 'Expand navigation' })
  fireEvent.click(screen.getByRole('button', { name: 'Open navigation' }))
  const drawer = screen.getByRole('dialog', { name: 'Menu' })
  expect(within(drawer).getByRole('link', { name: 'Audit Trail' })).toHaveTextContent('Audit Trail')
  fireEvent.click(within(drawer).getByRole('button', { name: 'Close' }))
  fireEvent.click(expand)
  expect(screen.getByRole('button', { name: 'Collapse navigation' })).toHaveAttribute(
    'aria-expanded',
    'true',
  )
  localStorage.removeItem('lara:compact-navigation')
})
