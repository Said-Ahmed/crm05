import { DealsPage } from './modules/deals/DealsPage.jsx'
import { DealFormPage } from './modules/deals/DealFormPage.jsx'
import { DealDetailPage } from './modules/deals/DealDetailPage.jsx'
import { Navigate, Route, Routes, Link } from 'react-router-dom'
import { Box, Button, CssBaseline, ThemeProvider, createTheme } from '@mui/material'
import { SessionGate } from './modules/auth/SessionGate.jsx'
import { ClientsPage } from './modules/clients/ClientsPage.jsx'
import { ClientFormPage } from './modules/clients/ClientFormPage.jsx'
import { PageHeading } from './components/PageHeading.jsx'
import { ClientDetailPage } from './modules/clients/ClientDetailPage.jsx'

const theme = createTheme({
  palette: { primary: { main: '#245b66' }, background: { default: '#f6f8fb' } },
  typography: { fontFamily: 'Inter, system-ui, sans-serif' },
  shape: { borderRadius: 10 },
})

export default function App() {
  return <ThemeProvider theme={theme}>
    <CssBaseline />
    <a className="skip-link" href="#main-content">К основному содержимому</a>
    <Routes>
      <Route path="/" element={<Navigate to="/clients" replace />} />
      <Route path="/clients" element={<SessionGate><ClientsPage /></SessionGate>} />
      <Route path="/clients/new/:type" element={<SessionGate><ClientFormPage /></SessionGate>} />
      <Route path="/clients/:clientId/edit" element={<SessionGate><ClientFormPage /></SessionGate>} />
      <Route path="/clients/:clientId" element={<SessionGate><ClientDetailPage /></SessionGate>} />
      <Route path="/deals" element={<SessionGate><DealsPage /></SessionGate>} />
      <Route path="/deals/new" element={<SessionGate><DealFormPage /></SessionGate>} />
      <Route path="/deals/:dealId/edit" element={<SessionGate><DealFormPage /></SessionGate>} />
      <Route path="/deals/:dealId" element={<SessionGate><DealDetailPage /></SessionGate>} />
      <Route path="*" element={<Box component="main" id="main-content" tabIndex={-1} sx={{ p: 4 }}>
        <PageHeading>Страница не найдена</PageHeading>
        <Button component={Link} to="/clients">К списку клиентов</Button>
      </Box>} />
    </Routes>
  </ThemeProvider>
}
