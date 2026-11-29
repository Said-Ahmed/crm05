import {Box,Paper,Stack,Table,TableBody,TableCell,TableContainer,TableHead,TableRow,Typography} from '@mui/material'

import {barWidth,cents} from './moneyGeometry.js'

const series=[['won','Выигранные сделки','#245b66'],['issued','Выставленные счета','#866329'],['paid','Оплаченные счета','#4d638b']]
function Bar({label,amount,count,currency,maximum,color='#245b66'}) {
  return <Box sx={{my:1.5}}><Stack direction="row" sx={{justifyContent:'space-between',gap:1,flexWrap:'wrap'}}>
    <Typography variant="body2" sx={{overflowWrap:'anywhere'}}>{label}</Typography>
    <Typography variant="body2" sx={{fontVariantNumeric:'tabular-nums',overflowWrap:'anywhere'}}>{amount} {currency} · {count} шт.</Typography>
  </Stack><Box aria-hidden="true" sx={{height:12,bgcolor:'#edf1f5',borderRadius:1,mt:.5}}><Box sx={{height:'100%',width:`${barWidth(amount,maximum)}%`,bgcolor:color,borderRadius:1}}/></Box></Box>
}
function DataTable({title,head,rows}) {
  return <Box component="details" sx={{mt:2}}><Box component="summary" sx={{cursor:'pointer',color:'primary.main',py:1}}>{title}</Box>
    <TableContainer role="region" aria-label={title} tabIndex={0}><Table size="small" sx={{minWidth:480}}><TableHead><TableRow>{head.map(label=><TableCell key={label} scope="col">{label}</TableCell>)}</TableRow></TableHead>
      <TableBody>{rows.map((row,i)=><TableRow key={i}>{row.map((value,j)=><TableCell key={j} sx={{overflowWrap:'anywhere'}}>{value}</TableCell>)}</TableRow>)}</TableBody></Table></TableContainer>
  </Box>
}
export function StageChart({items}) {
  const currencies=[...new Set(items.flatMap(row=>row.by_currency.map(value=>value.currency)))].sort()
  if(!currencies.length)return <Typography>Сделок за выбранный период нет.</Typography>
  return <Stack spacing={2}>{currencies.map(currency=>{
    const rows=items.flatMap(row=>row.by_currency.filter(v=>v.currency===currency).map(value=>({...value,label:row.stage_name,id:row.stage_id})))
    const maximum=rows.reduce((max,row)=>cents(row.amount)>max?cents(row.amount):max,0n)
    return <Paper component="section" variant="outlined" sx={{p:2,minWidth:0}} key={currency} aria-label={`Этапы сделок — ${currency}`}>
      <Typography component="h3" variant="subtitle1" fontWeight={700}>{currency}</Typography>
      {rows.map(row=><Bar key={row.id} {...row} currency={currency} maximum={maximum}/>)}
      <DataTable title={`Данные по этапам — ${currency}`} head={['Этап','Количество','Сумма']} rows={rows.map(row=>[row.label,row.count,`${row.amount} ${currency}`])}/>
    </Paper>
  })}</Stack>
}
export function RevenueChart({items}) {
  const currencies=[...new Set(items.map(row=>row.currency))].sort()
  if(!currencies.length)return <Typography>Продаж и счетов за выбранный период нет.</Typography>
  return <Stack spacing={2}>{currencies.map(currency=>{
    const rows=items.filter(row=>row.currency===currency)
    const maximum=rows.reduce((max,row)=>series.reduce((m,[key])=>cents(row[key].amount)>m?cents(row[key].amount):m,max),0n)
    return <Paper component="section" variant="outlined" sx={{p:2,minWidth:0}} key={currency} aria-label={`Продажи по месяцам — ${currency}`}>
      <Typography component="h3" variant="subtitle1" fontWeight={700}>{currency}</Typography>
      {rows.map(row=><Box key={row.month} sx={{mt:2}}><Typography component="h4" variant="subtitle2">{row.month.slice(0,7)}</Typography>
        {series.map(([key,label,color])=><Bar key={key} label={label} {...row[key]} currency={currency} maximum={maximum} color={color}/>)}</Box>)}
      <DataTable title={`Данные по месяцам — ${currency}`} head={['Месяц','Показатель','Количество','Сумма']} rows={rows.flatMap(row=>series.map(([key,label])=>[row.month.slice(0,7),label,row[key].count,`${row[key].amount} ${currency}`]))}/>
    </Paper>
  })}</Stack>
}
