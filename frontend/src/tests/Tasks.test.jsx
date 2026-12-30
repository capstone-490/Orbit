// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { listClients } from '../api/clients'
import { listMeetings } from '../api/meetings'
import { createTask, listTasks, updateTask } from '../api/tasks'
import TasksPage, { TasksList } from '../pages/Tasks'

vi.mock('../api/clients', () => ({
  listClients: vi.fn(),
}))
vi.mock('../api/tasks', () => ({
  listTasks: vi.fn(),
  createTask: vi.fn(),
  updateTask: vi.fn(),
}))
vi.mock('../api/meetings', () => ({
  listMeetings: vi.fn(),
}))

const CLIENT_1 = '0195a1b2-c3d4-7e5f-8a9b-000000000001'
const CLIENT_2 = '0195a1b2-c3d4-7e5f-8a9b-000000000002'
const TASK_1 = '0195a1b2-c3d4-7e5f-8a9b-100000000001'
const TASK_2 = '0195a1b2-c3d4-7e5f-8a9b-100000000002'
const MEETING_ID = '0195a1b2-c3d4-7e5f-8a9b-200000000001'

beforeEach(() => {
  vi.clearAllMocks()
  listMeetings.mockResolvedValue([])
})

afterEach(() => {
  cleanup()
})

describe('TasksList', () => {
  it('displays the tasks passed through its tasks prop', () => {
    render(
      <TasksList
        tasks={[
          {
            id: TASK_1,
            title: 'Call client',
            client_display_name: 'Sarah Smith',
            due_at: '2026-11-12T17:00:00Z',
            task_status: 'todo',
            version: 1,
          },
          {
            id: TASK_2,
            title: 'Prepare review',
            client_display_name: null,
            due_at: null,
            task_status: 'completed',
            version: 1,
          },
        ]}
        isLoading={false}
        error=""
      />,
    )

    expect(screen.getByText('Call client')).toBeInTheDocument()
    expect(screen.getByText('Sarah Smith')).toBeInTheDocument()
    expect(screen.getByText('Prepare review')).toBeInTheDocument()
    expect(screen.getByText('No client assigned')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'To Do' })).toContainElement(
      screen.getByText('Call client'),
    )
    expect(screen.getByRole('region', { name: 'Completed' })).toContainElement(
      screen.getByText('Prepare review'),
    )
    expect(screen.getByRole('combobox', { name: 'Move Call client to' })).toHaveValue('todo')
    expect(screen.getByRole('combobox', { name: 'Move Prepare review to' })).toHaveValue(
      'completed',
    )
  })

  it('filters the passed task list by title and client', () => {
    render(
      <TasksList
        tasks={[
          {
            id: TASK_1,
            title: 'Call client',
            client_display_name: 'Sarah Smith',
            task_status: 'todo',
          },
          {
            id: TASK_2,
            title: 'Prepare review',
            client_display_name: 'Alex Jones',
            task_status: 'todo',
          },
        ]}
        isLoading={false}
        error=""
      />,
    )

    fireEvent.change(screen.getByRole('searchbox', { name: 'Search tasks' }), {
      target: { value: 'alex' },
    })

    expect(screen.getByText('Prepare review')).toBeInTheDocument()
    expect(screen.queryByText('Call client')).not.toBeInTheDocument()
  })

  it('lists assigned clients and filters tasks by the selected client', () => {
    render(
      <TasksList
        clients={[
          { id: CLIENT_1, display_name: 'Sarah Smith' },
          { id: CLIENT_2, display_name: 'Alex Jones' },
        ]}
        tasks={[
          {
            id: TASK_1,
            client_id: CLIENT_1,
            title: 'Call Sarah',
            client_display_name: 'Sarah Smith',
            task_status: 'todo',
          },
          {
            id: TASK_2,
            client_id: CLIENT_2,
            title: 'Review Alex',
            client_display_name: 'Alex Jones',
            task_status: 'todo',
          },
        ]}
        isLoading={false}
        error=""
      />,
    )

    const clientFilter = screen.getByRole('combobox', { name: 'Filter tasks by client' })
    expect(clientFilter.querySelectorAll('option')).toHaveLength(3)

    fireEvent.change(clientFilter, { target: { value: CLIENT_2 } })

    expect(screen.getByText('Review Alex')).toBeInTheDocument()
    expect(screen.queryByText('Call Sarah')).not.toBeInTheDocument()
    expect(screen.getByText('1 Active Tasks')).toBeInTheDocument()
  })

  it('moves a task to another column when the card is dropped there', () => {
    const onStatusChange = vi.fn()
    const task = {
      id: TASK_1,
      title: 'Call client',
      client_display_name: 'Sarah Smith',
      task_status: 'todo',
      version: 1,
    }
    const dataTransfer = {
      effectAllowed: '',
      dropEffect: '',
      data: {},
      setData(type, value) {
        this.data[type] = value
      },
      getData(type) {
        return this.data[type] ?? ''
      },
    }

    render(<TasksList tasks={[task]} isLoading={false} error="" onStatusChange={onStatusChange} />)

    const card = screen.getByText('Call client').closest('.tasks-card')
    const inProgressColumn = screen.getByRole('region', { name: 'In Progress' })
    fireEvent.dragStart(card, { dataTransfer })
    fireEvent.dragOver(inProgressColumn, { dataTransfer })
    fireEvent.drop(inProgressColumn, { dataTransfer })

    expect(onStatusChange).toHaveBeenCalledWith(task, 'in_progress')
  })
})

