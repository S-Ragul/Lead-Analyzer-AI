import { BrowserRouter } from 'react-router-dom'
import AppRoutes from './routes.jsx'
import Sidebar from '../shared/components/Sidebar.jsx'
import Topbar from '../shared/components/Topbar.jsx'

export default function App() {
  return (
    <BrowserRouter>
      <div className="flex h-screen w-screen bg-gray-50 overflow-hidden">
        <Sidebar />
        <div className="flex-1 flex flex-col min-w-0 min-h-0 overflow-hidden">
          <Topbar />
          <div className="flex-1 overflow-y-auto">
            <AppRoutes />
          </div>
        </div>
      </div>
    </BrowserRouter>
  )
}
