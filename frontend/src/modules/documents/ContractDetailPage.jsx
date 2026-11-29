import { useState } from 'react'
import { Link as RouterLink,useLocation,useParams,useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Alert,Box,Button,Container,Paper,Stack,Tab,Tabs,Typography } from '@mui/material'
import { PageHeading } from '../../components/PageHeading.jsx'
import { getContract,getDocument } from '../../services/documents.js'
import { getClient } from '../../services/clients.js'
import { getDeal } from '../../services/deals.js'
import { RequestState } from '../clients/RequestState.jsx'
import { useSessionError } from '../auth/useSessionError.js'
import { documentReturnUrl,readableData } from './shared.js'
import { DownloadButton } from './DocumentTable.jsx'
import { ContractMetadataForm } from './ContractMetadataForm.jsx'
import { ContractInvoices } from './ContractInvoices.jsx'
export function ContractDetailPage(){
  const {contractId}=useParams();const location=useLocation();const [search,setSearch]=useSearchParams();const [success,setSuccess]=useState('')
  const query=useQuery({queryKey:['contract',contractId],queryFn:({signal})=>getContract(contractId,signal),retry:false})
  const row=readableData(query)
  const document=useQuery({queryKey:['document',row?.document_id],queryFn:({signal})=>getDocument(row.document_id,signal),enabled:!!row,retry:false})
  const customer=useQuery({queryKey:['client',row?.client_id],queryFn:({signal})=>getClient(row.client_id,signal),enabled:!!row,retry:false})
  const deal=useQuery({queryKey:['deal',row?.deal_id],queryFn:({signal})=>getDeal(row.deal_id,signal),enabled:!!row?.deal_id,retry:false})
  useSessionError(query.error);useSessionError(document.error);useSessionError(customer.error);useSessionError(deal.error)
  const file=readableData(document);const customerRow=readableData(customer);const dealRow=readableData(deal)
  const ready=!!row&&!!file&&(!customer.isError||!!customerRow)&&(!deal.isError||!!dealRow)
  const editable=ready&&!!customerRow&&!row.archived_at&&!file.archived_at&&!customerRow.archived_at&&(!row.deal_id||!!dealRow&&!dealRow.archived_at)
  const tab=search.get('tab')==='invoices'?'invoices':'general'
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="lg" sx={{py:4}}>
    <Button component={RouterLink} to={documentReturnUrl(location.state)}>← Назад</Button><PageHeading sx={{my:2,overflowWrap:'anywhere'}}>{ready?file.title:'Карточка договора'}</PageHeading>
    <RequestState query={query} label="Загрузка договора"/>{row&&<><RequestState query={document} label="Загрузка файла договора"/><RequestState query={customer} label="Загрузка клиента договора"/>{row.deal_id&&<RequestState query={deal} label="Загрузка сделки договора"/>}</>}
    {ready&&<>
      {(success||location.state?.success)&&<Alert severity="success" role="status">{success||location.state.success}</Alert>}
      {file.archived_at&&<Alert severity="info">Файл договора в архиве. Доступно чтение и удаление связей.</Alert>}
      <Tabs value={tab} onChange={(_,value)=>{const next=new URLSearchParams(search);next.set('tab',value);setSearch(next,{state:location.state})}} variant="scrollable" scrollButtons="auto" aria-label="Карточка договора" sx={{my:2}}>
        <Tab value="general" label="Договор" id="contract-general-tab" aria-controls="contract-general-panel"/><Tab value="invoices" label="Связанные счета" id="contract-invoices-tab" aria-controls="contract-invoices-panel"/>
      </Tabs>
      <Box role="tabpanel" tabIndex={0} hidden={tab!=='general'} id="contract-general-panel" aria-labelledby="contract-general-tab">{tab==='general'&&<Paper variant="outlined" sx={{p:{xs:2,sm:3}}}><Stack spacing={1} sx={{overflowWrap:'anywhere'}}>
        <Typography>Номер: {row.contract_number||'Не указан'}</Typography><Typography>Дата: {row.contract_date||'Не указана'}</Typography><Typography>Действует до: {row.valid_until||'Не указано'}</Typography>
        {customerRow&&<Button component={RouterLink} to={`/clients/${row.client_id}?tab=documents`}>{customerRow.display_name}</Button>}
        {dealRow&&<Button component={RouterLink} to={`/deals/${row.deal_id}`}>{dealRow.title}</Button>}
        <Typography>{file.original_filename}</Typography><DownloadButton key={file.id} document={file}/>
        {editable&&<ContractMetadataForm key={contractId} record={row} onSaved={()=>setSuccess('Реквизиты договора сохранены.')}/>}
      </Stack></Paper>}</Box>
      <Box role="tabpanel" tabIndex={0} hidden={tab!=='invoices'} id="contract-invoices-panel" aria-labelledby="contract-invoices-tab">{tab==='invoices'&&<ContractInvoices key={contractId} contract={row} editable={editable}/>}</Box>
    </>}
  </Container>
}
