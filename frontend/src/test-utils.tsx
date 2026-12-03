import { render } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { routes } from './routes';

/** Renders the app's routes at `path` (opening that case), as the browser would. */
export const renderApp = (path = '/sar/CASE-001') =>
  render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: [path] })} />);
