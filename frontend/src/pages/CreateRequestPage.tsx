
import { useEffect, useRef, useState } from 'react'
import axios from 'axios'
import { CheckCircle2, MapPin, Plus, Trash2 } from 'lucide-react'
import { api } from '../services/api'
import { useSearchParams } from 'react-router-dom'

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

interface Location {
  id: string
  name: string
  display_name?: string
  code: string | null
  type?: 'CITY' | 'VILLAGE'
}

type LocationType =
  | 'country'
  | 'province'
  | 'county'
  | 'city'
  | 'neighborhood'

interface SelectedArea {
  location_type: LocationType
  location_id: string
  location_name: string
}

interface CreatedRequest {
  id: string
  title: string
  status: string
  service_name_snapshot: string
}

function createIdempotencyKey(): string {
  return crypto.randomUUID()
}

function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data

    if (typeof data?.detail === 'string') {
      return data.detail
    }

    if (data && typeof data === 'object') {
      return Object.entries(data)
        .map(([field, messages]) => {
          const message = Array.isArray(messages)
            ? messages.join('، ')
            : String(messages)

          return `${field}: ${message}`
        })
        .join(' | ')
    }

    if (error.response?.status === 401) {
      return 'برای ثبت درخواست ابتدا باید وارد حساب کاربری شوید.'
    }

    if (error.response?.status === 403) {
      return 'حساب شما مجوز ثبت درخواست را ندارد. نقش مشتری باید برای حساب فعال باشد.'
    }

    return 'ارتباط با سرور برقرار نشد. دوباره تلاش کنید.'
  }

  return 'خطای غیرمنتظره‌ای رخ داد.'
}

const locationLabels: Record<LocationType, string> = {
  country: 'کشور',
  province: 'استان',
  county: 'شهرستان',
  city: 'شهر/روستا',
  neighborhood: 'محله',
}

interface LocationComboboxProps {
  options: Location[]
  selectedLabel: string
  searchValue: string
  placeholder: string
  disabled?: boolean
  emptyMessage: string
  noResultsMessage?: string
  getOptionLabel?: (item: Location) => string
  onSearchChange: (value: string) => void
  onSelect: (item: Location) => void
}

function LocationCombobox({
  options,
  selectedLabel,
  searchValue,
  placeholder,
  disabled = false,
  emptyMessage,
  noResultsMessage = 'نتیجه‌ای پیدا نشد.',
  getOptionLabel = (item) => item.name,
  onSearchChange,
  onSelect,
}: LocationComboboxProps) {
  const [open, setOpen] = useState(false)

  return (
    <div
      className="relative"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
          setOpen(false)
        }
      }}
    >
      <div className="relative">
        <input
          type="text"
          value={open ? searchValue : selectedLabel}
          onFocus={() => setOpen(true)}
          onChange={(event) => {
            onSearchChange(event.target.value)
            setOpen(true)
          }}
          placeholder={placeholder}
          disabled={disabled}
          autoComplete="off"
          className="w-full rounded-xl border border-slate-300 bg-white p-3 pl-9 text-sm outline-none focus:border-blue-500 disabled:bg-slate-100"
        />

        <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400">
          {open ? '⌃' : '⌄'}
        </span>
      </div>

      {open && !disabled && (
        <div className="absolute z-20 mt-1 max-h-60 w-full overflow-y-auto rounded-xl border border-slate-200 bg-white py-1 shadow-lg">
          {options.length > 0 ? (
            options.map((item) => (
              <button
                key={item.id}
                type="button"
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => {
                  onSelect(item)
                  setOpen(false)
                }}
                className="w-full px-3 py-3 text-right text-sm hover:bg-blue-50"
              >
                {getOptionLabel(item)}
              </button>
            ))
          ) : (
            <p className="px-3 py-3 text-sm text-slate-500">
              {searchValue.trim() ? noResultsMessage : emptyMessage}
            </p>
          )}
        </div>
      )}
    </div>
  )
}

