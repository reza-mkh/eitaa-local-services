
import { useCallback, useEffect, useState } from 'react'
import {
  RefreshCw,
  MessageCircle,
  Check,
  X,
  CalendarDays,
  FileText,
} from 'lucide-react'
import axios from 'axios'

import { api } from '../services/api'

type Conversation = {
  id: string
  service_request: string
  service_request_title: string
  specialist: string
  specialist_name: string
  requested_by: string
  requested_by_name: string
  status: 'pending' | 'active' | 'rejected' | 'closed'
  requested_at: string
  responded_at: string | null
  response_reason: string
  closed_at: string | null
  closed_by: string | null
  close_reason: string
  updated_at: string
}

type FinalAgreement = {
  id: string
  service_request: string
  service_request_title: string
  specialist: string
  specialist_name: string
  status: 'pending' | 'confirmed' | 'rejected' | 'expired'
  requested_at: string
  expires_at: string | null
  responded_at: string | null
  response_reason: string
}

type CurrentUser = {
  id: string
  first_name: string
  last_name: string
  roles: string[]
}

const statusLabels: Record<string, string> = {
  pending: 'در انتظار پاسخ متخصص',
  active: 'گفت‌وگو تأیید شده',
  rejected: 'درخواست رد شده',
  closed: 'گفت‌وگو بسته شده',
}

const statusStyles: Record<string, string> = {
  pending: 'bg-amber-50 text-amber-700',
  active: 'bg-green-50 text-green-700',
  rejected: 'bg-red-50 text-red-700',
  closed: 'bg-gray-100 text-gray-700',
}

const agreementStatusLabels: Record<string, string> = {
  pending: 'در انتظار تأیید متخصص',
  confirmed: 'توافق تأیید شده',
  rejected: 'توافق رد شده',
  expired: 'توافق منقضی شده',
}

const agreementStatusStyles: Record<string, string> = {
  pending: 'bg-amber-50 text-amber-700',
  confirmed: 'bg-green-50 text-green-700',
  rejected: 'bg-red-50 text-red-700',
  expired: 'bg-gray-100 text-gray-700',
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
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

function getErrorMessage(error: unknown) {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail

    if (typeof detail === 'string') {
      return detail
    }

    if (error.response?.status === 401) {
      return 'برای مشاهده گفت‌وگوها باید وارد حساب کاربری شوید.'
    }

    if (error.response?.status === 403) {
      return 'حساب کاربری شما مجوز انجام این عملیات را ندارد.'
    }
  }

  return 'دریافت اطلاعات یا انجام عملیات با خطا مواجه شد.'
}

