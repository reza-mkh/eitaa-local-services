export interface Notification {
  id: string
  title: string
  message: string
  event_type: string
  is_read: boolean
  created_at: string
  read_at: string | null
  related_object_type: string | null
  related_object_id: string | null
}