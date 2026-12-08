import { createBrowserRouter, Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuthStore } from './auth';
import LoginPage from './pages/LoginPage';
import ListPage from './pages/ListPage';
import DetailPage from './pages/DetailPage';

/** Защищённый маршрут: без токена — редирект на /login. */
function ProtectedRoute() {
  const token = useAuthStore((s) => s.token);
  const location = useLocation();
  if (!token) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }
  return <Outlet />;
}

export const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
  {
    element: <ProtectedRoute />,
    children: [
      { path: '/', element: <ListPage /> },
      { path: '/requests/:id', element: <DetailPage /> },
    ],
  },
  { path: '*', element: <Navigate to="/" replace /> },
]);
