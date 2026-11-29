import { useEffect } from 'react'
import { useQueryClient } from '@tanstack/react-query'

const isPrivate = (query) => query.queryKey[0] !== 'session'

export async function clearPrivateQueries(client) {
  await client.cancelQueries({ predicate: isPrivate })
  client.removeQueries({ predicate: isPrivate })
}

export async function endSession(client) {
  await client.cancelQueries()
  client.removeQueries({ predicate: isPrivate })
  client.setQueryData(['session'], null)
}

export function useSessionError(error) {
  const client = useQueryClient()
  useEffect(() => {
    if (error?.status === 401) void endSession(client)
  }, [error, client])
}
