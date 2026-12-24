import { useState } from 'react'
import { Bell, Check, CheckCheck, RefreshCw, Trash2 } from 'lucide-react'

import { useNotifications } from '../features/notifications/context/NotificationsContext'

function formatDate(value: string) {
  return new Intl.DateTimeFormat('fa-IR', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value))
}

export default function NotificationsPage() {
  const {
    notifications,
    unreadCount,
    loading,
    error,
    refreshNotifications,
    markAsRead,
    removeNotification,
  } = useNotifications()

  const [busyId, setBusyId] = useState<string | null>(null)
  const [actionError, setActionError] = useState('')

  async function handleMarkAsRead(id: string) {
    setBusyId(id)
    setActionError('')

    try {
      await markAsRead(id)
    } catch {
      setActionError('علامت‌گذاری اعلان به‌عنوان خوانده‌شده انجام نشد.')
    } finally {
      setBusyId(null)
    }
  }

  async function handleDelete(id: string) {
    setBusyId(id)
    setActionError('')

    try {
      await removeNotification(id)
    } catch {
      setActionError('حذف اعلان انجام نشد.')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <section className="space-y-5" dir="rtl">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-slate-900">اعلان‌ها</h2>
          <p className="mt-1 text-sm text-slate-500">
            {unreadCount > 0
              ? `${unreadCount} اعلان خوانده‌نشده`
              : 'همه اعلان‌ها خوانده شده‌اند'}
          </p>
        </div>

        <button
          type="button"
          onClick={() => void refreshNotifications()}
          disabled={loading}
          aria-label="به‌روزرسانی اعلان‌ها"
          className="flex h-10 w-10 items-center justify-center rounded-xl border border-slate-200 text-slate-600 transition hover:bg-slate-100 disabled:opacity-50"
        >
          <RefreshCw size={18} className={loading ? 'animate-spin' : ''} />
        </button>
      </div>

      {actionError && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {actionError}
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4">
          <p className="text-sm text-red-700">{error}</p>
          <button
            type="button"
            onClick={() => void refreshNotifications()}
            className="mt-3 text-sm font-semibold text-red-700 underline"
          >
            تلاش دوباره
          </button>
        </div>
      )}

      {loading && notifications.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          در حال دریافت اعلان‌ها...
        </div>
      ) : notifications.length === 0 && !error ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white px-5 py-12 text-center">
          <Bell size={32} className="mx-auto text-slate-300" />
          <p className="mt-3 font-semibold text-slate-700">
            اعلانی وجود ندارد
          </p>
          <p className="mt-1 text-sm text-slate-500">
            اعلان‌های جدید در این قسمت نمایش داده می‌شوند.
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {notifications.map((notification) => {
            const isBusy = busyId === notification.id

            return (
              <article
                key={notification.id}
                className={`rounded-2xl border p-4 transition ${
                  notification.is_read
                    ? 'border-slate-200 bg-white'
                    : 'border-blue-200 bg-blue-50/50'
                }`}
              >
                <div className="flex items-start gap-3">
                  <div
                    className={`mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${
                      notification.is_read
                        ? 'bg-slate-100 text-slate-500'
                        : 'bg-blue-100 text-blue-600'
                    }`}
                  >
                    {notification.is_read ? (
                      <Check size={18} />
                    ) : (
                      <Bell size={18} />
                    )}
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="font-semibold text-slate-900">
                        {notification.title}
                      </h3>

                      {!notification.is_read && (
                        <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-blue-600" />
                      )}
                    </div>

                    <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-slate-600">
                      {notification.message}
                    </p>

                    <p className="mt-3 text-xs text-slate-400">
                      {formatDate(notification.created_at)}
                    </p>

                    <div className="mt-3 flex flex-wrap items-center gap-3">
                      {!notification.is_read && (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => void handleMarkAsRead(notification.id)}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:text-blue-900 disabled:opacity-50"
                        >
                          <CheckCheck size={15} />
                          خواندم
                        </button>
                      )}

                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleDelete(notification.id)}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-red-600 hover:text-red-800 disabled:opacity-50"
                      >
                        <Trash2 size={15} />
                        حذف
                      </button>
                    </div>
                  </div>
                </div>
              </article>
            )
          })}
        </div>
      )}
    </section>
  )
}