import { expect, it } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { runtime, operator, auditor } from '../test/runtime'
import { ReadingGrid } from '../features/Evidence'
import App from '../App'

it('opens the inspection form from a fresh overview without submitting a task', async () => {
  const calls = runtime(operator, {
    '/tasks/catalogue': () => Response.json({ incident_investigation: [], inspection_maintenance: [] }),
  })
  render(<App />)
  fireEvent.click(await screen.findByRole('link', { name: /Inspection review/ }))
  expect(await screen.findByRole('radio', { name: /Inspection review/ })).toBeChecked()
  expect(calls.some((c) => c.path === '/tasks' && c.init.method === 'POST')).toBe(false)
})

it('keeps investigation shortcuts out of a read-only workspace', async () => {
  runtime(auditor)
  render(<App />)
  await screen.findByText('No investigations yet')
  expect(screen.queryByRole('link', { name: /Inspection review/ })).toBeNull()
})

it('combines queue type, search and status filters, sorts updates and recovers from empty results', async () => {
  const task = {
    purpose: 'inspection_maintenance',
    status: 'COMPLETED',
    asset_id: 'P-204',
    attempt: 1,
    updated_at: '2026-08-10T00:00:00Z',
  }
  const tasks = [
    { ...task, task_id: 'tsk_1', title: 'Pump inspection' },
    {
      ...task,
      task_id: 'tsk_2',
      title: 'Pump review',
      status: 'NEEDS_REVIEW',
      updated_at: '2026-08-08T00:00:00Z',
    },
    { ...task, task_id: 'tsk_3', title: 'Pump incident', purpose: 'incident_investigation' },
  ]
  history.replaceState(null, '', '/app/tasks?type=inspection_maintenance')
  runtime(operator, { '/tasks': () => Response.json(tasks) })
  render(<App />)
  const titles = () =>
    screen.queryAllByRole('link', { name: /Pump/ }).map((el) => el.querySelector('strong')?.textContent)
  await screen.findByText('Pump inspection')
  expect(titles()).toEqual(['Pump inspection', 'Pump review'])
  fireEvent.click(screen.getByRole('button', { name: /Newest first/ }))
  expect(titles()).toEqual(['Pump review', 'Pump inspection'])
  fireEvent.change(screen.getByLabelText('Filter by status'), { target: { value: 'NEEDS_REVIEW' } })
  expect(titles()).toEqual(['Pump review'])
  fireEvent.change(screen.getByLabelText('Search investigations'), {
    target: { value: 'Missing record' },
  })
  expect(screen.getByText('No matches')).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
  expect(titles()).toHaveLength(3)
  expect(location.search).toBe('')
})

it('keeps the numbers visible and avoids misleading scales for signed or zero readings', () => {
  const data = {
    metric: 'test',
    observed_at: '2026-08-08T00:00:00Z',
    value: 0,
    unit: 'mm/s',
    threshold: 0,
    delta: 0,
    above_threshold: false,
  }
  const { container } = render(
    <ReadingGrid
      rows={[
        data,
        { ...data, metric: 'low', value: -3, delta: -3 },
        { ...data, metric: 'high', value: 4, threshold: 3, delta: 1, above_threshold: true },
      ]}
    />,
  )
  expect(screen.getByText('At threshold')).toBeVisible()
  expect(screen.getByText('3 mm/s below')).toBeVisible()
  expect(screen.getByText('1 mm/s above')).toBeVisible()
  expect(container.querySelectorAll('.comparison')).toHaveLength(1)
  expect(container.querySelector('.comparison i')).toHaveStyle({ left: '67.5%' })
})