export default function ConversationsPage() {
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [agreements, setAgreements] = useState<FinalAgreement[]>([])
  const [currentUser, setCurrentUser] = useState<CurrentUser | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [processingId, setProcessingId] = useState<string | null>(null)
  const [creatingAgreementId, setCreatingAgreementId] = useState<string | null>(null)
  const [actionMessage, setActionMessage] = useState('')
  const [responseReasons, setResponseReasons] = useState<Record<string, string>>({})

  const loadData = useCallback(async () => {
    const [
      conversationResponse,
      userResponse,
      agreementResponse,
    ] = await Promise.all([
      api.get<Conversation[]>('/conversations/'),
      api.get<CurrentUser>('/accounts/me/'),
      api.get<FinalAgreement[]>('/requests/final-agreements/'),
    ])

    setConversations(
      [...conversationResponse.data].sort(
        (a, b) =>
          new Date(b.requested_at).getTime() -
          new Date(a.requested_at).getTime(),
      ),
    )

    setAgreements(agreementResponse.data)
    setCurrentUser(userResponse.data)
  }, [])

  const fetchData = useCallback(async () => {
    setLoading(true)
    setError('')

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

  const respondToConversation = async (
    conversationId: string,
    action: 'approve' | 'reject',
  ) => {
    setProcessingId(conversationId)
    setError('')
    setActionMessage('')

    try {
      await api.post(
        `/conversations/${conversationId}/${action}/`,
        {},
      )

      setActionMessage(
        action === 'approve'
          ? 'درخواست گفت‌وگو تأیید شد.'
          : 'درخواست گفت‌وگو رد شد.',
      )

      await loadData()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setProcessingId(null)
    }
  }

  const createFinalAgreement = async (conversation: Conversation) => {
    setCreatingAgreementId(conversation.service_request)
    setError('')
    setActionMessage('')

    try {
      await api.post('/requests/final-agreements/', {
        service_request_id: conversation.service_request,
        specialist_id: conversation.specialist,
      })

      setActionMessage('توافق نهایی برای تأیید متخصص ارسال شد.')
      await loadData()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setCreatingAgreementId(null)
    }
  }

  const respondToFinalAgreement = async (
    agreementId: string,
    confirmed: boolean,
  ) => {
    setProcessingId(agreementId)
    setError('')
    setActionMessage('')

    try {
      await api.post(
        `/requests/final-agreements/${agreementId}/respond/`,
        {
          confirmed,
          reason: confirmed
            ? ''
            : responseReasons[agreementId]?.trim() ||
              'با توافق نهایی موافقت نشد.',
        },
      )

      setActionMessage(
        confirmed
          ? 'توافق نهایی تأیید شد و درخواست وارد مرحله اجرا گردید.'
          : 'توافق نهایی رد شد.',
      )

      await loadData()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setProcessingId(null)
    }
  }

  const isSpecialist = currentUser?.roles.includes('specialist') ?? false
  const isCustomer = currentUser?.roles.includes('customer') ?? false

  return (
    <div className="space-y-5 pb-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-gray-900">
            گفت‌وگوها
          </h2>
          <p className="mt-1 text-sm text-gray-500">
            پیگیری درخواست‌های گفت‌وگو و توافق‌های نهایی
          </p>
        </div>

        <button
          type="button"
          onClick={() => void fetchData()}
          disabled={loading}
          aria-label="به‌روزرسانی گفت‌وگوها"
          className="rounded-xl border border-gray-200 p-2.5 text-gray-600 transition hover:bg-gray-50 disabled:opacity-50"
        >
          <RefreshCw
            size={19}
            className={loading ? 'animate-spin' : ''}
          />
        </button>
      </div>

      {actionMessage && (
        <div className="rounded-xl border border-green-200 bg-green-50 p-3 text-sm text-green-700">
          {actionMessage}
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

      {!loading && !error && conversations.length === 0 && (
        <div className="rounded-2xl border border-dashed border-gray-300 bg-white px-5 py-12 text-center">
          <MessageCircle
            size={42}
            className="mx-auto text-gray-400"
          />

          <h3 className="mt-4 font-bold text-gray-800">
            هنوز گفت‌وگویی ندارید
          </h3>

          <p className="mt-2 text-sm text-gray-500">
            پس از انتخاب متخصص یا دریافت درخواست گفت‌وگو، اطلاعات آن در این قسمت نمایش داده می‌شود.
          </p>
        </div>
      )}

      {!loading && !error && conversations.length > 0 && (
        <div className="space-y-4">
          {conversations.map((conversation) => {
            const isAssignedSpecialist =
              isSpecialist &&
              currentUser?.id === conversation.specialist

            const isRequestCustomer =
              isCustomer &&
              currentUser?.id === conversation.requested_by

            const canRespond =
              isAssignedSpecialist &&
              conversation.status === 'pending'

            const requestAgreements = agreements.filter(
              (agreement) =>
                agreement.service_request === conversation.service_request,
            )

            const pendingOrConfirmedAgreement = requestAgreements.some(
              (agreement) =>
                agreement.status === 'pending' ||
                agreement.status === 'confirmed',
            )

            const canCreateAgreement =
              isRequestCustomer &&
              conversation.status === 'active' &&
              !pendingOrConfirmedAgreement

            return (
              <article
                key={conversation.id}
                className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-xs text-gray-500">
                      درخواست خدمت
                    </p>

                    <h3 className="mt-1 font-bold text-gray-900">
                      {conversation.service_request_title}
                    </h3>
                  </div>

                  <span
                    className={`shrink-0 rounded-full px-3 py-1 text-xs font-medium ${
                      statusStyles[conversation.status] ??
                      'bg-gray-100 text-gray-700'
                    }`}
                  >
                    {statusLabels[conversation.status] ??
                      conversation.status}
                  </span>
                </div>

                <div className="mt-4 space-y-2 text-sm text-gray-600">
                  <p>
                    <span className="text-gray-400">متخصص: </span>
                    {conversation.specialist_name || 'نامشخص'}
                  </p>

                  <p>
                    <span className="text-gray-400">درخواست‌دهنده: </span>
                    {conversation.requested_by_name || 'نامشخص'}
                  </p>

                  <p className="flex items-center gap-1.5 text-xs text-gray-500">
                    <CalendarDays size={14} />
                    {formatDate(conversation.requested_at)}
                  </p>
                </div>

                {conversation.status === 'rejected' &&
                  conversation.response_reason && (
                    <p className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">
                      دلیل رد: {conversation.response_reason}
                    </p>
                  )}

                {canRespond && (
                  <div className="mt-4 grid grid-cols-2 gap-3 border-t border-gray-100 pt-4">
                    <button
                      type="button"
                      onClick={() =>
                        void respondToConversation(
                          conversation.id,
                          'approve',
                        )
                      }
                      disabled={processingId !== null}
                      className="flex items-center justify-center gap-2 rounded-xl bg-green-600 px-3 py-2.5 text-sm font-semibold text-white transition hover:bg-green-700 disabled:opacity-50"
                    >
                      <Check size={17} />
                      {processingId === conversation.id
                        ? 'در حال انجام...'
                        : 'تأیید گفت‌وگو'}
                    </button>

                    <button
                      type="button"
                      onClick={() =>
                        void respondToConversation(
                          conversation.id,
                          'reject',
                        )
                      }
                      disabled={processingId !== null}
                      className="flex items-center justify-center gap-2 rounded-xl border border-red-200 px-3 py-2.5 text-sm font-semibold text-red-600 transition hover:bg-red-50 disabled:opacity-50"
                    >
                      <X size={17} />
                      رد درخواست
                    </button>
                  </div>
                )}

                {conversation.status === 'active' && (
                  <div className="mt-4 rounded-xl bg-green-50 p-3 text-sm text-green-800">
                    گفت‌وگو تأیید شده است.
                    <p className="mt-1 text-xs text-green-700">
                      برای ادامه مذاکره می‌توانید از گفت‌وگوی خصوصی ایتا استفاده کنید.
                    </p>
                  </div>
                )}

                {requestAgreements.length > 0 && (
                  <div className="mt-4 space-y-3 border-t border-gray-100 pt-4">
                    <div className="flex items-center gap-2 font-semibold text-gray-800">
                      <FileText size={18} />
                      توافق نهایی
                    </div>

                    {requestAgreements.map((agreement) => {
                      const canRespondToAgreement =
                        isAssignedSpecialist &&
                        agreement.specialist === currentUser?.id &&
                        agreement.status === 'pending'

                      return (
                        <div
                          key={agreement.id}
                          className="rounded-xl border border-gray-200 p-3"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-sm font-medium text-gray-800">
                              وضعیت توافق
                            </span>

                            <span
                              className={`rounded-full px-3 py-1 text-xs font-medium ${
                                agreementStatusStyles[agreement.status] ??
                                'bg-gray-100 text-gray-700'
                              }`}
                            >
                              {agreementStatusLabels[agreement.status] ??
                                agreement.status}
                            </span>
                          </div>

                          <p className="mt-2 text-xs text-gray-500">
                            تاریخ ثبت: {formatDate(agreement.requested_at)}
                          </p>

                          {agreement.expires_at && (
                            <p className="mt-1 text-xs text-gray-500">
                              مهلت پاسخ: {formatDate(agreement.expires_at)}
                            </p>
                          )}

                          {agreement.response_reason && (
                            <p className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">
                              توضیح متخصص: {agreement.response_reason}
                            </p>
                          )}

                          {canRespondToAgreement && (
                            <div className="mt-4 space-y-3">
                              <textarea
                                value={responseReasons[agreement.id] ?? ''}
                                onChange={(event) =>
                                  setResponseReasons((previous) => ({
                                    ...previous,
                                    [agreement.id]: event.target.value,
                                  }))
                                }
                                rows={2}
                                maxLength={500}
                                placeholder="توضیح رد توافق (اختیاری)"
                                className="w-full rounded-xl border border-gray-200 p-3 text-sm outline-none focus:border-blue-500"
                              />

                              <div className="grid grid-cols-2 gap-3">
                                <button
                                  type="button"
                                  onClick={() =>
                                    void respondToFinalAgreement(
                                      agreement.id,
                                      true,
                                    )
                                  }
                                  disabled={processingId !== null}
                                  className="flex items-center justify-center gap-2 rounded-xl bg-green-600 px-3 py-2.5 text-sm font-semibold text-white hover:bg-green-700 disabled:opacity-50"
                                >
                                  <Check size={17} />
                                  تأیید توافق
                                </button>

                                <button
                                  type="button"
                                  onClick={() =>
                                    void respondToFinalAgreement(
                                      agreement.id,
                                      false,
                                    )
                                  }
                                  disabled={processingId !== null}
                                  className="flex items-center justify-center gap-2 rounded-xl border border-red-200 px-3 py-2.5 text-sm font-semibold text-red-600 hover:bg-red-50 disabled:opacity-50"
                                >
                                  <X size={17} />
                                  رد توافق
                                </button>
                              </div>
                            </div>
                          )}
                        </div>
                      )
                    })}
                  </div>
                )}

                {canCreateAgreement && (
                  <div className="mt-4 border-t border-gray-100 pt-4">
                    <p className="mb-3 text-sm text-gray-600">
                      پس از توافق با متخصص در گفت‌وگوی خصوصی ایتا، می‌توانید توافق نهایی را برای تأیید ارسال کنید.
                    </p>

                    <button
                      type="button"
                      onClick={() => void createFinalAgreement(conversation)}
                      disabled={
                        creatingAgreementId !== null ||
                        processingId !== null
                      }
                      className="flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 py-3 text-sm font-semibold text-white transition hover:bg-blue-700 disabled:opacity-50"
                    >
                      <FileText size={18} />
                      {creatingAgreementId === conversation.service_request
                        ? 'در حال ثبت توافق...'
                        : 'ثبت و ارسال توافق نهایی'}
                    </button>
                  </div>
                )}
              </article>
            )
          })}
        </div>
      )}
    </div>
  )
}
