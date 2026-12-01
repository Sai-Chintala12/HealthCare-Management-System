import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import { ToastProvider } from './components/Toast'
import AppLayout from './components/AppLayout'
import Login from './pages/Login'
import Register from './pages/Register'
import Placeholder from './pages/Placeholder'
import PatientDoctors from './pages/patient/Doctors'
import PatientHealth from './pages/patient/Health'
import PatientWearables from './pages/patient/Wearables'
import DoctorRequests from './pages/doctor/Requests'
import DoctorPatients from './pages/doctor/Patients'
import DoctorPatientDetail from './pages/doctor/PatientDetail'
import PatientDocuments from './pages/patient/Documents'
import PatientRecord from './pages/patient/Record'
import DoctorPatientRecord from './pages/doctor/PatientRecordPage'
import PatientPrivacy from './pages/patient/Privacy'
import PatientAppointments from './pages/patient/Appointments'
import DoctorAppointments from './pages/doctor/Appointments'
import DoctorHospitals from './pages/doctor/Hospitals'
import HelpdeskDoctors from './pages/helpdesk/Doctors'
import HelpdeskPatients from './pages/helpdesk/Patients'
import HelpdeskAppointments from './pages/helpdesk/Appointments'
import VerifyEmail from './pages/VerifyEmail'
import ForgotPassword from './pages/ForgotPassword'
import ResetPassword from './pages/ResetPassword'
import Settings from './pages/shared/Settings'
import PatientAssistant from './pages/patient/Assistant'
import DoctorAssistant from './pages/doctor/Assistant'
import PatientDashboard from './pages/patient/Dashboard'
import DoctorDashboard from './pages/doctor/Dashboard'

function RequireRole({ role }) {
  const { user } = useAuth()
  if (!user) return <Navigate to="/login" replace />
  if (user.role !== role) return <Navigate to={`/${user.role}`} replace />
  return <AppLayout />
}

function Home() {
  const { user } = useAuth()
  return <Navigate to={user ? `/${user.role}` : '/login'} replace />
}

const todo = (title) => <Placeholder title={title} />

export default function App() {
  return (
    <AuthProvider>
      <ToastProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />
            <Route path="/verify-email" element={<VerifyEmail />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />
            <Route path="/reset-password" element={<ResetPassword />} />


            <Route path="/patient" element={<RequireRole role="patient" />}>
              <Route index element={<PatientDashboard />} />              
              <Route path="health" element={<PatientHealth />} />
              <Route path="wearables" element={<PatientWearables />} />
              <Route path="doctors" element={<PatientDoctors />} />
              <Route path="appointments" element={<PatientAppointments />} />
              <Route path="documents" element={<PatientDocuments />} />              
              <Route path="assistant" element={<PatientAssistant />} />
              <Route path="settings" element={<Settings />} />
              <Route path="record" element={<PatientRecord />} />
              <Route path="privacy" element={<PatientPrivacy />} />
            </Route>

            <Route path="/doctor" element={<RequireRole role="doctor" />}>
              <Route index element={<DoctorDashboard />} />              
              <Route path="patients" element={<DoctorPatients />} />
              <Route path="patients/:patientId" element={<DoctorPatientDetail />} />
              <Route path="requests" element={<DoctorRequests />} />
              <Route path="appointments" element={<DoctorAppointments />} />
              <Route path="assistant" element={<DoctorAssistant />} />
              <Route path="settings" element={<Settings />} />
              <Route path="patients/:patientId/record" element={<DoctorPatientRecord />} />
              <Route path="hospitals" element={<DoctorHospitals />} />
            </Route>

            <Route path="/helpdesk" element={<RequireRole role="helpdesk" />}>
              <Route index element={<HelpdeskDoctors />} />
               <Route path="patients" element={<HelpdeskPatients />} />
              <Route path="appointments" element={<HelpdeskAppointments />} />             
              <Route path="settings" element={<Settings />} />
            </Route>

            <Route path="/admin" element={<RequireRole role="admin" />}>
              <Route index element={todo('Platform admin')} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </ToastProvider>
    </AuthProvider>
  )
}