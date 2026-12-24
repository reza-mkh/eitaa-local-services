import { api } from './api'
import type {
  ApiListResponse,
  Category,
} from '../types/catalog'

export async function getCategories(): Promise<Category[]> {
  const response = await api.get<ApiListResponse<Category>>(
    '/catalog/categories/',
  )

  const data = response.data

  return Array.isArray(data) ? data : data.results
}