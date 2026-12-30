// 50% or more AI-generated code

import { randomUUID } from 'node:crypto'
import pg from 'pg'

// Database connection

// Each Playwright worker maintains its own connection pool.
const databasePool = new pg.Pool({
  host: process.env.E2E_DB_HOST ?? '127.0.0.1',
  port: Number(process.env.E2E_DB_PORT ?? 55432),
  user: process.env.E2E_DB_USER ?? 'postgres',
  password: process.env.E2E_DB_PASSWORD ?? process.env.POSTGRES_PASSWORD ?? 'test_admin_password',
  database: process.env.E2E_DB_NAME ?? 'test_db',
  max: 4,
  allowExitOnIdle: true, // don't keep the worker alive after tests finish
})

// Execute a query and return its first result row.
async function executeQuery(query, values) {
  const result = await databasePool.query(query, values)
  return result.rows[0]
}

async function getAdvisorScope(advisorMembershipId) {
  const scope = await executeQuery(
    `SELECT m.organization_id, s.id AS subscription_id
     FROM memberships m
     JOIN advisor_profiles ap
       ON ap.organization_id = m.organization_id AND ap.membership_id = m.id
     JOIN subscriptions s
       ON s.organization_id = m.organization_id
      AND s.is_default = TRUE
      AND s.status = 'active'
     WHERE m.id = $1 AND m.status = 'active'`,
    [advisorMembershipId],
  )
  if (!scope) throw new Error(`No active advisor membership found for ${advisorMembershipId}`)
  return scope
}

// Date helpers

// Keep one reference time per worker so test data uses a consistent date.
export const NOW = new Date()

const MILLISECONDS_PER_DAY = 24 * 60 * 60 * 1000

// Return a date relative to NOW. Negative values represent past dates.
export const daysFromNow = (days) => new Date(NOW.getTime() + days * MILLISECONDS_PER_DAY)

// Convert a relative date into YYYY-MM-DD using UTC.
export const dateOnlyFromNow = (days) => daysFromNow(days).toISOString().slice(0, 10)

const dateAtNoonUtc = (date) => new Date(`${date}T12:00:00.000Z`)

// Test data utilities

// Generate a short identifier to keep test records unique.
const uid = () => randomUUID().slice(0, 8)

// Random North American phone number: area code and exchange start with 2-9 and aren't N11.
export function nanpPhone() {
  const part = () => {
    let n
    do {
      n = 200 + Math.floor(Math.random() * 800)
    } while (n % 100 === 11)
    return String(n)
  }
  const line = String(Math.floor(Math.random() * 10000)).padStart(4, '0')
  return `(${part()}) ${part()}-${line}`
}

// Clients

/**
 * Create a client associated with an advisor.
 * Optional overrides allow tests to customize individual database fields.
 */
export async function createClient(advisorMembershipId, overrides = {}) {
  if (!advisorMembershipId) throw new Error('createClient: advisorMembershipId is required')

  const id = uid()
  const clientData = {
    name: `E2E Client ${id}`,
    email: `client-${id}@example.com`,
    phoneNumber: nanpPhone(),
    createdAt: NOW,
    ...overrides,
  }
  const { organization_id, subscription_id } = await getAdvisorScope(advisorMembershipId)
  return executeQuery(
    `INSERT INTO clients (
       organization_id, subscription_id, primary_advisor_membership_id,
       display_name, email, phone, created_at
     )
     VALUES ($1, $2, $3, $4, $5, $6, $7)
     RETURNING id, display_name AS name, email, phone AS phone_number, created_at`,
    [
      organization_id,
      subscription_id,
      advisorMembershipId,
      clientData.name,
      clientData.email,
      clientData.phoneNumber,
      clientData.createdAt,
    ],
  )
}

// Retrieve a client using their email address.
export function findClientByEmail(email) {
  return executeQuery(
    'SELECT * FROM clients WHERE lower(email) = lower($1) AND deleted_at IS NULL',
    [email],
  )
}

export function findAdvisorByEmail(email) {
  return executeQuery(
    `SELECT email FROM identities
     WHERE issuer = 'local' AND lower(email) = lower($1) AND deleted_at IS NULL`,
    [email],
  )
}

// Meetings

// Reusable meeting configurations for different dashboard scenarios.
export const MEETING = {
  future: { start: daysFromNow(2), durationMinutes: 30, status: 'scheduled' },
  overdue: { start: daysFromNow(-2), durationMinutes: 30, status: 'scheduled' },
  completed: { start: daysFromNow(-3), durationMinutes: 45, status: 'completed' },
  cancelled: { start: daysFromNow(3), durationMinutes: 30, status: 'cancelled' },
}

