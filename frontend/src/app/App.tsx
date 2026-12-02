import { AuthProvider } from './AuthProvider'
import { BrowserAgentAutoConnect } from '../components/browser/BrowserAgentAutoConnect'
import { AppRouter } from './router'
import { ThemeProvider } from './ThemeProvider'

export default function App(){return <ThemeProvider><AuthProvider><BrowserAgentAutoConnect/><AppRouter/></AuthProvider></ThemeProvider>}
