// Substantial AI assistance used; verified with frontend tests and production build.
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import AdvisorLayout from './components/dashboard/AdvisorLayout'
import Activity from './pages/Activity'
import AdvisorDashboard from './pages/AdvisorDashboard'
import AIReview from './pages/AIReview'
import BookMeeting from './pages/BookMeeting'
import Calendar from './pages/Calendar'
import ClientInfo from './pages/ClientInfo'
import Clients from './pages/Clients'
import CreateAccount from './pages/CreateAccount'
import Documents from './pages/Documents'
import FollowUps from './pages/FollowUps'
import ForgotPassword from './pages/ForgotPassword'
import Login from './pages/Login'
import ManageBooking from './pages/ManageBooking'
import ResetPassword from './pages/ResetPassword'
import Tasks from './pages/Tasks'
import Welcome from './pages/Welcome'

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Welcome />} />
        <Route path="/login" element={<Login />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/create-account" element={<CreateAccount />} />
        <Route path="/book-meeting" element={<BookMeeting />} />
        <Route path="/manage-booking/:token" element={<ManageBooking />} />
        <Route element={<AdvisorLayout />}>
          <Route path="/dashboard" element={<AdvisorDashboard />} />
          <Route path="/clients" element={<Clients />} />
          <Route path="/clients/:clientId" element={<ClientInfo />} />
          <Route path="/calendar" element={<Calendar />} />
          <Route path="/follow-ups" element={<FollowUps />} />
          <Route path="/tasks" element={<Tasks />} />
          <Route path="/documents" element={<Documents />} />
          <Route path="/ai-review" element={<AIReview />} />
          <Route path="/activity" element={<Activity />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}

export default App
