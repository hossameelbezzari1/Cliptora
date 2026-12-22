import test from 'node:test'
import assert from 'node:assert/strict'
import { resolveWorkflowBackTarget } from '../../resources/js/components/workflow/workflowNavigation.ts'

const ORIGIN = 'http://localhost:8000'

test('direct workflow open shows Home icon and links to /dashboard', () => {
  const target = resolveWorkflowBackTarget({
    projectId: 12,
    referrer: '',
    origin: ORIGIN,
  })

  assert.deepEqual(target, {
    path: '/dashboard',
    label: 'Home',
    title: 'Go to Home',
    icon: 'home',
  })
})

test('opening from Video Editor via element param shows Video Editor back arrow', () => {
  const target = resolveWorkflowBackTarget({
    projectId: 12,
    elementId: 'clip_123',
    referrer: '',
    origin: ORIGIN,
  })

  assert.deepEqual(target, {
    path: '/projects/12/editor',
    label: 'Video Editor',
    title: 'Back to Video Editor',
    icon: 'back',
  })
})

test('opening from Dashboard or Workflows tab via navigation state shows matching back arrow', () => {
  assert.deepEqual(
    resolveWorkflowBackTarget({
      projectId: 12,
      locationState: { from: '/dashboard' },
      origin: ORIGIN,
    }),
    {
      path: '/dashboard',
      label: 'Dashboard',
      title: 'Back to Dashboard',
      icon: 'back',
    },
  )

  assert.deepEqual(
    resolveWorkflowBackTarget({
      projectId: 12,
      locationState: { from: '/dashboard?tab=workflows' },
      origin: ORIGIN,
    }),
    {
      path: '/dashboard?tab=workflows',
      label: 'Workflows',
      title: 'Back to Workflows',
      icon: 'back',
    },
  )
})

test('opening from same-origin referrer resolves Editor, AI Studio, Projects, Settings, Telegram, and Profile', () => {
  assert.deepEqual(
    resolveWorkflowBackTarget({
      projectId: 4,
      referrer: `${ORIGIN}/projects/4/editor`,
      origin: ORIGIN,
    }),
    {
      path: '/projects/4/editor',
      label: 'Video Editor',
      title: 'Back to Video Editor',
      icon: 'back',
    },
  )

  assert.deepEqual(
    resolveWorkflowBackTarget({
      projectId: 4,
      referrer: `${ORIGIN}/projects/4/ai-studio`,
      origin: ORIGIN,
    }),
    {
      path: '/projects/4/ai-studio',
      label: 'AI Studio',
      title: 'Back to AI Studio',
      icon: 'back',
    },
  )

  assert.deepEqual(
    resolveWorkflowBackTarget({
      projectId: 4,
      referrer: `${ORIGIN}/dashboard?tab=projects`,
      origin: ORIGIN,
    }),
    {
      path: '/dashboard?tab=projects',
      label: 'Projects',
      title: 'Back to Projects',
      icon: 'back',
    },
  )

  assert.deepEqual(
    resolveWorkflowBackTarget({
      projectId: 4,
      referrer: `${ORIGIN}/settings`,
      origin: ORIGIN,
    }),
    {
      path: '/settings',
      label: 'Settings',
      title: 'Back to Settings',
      icon: 'back',
    },
  )

  assert.deepEqual(
    resolveWorkflowBackTarget({
      projectId: 4,
      referrer: `${ORIGIN}/settings/telegram`,
      origin: ORIGIN,
    }),
    {
      path: '/settings/telegram',
      label: 'Telegram',
      title: 'Back to Telegram Settings',
      icon: 'back',
    },
  )

  assert.deepEqual(
    resolveWorkflowBackTarget({
      projectId: 4,
      referrer: `${ORIGIN}/profile`,
      origin: ORIGIN,
    }),
    {
      path: '/profile',
      label: 'Profile',
      title: 'Back to Profile',
      icon: 'back',
    },
  )
})

test('external referrer or workflow-to-workflow referrer falls back to Home', () => {
  assert.deepEqual(
    resolveWorkflowBackTarget({
      projectId: 4,
      referrer: 'https://google.com/',
      origin: ORIGIN,
    }),
    {
      path: '/dashboard',
      label: 'Home',
      title: 'Go to Home',
      icon: 'home',
    },
  )

  assert.deepEqual(
    resolveWorkflowBackTarget({
      projectId: 4,
      referrer: `${ORIGIN}/workflows/99`,
      origin: ORIGIN,
    }),
    {
      path: '/dashboard',
      label: 'Home',
      title: 'Go to Home',
      icon: 'home',
    },
  )
})
