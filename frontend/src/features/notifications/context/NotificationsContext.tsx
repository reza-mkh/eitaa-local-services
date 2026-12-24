import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react'

import { useAuth } from '../../../hooks/useAuth'
import {
  deleteNotification as deleteNotificationRequest,
  getNotifications,
  markNotificationAsRead as markNotificationAsReadRequest,
} from '../../../services/notifications'
import type { Notification } from '../types'

interface NotificationsContextValue {
  notifications: Notification[]
  unreadCount: number
  loading: boolean
  error: string
  refreshNotifications: () => Promise<void>
  markAsRead: (id: string) => Promise<void>
  removeNotification: (id: string) => Promise<void>
}

const NotificationsContext =
  createContext<NotificationsContextValue | null>(null)

interface NotificationsProviderProps {
  children: ReactNode
}

export function NotificationsProvider({
  children,
}: NotificationsProviderProps) {
  const { status } = useAuth()

  const [notifications, setNotifications] = useState<Notification[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const refreshNotifications = useCallback(async () => {
    if (status !== 'authenticated') {
      setNotifications([])
      return
    }

    setLoading(true)
    setError('')

    try {
      const data = await getNotifications()
      setNotifications(data)
    } catch {
      setError('دریافت اعلان‌ها با خطا مواجه شد.')
    } finally {
      setLoading(false)
    }
  }, [status])

  useEffect(() => {
    if (status === 'authenticated') {
      void refreshNotifications()
    } else {
      setNotifications([])
      setError('')
      setLoading(false)
    }
  }, [status, refreshNotifications])

  const markAsRead = useCallback(async (id: string) => {
    const updated = await markNotificationAsReadRequest(id)

    setNotifications((current) =>
      current.map((item) => (item.id === id ? updated : item)),
    )
  }, [])

  const removeNotification = useCallback(async (id: string) => {
    await deleteNotificationRequest(id)

    setNotifications((current) =>
      current.filter((item) => item.id !== id),
    )
  }, [])

  const unreadCount = notifications.filter(
    (notification) => !notification.is_read,
  ).length

  return (
    <NotificationsContext.Provider
      value={{
        notifications,
        unreadCount,
        loading,
        error,
        refreshNotifications,
        markAsRead,
        removeNotification,
      }}
    >
      {children}
    </NotificationsContext.Provider>
  )
}

export function useNotifications() {
  const context = useContext(NotificationsContext)

  if (!context) {
    throw new Error(
      'useNotifications must be used within NotificationsProvider',
    )
  }

  return context
}