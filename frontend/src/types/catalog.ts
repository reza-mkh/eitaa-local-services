export interface Specialty {
  id: string
  name: string
  slug: string
  description: string
}

export interface Service {
  id: string
  name: string
  slug: string
  description: string
  specialties: Specialty[]
}

export interface Category {
  id: string
  name: string
  slug: string
  description: string
  services: Service[]
}

export interface PaginatedResponse<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export type ApiListResponse<T> = T[] | PaginatedResponse<T>