export default function CreateRequestPage() {
  const [searchParams] = useSearchParams()

  const initialCategoryId = searchParams.get('categoryId') ?? ''
  const initialServiceId = searchParams.get('serviceId') ?? ''

  const idempotencyKey = useRef(createIdempotencyKey())

  const [categories, setCategories] = useState<Category[]>([])
  const [categoriesLoading, setCategoriesLoading] = useState(true)

  const [provinces, setProvinces] = useState<Location[]>([])
  const [counties, setCounties] = useState<Location[]>([])
  const [cities, setCities] = useState<Location[]>([])
  const [neighborhoods, setNeighborhoods] = useState<Location[]>([])
  const [allIran, setAllIran] = useState(false)
  const [countryId, setCountryId] = useState('')
  const [provinceId, setProvinceId] = useState('')
  const [countyId, setCountyId] = useState('')
  const [cityId, setCityId] = useState('')
  const [neighborhoodId, setNeighborhoodId] = useState('')

  const [categoryId, setCategoryId] = useState(initialCategoryId)
  const [serviceId, setServiceId] = useState(initialServiceId)

  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')

  const [serviceAreas, setServiceAreas] = useState<SelectedArea[]>([])

  const [loading, setLoading] = useState(false)
  const [pageError, setPageError] = useState('')
  const [locationError, setLocationError] = useState('')
  const [success, setSuccess] = useState<CreatedRequest | null>(null)

  const selectedCategory = categories.find(
    (category) => category.id === categoryId,
  )

  const availableServices = selectedCategory?.services ?? []
  const [provinceSearch, setProvinceSearch] = useState('')
  const [countySearch, setCountySearch] = useState('')
  const [citySearch, setCitySearch] = useState('')
  const filteredProvinces = provinces.filter((item) =>
    item.name.includes(provinceSearch.trim()),
  )

  const filteredCounties = counties.filter((item) =>
    item.name.includes(countySearch.trim()),
  )

  useEffect(() => {
    let cancelled = false

    async function loadCategories() {
      try {
        const response = await api.get<Category[]>('/catalog/categories/')

        if (!cancelled) {
          setCategories(response.data)
        }
      } catch (error) {
        if (!cancelled) {
          setPageError(getErrorMessage(error))
        }
      } finally {
        if (!cancelled) {
          setCategoriesLoading(false)
        }
      }
    }

    loadCategories()

    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    let cancelled = false

    async function loadIran() {
      try {
        const response = await api.get<Location[]>('/locations/countries/')

        if (cancelled) return

        const iran = response.data.find((country) => country.code === 'IR')

        if (!iran) {
          setLocationError('اطلاعات کشور ایران در سرور پیدا نشد.')
          return
        }

        setCountryId(iran.id)
      } catch (error) {
        if (!cancelled) {
          setLocationError(getErrorMessage(error))
        }
      }
    }

    loadIran()

    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (!provinceId) {
      setCounties([])
      return
    }

    let cancelled = false

    async function loadCounties() {
      try {
        const response = await api.get<Location[]>('/locations/counties/', {
          params: { province_id: provinceId },
        })

        if (!cancelled) {
          setCounties(response.data)
        }
      } catch (error) {
        if (!cancelled) {
          setLocationError(getErrorMessage(error))
        }
      }
    }

    loadCounties()

    return () => {
      cancelled = true
    }
  }, [provinceId])

  useEffect(() => {
    if (!countryId) {
      setProvinces([])
      return
    }

    let cancelled = false

    async function loadProvinces() {
      try {
        const response = await api.get<Location[]>('/locations/provinces/', {
          params: { country_id: countryId },
        })

        if (!cancelled) {
          setProvinces(response.data)
        }
      } catch (error) {
        if (!cancelled) {
          setLocationError(getErrorMessage(error))
        }
      }
    }

    loadProvinces()

    return () => {
      cancelled = true
    }
  }, [countryId])

  useEffect(() => {
    const searchTerm = citySearch.trim()

    if (!countyId || !searchTerm) {
      setCities([])
      return
    }

    let cancelled = false

    const timer = window.setTimeout(async () => {
      try {
        const response = await api.get<Location[]>('/locations/cities/', {
          params: {
            county_id: countyId,
            search: searchTerm,
          },
        })

        if (!cancelled) {
          setCities(response.data)
        }
      } catch (error) {
        if (!cancelled) {
          setLocationError(getErrorMessage(error))
        }
      }
    }, 300)

    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [countyId, citySearch])

  useEffect(() => {
    if (!cityId) return

    let cancelled = false

    async function loadNeighborhoods() {
      try {
        const response = await api.get<Location[]>(
          '/locations/neighborhoods/',
          {
            params: { city_id: cityId },
          },
        )

        if (!cancelled) {
          setNeighborhoods(response.data)
        }
      } catch (error) {
        if (!cancelled) {
          setLocationError(getErrorMessage(error))
        }
      }
    }

    loadNeighborhoods()

    return () => {
      cancelled = true
    }
  }, [cityId])

  function resetLocationChildren(level: LocationType) {
    setLocationError('')

    if (level === 'country') {
      setProvinceId('')
      setCountyId('')
      setCityId('')
      setNeighborhoodId('')

      setProvinceSearch('')
      setCountySearch('')
      setCitySearch('')

      setProvinces([])
      setCounties([])
      setCities([])
      setNeighborhoods([])
    }

    if (level === 'province') {
      setCountyId('')
      setCityId('')
      setNeighborhoodId('')

      setCountySearch('')
      setCitySearch('')

      setCounties([])
      setCities([])
      setNeighborhoods([])
    }

    if (level === 'county') {
      setCityId('')
      setNeighborhoodId('')

      setCitySearch('')

      setCities([])
      setNeighborhoods([])
    }

    if (level === 'city') {
      setNeighborhoodId('')
      setNeighborhoods([])
    }
  }

  function addServiceArea() {
    let selected: SelectedArea | null = null

    if (neighborhoodId) {
      const item = neighborhoods.find((location) => location.id === neighborhoodId)

      if (item) {
        selected = {
          location_type: 'neighborhood',
          location_id: item.id,
          location_name: item.name,
        }
      }
    } else if (cityId) {
      const item = cities.find((location) => location.id === cityId)

      if (item) {
        selected = {
          location_type: 'city',
          location_id: item.id,
          location_name: item.display_name ?? item.name,
        }
      }
    } else if (countyId) {
      const item = counties.find((location) => location.id === countyId)

      if (item) {
        selected = {
          location_type: 'county',
          location_id: item.id,
          location_name: item.name,
        }
      }
    } else if (provinceId) {
      const item = provinces.find((location) => location.id === provinceId)

      if (item) {
        selected = {
          location_type: 'province',
          location_id: item.id,
          location_name: item.name,
        }
      }
    } 
    if (!selected) {
      setLocationError('ابتدا محدوده موردنظر را انتخاب کنید.')
      return
    }

    const duplicate = serviceAreas.some(
      (area) =>
        area.location_type === selected.location_type &&
        area.location_id === selected.location_id,
    )

    if (duplicate) {
      setLocationError('این محدوده قبلاً اضافه شده است.')
      return
    }

    setServiceAreas((current) => [...current, selected])
    setLocationError('')
  }

  function removeServiceArea(area: SelectedArea) {
    setServiceAreas((current) =>
      current.filter(
        (item) =>
          item.location_type !== area.location_type ||
          item.location_id !== area.location_id,
      ),
    )
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPageError('')
    setSuccess(null)

    if (!serviceId) {
      setPageError('لطفاً خدمت موردنظر را انتخاب کنید.')
      return
    }

    if (serviceAreas.length === 0) {
      setPageError('حداقل یک محدوده جغرافیایی انتخاب کنید.')
      return
    }

    setLoading(true)

    try {
      const response = await api.post<CreatedRequest>('/requests/', {
        service_id: serviceId,
        title: title.trim(),
        description: description.trim(),
        idempotency_key: idempotencyKey.current,
        service_areas: serviceAreas.map((area) => ({
          location_type: area.location_type,
          location_id: area.location_id,
        })),
      })

      setSuccess(response.data)
      idempotencyKey.current = createIdempotencyKey()

      setCategoryId('')
      setServiceId('')
      setTitle('')
      setDescription('')
      setServiceAreas([])

      setAllIran(false)
      setProvinceId('')
      setCountyId('')
      setCityId('')
      setNeighborhoodId('')

      setProvinces([])
      setCounties([])
      setCities([])
      setNeighborhoods([])
    } catch (error) {
      setPageError(getErrorMessage(error))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-800">
          ثبت درخواست خدمت
        </h2>
        <p className="mt-2 text-sm text-slate-500">
          خدمت موردنیاز و محدوده انجام آن را مشخص کنید.
        </p>
      </div>

      {success && (
        <div className="rounded-xl border border-green-200 bg-green-50 p-4">
          <div className="flex items-center gap-2 font-bold text-green-700">
            <CheckCircle2 size={20} />
            درخواست شما با موفقیت ثبت شد.
          </div>
          <p className="mt-2 text-sm text-green-700">
            شماره درخواست: {success.id}
          </p>
        </div>
      )}

      {pageError && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700"
        >
          {pageError}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-5">
        <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-4">
          <h3 className="font-bold text-slate-800">
            اطلاعات خدمت
          </h3>

          <div>
            <label className="mb-2 block text-sm font-medium">
              دسته‌بندی
            </label>
            <select
              value={categoryId}
              onChange={(event) => {
                setCategoryId(event.target.value)
                setServiceId('')
              }}
              disabled={categoriesLoading}
              className="w-full rounded-xl border border-slate-300 bg-white p-3 text-sm outline-none focus:border-blue-500"
            >
              <option value="">
                {categoriesLoading
                  ? 'در حال دریافت دسته‌بندی‌ها...'
                  : 'انتخاب دسته‌بندی'}
              </option>

              {categories.map((category) => (
                <option key={category.id} value={category.id}>
                  {category.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-2 block text-sm font-medium">
              نوع خدمت
            </label>
            <select
              value={serviceId}
              onChange={(event) => setServiceId(event.target.value)}
              disabled={!categoryId}
              required
              className="w-full rounded-xl border border-slate-300 bg-white p-3 text-sm outline-none focus:border-blue-500 disabled:bg-slate-100"
            >
              <option value="">انتخاب خدمت</option>

              {availableServices.map((service) => (
                <option key={service.id} value={service.id}>
                  {service.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-2 block text-sm font-medium">
              عنوان درخواست
            </label>
            <input
              type="text"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              maxLength={200}
              required
              placeholder="مثلاً تعمیر ماشین لباسشویی"
              className="w-full rounded-xl border border-slate-300 p-3 text-sm outline-none focus:border-blue-500"
            />
          </div>

          <div>
            <label className="mb-2 block text-sm font-medium">
              توضیحات درخواست
            </label>
            <textarea
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              required
              rows={4}
              placeholder="مشکل یا خدمت موردنیاز را توضیح دهید..."
              className="w-full resize-y rounded-xl border border-slate-300 p-3 text-sm outline-none focus:border-blue-500"
            />
          </div>
        </section>

        <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-4">
          <div className="flex items-center gap-2">
            <MapPin size={20} className="text-blue-600" />
            <h3 className="font-bold text-slate-800">
              محدوده انجام خدمت
            </h3>
          </div>

          <p className="text-xs leading-6 text-slate-500">
            می‌توانید یک یا چند محدوده انتخاب کنید. اگر محله‌ای را انتخاب
            کنید، همان محله محدوده درخواست خواهد بود؛ اگر محله انتخاب
            نکنید، نزدیک‌ترین سطح انتخاب‌شده در نظر گرفته می‌شود.
          </p>

          {locationError && (
            <p role="alert" className="text-sm text-red-600">
              {locationError}
            </p>
          )}

          <div className="rounded-xl border border-blue-200 bg-blue-50 p-3">
            <label className="flex cursor-pointer items-center gap-3">
              <input
                type="checkbox"
                checked={allIran}
                disabled={!countryId}
                onChange={(event) => {
                  const checked = event.target.checked

                  setAllIran(checked)
                  setLocationError('')

                  if (checked) {
                    setProvinceId('')
                    setCountyId('')
                    setCityId('')
                    setNeighborhoodId('')

                    setProvinceSearch('')
                    setCountySearch('')
                    setCitySearch('')

                    setCounties([])
                    setCities([])
                    setNeighborhoods([])
                    setServiceAreas([
                      {
                        location_type: 'country',
                        location_id: countryId,
                        location_name: 'ایران',
                      },
                    ])
                  } else {
                    setServiceAreas((current) =>
                      current.filter((area) => area.location_type !== 'country'),
                    )
                  }
                }}
                className="h-5 w-5 accent-blue-600"
              />

              <span className="text-sm font-bold text-slate-800">
                تمام ایران
              </span>
            </label>

            <p className="mt-2 text-xs leading-5 text-slate-600">
              با انتخاب این گزینه، درخواست برای تمام متخصصان واجد شرایط در سراسر
              کشور در نظر گرفته می‌شود.
            </p>
          </div>


          <div>
            <label className="mb-2 block text-sm font-medium">
              استان
            </label>

            <LocationCombobox
              options={filteredProvinces}
              selectedLabel={
                provinces.find((item) => item.id === provinceId)?.name ?? ''
              }
              searchValue={provinceSearch}
              placeholder="انتخاب یا جستجوی استان..."
              disabled={!countryId || allIran}
              emptyMessage="استانی پیدا نشد."
              onSearchChange={(value) => {
                setProvinceSearch(value)
                setProvinceId('')
                resetLocationChildren('province')
              }}
              onSelect={(item) => {
                setProvinceId(item.id)
                setProvinceSearch('')
                resetLocationChildren('province')
              }}
            />
          </div>

          <div>
            <label className="mb-2 block text-sm font-medium">
              شهرستان
            </label>

            <LocationCombobox
              options={filteredCounties}
              selectedLabel={
                counties.find((item) => item.id === countyId)?.name ?? ''
              }
              searchValue={countySearch}
              placeholder="انتخاب یا جستجوی شهرستان..."
              disabled={!provinceId || allIran}
              emptyMessage="شهرستانی پیدا نشد."
              onSearchChange={(value) => {
                setCountySearch(value)
                setCountyId('')
                resetLocationChildren('county')
              }}
              onSelect={(item) => {
                setCountyId(item.id)
                setCountySearch('')
                resetLocationChildren('county')
              }}
            />
          </div>

          <div>
            <label className="mb-2 block text-sm font-medium">
              شهر / روستا
            </label>

            <LocationCombobox
              options={cities}
              selectedLabel={
                cities.find((item) => item.id === cityId)
                  ? `${cities.find((item) => item.id === cityId)?.display_name ?? cities.find((item) => item.id === cityId)?.name} (${cities.find((item) => item.id === cityId)?.type === 'CITY' ? 'شهر' : 'روستا'})`
                  : ''
              }
              searchValue={citySearch}
              placeholder="انتخاب یا جستجوی شهر و روستا..."
              disabled={!countyId || allIran}
              emptyMessage="برای نمایش نتایج، نام شهر یا روستا را تایپ کنید."
              getOptionLabel={(item) =>
                `${item.display_name ?? item.name} (${item.type === 'CITY' ? 'شهر' : 'روستا'})`
              }
              onSearchChange={(value) => {
                setCitySearch(value)
                setCityId('')
                resetLocationChildren('city')
              }}
              onSelect={(item) => {
                setCityId(item.id)
                setCitySearch(item.display_name ?? item.name)
                resetLocationChildren('city')
              }}
            />
          </div>


          <div>
            <label className="mb-2 block text-sm font-medium">
              محله
            </label>
            <select
              value={neighborhoodId}
              onChange={(event) => setNeighborhoodId(event.target.value)}
              disabled={!cityId || allIran}
              className="w-full rounded-xl border border-slate-300 bg-white p-3 text-sm disabled:bg-slate-100"
            >
              <option value="">انتخاب محله</option>
              {neighborhoods.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            onClick={addServiceArea}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-blue-200 bg-blue-50 p-3 text-sm font-bold text-blue-700 hover:bg-blue-100 disabled:cursor-not-allowed disabled:opacity-50"
            disabled={allIran || !countryId}
          >
            <Plus size={18} />
            افزودن محدوده انتخاب‌شده
          </button>

          {serviceAreas.length > 0 && (
            <div className="space-y-2 border-t border-slate-100 pt-4">
              <p className="text-sm font-bold text-slate-700">
                محدوده‌های انتخاب‌شده
              </p>

              {serviceAreas.map((area) => (
                <div
                  key={`${area.location_type}-${area.location_id}`}
                  className="flex items-center justify-between rounded-xl bg-slate-50 p-3"
                >
                  <div>
                    <p className="text-sm font-medium text-slate-800">
                      {area.location_name}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      {locationLabels[area.location_type]}
                    </p>
                  </div>

                  <button
                    type="button"
                    onClick={() => removeServiceArea(area)}
                    aria-label="حذف محدوده"
                    className="rounded-lg p-2 text-red-500 hover:bg-red-50"
                  >
                    <Trash2 size={18} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>

        <button
          type="submit"
          disabled={loading || categoriesLoading}
          className="w-full rounded-xl bg-blue-600 p-4 font-bold text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {loading ? 'در حال ثبت درخواست...' : 'ثبت درخواست'}
        </button>
      </form>
    </div>
  )
}

