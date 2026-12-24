
import { useCallback, useEffect, useState } from 'react'
import {
  RefreshCw,
  MapPin,
  CalendarDays,
  ClipboardList,
  UserRound,
  MessageCircle,
  Pencil,
  Trash2,
  Send,
  X,
} from 'lucide-react'
import axios from 'axios'

import { api } from '../services/api'

type ServiceArea = {
  location_type: string
  location_id: string
  location_name_snapshot: string
}

type Specialty = {
  specialty_name_snapshot: string
}

type ServiceRequest = {
  id: string
  customer_id: string
  service_name_snapshot: string
  customer_name_snapshot: string
  title: string
  description: string
  status: string
  specialties: Specialty[]
  service_areas: ServiceArea[]
  assigned_specialist: string | null
  created_at: string
  updated_at: string
  permitted_specialist_ids: string[]
}

type Offer = {
  id: string
  service_request: string
  specialist: string
  specialist_name: string
  amount: string | null
  description: string
  status: string
  created_at: string
  updated_at: string
}

type CurrentUser = {
  id: string
  first_name: string
  last_name: string
  roles: string[]
}

type Conversation = {
  id: string
  service_request: string
  specialist: string
  specialist_name: string
  status: 'pending' | 'active' | 'rejected' | 'closed'
}

const statusLabels: Record<string, string> = {
  active: 'در انتظار پیشنهاد متخصصان',
  in_conversation: 'در حال گفت‌وگو',
  pending_final_agreement: 'در انتظار تأیید توافق',
  in_progress: 'در حال انجام',
  completed: 'تکمیل‌شده',
  cancelled: 'لغوشده',
}

const statusStyles: Record<string, string> = {
  active: 'bg-blue-50 text-blue-700',
  in_conversation: 'bg-amber-50 text-amber-700',
  pending_final_agreement: 'bg-orange-50 text-orange-700',
  in_progress: 'bg-indigo-50 text-indigo-700',
  completed: 'bg-green-50 text-green-700',
  cancelled: 'bg-red-50 text-red-700',
}

const offerStatusLabels: Record<string, string> = {
  active: 'پیشنهاد فعال',
  selected: 'انتخاب‌شده',
  withdrawn: 'پس‌گرفته‌شده',
  inactive: 'غیرفعال',
}

function formatDate(value: string) {
  const date = new Date(value)

  if (Number.isNaN(date.getTime())) {
    return 'نامشخص'
  }

  return new Intl.DateTimeFormat('fa-IR', {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  }).format(date)
}

function formatAmount(value: string | null) {
  if (value === null) {
    return 'قیمت توافقی'
  }

  return `${Number(value).toLocaleString('fa-IR')} تومان`
}

function getErrorMessage(error: unknown) {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data

    if (typeof data?.detail === 'string') {
      return data.detail
    }

    if (typeof data === 'string') {
      return data
    }

    if (data && typeof data === 'object') {
      const firstValue = Object.values(data)[0]

      if (typeof firstValue === 'string') {
        return firstValue
      }

      if (Array.isArray(firstValue) && typeof firstValue[0] === 'string') {
        return firstValue[0]
      }
    }

    if (error.response?.status === 401) {
      return 'برای مشاهده درخواست‌ها باید وارد حساب کاربری شوید.'
    }

    if (error.response?.status === 403) {
      return 'حساب کاربری شما مجوز انجام این عملیات را ندارد.'
    }
  }

  return 'عملیات با خطا مواجه شد. لطفاً دوباره تلاش کنید.'
}

