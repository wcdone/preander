import { createBrowserRouter, Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuthStore } from './auth';
import LoginPage from './pages/LoginPage';
import ListPage from './pages/ListPage';
import DetailPage from './pages/DetailPage';
import UsersPage from './pages/UsersPage';

/** Защищённый маршрут: без токена — редирект на /login. */
function ProtectedRoute() {
  const token = useAuthStore((s) => s.token);
  const location = useLocation();
  if (!token) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }
  return <Outlet />;
}

/** Маршрут только для администраторов. */
function AdminRoute() {
  const isAdmin = useAuthStore((s) => s.isAdmin);
  if (!isAdmin) {
    return <Navigate to="/" replace />;
  }
  return <Outlet />;
}

export const router = createBrowserRouter(
  [
    { path: '/login', element: <LoginPage /> },
    {
      element: <ProtectedRoute />,
      children: [
        { path: '/', element: <ListPage /> },
        { path: '/requests/:id', element: <DetailPage /> },
        {
          element: <AdminRoute />,
          children: [{ path: '/users', element: <UsersPage /> }],
        },
      ],
    },
    { path: '*', element: <Navigate to="/" replace /> },
  ],
  { basename: '/cabinet' },
);
