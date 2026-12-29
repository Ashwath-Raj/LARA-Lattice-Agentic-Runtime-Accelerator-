import { it, expect } from 'vitest'
import { render, screen, fireEvent, within } from '@testing-library/react'
import App from '../App'
import Graph from '../features/highways/Graph'
import { runtime, route } from '../test/runtime'

it('supports dismissal of the navigation drawer by close button, backdrop and native cancel', async () => {
  runtime()
  render(<App />)
  const menu = await screen.findByRole('button', { name: 'Open navigation' })
  for (const method of ['button', 'backdrop', 'cancel']) {
    fireEvent.click(menu)
    const dialog = screen.getByRole('dialog', { name: 'Menu' })
    expect(within(dialog).getByRole('navigation')).toBeVisible()
    if (method === 'button') fireEvent.click(within(dialog).getByRole('button', { name: 'Close' }))
    else if (method === 'backdrop') fireEvent.click(dialog)
    else fireEvent(dialog, new Event('cancel', { bubbles: true, cancelable: true }))
    expect(screen.queryByRole('dialog')).toBeNull()
  }
})
it('pans the graph and exposes the selected node to keyboard and screen reader users', () => {
  render(<Graph route={route()} />)
  fireEvent.click(screen.getByRole('button', { name: 'Pan right' }))
  expect(Element.prototype.scrollBy).toHaveBeenCalledWith({ left: 240, top: 0 })
  const node = screen.getByRole('button', { name: /Research specialist · Agent/ })
  node.focus()
  expect(node).toHaveFocus()
  fireEvent.click(node)
  expect(node).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('region', { name: 'Selected node details' })).toHaveTextContent(
    'Research specialist',
  )
  fireEvent.click(screen.getByRole('button', { name: 'List' }))
  expect(screen.getByRole('button', { name: 'List' })).toHaveAttribute('aria-pressed', 'true')
})
