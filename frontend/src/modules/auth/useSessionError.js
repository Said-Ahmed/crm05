import { useEffect } from 'react'
import { useQueryClient } from '@tanstack/react-query'

export function useSessionError(error) {
  const client = useQueryClient()
  useEffect(() => {
    if (error?.status === 401) {
      void client.cancelQueries().then(() => {
        client.removeQueries({ predicate: (query) => query.queryKey[0] !== 'session' })
        client.setQueryData(['session'], null)
      })
    }
  }, [error, client])
}
