import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App.tsx';
import './index.css';
import { setAuthToken } from './site/services/siteApi';

const params = new URLSearchParams(window.location.search);
const impToken = params.get('impersonate_token');
if (impToken) {
  setAuthToken(impToken);
  params.delete('impersonate_token');
  const nextQuery = params.toString();
  const nextUrl = `${window.location.pathname}${nextQuery ? `?${nextQuery}` : ''}${window.location.hash}`;
  window.history.replaceState({}, '', nextUrl);
}

createRoot(document.getElementById('root')!).render(
  <BrowserRouter>
    <App />
  </BrowserRouter>
);
