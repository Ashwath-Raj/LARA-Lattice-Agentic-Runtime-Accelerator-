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

it('traces a single path by edge ID in the map and list, including source-to-agent edges', () => {
  const data = route()
  data.nodes.push({
    ...data.nodes[1],
    node_id: 'source:history',
    type: 'source',
    label: 'Repair history',
  })
  data.edges.push({
    ...data.edges[0],
    edge_id: 'edge:2',
    source: 'source:history',
    edge_type: 'provides_context',
    selected: false,
  })
  data.alternatives.push({
    ...data.selected_paths[0],
    capability: 'history',
    path: ['agent:research', 'source:history'],
    edge_ids: ['edge:2'],
  })
  const { container } = render(<Graph route={data} />)
  const picker = screen.getByRole('combobox', { name: 'Trace a path' })
  fireEvent.change(picker, { target: { value: 'alternative-0' } })
  expect(container.querySelectorAll('g[data-traced="true"]')).toHaveLength(1)
  expect(screen.getByRole('button', { name: /Inspect record/ })).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'List' }))
  expect(screen.queryByText('Inspect record')).toBeNull()
  expect(Array.from(container.querySelectorAll('.edge-list button'), (el) => el.textContent)).toEqual([
    'Repair history',
    'Research specialist',
  ])
  fireEvent.click(screen.getByRole('button', { name: 'Repair history' }))
  expect(screen.getByRole('region', { name: 'Selected node details' })).toHaveTextContent(
    'Repair history',
  )
  fireEvent.click(screen.getByRole('button', { name: 'Clear trace' }))
  expect(picker).toHaveFocus()
  expect(screen.queryByRole('region', { name: 'Selected node details' })).toBeNull()
  expect(screen.getByText('Inspect record')).toBeVisible()
})

it('opens the requested stage only for the matching investigation and keeps it in expanded view', () => {
  history.replaceState(null, '', '/app/highways?task=tsk_1&stage=research')
  const { unmount } = render(<Graph route={{ ...route(), task_id: 'tsk_2' }} />)
  expect(screen.getByRole('combobox')).toHaveValue('')
  unmount()
  render(<Graph route={{ ...route(), task_id: 'tsk_1' }} />)
  fireEvent.click(screen.getByRole('button', { name: 'Expand route map' }))
  const dialog = screen.getByRole('dialog', { name: 'Route map' })
  expect(within(dialog).getByRole('combobox')).toHaveValue('chosen-0')
  fireEvent.click(within(dialog).getByRole('button', { name: 'List' }))
  fireEvent.click(within(dialog).getByRole('button', { name: 'Close' }))
  expect(screen.getByRole('button', { name: 'List' })).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(screen.getByRole('button', { name: 'Clear trace' }))
  expect(location.search).toBe('?task=tsk_1')
})
