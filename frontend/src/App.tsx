import { Navigate, Route, Routes } from 'react-router-dom'
import type { Role } from './api'
import { useAuth } from './auth'
import Layout from './components/Layout'
import Fleet from './pages/Fleet'
import Guide from './pages/Guide'
import LandDetail from './pages/LandDetail'
import Login from './pages/Login'
import Overview from './pages/Overview'
import ProjectDetail from './pages/ProjectDetail'
import Projects from './pages/Projects'
import Reports from './pages/Reports'
import Team from './pages/Team'

// Where each role lands after login.
const HOME: Record<Role, string> = {
  super_admin: '/overview',
  agronomist: '/overview',
  farmer: '/reports',
  operator: '/fleet',
}

function App() {
  const { user, loading } = useAuth()

  if (loading) {
    return (
      <div
        className="flex min-h-screen items-center justify-center"
        style={{ background: 'var(--bg)', color: 'var(--muted)' }}
      >
        Loading…
      </div>
    )
  }

  if (!user) return <Login />

  const home = HOME[user.role]

  return (
    <Routes>
      <Route element={<Layout />}>
        {/* Shared */}
        <Route path="/guide" element={<Guide />} />
        {user.role !== 'operator' && <Route path="/reports" element={<Reports />} />}
        {(user.role === 'agronomist' || user.role === 'super_admin') && (
          <Route path="/overview" element={<Overview />} />
        )}

        {/* Agronomist — projects (farmers) → lands → analysis */}
        {user.role === 'agronomist' && (
          <>
            <Route path="/projects" element={<Projects />} />
            <Route path="/projects/:farmerId" element={<ProjectDetail />} />
            <Route path="/projects/:farmerId/lands/:landId" element={<LandDetail />} />
          </>
        )}

        {/* Drones: agronomists, flight operators and super admins */}
        {user.role !== 'farmer' && <Route path="/fleet" element={<Fleet />} />}

        {/* Super admin */}
        {user.role === 'super_admin' && <Route path="/team" element={<Team />} />}

        {/* Anything else → the role's home. */}
        <Route path="*" element={<Navigate to={home} replace />} />
      </Route>
    </Routes>
  )
}

export default App
