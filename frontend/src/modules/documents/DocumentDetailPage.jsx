import { Link as RouterLink, useLocation, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Alert, Button, Container, Stack, Typography } from '@mui/material'
import { PageHeading } from '../../components/PageHeading.jsx'
import { getDocument, listContracts } from '../../services/documents.js'
import { getClient } from '../../services/clients.js'
import { getDeal } from '../../services/deals.js'
import { RequestState } from '../clients/RequestState.jsx'
import { useSessionError } from '../auth/useSessionError.js'
import { documentReturnUrl, documentTypes } from './shared.js'
import { DownloadButton } from './DocumentTable.jsx'
import { ContractMetadataForm } from './ContractMetadataForm.jsx'
export function DocumentDetailPage(){
  const {documentId}=useParams();const location=useLocation();const back=documentReturnUrl(location.state)
  const query=useQuery({queryKey:['document',documentId],queryFn:({signal})=>getDocument(documentId,signal),retry:false})
  useSessionError(query.error);const row=query.isError?null:query.data
  const deal=useQuery({queryKey:['deal',row?.deal_id],queryFn:({signal})=>getDeal(row.deal_id,signal),enabled:!!row?.deal_id,retry:false})
  const clientId=row?.client_id||deal.data?.client_id
  const customer=useQuery({queryKey:['client',clientId],queryFn:({signal})=>getClient(clientId,signal),enabled:!!clientId,retry:false})
  const cards=useQuery({queryKey:['contracts','document',documentId],queryFn:({signal})=>listContracts({document_id:documentId},signal),enabled:row?.document_type==='contract',retry:false})
  useSessionError(deal.error);useSessionError(customer.error);useSessionError(cards.error)
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="md" sx={{py:4}}>
    <Button component={RouterLink} to={back}>← Назад</Button><PageHeading sx={{my:2,overflowWrap:'anywhere'}}>{row?.title||'Документ'}</PageHeading><RequestState query={query} label="Загрузка документа"/>
    {row && <Stack spacing={2} sx={{overflowWrap:'anywhere'}}>
      {location.state?.success&&<Alert severity="success" role="status">{location.state.success}</Alert>}
      <Typography>{documentTypes[row.document_type]} · {row.original_filename}</Typography>{row.archived_at&&<Alert severity="info">Документ в архиве. Файл доступен для скачивания.</Alert>}
      <DownloadButton key={row.id} document={row}/>
      {row.deal_id&&<><RequestState query={deal} label="Загрузка сделки документа"/>{!deal.isError&&deal.data&&<Button component={RouterLink} to={`/deals/${row.deal_id}`}>{deal.data.title}</Button>}</>}
      {clientId&&<><RequestState query={customer} label="Загрузка клиента документа"/>{!customer.isError&&customer.data&&<Button component={RouterLink} to={`/clients/${clientId}?tab=documents`}>{customer.data.display_name}</Button>}</>}
      {row.document_type==='contract'&&<><RequestState query={cards} label="Загрузка карточки договора"/>{!cards.isError&&cards.data&&(cards.data.items[0]?
        <Button component={RouterLink} to={`/contracts/${cards.data.items[0].id}`} state={{documentReturnUrl:back}}>Открыть карточку договора</Button>:
        clientId&&!row.archived_at&&!deal.isError&&!customer.isError&&customer.data&&!customer.data.archived_at&&!deal.data?.archived_at&&<ContractMetadataForm key={row.id} document={row} clientId={clientId}/>)}</>}
    </Stack>}
  </Container>
}
