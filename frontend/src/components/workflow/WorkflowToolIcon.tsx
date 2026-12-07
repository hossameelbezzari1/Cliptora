import {
  NodeIcon,
  TelegramNodeIcon,
  isTelegramNode,
  getNodeIconColor,
  useNodeIcon,
} from './NodeIcon'

/**
 * Centralized workflow icon renderer.
 *
 * Telegram:
 * Brand logo + small operation badge.
 *
 * Other nodes:
 * Existing catalog icon system.
 */
export function WorkflowToolIcon({
  type,
  label,
  size = 32,
  actionId,
  nodeId,
  brandOnly = false,
}: {
  type: string
  label?: string
  size?: number
  actionId?: string
  nodeId?: string
  brandOnly?: boolean
}) {
  const icon = useNodeIcon(type, actionId, nodeId)

  if (isTelegramNode(type, label)) {
    return (
      <TelegramNodeIcon
        type={type}
        label={label}
        actionId={actionId}
        catalogIcon={icon}
        size={size}
        brandOnly={brandOnly}
      />
    )
  }

  return (
    <NodeIcon
      icon={icon}
      size={size}
      color={getNodeIconColor(type)}
    />
  )
}