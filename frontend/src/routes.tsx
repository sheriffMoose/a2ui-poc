import { Navigate, type RouteObject } from 'react-router';
import App from './App';
import WorkspaceView from './workspace/WorkspaceView';

/** App views, one entry each (a workspace view would add `{ path: '/workspace/:caseId', ... }`). */
export const routes: RouteObject[] = [
  { path: '/', element: <Navigate to="/sar/CASE-001" replace /> },
  { path: '/sar/:caseId', element: <App /> },
  // shortcut: unstyled until the workspace moves onto the HeroUI shell (next commit).
  { path: '/workspace', element: <WorkspaceView /> },
];
