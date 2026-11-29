import { useEffect, useRef } from 'react'
import { Link as RouterLink } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Alert, Box, Button, Link, Table, TableBody, TableCell, TableContainer, TableHead, TableRow } from '@mui/material'
import { downloadDocument } from '../../services/documents.js'
import { useSessionError } from '../auth/useSessionError.js'
import { documentTypes } from './shared.js'

export function DownloadButton({ document }) {
  const controller = useRef(null); const client = useQueryClient(); const actorId = client.getQueryData(['session'])?.id
  useEffect(() => () => controller.current?.abort(), [])
  const mutation = useMutation({ mutationFn: () => { controller.current = new AbortController(); return downloadDocument(document.id, controller.current.signal) }, onSuccess: (blob) => {
    if (controller.current?.signal.aborted || client.getQueryData(['session'])?.id !== actorId) return
    const url = URL.createObjectURL(blob)
    const anchor = window.document.createElement('a'); anchor.href = url; anchor.download = document.original_filename
    anchor.click(); setTimeout(() => URL.revokeObjectURL(url), 0)
  } })
  useSessionError(mutation.error)
  return <Box><Button onClick={() => mutation.mutate()} disabled={mutation.isPending} aria-label={`Скачать: ${document.title}`}>{mutation.isPending ? 'Скачивание…' : 'Скачать'}</Button>
    {mutation.isPending && <Box role="status">Скачивание файла…</Box>}
    {mutation.error && <Alert severity="error">{mutation.error.message}</Alert>}</Box>
}
export function DocumentTable({ rows, returnUrl = '/documents' }) {
  return <TableContainer component="div" role="region" aria-label="Документы" tabIndex={0} sx={{ overflowX: 'auto' }}>
    <Table sx={{ minWidth: 620 }}><TableHead><TableRow>{['Название','Тип','Файл','Состояние','Действия'].map((label) => <TableCell key={label} scope="col">{label}</TableCell>)}</TableRow></TableHead>
      <TableBody>{rows.map((row) => <TableRow key={row.id}>
        <TableCell sx={{ overflowWrap: 'anywhere', maxWidth: 260 }}><Link component={RouterLink} to={`/documents/${row.id}`} state={{ documentReturnUrl: returnUrl }}>{row.title}</Link></TableCell>
        <TableCell>{documentTypes[row.document_type]}</TableCell><TableCell sx={{ overflowWrap: 'anywhere', maxWidth: 220 }}>{row.original_filename}</TableCell>
        <TableCell>{row.archived_at ? 'Архив' : 'Доступен'}</TableCell><TableCell><DownloadButton document={row} /></TableCell>
      </TableRow>)}</TableBody></Table>
  </TableContainer>
}
