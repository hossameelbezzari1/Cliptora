import {
  CompositeNodeIcon,
  getNodeIconColor,
  useCompositeNodeIcon,
} from './NodeIcon'

/**
 * Global workflow icon renderer.
 *
 * Provider logo + operation micro-icon.
 *
 * Supports branded and native node families.
 */
export function WorkflowToolIcon({
  type,
  label,
  size = 32,
  actionId,
  nodeId,
  brandOnly = false,
  className = '',
}: {
  type: string
  label?: string
  size?: number
  actionId?: string
  nodeId?: string
  brandOnly?: boolean
  className?: string
}) {
  const icon = useCompositeNodeIcon({
    type,
    label,
    actionId,
    nodeId,
  })

  return (
    <CompositeNodeIcon
      main={icon.main}
      operation={icon.operation}
      size={size}
      brandOnly={brandOnly}
      color={getNodeIconColor(type)}
      className={className}
    />
  )
}