import {useEffect,useRef,useState} from 'react'
import {Link as RouterLink,useSearchParams} from 'react-router-dom'
import {useMutation,useQueryClient} from '@tanstack/react-query'
import {useForm} from 'react-hook-form'
import {zodResolver} from '@hookform/resolvers/zod'
import {z} from 'zod'
import {Alert,Box,Button,Container,Link,Paper,Stack,TextField,Typography} from '@mui/material'
import {PageHeading} from '../../components/PageHeading.jsx'
import {useSessionError} from '../auth/useSessionError.js'
import {useActor} from '../deals/shared.js'
import {askAssistant,indexDocuments} from '../../services/assistant.js'

const schema=z.object({message:z.string().trim().min(1,'Введите вопрос').max(4000,'Не более 4000 символов')})
const examples=['Какие мои счета просрочены?','Покажи выигранные сделки и суммы по валютам за текущий месяц.','Найди в документах условия предоплаты.','Подготовь черновик напоминания об оплате счёта.']
export function AssistantPage(){
  const [search]=useSearchParams()
  return <AssistantSession key={`${search.get('client_id')||''}:${search.get('deal_id')||''}`}/>
}
function AssistantSession(){
  const [search]=useSearchParams();const actor=useActor();const cache=useQueryClient();const controller=useRef(null)
  const [messages,setMessages]=useState([]);const [indexed,setIndexed]=useState(null)
  const client_id=search.get('client_id');const deal_id=search.get('deal_id')
  const action=search.get('action')
  const prompt=client_id?'Подготовь краткую справку по клиенту: сделки, счета, документы, последние изменения. Укажи, что требует внимания.':deal_id?'Проанализируй сделку: факты, последние изменения, счета, договоры, риски и рекомендуемые следующие шаги. Отделяй факты от предположений.':''
  const {register,handleSubmit,setValue,reset,formState:{errors}}=useForm({resolver:zodResolver(schema),defaultValues:{message:prompt}})
  useEffect(()=>()=>controller.current?.abort(),[])
  const sameActor=()=>cache.getQueryData(['session'])?.id===actor.id
  const ask=useMutation({gcTime:0,mutationFn:async({message})=>{
    controller.current=new AbortController()
    const signal=controller.current.signal
    const response=await askAssistant({message,...(client_id?{client_id}:{}),...(deal_id?{deal_id}:{})},signal)
    return {...response,requestSignal:signal}
  },onSuccess:(result,values)=>{if(sameActor()&&!result.requestSignal.aborted){setMessages(current=>[...current.slice(-9),{question:values.message,...result}]);reset({message:''})}}})
  const index=useMutation({gcTime:0,mutationFn:async(document_id)=>{
    controller.current=new AbortController();const signal=controller.current.signal;const response=await indexDocuments(document_id?{document_id}:{},signal);return {...response,requestSignal:signal}
  },onSuccess:result=>{if(sameActor()&&!result.requestSignal.aborted)setIndexed(result)}})
  useSessionError(ask.error);useSessionError(index.error)
  const busy=ask.isPending||index.isPending
  return <Container component="main" id="main-content" tabIndex={-1} maxWidth="md" sx={{py:4}}><PageHeading>AI-помощник</PageHeading>
    <Alert severity="info" sx={{my:2}}>Помощник читает доступные вам данные CRM. Выбранные сведения и вопрос передаются в Groq. Проверяйте выводы по источникам. Подготовленные сообщения отправляете вы.</Alert>
    <Typography sx={{mb:2}}>Каждый вопрос обрабатывается отдельно. Для продолжения укажите клиента, сделку или номер счёта в новом вопросе.</Typography>
    {(client_id||deal_id)&&<Paper variant="outlined" sx={{p:2,mb:2,overflowWrap:'anywhere'}}><Typography>Контекст: {client_id?'клиент':'сделка'}</Typography><Button component={RouterLink} to={client_id?`/clients/${encodeURIComponent(client_id)}`:`/deals/${encodeURIComponent(deal_id)}`}>Открыть карточку</Button><Button onClick={()=>setValue('message',prompt)}>Подготовить {client_id?'справку':'анализ'}</Button></Paper>}
    <Stack direction="row" sx={{gap:1,flexWrap:'wrap',mb:2}}>{!action&&examples.map(value=><Button key={value} variant="outlined" disabled={busy} onClick={()=>setValue('message',value,{shouldValidate:true})}>{value}</Button>)}</Stack>
    <Box component="section" aria-label="Ответы помощника"><Stack spacing={2}>{messages.map((item,i)=><Paper component="article" key={i} variant="outlined" sx={{p:2,overflowWrap:'anywhere'}}><Typography component="h2" variant="subtitle1" sx={{mb:2}}>Вопрос: {item.question}</Typography>
      <Typography sx={{whiteSpace:'pre-wrap'}}>{item.answer}</Typography>{item.warnings.map((warning,j)=><Alert key={j} severity="warning" sx={{mt:1}}>{warning}</Alert>)}
      {!!item.sources.length&&<><Typography component="h3" variant="subtitle1" sx={{mt:2}}>Источники</Typography><Stack component="ul" spacing={1} sx={{pl:2}}>{item.sources.map(source=><Box component="li" key={source.id}>
        <Link component={RouterLink} to={source.url}>{source.title}</Link>{source.locator&&<Typography variant="caption" sx={{ml:1}}>{source.locator}</Typography>}
        {source.quote&&<Box component="blockquote" sx={{m:1,borderLeft:'3px solid',borderColor:'divider',pl:2,whiteSpace:'pre-wrap'}}>{source.quote}</Box>}
      </Box>)}</Stack></>}
    </Paper>)}</Stack></Box>
    <Stack component="form" noValidate spacing={2} sx={{my:3}} onSubmit={handleSubmit(values=>ask.mutate(values))}>
      <TextField fullWidth multiline minRows={3} label="Вопрос помощнику" {...register('message')} error={!!errors.message} helperText={errors.message?.message} disabled={busy}/>
      <Stack direction="row" sx={{gap:1,flexWrap:'wrap'}}><Button type="submit" variant="contained" disabled={busy}>Спросить</Button><Button disabled={busy||!messages.length} onClick={()=>{setMessages([]);ask.reset()}}>Очистить ответы</Button></Stack>
    </Stack>
    {ask.isPending&&<Typography role="status">Помощник изучает данные…</Typography>}{ask.error&&ask.error.name!=='AbortError'&&<Alert severity="error">{ask.error.message}</Alert>}
    <Paper component="section" variant="outlined" sx={{p:2,mt:3}} aria-label="Поиск по документам"><Typography component="h2" variant="h6">Поиск по документам</Typography>
      <Typography sx={{my:1}}>Перед поиском подготовьте текст документов. За один шаг обрабатываются до трёх доступных файлов. Сканы без текста требуют OCR; поиск по ключевым словам может не найти перефразированное условие.</Typography>
      <Button disabled={busy} onClick={()=>index.mutate(null)}>Подготовить документы к поиску</Button>
      {index.isPending&&<Typography role="status">Подготовка документов…</Typography>}{index.error&&index.error.name!=='AbortError'&&<Alert severity="error">{index.error.message}</Alert>}
      {indexed&&<Alert severity={indexed.items.some(row=>row.status!=='indexed')?'warning':'success'}>Обработано: {indexed.items.length}. Осталось: {indexed.remaining}. {indexed.items.some(row=>row.status!=='indexed')?'Некоторые файлы обработаны частично, не содержат текста или не прочитаны.':''}</Alert>}
      {indexed?.items.map(row=><Box key={row.document_id} sx={{mt:1,overflowWrap:'anywhere'}}><Link component={RouterLink} to={`/documents/${row.document_id}`}>Документ</Link> · {{indexed:'Готов',partial:'Частично',empty:'Нет текста',failed:'Ошибка чтения'}[row.status]}
        {row.status!=='indexed'&&<Button disabled={busy} onClick={()=>index.mutate(row.document_id)}>Повторить подготовку</Button>}</Box>)}
    </Paper>
  </Container>
}
