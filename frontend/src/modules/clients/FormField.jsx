import { Controller } from 'react-hook-form'
import { TextField } from '@mui/material'

export function FormField({ control, name, label, ...props }) {
  return <Controller control={control} name={name} render={({ field: { ref, ...field }, fieldState }) =>
    <TextField {...field} inputRef={ref} label={label} fullWidth error={!!fieldState.error}
      helperText={fieldState.error?.message} {...props} />
  } />
}
