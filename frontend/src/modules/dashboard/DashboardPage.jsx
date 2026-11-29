import {useEffect} from 'react'
import {Link as RouterLink,useSearchParams} from 'react-router-dom'
import {useQuery} from '@tanstack/react-query'
import {Controller,useForm} from 'react-hook-form'
import {zodResolver} from '@hookform/resolvers/zod'
import {z} from 'zod'
import {Alert,Box,Button,Container,MenuItem,Paper,Stack,Table,TableBody,TableCell,TableContainer,TableHead,TableRow,TextField,Typography} from '@mui/material'
import {PageHeading} from '../../components/PageHeading.jsx'
import {RequestState} from '../clients/RequestState.jsx'
import {useSessionError} from '../auth/useSessionError.js'
import {useActor,privileged} from '../deals/shared.js'
import {getCurrencies} from '../../services/deals.js'
import {getDashboard} from '../../services/dashboard.js'
import {StageChart,RevenueChart} from './Charts.jsx'

const validDate=value=>!value||(value.slice(0,4)!=='0000'&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&!Number.isNaN(Date.parse(`${value}T00:00:00Z`))&&new Date(`${value}T00:00:00Z`).toISOString().slice(0,10)===value)
const schema=z.object({date_from:z.string().refine(validDate,'Введите корректную дату'),date_to:z.string().refine(validDate,'Введите корректную дату'),currency:z.string()})
  .refine(v=>!v.date_from||!v.date_to||v.date_from<=v.date_to,{path:['date_to'],message:'Конец периода раньше начала'})
