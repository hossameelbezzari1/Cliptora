import { Skeleton } from '../ui/Skeleton'

function WorkflowCanvasNodesSkeleton() {
  return (
    <div
      className="relative flex min-h-0 flex-1 items-center justify-center overflow-hidden bg-[#fafafa] p-6 dark:bg-[#1f2937]"
      style={{
        backgroundImage:
          'radial-gradient(circle, rgba(148, 163, 184, 0.25) 1px, transparent 1px)',
        backgroundSize: '20px 20px',
      }}
    >
      {/* Connected workflow nodes */}
      <div className="flex flex-col items-center gap-6 md:flex-row md:gap-4">
        <div className="rounded-2xl border border-[#e5e7eb] bg-white p-5 shadow-xs dark:border-[#374151] dark:bg-cl-dark-panel">
          <Skeleton variant="node" animation="shimmer" />
        </div>

        <Skeleton
          animation="shimmer"
          className="h-8 w-0.5 md:h-0.5 md:w-14"
        />

        <div className="rounded-2xl border border-[#e5e7eb] bg-white p-5 shadow-xs dark:border-[#374151] dark:bg-cl-dark-panel">
          <Skeleton variant="node" animation="shimmer" />
        </div>

        <Skeleton
          animation="shimmer"
          className="hidden h-0.5 w-14 lg:block"
        />

        <div className="hidden rounded-2xl border border-[#e5e7eb] bg-white p-5 shadow-xs dark:border-[#374151] dark:bg-cl-dark-panel lg:block">
          <Skeleton variant="node" animation="shimmer" />
        </div>
      </div>

      {/* Bottom-left canvas controls */}
      <div className="absolute bottom-5 left-5 flex items-center gap-1.5 rounded-xl border border-[#e5e7eb] bg-white p-1.5 shadow-sm dark:border-[#374151] dark:bg-cl-dark-panel">
        <Skeleton variant="icon" animation="shimmer" className="size-7 rounded-lg" />
        <Skeleton variant="icon" animation="shimmer" className="size-7 rounded-lg" />
        <Skeleton variant="icon" animation="shimmer" className="size-7 rounded-lg" />
      </div>
    </div>
  )
}

export function WorkflowStudioSkeleton({ label }: { label: string }) {
  return (
    <main
      role="status"
      aria-label={label}
      className="fixed inset-0 z-[100] flex min-h-0 min-w-0 flex-col overflow-hidden bg-[#fafafa] dark:bg-[#1f2937]"
    >
      <span className="sr-only">{label}</span>

      {/* Topbar skeleton */}
      <header className="flex h-[66px] shrink-0 items-center gap-2 border-b border-[#e5e7eb] bg-white px-3 dark:border-[#374151] dark:bg-cl-dark-panel lg:gap-3 lg:px-5">
        <Skeleton variant="button" animation="shimmer" className="h-9 w-9 lg:w-28" />
        <span className="hidden h-6 w-px bg-[#e5e7eb] dark:bg-[#374151] sm:block" />

        <div className="flex items-center gap-1">
          <Skeleton variant="icon" animation="shimmer" className="size-8 rounded-lg" />
          <Skeleton variant="icon" animation="shimmer" className="size-8 rounded-lg" />
          <Skeleton variant="icon" animation="shimmer" className="size-8 rounded-lg" />
        </div>

        <div className="flex min-w-0 flex-1 items-center gap-2 lg:flex-initial">
          <Skeleton animation="shimmer" className="h-6 w-36 rounded-lg sm:w-48" />
          <Skeleton variant="badge" animation="shimmer" className="hidden h-5 w-10 rounded-md xl:block" />
        </div>

        <div className="ml-auto flex items-center gap-1.5 lg:gap-2">
          <Skeleton variant="button" animation="shimmer" className="hidden h-9 w-24 rounded-xl lg:block" />
          <Skeleton variant="button" animation="shimmer" className="hidden h-9 w-24 rounded-xl lg:block" />
          <Skeleton variant="button" animation="shimmer" className="h-9 w-20 rounded-xl sm:w-24" />
          <Skeleton variant="button" animation="shimmer" className="h-9 w-20 rounded-xl" />
          <Skeleton variant="button" animation="shimmer" className="h-9 w-24 rounded-xl" />
        </div>
      </header>

      <WorkflowCanvasNodesSkeleton />
    </main>
  )
}

export function WorkflowCanvasSkeleton() {
  return (
    <div
      role="status"
      aria-label="Loading workflow canvas"
      className="flex min-h-0 flex-1 flex-col"
    >
      <span className="sr-only">Loading workflow canvas</span>
      <WorkflowCanvasNodesSkeleton />
    </div>
  )
}

export function WorkflowRunsSkeleton() {
  return (
    <div
      role="status"
      aria-label="Loading workflow executions"
      className="grid min-h-0 flex-1 grid-cols-1 gap-4 bg-[#fafafa] p-5 dark:bg-[#1f2937] lg:grid-cols-[320px_minmax(0,1fr)]"
    >
      <span className="sr-only">Loading workflow executions</span>

      <div className="rounded-2xl border border-[#e5e7eb] bg-white p-4 dark:border-[#374151] dark:bg-cl-dark-panel">
        <Skeleton variant="title" animation="shimmer" className="mb-4 h-5 w-32" />
        <Skeleton variant="list" rows={6} animation="shimmer" />
      </div>

      <div className="space-y-4 rounded-2xl border border-[#e5e7eb] bg-white p-5 dark:border-[#374151] dark:bg-cl-dark-panel">
        <div className="flex items-center justify-between gap-3">
          <Skeleton variant="title" animation="shimmer" className="h-6 w-48" />
          <Skeleton variant="badge" animation="shimmer" className="h-6 w-24" />
        </div>
        <Skeleton variant="table" rows={5} columns={4} animation="shimmer" />
      </div>
    </div>
  )
}

export function WorkflowOverlaySkeleton() {
  return (
    <div
      role="status"
      aria-label="Loading panel"
      className="absolute inset-0 z-[101] grid place-items-center bg-black/20 p-4 backdrop-blur-[1px] dark:bg-black/40"
    >
      <span className="sr-only">Loading panel</span>
      <div className="w-full max-w-lg rounded-2xl border border-[#e5e7eb] bg-white p-6 shadow-xl dark:border-[#374151] dark:bg-cl-dark-panel">
        <Skeleton variant="title" animation="shimmer" className="mb-5 h-5 w-44" />
        <Skeleton variant="form" rows={4} animation="shimmer" />
      </div>
    </div>
  )
}
