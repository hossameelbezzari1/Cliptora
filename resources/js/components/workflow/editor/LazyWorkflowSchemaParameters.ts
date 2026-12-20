import { lazy } from 'react'

// The canvas registers node cards eagerly. Load their settings only when the editor opens.
export const WorkflowSchemaParameters = lazy(() => import('./WorkflowSchemaParameters')
  .then(module => ({ default: module.WorkflowSchemaParameters })))
