import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { Protected } from './AuthProvider'
import { LoginPage } from '../pages/auth/LoginPage'
import { RegisterPage } from '../pages/auth/RegisterPage'
import { ForgotPage } from '../pages/auth/ForgotPage'
import { ResetPage } from '../pages/auth/ResetPage'
import { HomePage } from '../pages/HomePage'
import { ProfilePage } from '../pages/profile/ProfilePage'

const EditorPage = lazy(() => import('../pages/editor/EditorPage').then(module => ({ default: module.EditorPage })))
const WorkflowPage = lazy(() => import('../pages/workflows').then(module => ({ default: module.WorkflowPage })))
const AIStudioPage = lazy(() => import('../pages/ai-studio/AIStudioPage').then(module => ({ default: module.AIStudioPage })))
const SettingsPage = lazy(() => import('../pages/settings/SettingsPage').then(module => ({ default: module.SettingsPage })))
const TelegramManagerPage = lazy(() => import('../pages/settings/TelegramManagerPage').then(module => ({ default: module.TelegramManagerPage })))

export function AppRouter() {
  return (
    <Suspense fallback={<div role="status" className="grid min-h-dvh place-items-center text-sm">Loading Cliptora…</div>}>
      <Routes>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/forgot-password" element={<ForgotPage />} />
        <Route path="/reset-password" element={<ResetPage />} />
        <Route path="/dashboard" element={<Protected><HomePage /></Protected>} />
        <Route path="/projects/:id/editor" element={<Protected><EditorPage /></Protected>} />
        <Route path="/workflows/:workflowId" element={<Protected><WorkflowPage /></Protected>} />
        <Route path="/projects/:id/workflows/:workflowId" element={<Protected><WorkflowPage /></Protected>} />
        <Route path="/projects/:id/ai-studio" element={<Protected><AIStudioPage /></Protected>} />
        <Route path="/profile" element={<Protected><ProfilePage /></Protected>} />
        <Route path="/settings" element={<Protected><SettingsPage /></Protected>} />
        <Route path="/settings/telegram" element={<Protected><TelegramManagerPage /></Protected>} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </Suspense>
  )
}
