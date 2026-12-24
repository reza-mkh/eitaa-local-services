import { Outlet } from 'react-router-dom'

import Header from './Header'
import BottomNavigation from './BottomNavigation'
import { NotificationsProvider } from '../../features/notifications/context/NotificationsContext'

export default function AppLayout() {
  return (
    <NotificationsProvider>
      <div className="min-h-screen bg-slate-50">
        <Header />
        <main className="mx-auto max-w-3xl px-4 py-5 pb-24">
          <Outlet />
        </main>
        <BottomNavigation />
      </div>
    </NotificationsProvider>
  )
}