describe('TasksPage', () => {
  it('creates a task and shows it on the board', async () => {
    listTasks.mockResolvedValue([
      { id: TASK_1, title: 'Review portfolio', task_status: 'todo', version: 1 },
    ])
    listClients.mockResolvedValue([{ id: CLIENT_1, display_name: 'Sarah Smith' }])
    createTask.mockResolvedValue({
      id: TASK_2,
      title: 'Call Sarah',
      due_at: '2026-11-20T17:00:00.000Z',
      client_id: CLIENT_1,
      client_display_name: 'Sarah Smith',
      task_status: 'todo',
      priority: 'medium',
      version: 1,
    })

    render(<TasksPage />)

    fireEvent.click(await screen.findByRole('button', { name: 'Add a new task' }))
    fireEvent.change(screen.getByLabelText('Task title'), { target: { value: 'Call Sarah' } })
    fireEvent.change(screen.getByLabelText('Due date (optional)'), {
      target: { value: '2026-11-20' },
    })
    fireEvent.change(screen.getByLabelText('Client (optional)'), { target: { value: CLIENT_1 } })
    fireEvent.click(screen.getByRole('button', { name: 'Add Task', exact: true }))

    expect(await screen.findByText('Call Sarah')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(createTask).toHaveBeenCalledWith(
      expect.objectContaining({
        title: 'Call Sarah',
        task_type: 'general',
        priority: 'medium',
        client_id: CLIENT_1,
        task_status: 'todo',
        due_at: expect.any(String),
      }),
    )
  })

  it('creates a task linked to a selected client meeting', async () => {
    listClients.mockResolvedValue([{ id: CLIENT_1, display_name: 'Sarah Smith' }])
    listMeetings.mockResolvedValue([
      {
        id: MEETING_ID,
        title: 'FC1 Meeting',
        client_id: CLIENT_1,
        completion_status: 'scheduled',
        scheduled_at: '2030-01-15T15:00:00Z',
      },
    ])
    listTasks.mockResolvedValue([])
    createTask.mockResolvedValue({
      id: TASK_1,
      title: 'Account agreement signed',
      client_id: CLIENT_1,
      meeting_id: MEETING_ID,
      task_status: 'todo',
      version: 1,
    })
    render(<TasksPage />)

    await screen.findByText('0 Active Tasks')
    fireEvent.click(screen.getByRole('button', { name: 'Add a new task' }))
    fireEvent.change(screen.getByLabelText('Task title'), {
      target: { value: 'Account agreement signed' },
    })
    fireEvent.change(screen.getByLabelText(/Client \(optional\)/i), {
      target: { value: CLIENT_1 },
    })
    fireEvent.change(screen.getByLabelText(/Meeting \(optional\)/i), {
      target: { value: MEETING_ID },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Add Task' }))

    await waitFor(() =>
      expect(createTask).toHaveBeenCalledWith(
        expect.objectContaining({
          title: 'Account agreement signed',
          client_id: CLIENT_1,
          meeting_id: MEETING_ID,
        }),
      ),
    )
    expect(await screen.findByText('Meeting: FC1 Meeting')).toHaveClass('tasks-card-meeting')
  })

  it('keeps the task form open and shows an API error', async () => {
    listTasks.mockResolvedValue([])
    listClients.mockResolvedValue([])
    createTask.mockRejectedValue(new Error('Unable to save task.'))

    render(<TasksPage />)

    fireEvent.click(await screen.findByRole('button', { name: 'Add a new task' }))
    fireEvent.change(screen.getByLabelText('Task title'), { target: { value: 'Call Sarah' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add Task', exact: true }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Unable to save task.')
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('loads the full advisor task list and passes it to TasksList', async () => {
    listTasks.mockResolvedValue([
      {
        id: TASK_1,
        client_id: CLIENT_1,
        title: 'Review portfolio',
        client_display_name: 'Sarah Smith',
        task_status: 'todo',
        version: 1,
      },
    ])
    listClients.mockResolvedValue([{ id: CLIENT_1, display_name: 'Sarah Smith' }])

    render(<TasksPage />)

    expect(await screen.findByText('Review portfolio')).toBeInTheDocument()
    expect(listTasks).toHaveBeenCalledWith({
      task_type: 'general',
      limit: 200,
      signal: expect.any(AbortSignal),
    })
    expect(listClients).toHaveBeenCalledWith({
      limit: 200,
      signal: expect.any(AbortSignal),
    })
    expect(screen.getByRole('option', { name: 'Sarah Smith' })).toBeInTheDocument()
  })

  it('reports a task-loading error', async () => {
    listTasks.mockRejectedValue(new Error('Unable to load tasks. Please try again.'))
    listClients.mockResolvedValue([])

    render(<TasksPage />)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Unable to load tasks. Please try again.',
    )
  })

  it('reports a meeting-loading error', async () => {
    listTasks.mockResolvedValue([])
    listClients.mockResolvedValue([])
    listMeetings.mockRejectedValue(new Error('Unable to load meetings'))
    render(<TasksPage />)

    expect(await screen.findByRole('alert')).toHaveTextContent('Unable to load meetings')
  })

  it('persists a changed task status with optimistic locking version', async () => {
    listTasks.mockResolvedValue([
      { id: TASK_1, title: 'Review portfolio', task_status: 'todo', version: 3 },
    ])
    listClients.mockResolvedValue([])
    updateTask.mockResolvedValue({ id: TASK_1, task_status: 'in_review', version: 4 })

    render(<TasksPage />)

    const status = await screen.findByRole('combobox', { name: 'Move Review portfolio to' })
    fireEvent.change(status, { target: { value: 'in_review' } })

    await waitFor(() => {
      expect(screen.getByRole('combobox', { name: 'Move Review portfolio to' })).toHaveValue(
        'in_review',
      )
    })
    expect(updateTask).toHaveBeenCalledWith(TASK_1, {
      task_status: 'in_review',
      expected_version: 3,
    })
  })
})