export default function RequestsPage() {
  const [requests, setRequests] = useState<ServiceRequest[]>([])
  const [offers, setOffers] = useState<Offer[]>([])
  const [currentUser, setCurrentUser] = useState<CurrentUser | null>(null)

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [actionMessage, setActionMessage] = useState('')
  const [actionError, setActionError] = useState('')

  const [submitting, setSubmitting] = useState(false)
  const [activeActionId, setActiveActionId] = useState<string | null>(null)

  const [creatingRequestId, setCreatingRequestId] = useState<string | null>(null)
  const [amount, setAmount] = useState('')
  const [description, setDescription] = useState('')

  const [editingOfferId, setEditingOfferId] = useState<string | null>(null)
  const [editAmount, setEditAmount] = useState('')
  const [editDescription, setEditDescription] = useState('')
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [grantingPermissionId, setGrantingPermissionId] =
    useState<string | null>(null)
  const isCustomer = currentUser?.roles.includes('customer') ?? false
  const isSpecialist = currentUser?.roles.includes('specialist') ?? false

  const loadData = useCallback(async () => {
    const [
      requestsResponse,
      offersResponse,
      userResponse,
      conversationsResponse,
    ] = await Promise.all([
      api.get<ServiceRequest[]>('/requests/'),
      api.get<Offer[]>('/offers/'),
      api.get<CurrentUser>('/accounts/me/'),
      api.get<Conversation[]>('/conversations/'),
    ])

    const sortedRequests = [...requestsResponse.data].sort(
      (a, b) =>
        new Date(b.created_at).getTime() -
        new Date(a.created_at).getTime(),
    )

    setRequests(sortedRequests)
    setOffers(offersResponse.data)
    setCurrentUser(userResponse.data)
    setConversations(conversationsResponse.data)
  }, [])

  const fetchData = useCallback(async () => {
    setLoading(true)
    setError('')
    setActionError('')

    try {
      await loadData()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [loadData])

  useEffect(() => {
    void fetchData()
  }, [fetchData])

  const resetOfferForm = () => {
    setCreatingRequestId(null)
    setAmount('')
    setDescription('')
  }

  const createOffer = async (requestId: string) => {
    const normalizedAmount = amount.trim()

    if (
      normalizedAmount !== '' &&
      (!/^\d+$/.test(normalizedAmount) || Number(normalizedAmount) < 0)
    ) {
      setActionError('مبلغ باید یک عدد صحیح و غیرمنفی باشد.')
      return
    }

    if (description.length > 500) {
      setActionError('توضیحات نمی‌تواند بیشتر از ۵۰۰ کاراکتر باشد.')
      return
    }

    setSubmitting(true)
    setActionError('')
    setActionMessage('')

    try {
      await api.post('/offers/', {
        service_request_id: requestId,
        amount: normalizedAmount === '' ? null : normalizedAmount,
        description,
      })

      setActionMessage('پیشنهاد شما با موفقیت ثبت شد.')
      resetOfferForm()
      await loadData()
    } catch (err) {
      setActionError(getErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  const startEditingOffer = (offer: Offer) => {
    setEditingOfferId(offer.id)
    setEditAmount(offer.amount ?? '')
    setEditDescription(offer.description)
    setActionError('')
  }

  const updateOffer = async (offerId: string) => {
    const normalizedAmount = editAmount.trim()

    if (
      normalizedAmount !== '' &&
      (!/^\d+$/.test(normalizedAmount) || Number(normalizedAmount) < 0)
    ) {
      setActionError('مبلغ باید یک عدد صحیح و غیرمنفی باشد.')
      return
    }

    if (editDescription.length > 500) {
      setActionError('توضیحات نمی‌تواند بیشتر از ۵۰۰ کاراکتر باشد.')
      return
    }

    setActiveActionId(offerId)
    setActionError('')
    setActionMessage('')

    try {
      await api.put(`/offers/${offerId}/`, {
        amount: normalizedAmount === '' ? null : normalizedAmount,
        description: editDescription,
      })

      setActionMessage('پیشنهاد با موفقیت ویرایش شد.')
      setEditingOfferId(null)
      await loadData()
    } catch (err) {
      setActionError(getErrorMessage(err))
    } finally {
      setActiveActionId(null)
    }
  }

  const withdrawOffer = async (offerId: string) => {
    const confirmed = window.confirm(
      'آیا از پس‌گرفتن این پیشنهاد اطمینان دارید؟',
    )

    if (!confirmed) return

    setActiveActionId(offerId)
    setActionError('')
    setActionMessage('')

    try {
      await api.delete(`/offers/${offerId}/`)

      setActionMessage('پیشنهاد با موفقیت پس گرفته شد.')
      await loadData()
    } catch (err) {
      setActionError(getErrorMessage(err))
    } finally {
      setActiveActionId(null)
    }
  }
  const grantSpecialistPermission = async (
    requestId: string,
    specialistId: string,
  ) => {
    setGrantingPermissionId(specialistId)
    setActionError('')
    setActionMessage('')

    try {
      await api.post(
        `/requests/${requestId}/specialist-permissions/`,
        {
          specialist_id: specialistId,
        },
      )

      setActionMessage(
        'اجازه ارسال پیشنهاد مجدد برای این متخصص صادر شد.',
      )

      await loadData()
    } catch (err) {
      setActionError(getErrorMessage(err))
    } finally {
      setGrantingPermissionId(null)
    }
  }
  const selectOffer = async (offerId: string) => {
    setActiveActionId(offerId)
    setActionError('')
    setActionMessage('')

    try {
      await api.post(`/offers/${offerId}/select/`)

      setActionMessage(
        'متخصص انتخاب شد و درخواست گفت‌وگوی اولیه ثبت گردید.',
      )

      await loadData()
    } catch (err) {
      setActionError(getErrorMessage(err))
    } finally {
      setActiveActionId(null)
    }
  }

  const handleRequestAction = async (
    request: ServiceRequest,
    action: 'complete' | 'cancel',
  ) => {
    const isComplete = action === 'complete'

    const message = isComplete
      ? 'آیا از تکمیل این درخواست اطمینان دارید؟'
      : 'آیا از لغو این درخواست اطمینان دارید؟'

    if (!window.confirm(message)) return

    setActiveActionId(request.id)
    setActionError('')
    setActionMessage('')

    try {
      if (isComplete) {
        await api.post(`/requests/${request.id}/complete/`)
        setActionMessage('درخواست با موفقیت تکمیل شد.')
      } else {
        await api.post(`/requests/${request.id}/cancel/`, {
          reason: '',
        })
        setActionMessage('درخواست با موفقیت لغو شد.')
      }

      await loadData()
    } catch (err) {
      setActionError(getErrorMessage(err))
    } finally {
      setActiveActionId(null)
    }
  }

const getRequestStatusLabel = (request: ServiceRequest) => {
  if (request.status === 'active') {
    const hasPendingConversation = conversations.some(
      (conversation) =>
        conversation.service_request === request.id &&
        conversation.status === 'pending',
    )

    if (hasPendingConversation) {
      return 'در انتظار پاسخ متخصص'
    }
  }

  return statusLabels[request.status] ?? request.status
}

  return (
    <div className="space-y-5 pb-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-gray-900">
            درخواست‌های من
          </h2>
          <p className="mt-1 text-sm text-gray-500">
            مشاهده و مدیریت درخواست‌ها و پیشنهادها
          </p>
        </div>

        <button
          type="button"
          onClick={() => void fetchData()}
          disabled={loading}
          aria-label="به‌روزرسانی درخواست‌ها"
          className="rounded-xl border border-gray-200 p-2.5 text-gray-600 transition hover:bg-gray-50 disabled:opacity-50"
        >
          <RefreshCw
            size={19}
            className={loading ? 'animate-spin' : ''}
          />
        </button>
      </div>

      {(isCustomer || isSpecialist) && (
        <div className="flex flex-wrap gap-2">
          {isCustomer && (
            <span className="rounded-lg bg-blue-50 px-3 py-1.5 text-xs font-medium text-blue-700">
              پنل مشتری
            </span>
          )}
          {isSpecialist && (
            <span className="rounded-lg bg-purple-50 px-3 py-1.5 text-xs font-medium text-purple-700">
              پنل متخصص
            </span>
          )}
        </div>
      )}

      {actionMessage && (
        <div className="rounded-xl border border-green-200 bg-green-50 p-3 text-sm text-green-700">
          {actionMessage}
          {actionMessage.includes('گفت‌وگوی اولیه') && (
            <p className="mt-1">
              برای مشاهده وضعیت گفت‌وگو، به صفحه گفت‌وگوها بروید.
            </p>
          )}
        </div>
      )}

      {actionError && (
        <div className="rounded-xl border border-red-100 bg-red-50 p-3 text-sm text-red-700">
          {actionError}
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-red-100 bg-red-50 p-4">
          <p className="text-sm text-red-700">{error}</p>
          <button
            type="button"
            onClick={() => void fetchData()}
            className="mt-3 text-sm font-semibold text-red-700 underline"
          >
            تلاش مجدد
          </button>
        </div>
      )}

      {loading && (
        <div className="flex flex-col items-center justify-center py-16 text-gray-500">
          <RefreshCw size={28} className="animate-spin" />
          <p className="mt-3 text-sm">در حال دریافت اطلاعات...</p>
        </div>
      )}

      {!loading && !error && requests.length === 0 && (
        <div className="rounded-2xl border border-dashed border-gray-300 bg-white px-5 py-12 text-center">
          <ClipboardList
            size={42}
            className="mx-auto text-gray-400"
          />
          <h3 className="mt-4 font-bold text-gray-800">
            درخواستی برای نمایش وجود ندارد
          </h3>
          <p className="mt-2 text-sm text-gray-500">
            درخواست‌های ثبت‌شده یا درخواست‌های متناسب با تخصص شما در این قسمت نمایش داده می‌شوند.
          </p>
        </div>
      )}

      {!loading && !error && requests.length > 0 && (
        <>
          <p className="text-sm text-gray-500">
            {requests.length.toLocaleString('fa-IR')} درخواست
          </p>

          <div className="space-y-4">
            {requests.map((request) => {
              const requestOffers = offers.filter(
                (offer) => offer.service_request === request.id,
              )
              const requestConversations = conversations.filter(
                (conversation) => conversation.service_request === request.id,
              )

              const previousSpecialists = new Map<string, string>()

              requestOffers.forEach((offer) => {
                previousSpecialists.set(
                  offer.specialist,
                  offer.specialist_name || 'متخصص',
                )
              })

              requestConversations.forEach((conversation) => {
                previousSpecialists.set(
                  conversation.specialist,
                  conversation.specialist_name ||
                    previousSpecialists.get(conversation.specialist) ||
                    'متخصص',
                )
              })

              const permittedSpecialistIds = new Set(
                request.permitted_specialist_ids || [],
              )
              const myOffer = requestOffers.find(
                (offer) => offer.specialist === currentUser?.id,
              )

              const canCreateOffer =
                isSpecialist &&
                request.status === 'active' &&
                !myOffer
              
              const isRequestOwner =
                isCustomer && request.customer_id === currentUser?.id

              const canCompleteRequest =
                isRequestOwner && request.status === 'in_progress'

              const canCancelRequest =
                isRequestOwner &&
                ['active', 'in_conversation', 'pending_final_agreement', 'in_progress']
                  .includes(request.status)


              return (
                <article
                  key={request.id}
                  className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-xs text-gray-500">
                        {request.service_name_snapshot}
                      </p>
                      <h3 className="mt-1 font-bold text-gray-900">
                        {request.title}
                      </h3>
                      {isSpecialist && (
                        <p className="mt-1 text-xs text-gray-500">
                          مشتری: {request.customer_name_snapshot || 'نامشخص'}
                        </p>
                      )}
                    </div>

                    <span
                      className={`shrink-0 rounded-full px-3 py-1 text-xs font-medium ${
                        statusStyles[request.status] ??
                        'bg-gray-100 text-gray-700'
                      }`}
                    >
                      {getRequestStatusLabel(request) ?? request.status}
                    </span>
                  </div>

                  {request.description && (
                    <p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-gray-600">
                      {request.description}
                    </p>
                  )}

                  {request.specialties.length > 0 && (
                    <div className="mt-3">
                      <p className="mb-2 text-xs text-gray-500">
                        تخصص‌های موردنیاز
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {request.specialties.map((specialty, index) => (
                          <span
                            key={`${specialty.specialty_name_snapshot}-${index}`}
                            className="rounded-lg bg-gray-100 px-2.5 py-1 text-xs text-gray-700"
                          >
                            {specialty.specialty_name_snapshot}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {request.service_areas.length > 0 && (
                    <div className="mt-3">
                      <div className="mb-2 flex items-center gap-1.5 text-xs text-gray-500">
                        <MapPin size={14} />
                        محدوده خدمت
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {request.service_areas.map((area) => (
                          <span
                            key={`${area.location_type}-${area.location_id}`}
                            className="rounded-lg bg-blue-50 px-2.5 py-1 text-xs text-blue-700"
                          >
                            {area.location_name_snapshot}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="mt-4 flex items-center justify-between border-t border-gray-100 pt-3">
                    <div className="flex items-center gap-1.5 text-xs text-gray-500">
                      <CalendarDays size={14} />
                      {formatDate(request.created_at)}
                    </div>
                    <span className="text-xs text-gray-400">
                      کد: {request.id.slice(0, 8)}
                    </span>
                  </div>

                  {(canCompleteRequest || canCancelRequest) && (
                    <div className="mt-4 flex gap-2 border-t border-gray-100 pt-4">
                      {canCompleteRequest && (
                        <button
                          type="button"
                          onClick={() =>
                            void handleRequestAction(request, 'complete')
                          }
                          disabled={activeActionId !== null}
                          className="flex-1 rounded-xl bg-green-600 px-3 py-2.5 text-sm font-semibold text-white transition hover:bg-green-700 disabled:opacity-50"
                        >
                          {activeActionId === request.id
                            ? 'در حال انجام...'
                            : 'تکمیل درخواست'}
                        </button>
                      )}

                      {canCancelRequest && (
                        <button
                          type="button"
                          onClick={() =>
                            void handleRequestAction(request, 'cancel')
                          }
                          disabled={activeActionId !== null}
                          className="flex-1 rounded-xl border border-red-200 px-3 py-2.5 text-sm font-semibold text-red-700 transition hover:bg-red-50 disabled:opacity-50"
                        >
                          {activeActionId === request.id
                            ? 'در حال انجام...'
                            : 'لغو درخواست'}
                        </button>
                      )}
                    </div>
                  )}

                  {isCustomer &&(requestOffers.length > 0 || requestConversations.length > 0) && (
                    <div className="mt-4 border-t border-gray-100 pt-4">
                      <h4 className="mb-3 flex items-center gap-2 font-bold text-gray-800">
                        <UserRound size={17} />
                        پیشنهاد متخصصان
                        <span className="text-xs font-normal text-gray-500">
                          ({requestOffers.length.toLocaleString('fa-IR')})
                        </span>
                      </h4>

                      <div className="space-y-3">
                        {requestOffers.map((offer) => (
                          <div
                            key={offer.id}
                            className="rounded-xl border border-gray-200 p-3"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <p className="font-semibold text-gray-800">
                                {offer.specialist_name || 'متخصص'}
                              </p>
                              <span className="text-sm font-bold text-blue-700">
                                {formatAmount(offer.amount)}
                              </span>
                            </div>

                            {offer.description && (
                              <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-gray-600">
                                {offer.description}
                              </p>
                            )}

                            {offer.status === 'selected' ? (
                              <p className="mt-3 flex items-center gap-1.5 text-sm font-medium text-green-700">
                                <MessageCircle size={16} />
                                این متخصص انتخاب شده است.
                              </p>
                            ) : offer.status === 'active' &&
                              request.status === 'active' ? (
                              <button
                                type="button"
                                onClick={() => void selectOffer(offer.id)}
                                disabled={activeActionId !== null}
                                className="mt-3 w-full rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                              >
                                {activeActionId === offer.id
                                  ? 'در حال انتخاب...'
                                  : 'انتخاب این متخصص'}
                              </button>
                            ) : null}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                  {isCustomer && request.status === 'active' && previousSpecialists.size > 0 && (
                    <div className="mt-4 border-t border-gray-100 pt-4">
                      <h4 className="mb-3 flex items-center gap-2 font-bold text-gray-800">
                        <UserRound size={17} />
                        دسترسی متخصصان قبلی
                      </h4>

                      <div className="space-y-2">
                        {[...previousSpecialists.entries()].map(
                          ([specialistId, specialistName]) => {
                            const hasPermission = permittedSpecialistIds.has(specialistId)

                            const hasActiveOffer = requestOffers.some(
                              (offer) =>
                                offer.specialist === specialistId &&
                                offer.status === 'active',
                            )

                            const hasSelectedOffer = requestOffers.some(
                              (offer) =>
                                offer.specialist === specialistId &&
                                offer.status === 'selected',
                            )

                            return (
                              <div
                                key={specialistId}
                                className="flex items-center justify-between gap-3 rounded-xl border border-gray-200 p-3"
                              >
                                <p className="text-sm font-medium text-gray-800">
                                  {specialistName}
                                </p>

                                {hasPermission ? (
                                  <span className="shrink-0 text-xs font-medium text-green-700">
                                    مجوز صادر شده
                                  </span>
                                ) : hasActiveOffer || hasSelectedOffer ? (
                                  <span className="shrink-0 text-xs font-medium text-gray-500">
                                    پیشنهاد فعال دارد
                                  </span>
                                ) : (
                                  <button
                                    type="button"
                                    onClick={() =>
                                      void grantSpecialistPermission(
                                        request.id,
                                        specialistId,
                                      )
                                    }
                                    disabled={grantingPermissionId !== null}
                                    className="shrink-0 rounded-lg bg-blue-50 px-3 py-2 text-xs font-semibold text-blue-700 transition hover:bg-blue-100 disabled:cursor-not-allowed disabled:opacity-50"
                                  >
                                    {grantingPermissionId === specialistId
                                      ? 'در حال ثبت...'
                                      : 'اجازه ارسال پیشنهاد'}
                                  </button>
                                )}
                              </div>
                            )
                          },
                        )}
                      </div>
                    </div>
                  )}
                  {isSpecialist && (
                    <div className="mt-4 border-t border-gray-100 pt-4">
                      {myOffer ? (
                        <div className="rounded-xl bg-purple-50 p-3">
                          <div className="flex items-center justify-between gap-2">
                            <h4 className="font-bold text-purple-900">
                              پیشنهاد شما
                            </h4>
                            <span className="text-xs font-medium text-purple-700">
                              {offerStatusLabels[myOffer.status] ?? myOffer.status}
                            </span>
                          </div>

                          <p className="mt-2 text-sm font-semibold text-gray-800">
                            {formatAmount(myOffer.amount)}
                          </p>

                          {myOffer.description && (
                            <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-gray-600">
                              {myOffer.description}
                            </p>
                          )}

                          {myOffer.status === 'active' &&
                            request.status === 'active' && (
                              <>
                                {editingOfferId === myOffer.id ? (
                                  <div className="mt-3 space-y-3">
                                    <div>
                                      <label className="mb-1 block text-sm text-gray-700">
                                        مبلغ پیشنهادی (تومان)
                                      </label>
                                      <input
                                        type="number"
                                        min="0"
                                        step="1"
                                        value={editAmount}
                                        onChange={(event) =>
                                          setEditAmount(event.target.value)
                                        }
                                        placeholder="خالی بگذارید برای قیمت توافقی"
                                        className="w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm outline-none focus:border-blue-500"
                                      />
                                    </div>

                                    <div>
                                      <label className="mb-1 block text-sm text-gray-700">
                                        توضیحات
                                      </label>
                                      <textarea
                                        value={editDescription}
                                        onChange={(event) =>
                                          setEditDescription(event.target.value)
                                        }
                                        maxLength={500}
                                        rows={3}
                                        className="w-full rounded-xl border border-gray-300 px-3 py-2.5 text-sm outline-none focus:border-blue-500"
                                      />
                                      <p className="mt-1 text-left text-xs text-gray-400">
                                        {editDescription.length}/۵۰۰
                                      </p>
                                    </div>

                                    <div className="flex gap-2">
                                      <button
                                        type="button"
                                        onClick={() => void updateOffer(myOffer.id)}
                                        disabled={activeActionId !== null}
                                        className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-blue-600 px-3 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
                                      >
                                        <Send size={15} />
                                        ذخیره تغییرات
                                      </button>
                                      <button
                                        type="button"
                                        onClick={() => setEditingOfferId(null)}
                                        className="flex items-center justify-center gap-1.5 rounded-xl border border-gray-300 px-3 py-2.5 text-sm text-gray-600"
                                      >
                                        <X size={15} />
                                        انصراف
                                      </button>
                                    </div>
                                  </div>
                                ) : (
                                  <div className="mt-3 flex gap-2">
                                    <button
                                      type="button"
                                      onClick={() => startEditingOffer(myOffer)}
                                      className="flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-blue-200 px-3 py-2.5 text-sm font-medium text-blue-700 hover:bg-blue-50"
                                    >
                                      <Pencil size={15} />
                                      ویرایش پیشنهاد
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => void withdrawOffer(myOffer.id)}
                                      disabled={activeActionId !== null}
                                      className="flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-red-200 px-3 py-2.5 text-sm font-medium text-red-700 hover:bg-red-50 disabled:opacity-50"
                                    >
                                      <Trash2 size={15} />
                                      پس‌گرفتن
                                    </button>
                                  </div>
                                )}
                              </>
                            )}

                          {myOffer.status === 'selected' && (
                            <p className="mt-3 flex items-center gap-1.5 text-sm text-green-700">
                              <MessageCircle size={16} />
                              پیشنهاد شما انتخاب شده است.
                            </p>
                          )}
                        </div>
                      ) : canCreateOffer ? (
                        <div>
                          {creatingRequestId === request.id ? (
                            <div className="space-y-3 rounded-xl border border-purple-100 bg-purple-50 p-3">
                              <h4 className="font-bold text-purple-900">
                                ثبت پیشنهاد برای این درخواست
                              </h4>

                              <div>
                                <label className="mb-1 block text-sm text-gray-700">
                                  مبلغ پیشنهادی (تومان)
                                </label>
                                <input
                                  type="number"
                                  min="0"
                                  step="1"
                                  value={amount}
                                  onChange={(event) => setAmount(event.target.value)}
                                  placeholder="خالی بگذارید برای قیمت توافقی"
                                  className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2.5 text-sm outline-none focus:border-purple-500"
                                />
                              </div>

                              <div>
                                <label className="mb-1 block text-sm text-gray-700">
                                  توضیحات
                                </label>
                                <textarea
                                  value={description}
                                  onChange={(event) =>
                                    setDescription(event.target.value)
                                  }
                                  maxLength={500}
                                  rows={3}
                                  placeholder="توضیحات پیشنهاد خود را بنویسید..."
                                  className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2.5 text-sm outline-none focus:border-purple-500"
                                />
                                <p className="mt-1 text-left text-xs text-gray-400">
                                  {description.length}/۵۰۰
                                </p>
                              </div>

                              <div className="flex gap-2">
                                <button
                                  type="button"
                                  onClick={() => void createOffer(request.id)}
                                  disabled={submitting}
                                  className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-purple-600 px-3 py-2.5 text-sm font-semibold text-white hover:bg-purple-700 disabled:opacity-50"
                                >
                                  <Send size={15} />
                                  {submitting ? 'در حال ثبت...' : 'ثبت پیشنهاد'}
                                </button>

                                <button
                                  type="button"
                                  onClick={resetOfferForm}
                                  disabled={submitting}
                                  className="flex items-center justify-center gap-1.5 rounded-xl border border-gray-300 bg-white px-3 py-2.5 text-sm text-gray-600"
                                >
                                  <X size={15} />
                                  انصراف
                                </button>
                              </div>
                            </div>
                          ) : (
                            <button
                              type="button"
                              onClick={() => {
                                setCreatingRequestId(request.id)
                                setAmount('')
                                setDescription('')
                                setActionError('')
                              }}
                              className="flex w-full items-center justify-center gap-2 rounded-xl bg-purple-600 px-4 py-3 text-sm font-semibold text-white transition hover:bg-purple-700"
                            >
                              <Send size={16} />
                              ثبت پیشنهاد برای این درخواست
                            </button>
                          )}
                        </div>
                      ) : null}
                    </div>
                  )}
                </article>
              )
            })}
          </div>
        </>
      )}
    </div>
  )
}
