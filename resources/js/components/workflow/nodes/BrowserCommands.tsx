import { lazy } from 'react'
import { ListChecks } from 'lucide-react'

import type {
  WorkflowNodeParametersProps,
  WorkflowNodeUI,
} from '../nodeTypes'

import {
  useBrowserDev,
} from '../editor/BrowserDevControls'

import type {
  BrowserAction,
} from '../editor/browser-commands/BrowserCommandsEditor'

const BrowserCommandsEditor = lazy(() => import('../editor/browser-commands/BrowserCommandsEditor')
  .then(module => ({ default: module.BrowserCommandsEditor })))

function Parameters(props: WorkflowNodeParametersProps) {

  const { node, studio } = props

  const dev = useBrowserDev(studio)

  const actions = Array.isArray(node.settings.actions)
    ? node.settings.actions as BrowserAction[]
    : []

  const providers = studio?.nodes.filter(item =>
    [
      'browser.playwright',
      'browser.selenium',
      'browser.extension',
      'browser.bot',
    ].includes(item.type) &&
    item.depends_on.includes(node.id)
  ) ?? []

  const browserNode = providers.length === 1
    ? providers[0]
    : null

  const providerNames: Record<string, string> = {
    'browser.playwright': 'Playwright Browser',
    'browser.selenium': 'Selenium Browser',
    'browser.extension': 'CLIPTORA Browser Agent',
    'browser.bot': 'Browser Bot',
  }

  const canExecute =
    browserNode?.type === 'browser.playwright'

  const connected = canExecute && (
    dev.session.status === 'ready' ||
    dev.session.status === 'running'
  )

  function invoke(name: string, ...args: unknown[]) {

    const source =
      props as unknown as Record<string, unknown>

    const callback = source[name]

    if (typeof callback !== 'function') {
      throw new Error(
        `Workflow settings callback is unavailable: ${name}`
      )
    }

    callback(...args)
  }

  function updateActions(next: BrowserAction[]) {

    invoke('onChange', 'actions', next)
  }

  return (
    <BrowserCommandsEditor

      key={node.id}

      actions={actions}

      onChange={updateActions}

      browserName={
        providers.length > 1
          ? 'Multiple browser providers'
          : browserNode
            ? providerNames[browserNode.type]
            : 'No browser connected'
      }

      browserUrl={dev.session.url}

      connected={connected}

      canExecute={canExecute}

      onStart={async () => {

        if (!browserNode || !canExecute) {
          throw new Error('No supported browser provider')
        }

        await dev.start(browserNode.id)
      }}

      onClose={() => dev.close()}

      onExecute={async index => {

        if (!browserNode || !canExecute) {
          throw new Error('No supported browser provider')
        }

        const result = await dev.execute(
          browserNode.id,
          node.id,
          index,
        )

        if (!result) {
          throw new Error('Browser returned no execution result')
        }

        return result
      }}

    />
  )
}

const node: WorkflowNodeUI = {
  type: 'browser.commands',
  Icon: ListChecks,
  Parameters,
}

export default node
