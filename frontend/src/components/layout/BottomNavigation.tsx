import { NavLink } from 'react-router-dom'
import {
  House,
  ClipboardList,
  PlusCircle,
  MessagesSquare,
  UserRound,
} from 'lucide-react'

const items = [
  { to: '/', label: 'خانه', icon: House, end: true },
  { to: '/requests', label: 'درخواست‌ها', icon: ClipboardList },
  { to: '/create-request', label: 'ثبت درخواست', icon: PlusCircle },
  { to: '/conversations', label: 'گفتگوها', icon: MessagesSquare },
  { to: '/account', label: 'حساب من', icon: UserRound },
]

export default function BottomNavigation() {
  return (
    <nav className="fixed inset-x-0 bottom-0 z-50 border-t border-slate-200 bg-white">
      <div className="mx-auto grid max-w-3xl grid-cols-5">
        {items.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              `flex flex-col items-center justify-center gap-1 py-3 text-xs transition ${
                isActive
                  ? 'font-bold text-blue-600'
                  : 'text-slate-500'
              }`
            }
          >
            <Icon size={22} strokeWidth={2} />
            <span>{label}</span>
          </NavLink>
        ))}
      </div>
    </nav>
  )
}