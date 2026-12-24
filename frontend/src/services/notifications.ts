import { api } from './api'
import type { Notification } from '../features/notifications/types'

interface PaginatedResponse<T> {
  results: T[]
}

function extractNotifications(
  data: Notification[] | PaginatedResponse<Notification>,
): Notification[] {
  return Array.isArray(data) ? data : data.results
}

export async function getNotifications(): Promise<Notification[]> {
  const response = await api.get<
    Notification[] | PaginatedResponse<Notification>
  >('/notifications/')

  return extractNotifications(response.data)
}

export async function markNotificationAsRead(
  notificationId: string,
): Promise<Notification> {
  const response = await api.post<Notification>(
    `/notifications/${notificationId}/`,
  )

  return response.data
}

export async function deleteNotification(
  notificationId: string,
): Promise<void> {
  await api.delete(`/notifications/${notificationId}/`)
}