import React from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { AuthProvider } from './app/AuthProvider'
import { ThemeProvider } from './app/ThemeProvider'
import { BrowserAgentAutoConnect } from './components/browser/BrowserAgentAutoConnect'
import { AppRouter } from './routes'
import '../css/app.css'

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserAgentAutoConnect />
        <AppRouter />
      </AuthProvider>
    </ThemeProvider>
  )
}

createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>,
)
