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

            <Route path="/patient" element={<RequireRole role="patient" />}>
              <Route index element={todo('Patient dashboard')} />
              <Route path="health" element={<PatientHealth />} />
              <Route path="wearables" element={<PatientWearables />} />
              <Route path="doctors" element={<PatientDoctors />} />
              <Route path="appointments" element={<PatientAppointments />} />
              <Route path="documents" element={<PatientDocuments />} />              
              <Route path="assistant" element={todo('AI Assistant')} />
              <Route path="settings" element={todo('Settings')} />
              <Route path="record" element={<PatientRecord />} />
              <Route path="privacy" element={<PatientPrivacy />} />
            </Route>

            <Route path="/doctor" element={<RequireRole role="doctor" />}>
              <Route index element={todo('Doctor dashboard')} />
              <Route path="patients" element={<DoctorPatients />} />
              <Route path="patients/:patientId" element={<DoctorPatientDetail />} />
              <Route path="requests" element={<DoctorRequests />} />
              <Route path="appointments" element={<DoctorAppointments />} />
              <Route path="assistant" element={todo('AI Assistant')} />
              <Route path="settings" element={todo('Settings')} />
              <Route path="patients/:patientId/record" element={<DoctorPatientRecord />} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </ToastProvider>
    </AuthProvider>
  )
}