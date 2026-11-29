// 50% or more Ai-generated code
import { lazy } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import DevFeatureFlagBar from './components/DevFeatureFlagBar'
import AdvisorLayoutV1 from './components/dashboard/AdvisorLayout'
import { FlaggedView } from './components/FlaggedView'
import { FeatureFlagsProvider } from './context/FeatureFlagsContext'
import AdvisorDashboardV1 from './pages/AdvisorDashboard'
import AvailabilityV1 from './pages/Availability'
import BookMeetingV1 from './pages/BookMeeting'
import CalendarV1 from './pages/Calendar'
import ClientInfoV1 from './pages/ClientInfo'
import ClientsV1 from './pages/Clients'
import CreateAccountV1 from './pages/CreateAccount'
import FollowUpsV1 from './pages/FollowUps'
import ForgotPasswordV1 from './pages/ForgotPassword'
import LoginV1 from './pages/Login'
import ManageBookingV1 from './pages/ManageBooking'
import ResetPasswordV1 from './pages/ResetPassword'
import TasksV1 from './pages/Tasks'

// V2 lazy imports
const AdvisorLayoutV2 = lazy(() => import('./v2/components/dashboard/AdvisorLayout'))
const LoginV2 = lazy(() => import('./v2/pages/Login'))
const CreateAccountV2 = lazy(() => import('./v2/pages/CreateAccount'))
const ForgotPasswordV2 = lazy(() => import('./v2/pages/ForgotPassword'))
const ResetPasswordV2 = lazy(() => import('./v2/pages/ResetPassword'))
const AdvisorDashboardV2 = lazy(() => import('./v2/pages/AdvisorDashboard'))
const ClientsV2 = lazy(() => import('./v2/pages/Clients'))
const ClientInfoV2 = lazy(() => import('./v2/pages/ClientInfo'))
const TasksV2 = lazy(() => import('./v2/pages/Tasks'))
const FollowUpsV2 = lazy(() => import('./v2/pages/FollowUps'))
const CalendarV2 = lazy(() => import('./v2/pages/Calendar'))
const BookMeetingV2 = lazy(() => import('./v2/pages/BookMeeting'))

import Activity from './pages/Activity'
import AIReview from './pages/AIReview'
import Documents from './pages/Documents'
import Welcome from './pages/Welcome'

function App() {
  return (
    <FeatureFlagsProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<FlaggedView v1={LoginV1} v2={LoginV2} />} />
          <Route
            path="/book-meeting"
            element={<FlaggedView v1={BookMeetingV1} v2={BookMeetingV2} />}
          />
          <Route
            path="/book-meeting/:publicToken"
            element={<FlaggedView v1={BookMeetingV1} v2={BookMeetingV2} />}
          />
          <Route
            path="/create-account"
            element={<FlaggedView v1={CreateAccountV1} v2={CreateAccountV2} />}
          />
          <Route
            path="/forgot-password"
            element={<FlaggedView v1={ForgotPasswordV1} v2={ForgotPasswordV2} />}
          />
          <Route
            path="/reset-password"
            element={<FlaggedView v1={ResetPasswordV1} v2={ResetPasswordV2} />}
          />
          <Route path="/" element={<Welcome />} />
          <Route path="/manage-booking/:token" element={<FlaggedView v1={ManageBookingV1} />} />
          <Route element={<FlaggedView v1={AdvisorLayoutV1} v2={AdvisorLayoutV2} />}>
            <Route
              path="/dashboard"
              element={<FlaggedView v1={AdvisorDashboardV1} v2={AdvisorDashboardV2} />}
            />
            <Route path="/availability" element={<FlaggedView v1={AvailabilityV1} />} />
            <Route path="/clients" element={<FlaggedView v1={ClientsV1} v2={ClientsV2} />} />
            <Route
              path="/clients/:clientId"
              element={<FlaggedView v1={ClientInfoV1} v2={ClientInfoV2} />}
            />
            <Route path="/tasks" element={<FlaggedView v1={TasksV1} v2={TasksV2} />} />
            <Route path="/follow-ups" element={<FlaggedView v1={FollowUpsV1} v2={FollowUpsV2} />} />
            <Route path="/calendar" element={<FlaggedView v1={CalendarV1} v2={CalendarV2} />} />
            <Route path="/documents" element={<Documents />} />
            <Route path="/ai-review" element={<AIReview />} />
            <Route path="/activity" element={<Activity />} />
          </Route>
        </Routes>
        {import.meta.env.DEV && <DevFeatureFlagBar />}
      </BrowserRouter>
    </FeatureFlagsProvider>
  )
}
export default App
