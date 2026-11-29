import { useEffect, useRef } from 'react'
import { Typography } from '@mui/material'

export function PageHeading({ children, ...props }) {
  const ref = useRef(null)
  useEffect(() => {
    document.title = `${children} — CRM`
    ref.current?.focus()
  }, [children])
  return <Typography ref={ref} variant="h4" component="h1" tabIndex={-1} {...props}>{children}</Typography>
}
