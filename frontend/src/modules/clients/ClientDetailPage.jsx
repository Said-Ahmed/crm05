import {ClientInvoicesPanel} from '../invoices/ClientInvoicesPanel.jsx'
import { ClientDocumentsPanel } from '../documents/ContextDocuments.jsx'
import { ClientDealsPanel } from '../deals/ClientDealsPanel.jsx'
import { Link as RouterLink, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Alert, Box, Button, Container, Link, Paper, Stack, Tab, Tabs, Typography } from '@mui/material'
import { PageHeading } from '../../components/PageHeading.jsx'
import { getClient } from '../../services/clients.js'
import { useSessionError } from '../auth/useSessionError.js'
import { ContactsPanel } from './ContactsPanel.jsx'
import { RequestState } from './RequestState.jsx'
import { clientFields, listReturnUrl } from './forms.js'
import { clientStatuses, clientTypes } from './listParams.js'

export function ClientDetailPage() {
  const { clientId } = useParams()
  const location = useLocation()
  const navigate = useNavigate()
  const [search, setSearch] = useSearchParams()
  const listUrl = listReturnUrl(location.state)
  const tab = ['contacts', 'deals', 'documents', 'invoices'].includes(search.get('tab')) ? search.get('tab') : 'general'
  const query = useQuery({ queryKey: ['client', clientId], queryFn: ({ signal }) => getClient(clientId, signal), retry: false })
  useSessionError(query.error)
  const record = query.data
  const dismissSuccess = () => {
    const { success: _success, ...state } = location.state || {}
    navigate(location.pathname + location.search, { replace: true, state })
  }
  const changeTab = (_, value) => { const next = new URLSearchParams(search); next.set('tab', value); setSearch(next, { state: location.state }) }
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="lg" sx={{ py: 4 }}>
    <Button component={RouterLink} to={listUrl}>← К списку клиентов</Button>
    {(!record || query.isError) && <PageHeading sx={{ my: 2 }}>Карточка клиента</PageHeading>}
    <RequestState query={query} label="Загрузка клиента" />
    {!query.isError && record && <>
      <Stack direction="row" sx={{ alignItems: 'center', gap: 2, mb: 3, flexWrap: 'wrap' }}>
        <Box sx={{ flexGrow: 1, minWidth: 0 }}><PageHeading sx={{ overflowWrap: 'anywhere' }}>{record.display_name}</PageHeading>
          <Typography color="text.secondary">{clientTypes[record.client_type]} · {clientStatuses[record.status]}</Typography></Box>
        <Button component={RouterLink} to={`/assistant?client_id=${clientId}&action=summary`} variant="outlined">Подготовить справку</Button>
        {!record.archived_at && <Button component={RouterLink} to={`/clients/${clientId}/edit`} state={{ listUrl }} variant="outlined">Редактировать клиента</Button>}
      </Stack>
      {location.state?.success && <Alert severity="success" role="status" onClose={dismissSuccess} closeText="Закрыть сообщение" sx={{ mb: 2 }}>{location.state.success}</Alert>}
      {location.state?.duplicateWarning?.total > 0 && <Alert severity="warning" sx={{ mb: 2 }}>
        Найдены вероятные дубликаты: {location.state.duplicateWarning.total}. Проверьте карточки:
        {location.state.duplicateWarning.items.map((item) => <Box key={item.id}><Link component={RouterLink} to={`/clients/${item.id}`} state={{ listUrl }}>{item.display_name}</Link></Box>)}
      </Alert>}
      {record.archived_at && <Alert severity="info" sx={{ mb: 2 }}>Клиент в архиве. Изменение карточки и контактов недоступно.</Alert>}
      <Tabs variant="scrollable" scrollButtons="auto" allowScrollButtonsMobile value={tab} onChange={changeTab} aria-label="Карточка клиента" sx={{ mb: 3 }}>
        <Tab value="general" label="Общая информация" id="client-general-tab" aria-controls="client-general-panel" />
        <Tab value="contacts" label="Контактные лица" id="client-contacts-tab" aria-controls="client-contacts-panel" />
        <Tab value="deals" label="Сделки" id="client-deals-tab" aria-controls="client-deals-panel" />
        <Tab value="documents" label="Документы" id="client-documents-tab" aria-controls="client-documents-panel" />
        <Tab value="invoices" label="Счета" id="client-invoices-tab" aria-controls="client-invoices-panel" />
      </Tabs>
      <Box role="tabpanel" tabIndex={0} id="client-general-panel" aria-labelledby="client-general-tab" hidden={tab !== 'general'}>
        {tab === 'general' && <Paper variant="outlined" sx={{ p: 3 }}><Box component="dl" sx={{ m: 0, display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '200px minmax(0, 1fr)' }, gap: 2 }}>
          {clientFields.map(([name, label]) => <Box key={name} sx={{ display: 'contents' }}>
            <Typography component="dt" color="text.secondary">{label}</Typography>
            <Typography component="dd" sx={{ m: 0, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{record[name] || '—'}</Typography>
          </Box>)}
        </Box></Paper>}
      </Box>
      <Box role="tabpanel" tabIndex={0} id="client-contacts-panel" aria-labelledby="client-contacts-tab" hidden={tab !== 'contacts'}>
        {tab === 'contacts' && <ContactsPanel key={clientId} record={record} />}
      </Box>
      <Box role="tabpanel" tabIndex={0} id="client-deals-panel" aria-labelledby="client-deals-tab" hidden={tab !== 'deals'}>
        {tab === 'deals' && <ClientDealsPanel key={clientId} record={record} />}
      </Box>
      <Box role="tabpanel" tabIndex={0} id="client-documents-panel" aria-labelledby="client-documents-tab" hidden={tab !== 'documents'}>
        {tab === 'documents' && <ClientDocumentsPanel key={clientId} record={record} />}
      </Box>
      <Box role="tabpanel" tabIndex={0} id="client-invoices-panel" aria-labelledby="client-invoices-tab" hidden={tab !== 'invoices'}>
        {tab === 'invoices' && <ClientInvoicesPanel key={clientId} record={record} />}
      </Box>
    </>}
  </Container>
}
