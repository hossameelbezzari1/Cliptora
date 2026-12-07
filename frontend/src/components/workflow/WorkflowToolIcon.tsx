import {
  CompositeNodeIcon,
  getNodeIconColor,
  resolveProviderBrand,
  useCompositeNodeIcon,
} from './NodeIcon'

export type WorkflowToolIconProps = {
  type: string
  label?: string
  providerLabel?: string
  size?: number
  actionId?: string
  nodeId?: string
  brandOnly?: boolean
  className?: string
}

export function WorkflowToolIcon({
  type,
  label,
  providerLabel,
  size = 32,
  actionId,
  nodeId,
  brandOnly = false,
  className = '',
}: WorkflowToolIconProps) {
  const icon = useCompositeNodeIcon({
    type,
    label,
    actionId,
    nodeId,
  })

  const providerBrand = resolveProviderBrand(
    providerLabel ?? (brandOnly ? label : undefined),
  )

  const main = providerBrand ?? icon.main

  const operation =
    brandOnly
      ? undefined
      : icon.operation ??
        (
          providerBrand &&
          icon.main.startsWith('lucide:')
            ? icon.main
            : undefined
        )

  return (
    <CompositeNodeIcon
      main={main}
      operation={operation}
      size={size}
      brandOnly={brandOnly}
      color={getNodeIconColor(type)}
      className={className}
    />
  )
}