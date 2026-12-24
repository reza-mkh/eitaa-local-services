import { Wrench, Bell } from 'lucide-react'
import { Link } from 'react-router-dom'

import { useNotifications } from '../../features/notifications/context/NotificationsContext'

export default function Header() {
  const { unreadCount } = useNotifications()

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-3xl items-center justify-between px-5 py-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-white">
            <Wrench size={22} />
          </div>

          <div>
            <h1 className="font-bold text-slate-900">خدمات‌یار</h1>
            <p className="text-xs text-slate-500">
              بازار خدمات محلی
            </p>
          </div>
        </div>

        <Link
          to="/notifications"
          aria-label="اعلان‌ها"
          className="relative flex h-10 w-10 items-center justify-center rounded-xl text-slate-600 transition hover:bg-slate-100"
        >
          <Bell size={23} />

          {unreadCount > 0 && (
            <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">
              {unreadCount > 99 ? '99+' : unreadCount}
            </span>
          )}
        </Link>
      </div>
    </header>
  )
}