import { createBrowserRouter } from 'react-router-dom'

import AppLayout from '../components/layout/AppLayout'
import HomePage from '../pages/HomePage'
import RequestsPage from '../pages/RequestsPage'
import CreateRequestPage from '../pages/CreateRequestPage'
import ConversationsPage from '../pages/ConversationsPage'
import AccountPage from '../pages/AccountPage'
import NotificationsPage from '../pages/NotificationsPage'

export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppLayout />,
    children: [
      { index: true, element: <HomePage /> },
      { path: 'requests', element: <RequestsPage /> },
      { path: 'create-request', element: <CreateRequestPage /> },
      { path: 'conversations', element: <ConversationsPage /> },
      { path: 'notifications', element: <NotificationsPage /> },
      { path: 'account', element: <AccountPage /> },
    ],
  },
])