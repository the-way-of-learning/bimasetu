/**
 * Routes
 *   /                  Setup & consent (pick scenario/product, proposal form, consent)
 *   /session/:id       Executive live console (wireframe A) + demo/assistant side panel
 *   /underwriter/:id?  Underwriting queue + Disclosure Report (wireframe B)
 *   /verify/:id        Customer confirmation page behind the WhatsApp link (wireframe C)
 *   /record/:id        Sealed Trust Record (same copy for both sides)
 *   /insights          Missed-points insights (bonus)
 */
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, RouterProvider } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { CustomerVerifyPage } from './pages/CustomerVerifyPage'
import { ExecutiveConsole } from './pages/ExecutiveConsole'
import { InsightsPage } from './pages/InsightsPage'
import { SetupPage } from './pages/SetupPage'
import { TrustRecordPage } from './pages/TrustRecordPage'
import { UnderwriterPage } from './pages/UnderwriterPage'
import './theme/theme.css'
import './theme/setup.css'

const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { path: '/', element: <SetupPage /> },
      { path: '/session/:id', element: <ExecutiveConsole /> },
      { path: '/underwriter', element: <UnderwriterPage /> },
      { path: '/underwriter/:id', element: <UnderwriterPage /> },
      { path: '/record/:id', element: <TrustRecordPage /> },
      { path: '/insights', element: <InsightsPage /> },
    ],
  },
  // The customer page has no internal navigation: it is what the customer opens from WhatsApp.
  { path: '/verify/:id', element: <CustomerVerifyPage /> },
])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
)
