import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm, useWatch } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Alert, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Stack } from '@mui/material'
import { changeDealStage } from '../../services/deals.js'
import { FormField } from '../clients/FormField.jsx'
import { useSessionError } from '../auth/useSessionError.js'
import { canMove, publishDeal, useActor } from './shared.js'

export function StageDialog({ deal, stages, target, onClose, onSuccess }) {
  const client = useQueryClient()
  const actor = useActor()
  const [actorId] = useState(actor?.id)
  const schema = z.object({ stage_id: z.string().min(1, 'Выберите этап'), lost_reason: z.string().trim() })
    .refine((v) => !stages.find((s) => s.id === v.stage_id)?.is_lost || !!v.lost_reason, { path: ['lost_reason'], message: 'Укажите причину проигрыша' })
  const { control, handleSubmit } = useForm({ resolver: zodResolver(schema), defaultValues: { stage_id: target?.id || '', lost_reason: '' } })
  const stageId = useWatch({ control, name: 'stage_id' })
  const stage = stages.find((s) => s.id === stageId)
  const mutation = useMutation({ mutationFn: (values) => changeDealStage(deal.id, { stage_id: values.stage_id, ...(stage?.is_lost ? { lost_reason: values.lost_reason } : {}) }),
    onSuccess: async (record) => { if (await publishDeal(client, record, actorId)) { onSuccess?.(); onClose() } },
    onError: () => { void client.invalidateQueries({ queryKey: ['deals'] }); void client.invalidateQueries({ queryKey: ['client-deals'] }) },
  })
  useSessionError(mutation.error)
  return <Dialog open onClose={() => !mutation.isPending && onClose()} fullWidth maxWidth="sm" aria-labelledby="stage-title">
    <DialogTitle id="stage-title">Изменение этапа: {deal.title}</DialogTitle>
    <Box component="form" noValidate onSubmit={handleSubmit((values) => mutation.mutate(values))}>
      <DialogContent><Stack spacing={2}>
        {mutation.isError && <Alert severity="error">{mutation.error.message}</Alert>}
        {mutation.isPending && <Box role="status">Изменение этапа…</Box>}
        <FormField control={control} name="stage_id" label="Новый этап" select disabled={mutation.isPending}>
          <MenuItem value="">Выберите этап</MenuItem>
          {stages.filter((s) => s.id === stageId || (s.id !== deal.stage_id && canMove(actor, deal, s))).map((s) => <MenuItem key={s.id} value={s.id} disabled={s.id === deal.stage_id || !canMove(actor, deal, s)}>{s.name}</MenuItem>)}
        </FormField>
        {stage?.is_lost && <FormField control={control} name="lost_reason" label="Причина проигрыша" required multiline minRows={3} disabled={mutation.isPending} />}
        {(stage?.is_won || stage?.is_lost) && <Alert severity="warning">Подтвердите закрытие сделки. Дату закрытия установит сервер.</Alert>}
        {deal.closed_at && stage && !stage.is_won && !stage.is_lost && <Alert severity="info">Сделка будет открыта повторно. Дата закрытия и текущая причина проигрыша будут очищены; история сохранится.</Alert>}
      </Stack></DialogContent>
      <DialogActions><Button onClick={onClose} disabled={mutation.isPending}>Отмена</Button><Button type="submit" variant="contained" disabled={mutation.isPending || [403,404].includes(mutation.error?.status) || !stage || stage.id === deal.stage_id || !canMove(actor, deal, stage)}>Подтвердить переход</Button></DialogActions>
    </Box>
  </Dialog>
}
