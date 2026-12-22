import { Globe2 } from 'lucide-react'

import { BrowserProviderCard } from '../canvas/BrowserProviderCard'
import { WorkflowSchemaParameters } from '../editor/LazyWorkflowSchemaParameters'
import type { WorkflowNodeParametersProps, WorkflowNodeUI } from '../nodeTypes'

function Parameters(props: WorkflowNodeParametersProps) {
  return <WorkflowSchemaParameters {...props} />
}

const node: WorkflowNodeUI = {
  type: 'browser.extension',
  Icon: Globe2,
  Card: BrowserProviderCard,
  Parameters,
}

export default node
