import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, FolderOpen, RefreshCw, Wrench } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { api } from '../services/api'

interface Specialty {
  id: string
  name: string
  slug: string
  description: string
}

interface Service {
  id: string
  name: string
  slug: string
  description: string
  specialties: Specialty[]
}

interface Category {
  id: string
  name: string
  slug: string
  description: string
  services: Service[]
}

export default function HomePage() {
  const navigate = useNavigate()

  const [categories, setCategories] = useState<Category[]>([])
  const [selectedCategoryId, setSelectedCategoryId] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [reloadKey, setReloadKey] = useState(0)

  const selectedCategory = categories.find(
    (category) => category.id === selectedCategoryId,
  )

  useEffect(() => {
    let cancelled = false

    async function loadCategories() {
      try {
        const response = await api.get<Category[]>('/catalog/categories/')

        if (!cancelled) {
          setCategories(response.data)
          setError('')
        }
      } catch {
        if (!cancelled) {
          setError('دریافت دسته‌بندی خدمات با خطا مواجه شد.')
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    void loadCategories()

    return () => {
      cancelled = true
    }
  }, [reloadKey])

  function retryLoading() {
    setLoading(true)
    setError('')
    setReloadKey((current) => current + 1)
  }

  function selectService(service: Service) {
    if (!selectedCategory) return

    const params = new URLSearchParams({
      categoryId: selectedCategory.id,
      serviceId: service.id,
    })

    navigate(`/create-request?${params.toString()}`)
  }

  return (
    <div className="space-y-7">
      <section className="rounded-2xl bg-blue-600 px-5 py-7 text-white">
        <p className="mb-2 text-sm text-blue-100">
          خدمات موردنیازت را آسان‌تر پیدا کن
        </p>

        <h2 className="text-2xl font-bold leading-relaxed">
          چه خدمتی نیاز داری؟
        </h2>

        <p className="mt-3 text-sm leading-7 text-blue-100">
          درخواستت را ثبت کن و از متخصصان مرتبط پیشنهاد دریافت کن.
        </p>
      </section>

      <section>
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              {selectedCategory ? selectedCategory.name : 'دسته‌بندی خدمات'}
            </h2>

            <p className="mt-1 text-sm text-slate-500">
              {selectedCategory
                ? 'خدمت موردنظرت را انتخاب کن'
                : 'خدمات موردنظرت را انتخاب کن'}
            </p>
          </div>

          <FolderOpen className="text-blue-600" size={23} />
        </div>

        {selectedCategory && (
          <button
            type="button"
            onClick={() => setSelectedCategoryId('')}
            className="mb-4 inline-flex items-center gap-2 text-sm font-medium text-blue-600"
          >
            <ArrowRight size={17} />
            بازگشت به دسته‌بندی‌ها
          </button>
        )}

        {loading && (
          <div className="rounded-xl bg-white p-8 text-center text-sm text-slate-500">
            در حال دریافت دسته‌بندی‌ها...
          </div>
        )}

        {!loading && error && (
          <div className="rounded-xl border border-red-100 bg-white p-6 text-center">
            <p className="text-sm text-red-600">{error}</p>

            <button
              type="button"
              onClick={retryLoading}
              className="mt-4 inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white"
            >
              <RefreshCw size={16} />
              تلاش مجدد
            </button>
          </div>
        )}

        {!loading && !error && categories.length === 0 && (
          <div className="rounded-xl bg-white p-8 text-center text-sm text-slate-500">
            هنوز دسته‌بندی فعالی ثبت نشده است.
          </div>
        )}

        {!loading && !error && !selectedCategory && categories.length > 0 && (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {categories.map((category) => (
              <button
                key={category.id}
                type="button"
                onClick={() => setSelectedCategoryId(category.id)}
                className="rounded-xl border border-slate-100 bg-white p-4 text-right shadow-sm transition hover:border-blue-200 hover:bg-blue-50"
              >
                <div className="flex items-start gap-3">
                  <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-blue-50 text-blue-600">
                    <Wrench size={22} />
                  </div>

                  <div className="min-w-0 flex-1">
                    <h3 className="font-bold text-slate-900">
                      {category.name}
                    </h3>

                    {category.description && (
                      <p className="mt-1 text-xs leading-6 text-slate-500">
                        {category.description}
                      </p>
                    )}
                  </div>
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
                  <span className="text-xs text-slate-500">
                    {category.services.length.toLocaleString('fa-IR')} خدمت
                  </span>

                  <span className="flex items-center gap-1 text-xs font-medium text-blue-600">
                    مشاهده خدمات
                    <ArrowLeft size={15} />
                  </span>
                </div>
              </button>
            ))}
          </div>
        )}

        {!loading && !error && selectedCategory && (
          <div className="space-y-3">
            {selectedCategory.services.length > 0 ? (
              selectedCategory.services.map((service) => (
                <button
                  key={service.id}
                  type="button"
                  onClick={() => selectService(service)}
                  className="flex w-full items-center justify-between gap-3 rounded-xl border border-slate-100 bg-white p-4 text-right shadow-sm transition hover:border-blue-200 hover:bg-blue-50"
                >
                  <div className="min-w-0">
                    <h3 className="font-bold text-slate-800">
                      {service.name}
                    </h3>

                    {service.description && (
                      <p className="mt-1 text-xs leading-6 text-slate-500">
                        {service.description}
                      </p>
                    )}
                  </div>

                  <ArrowLeft
                    size={18}
                    className="shrink-0 text-blue-600"
                  />
                </button>
              ))
            ) : (
              <div className="rounded-xl bg-white p-8 text-center text-sm text-slate-500">
                هنوز خدمتی در این دسته‌بندی ثبت نشده است.
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  )
}