/**
 * Insert a meeting for an advisor and client.
 * Custom start time, duration, and status can be supplied when needed.
 */
export async function createMeeting(
  advisorMembershipId,
  clientId,
  { start = daysFromNow(1), durationMinutes = 30, status = 'scheduled' } = {},
) {
  if (!advisorMembershipId) throw new Error('createMeeting: advisorMembershipId is required')

  const { organization_id, subscription_id } = await getAdvisorScope(advisorMembershipId)
  return executeQuery(
    `INSERT INTO meetings (
       organization_id, subscription_id, advisor_membership_id,
       organizer_membership_id, client_id, title, category, is_busy,
       scheduled_range, completion_status
     )
     VALUES (
       $1, $2, $3, $3, $4, 'Client meeting', 'Consultation', $5,
       tstzrange($6::timestamptz, $6::timestamptz + make_interval(mins => $7), '[)'),
       $8
     )
     RETURNING *`,
    [
      organization_id,
      subscription_id,
      advisorMembershipId,
      clientId,
      status !== 'cancelled',
      start,
      durationMinutes,
      status,
    ],
  )
}

// Tasks

// Preset task data for pending, overdue, and completed scenarios.
export const TASK = {
  pending: { dueDate: dateOnlyFromNow(3), status: 'todo' },
  overdue: { dueDate: dateOnlyFromNow(-2), status: 'todo' },
  done: { dueDate: dateOnlyFromNow(-1), status: 'completed' },
}

// Create a task for an advisor.

export async function createTask(
  advisorMembershipId,
  {
    title = `E2E Task ${uid()}`,
    dueDate = dateOnlyFromNow(3),
    status = 'todo',
    clientId = null,
  } = {},
) {
  if (!advisorMembershipId) throw new Error('createTask: advisorMembershipId is required')

  const { organization_id, subscription_id } = await getAdvisorScope(advisorMembershipId)
  return executeQuery(
    `INSERT INTO tasks (
       organization_id, subscription_id, advisor_membership_id,
       client_id, task_type, category, title, due_at, task_status, completed_at
     )
     VALUES ($1, $2, $3, $4, 'general', 'presentations', $5, $6, $7, $8)
     RETURNING *`,
    [
      organization_id,
      subscription_id,
      advisorMembershipId,
      clientId,
      title,
      dateAtNoonUtc(dueDate),
      status,
      status === 'completed' ? NOW : null,
    ],
  )
}

// Follow-ups

// Preset follow-up configurations for dashboard filtering and status tests.
export const FOLLOW_UP = {
  overdue: { dueDate: dateOnlyFromNow(-3), status: 'todo' },
  today: { dueDate: dateOnlyFromNow(0), status: 'todo' },
  upcoming: { dueDate: dateOnlyFromNow(5), status: 'todo' },
  completedOverdue: { dueDate: dateOnlyFromNow(-4), status: 'completed' },
  cancelledUpcoming: { dueDate: dateOnlyFromNow(6), status: 'cancelled' },
}

//Create a follow-up linked to an advisor and client.

export async function createFollowUp(
  advisorMembershipId,
  clientId,
  {
    reason = `E2E follow-up ${uid()}`,
    stage = 'financial_needs_analysis',
    dueDate = dateOnlyFromNow(5),
    priority = 'medium',
    status = 'todo',
    discussionNotes = null,
  } = {},
) {
  if (!advisorMembershipId || !clientId)
    throw new Error('createFollowUp: advisorMembershipId and clientId are required')

  const { organization_id, subscription_id } = await getAdvisorScope(advisorMembershipId)
  return executeQuery(
    `INSERT INTO tasks (
       organization_id, subscription_id, advisor_membership_id,
       client_id, task_type, category, title, description, priority,
       onboarding_stage, due_at, task_status, completed_at
     )
     VALUES ($1, $2, $3, $4, 'follow_up', 'follow_ups', $5, $6, $7, $8, $9, $10, $11)
     RETURNING *`,
    [
      organization_id,
      subscription_id,
      advisorMembershipId,
      clientId,
      reason,
      discussionNotes,
      priority,
      stage,
      dateAtNoonUtc(dueDate),
      status,
      status === 'completed' ? NOW : null,
    ],
  )
}
