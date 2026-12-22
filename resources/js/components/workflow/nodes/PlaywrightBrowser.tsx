import { Globe2 } from 'lucide-react'
import type { WorkflowNodeParametersProps, WorkflowNodeUI } from '../nodeTypes'
import { WorkflowSchemaParameters } from '../editor/LazyWorkflowSchemaParameters'
import { PlaywrightDevPanel } from '../editor/BrowserDevControls'
import { BrowserProviderCard } from '../canvas/BrowserProviderCard'

function Parameters(props: WorkflowNodeParametersProps) {
  return <div>
    <PlaywrightDevPanel node={props.node} studio={props.studio}/>
    <WorkflowSchemaParameters {...props}/>
  </div>
}

const node: WorkflowNodeUI = { type: 'browser.playwright', Icon: Globe2, Card: BrowserProviderCard, Parameters }
export default node
