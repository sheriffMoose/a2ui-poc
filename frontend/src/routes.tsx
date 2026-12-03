import { Navigate, type RouteObject } from 'react-router';
import App from './App';

/** App views, one entry each; the top bar switches between them and keeps the case. */
export const routes: RouteObject[] = [
  { path: '/', element: <Navigate to="/sar/CASE-001" replace /> },
  { path: '/sar/:caseId', element: <App view="sar" /> },
  { path: '/workspace', element: <Navigate to="/workspace/CASE-002" replace /> },
  { path: '/workspace/:caseId', element: <App view="workspace" /> },
];