const grid={display:'grid',gridTemplateColumns:{xs:'minmax(0,1fr)',sm:'repeat(2,minmax(0,1fr))',lg:'repeat(3,minmax(0,1fr))'},gap:2}
function MoneyList({stat}) {
  return stat.by_currency.length?<Stack component="ul" spacing={.5} sx={{m:0,pl:2.5}}>{stat.by_currency.map(row=><Typography component="li" key={row.currency} sx={{overflowWrap:'anywhere',fontVariantNumeric:'tabular-nums'}}>{row.amount} {row.currency} · {row.count} шт.</Typography>)}</Stack>:<Typography color="text.secondary" variant="body2">Нет сумм за выбранный период.</Typography>
}
function Metric({label,stat,value,description}) {
  return <Paper component="section" aria-label={label} variant="outlined" sx={{p:2,minWidth:0}}><Typography component="h3" variant="subtitle1">{label}</Typography>
    <Typography variant="h4" component="p" sx={{my:1}}>{stat?stat.count:value}</Typography>{stat&&<MoneyList stat={stat}/>}
    {description&&<Typography variant="caption" color="text.secondary">{description}</Typography>}
  </Paper>
}
function QuerySection({title,query,children}) {
  useSessionError(query.error)
  return <Box component="section" aria-label={title} sx={{mt:4,minWidth:0}}><Typography component="h2" variant="h5" sx={{mb:2}}>{title}</Typography>
    <RequestState query={query} label={`Загрузка: ${title}`} forbiddenMessage="Нет доступа к аналитике."/>
    {!query.isError&&query.data&&children(query.data)}
  </Box>
}
function ManagerTable({items}) {
  if(!items.length)return <Typography>Нет показателей по менеджерам за выбранный период.</Typography>
  return <TableContainer role="region" aria-label="Таблица показателей менеджеров" tabIndex={0}><Table sx={{minWidth:700}}><TableHead><TableRow>{['Менеджер','Активные сделки','Выигранные сделки','Проигранные сделки'].map(label=><TableCell scope="col" key={label}>{label}</TableCell>)}</TableRow></TableHead>
    <TableBody>{items.map(row=><TableRow key={row.user_id}><TableCell sx={{overflowWrap:'anywhere',maxWidth:260}}>{row.full_name}</TableCell>{['active','won','lost'].map(key=><TableCell key={key}><Typography sx={{mb:1}}>Количество: {row[key].count}</Typography><MoneyList stat={row[key]}/></TableCell>)}</TableRow>)}</TableBody></Table></TableContainer>
}
export function DashboardPage() {
  const actor=useActor();const [search,setSearch]=useSearchParams()
  const params={date_from:search.get('date_from')||'',date_to:search.get('date_to')||'',currency:search.get('currency')||''}
  const serialized=JSON.stringify(params)
  const {control,register,handleSubmit,reset,formState:{errors}}=useForm({resolver:zodResolver(schema),defaultValues:params})
  useEffect(()=>reset(JSON.parse(serialized)),[serialized,reset])
  const catalog=useQuery({queryKey:['currencies'],queryFn:({signal})=>getCurrencies(signal),retry:false});useSessionError(catalog.error)
  const currencyValid=!params.currency||catalog.data?.some(row=>row.code===params.currency)
  const valid=schema.safeParse(params).success&&currencyValid
  const enabled=catalog.isSuccess&&!!valid
  const query=(section,canLoad=true)=>({queryKey:['dashboard',actor.id,actor.role,section,params],queryFn:({signal})=>getDashboard(section,params,signal),enabled:enabled&&canLoad,retry:false})
  const summary=useQuery(query('summary'));useSessionError(summary.error)
  const stages=useQuery(query('deals-by-stage',summary.isSuccess));const revenue=useQuery(query('revenue',summary.isSuccess));const sales=useQuery(query('sales-by-users',summary.isSuccess&&privileged(actor)))
  const apply=values=>{const next=new URLSearchParams();for(const [key,value] of Object.entries(values))if(value)next.set(key,value);setSearch(next)}
  const busy=[summary,stages,revenue,sales].some(q=>q.isFetching)
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="lg" sx={{py:4}}>
    <PageHeading>Dashboard</PageHeading><Typography sx={{mt:1,mb:3}}>{privileged(actor)?'Показатели отдела':'Личные показатели'} · Суммы отдельно по валютам</Typography>
    <Paper component="form" noValidate onSubmit={handleSubmit(apply)} variant="outlined" sx={{p:2,mb:3}} aria-label="Фильтры Dashboard"><Stack spacing={2}>
      <Stack direction={{xs:'column',sm:'row'}} spacing={2}>{[['date_from','Период с'],['date_to','Период по']].map(([name,label])=><TextField key={name} fullWidth type="date" label={label} {...register(name)} slotProps={{inputLabel:{shrink:true}}} error={!!errors[name]} helperText={errors[name]?.message}/>)}
        <Controller name="currency" control={control} render={({field})=><TextField fullWidth select label="Валюта Dashboard" {...field} slotProps={{inputLabel:{shrink:true},select:{displayEmpty:true,renderValue:value=>value||'Все валюты'}}}>
          <MenuItem value="">Все валюты</MenuItem>{[...new Set([...(catalog.data||[]).map(row=>row.code),...(field.value?[field.value]:[])])].map(code=><MenuItem key={code} value={code}>{code}</MenuItem>)}
        </TextField>}/></Stack>
      <Stack direction="row" sx={{gap:1,flexWrap:'wrap'}}><Button type="submit" variant="contained">Применить фильтры</Button><Button onClick={()=>setSearch({})}>Сбросить фильтры</Button><Button disabled={!enabled||busy} onClick={()=>{summary.refetch();if(summary.isSuccess){stages.refetch();revenue.refetch();if(privileged(actor))sales.refetch()}}}>Обновить показатели</Button></Stack>
    </Stack></Paper>
    <RequestState query={catalog} label="Загрузка валют Dashboard"/>
    {catalog.isSuccess&&!valid&&<Alert severity="error">Некорректные фильтры в адресе. Исправьте период или валюту и примените фильтры.</Alert>}
    {enabled&&<><RequestState query={summary} label="Загрузка сводки Dashboard" forbiddenMessage="Нет доступа к аналитике."/>
      {summary.error?.code==='COMPANY_NOT_CONFIGURED'&&<Alert severity="info">Для аналитики нужен часовой пояс компании.{actor.role==='admin'?<Button component={RouterLink} to="/settings/company">Настроить компанию</Button>:' Обратитесь к администратору.'}</Alert>}
      {!summary.isError&&summary.data&&<>
        <Typography variant="body2" sx={{mb:2}}>Часовой пояс: {summary.data.filters.timezone}. Бизнес-дата: {summary.data.filters.business_date}. {params.date_from||params.date_to?'Выбранный период':'За всё время'}.</Typography>
        <Box component="section" aria-label="Основные показатели"><Typography component="h2" variant="h5" sx={{mb:2}}>Основные показатели</Typography><Box sx={grid}>
          <Metric label="Всего клиентов" value={summary.data.clients.total} description="Неархивные, за всё время; валюта не ограничивает клиентов."/>
          <Metric label="Новые клиенты" value={summary.data.clients.new} description="По дате создания клиента."/>
          <Metric label="Активные сделки" stat={summary.data.deals.active}/><Metric label="Выигранные сделки" stat={summary.data.deals.won}/><Metric label="Проигранные сделки" stat={summary.data.deals.lost}/>
        </Box></Box>
        <Box component="section" aria-label="Статистика счетов" sx={{mt:4}}><Typography component="h2" variant="h5" sx={{mb:2}}>Статистика счетов</Typography><Box sx={grid}>
          <Metric label="Выставленные счета" stat={summary.data.invoices.issued} description="Без оплаченных и отменённых, по дате выставления."/>
          <Metric label="Оплаченные счета" stat={summary.data.invoices.paid} description="По дате оплаты."/>
          <Metric label="Просроченные счета" stat={summary.data.invoices.overdue} description="Входят в выставленные; срок оплаты наступил или прошёл."/>
        </Box></Box>
        <Box component="details" sx={{mt:3}}><Box component="summary" sx={{cursor:'pointer',py:1}}>Как считаются показатели</Box><Typography variant="body2">Показатели отражают текущие статусы и владельцев. Период активных сделок — дата создания; выигранных и проигранных — дата закрытия. Архивные сделки исключены, их счета сохранены. Личные клиенты — уникальные клиенты своих неархивных сделок. Валюта фильтрует сделки и счета. Даты — в часовом поясе компании. Месячные значения относятся к разным событиям, они не складываются. Отдельные блоки могут обновляться в разное время.</Typography></Box>
        <QuerySection title="Распределение сделок по этапам" query={stages}>{data=><StageChart items={data.items}/>}</QuerySection>
        <QuerySection title="Продажи по месяцам" query={revenue}>{data=><RevenueChart items={data.items}/>}</QuerySection>
        {privileged(actor)&&<QuerySection title="Показатели по менеджерам" query={sales}>{data=><ManagerTable items={data.items}/>}</QuerySection>}
      </>}
    </>}
  </Container>
}
