import { Navigate, type RouteObject } from 'react-router';
import App from './App';

/** App views, one entry each (a workspace view would add `{ path: '/workspace/:caseId', ... }`). */
export const routes: RouteObject[] = [
  { path: '/', element: <Navigate to="/sar/CASE-001" replace /> },
  { path: '/sar/:caseId', element: <App /> },
];
