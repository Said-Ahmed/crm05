import { Link as RouterLink,useLocation,useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Alert,Box,Button,Stack,Typography } from '@mui/material'
import { clientDocuments,listDocuments } from '../../services/documents.js'
import { RequestState } from '../clients/RequestState.jsx'
import { useSessionError } from '../auth/useSessionError.js'
import { parsePage } from '../deals/shared.js'
import { Pager } from '../deals/DealTable.jsx'
import { DocumentTable } from './DocumentTable.jsx'
function Panel({record,kind,type}){
  const [search,setSearch]=useSearchParams();const location=useLocation();const key=kind==='client'?'documents_page':type==='contract'?'contracts_page':'offers_page';const page=parsePage(search.get(key))
  const query=useQuery({queryKey:['documents',kind,record.id,type,page],queryFn:({signal})=>kind==='client'?clientDocuments(record.id,page,signal):listDocuments({deal_id:record.id,document_type:type,page,page_size:20},signal),retry:false})
  useSessionError(query.error)
  const back=location.pathname+location.search
  const params=new URLSearchParams({client_id:kind==='client'?record.id:record.client_id,...(kind==='deal'?{deal_id:record.id}:{})})
  return <Box sx={{my:2}}>{!record.archived_at&&<Stack direction="row" sx={{gap:1,flexWrap:'wrap',mb:2}}>
    {(type?[type]:['contract','commercial_offer']).map(value=><Button key={value} component={RouterLink} to={`/documents/new/${value}?${params}`} state={{documentReturnUrl:back}}>{value==='contract'?'Загрузить договор':'Загрузить коммерческое предложение'}</Button>)}</Stack>}
    <RequestState query={query} label={type==='commercial_offer'?'Загрузка коммерческих предложений':'Загрузка документов'}/>
    {!query.isError&&query.data&&<>{query.data.items.length?<DocumentTable rows={query.data.items} returnUrl={back}/>:<Alert severity="info">Доступных документов на этой странице нет.</Alert>}
      <Pager page={page} total={query.data.total} busy={query.isFetching} onChange={value=>{const next=new URLSearchParams(search);next.set(key,value);setSearch(next,{state:location.state})}} label="документов"/></>}
  </Box>
}
export function ClientDocumentsPanel({record}){return <Panel record={record} kind="client"/>}
export function DealDocumentsPanel({record}){return <Box sx={{mt:4}}>{[['contract','Договоры'],['commercial_offer','Коммерческие предложения']].map(([type,title])=><Box component="section" key={type}><Typography component="h2" variant="h5">{title}</Typography><Panel record={record} kind="deal" type={type}/></Box>)}</Box>}
